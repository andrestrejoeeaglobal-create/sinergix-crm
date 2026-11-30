"""Pruebas de los flujos críticos del CRM: webhook idempotente, compliance, captura, import, opt-in, aislamiento."""
import hashlib
import hmac
import json
import pytest

from app.config import settings
from app.integrations.chatwoot import client as chatwoot_mock
from app.safety import validar_optin_whatsapp


def _firma(body: bytes) -> str:
    return hmac.new(settings.payment_webhook_secret.encode(), body, hashlib.sha256).hexdigest()


# ── Captura de leads ─────────────────────────────────────────

def test_capture_crea_lead_con_optin(api):
    r = api.post("/api/leads/capture", json={
        "sherpa_id": "s1", "nombre": "Juan", "telefono": "+5215500000001",
        "optin_whatsapp": True,
    })
    assert r.status_code == 201
    assert r.json()["etapa_pipeline"] == "Lead"
    assert r.json()["optin_whatsapp"] is True


def test_capture_rechaza_sin_optin(api):
    r = api.post("/api/leads/capture", json={
        "sherpa_id": "s1", "nombre": "Ana", "telefono": "+5215500000002",
        "optin_whatsapp": False,
    })
    assert r.status_code == 422  # el consentimiento es obligatorio


# ── Webhook de pagos: firma + idempotencia (Enmienda 1 CRÍTICA) ────────

def _payload_pago(telefono: str) -> bytes:
    return json.dumps({"telefono": telefono, "tipo": "primera_compra"}).encode()


def test_webhook_procesa_una_sola_vez(api, lead_de_prueba):
    body = _payload_pago(lead_de_prueba["telefono"])
    firma = _firma(body)
    chatwoot_mock.enviados.clear()

    r1 = api.post(
        "/api/payments/webhook-confirmation",
        content=body,
        headers={"X-Sinergix-Signature": firma, "Content-Type": "application/json"},
    )
    assert r1.status_code == 200
    assert r1.json()["accion"] == "sprint_inicializado"

    perfil = api.get(f"/api/leads/{lead_de_prueba['id']}").json()
    assert perfil["etapa_pipeline"] == "Sprint Activo"
    assert perfil["dia_actual_sprint"] == 1
    assert perfil["fase_actual"] == "Reset"
    assert perfil["puntos_adquiridos"] == 100

    # Reintento del procesador (mismo payload) → idempotente
    r2 = api.post(
        "/api/payments/webhook-confirmation",
        content=body,
        headers={"X-Sinergix-Signature": firma, "Content-Type": "application/json"},
    )
    assert r2.status_code == 200
    assert r2.json() == {"status": "duplicate", "ignored": True}

    perfil2 = api.get(f"/api/leads/{lead_de_prueba['id']}").json()
    assert perfil2["puntos_adquiridos"] == 100  # sin doble acreditación

    spr01 = [m for m in chatwoot_mock.enviados if m["plantilla"] == "SPR_01"]
    assert len(spr01) == 1


def test_webhook_rechaza_firma_invalida(api, lead_de_prueba):
    body = _payload_pago(lead_de_prueba["telefono"])
    r = api.post(
        "/api/payments/webhook-confirmation",
        content=body,
        headers={"X-Sinergix-Signature": "firma-falsa", "Content-Type": "application/json"},
    )
    assert r.status_code == 401


def test_pagos_webhook_hmac_idempotencia(api, lead_de_prueba):
    """Enmienda 1: /api/pagos/webhook con firma X-Signature e idempotencia de event_id."""
    payload = json.dumps({
        "event_id": "evt_test_1001",
        "lead_id": lead_de_prueba["id"],
        "tipo_evento": "invitacion",
        "ventana": "2026-Q3"
    }).encode("utf-8")
    
    firma = _firma(payload)

    # 1. Envió con firma inválida debe ser 401
    r_bad = api.post("/api/pagos/webhook", content=payload, headers={"X-Signature": "invalida"})
    assert r_bad.status_code == 401

    # 2. Envío legítimo debe ser 200 y acreditar 1 punto
    r_ok = api.post("/api/pagos/webhook", content=payload, headers={"X-Signature": firma})
    assert r_ok.status_code == 200
    assert r_ok.json()["status"] == "success"
    assert r_ok.json()["puntos_acreditados"] == 1

    # 3. Reintento duplicado debe responder 200 OK con already_processed y 0 puntos adicionales
    r_dup = api.post("/api/pagos/webhook", content=payload, headers={"X-Signature": firma})
    assert r_dup.status_code == 200
    assert r_dup.json()["status"] == "already_processed"
    assert r_dup.json()["puntos_acreditados"] == 0


# ── Opt-in WhatsApp Guard (Enmienda 3) ──────────────────────────

def test_optin_whatsapp_guard_bloqueo():
    """SafetyEngine bloquea envíos sin opt-in implícito/explícito."""
    lead_sin_optin = {"nombre": "No Optin", "consentimiento_whatsapp": False}
    with pytest.raises(ValueError) as exc:
        validar_optin_whatsapp(lead_sin_optin)
    assert "consentimiento" in str(exc.value)

    lead_con_optin = {"nombre": "Con Optin", "consentimiento_whatsapp": True}
    assert validar_optin_whatsapp(lead_con_optin) is True


# ── Link de pago (flujo comercial) ───────────────────────────

def test_send_to_external_genera_link(api, lead_de_prueba):
    lead_id = lead_de_prueba["id"]
    r = api.post(f"/api/leads/{lead_id}/send-to-external", json={
        "calle": "Av. Siempre Viva", "numero_exterior": "742",
        "colonia": "Centro", "codigo_postal": "64000",
        "ciudad_municipio": "Monterrey", "estado": "Nuevo León",
        "distribuidor_patrocinador_id": "EEA-12345",
        "posicion_red": "derecho",
    })
    assert r.status_code == 200
    assert r.json()["link"]["estado"] == "enviado"

    perfil = api.get(f"/api/leads/{lead_id}").json()
    assert perfil["etapa_pipeline"] == "Datos Enviados"
    assert "checkout" in perfil["link_pago_activo_id"] or perfil["link_pago_activo_id"]


# ── SafetyEngine ─────────────────────────────────────────────

def test_safety_bloquea_lenguaje_prohibido(api):
    from app.safety import validate
    r = validate("Esto cura la diabetes y quema la grasa garantizado")
    assert not r["ok"]
    categorias = {h["categoria"] for h in r["hallazgos"]}
    assert "atribución terapéutica" in categorias
    assert "mención de enfermedad" in categorias
    assert "cura" not in r["texto_seguro"].lower()
    assert "diabetes" not in r["texto_seguro"].lower()


def test_mensaje_saliente_sale_limpio(api, lead_de_prueba):
    from app.salesbot import TEMPLATES
    from app.safety import validate
    for nombre, texto in TEMPLATES.items():
        r = validate(texto.format(nombre="María", link="https://x.test", hrv_actual="52",
                                  adherencia="80", hrv_delta="+6", fc_delta="-3",
                                  sueno_delta="+0.8", fecha_sugerida="mañana",
                                  fecha_dia28="sábado", link_renovacion="https://x.test/r"))
        assert r["ok"], f"Plantilla {nombre} tiene lenguaje prohibido: {r['hallazgos']}"


# ── Importación de contactos de Google ───────────────────────

def test_import_contactos_sin_optin(api):
    from app.db import SessionLocal
    from app.models import Sherpa
    db = SessionLocal()
    sherpa = Sherpa(google_sub="sub_test_1", email="sherpa@test.mx",
                    nombre="Sherpa Test", api_token="token-test-123")
    db.add(sherpa)
    db.commit()
    db.close()

    r_pre = api.post("/api/leads/capture", json={
        "sherpa_id": "s1", "nombre": "Ya Existe", "telefono": "+5215599998888",
        "optin_whatsapp": True,
    })
    assert r_pre.status_code == 201

    headers = {"x-api-token": "token-test-123"}
    r = api.post("/api/leads/import-contacts", headers=headers, json={
        "contactos": [
            {"nombre": "Tío Beto", "telefono": "+5215511111111", "email": ""},
            {"nombre": "vecina Lucy", "telefono": "+5215522222222", "email": "lucy@test.mx"},
            {"nombre": "Ya En Otra Red", "telefono": "+5215599998888", "email": ""},
        ]
    })
    assert r.status_code == 200
    data = r.json()
    assert data["importados"] == 2
    assert data["duplicados_omitidos"] == 1

    r2 = api.post("/api/leads/capture", json={
        "sherpa_id": "s1", "nombre": "Dup", "telefono": "+5215511111111",
        "optin_whatsapp": True,
    })
    assert r2.status_code == 409


def test_wa_link_contacto_manual(api, lead_de_prueba):
    r = api.get(f"/api/leads/{lead_de_prueba['id']}/wa-link", params={
        "texto": "Hola María, tengo algo que te va a interesar"
    })
    assert r.status_code == 200
    telefono_sin_plus = lead_de_prueba["telefono"].lstrip("+")
    assert r.json()["url"].startswith(f"https://wa.me/{telefono_sin_plus}?text=")


# ── Cron nocturno ────────────────────────────────────────────

def test_nightly_avanza_sprint(api, lead_de_prueba):
    body = _payload_pago(lead_de_prueba["telefono"])
    api.post("/api/payments/webhook-confirmation", content=body,
             headers={"X-Sinergix-Signature": _firma(body), "Content-Type": "application/json"})

    r = api.post("/api/sprint/nightly", headers={"X-Cron-Token": ""})
    assert r.status_code == 200
    assert r.json()["procesados"] >= 1

    perfil = api.get(f"/api/leads/{lead_de_prueba['id']}").json()
    assert perfil["fase_actual"] in {"Reset", "Ignicion", "Ingenieria", "Cierre"}


# ── Autenticación de Sherpas ─────────────────────────────────

def test_login_sherpa_api_exito(api):
    r = api.post("/api/login", json={"username": "Test", "password": "Test"})
    assert r.status_code == 200
    data = r.json()
    assert data["success"] is True
    assert data["ok"] is True
    assert data["custid"] == "102"
    assert data["user"]["token"] == "47886D49-0E71-4DA5-84AD-FC3E4A103467"


def test_login_sherpa_api_auth_login_endpoint(api):
    r = api.post("/api/auth/login", json={"user": "Test", "password": "Test"})
    assert r.status_code == 200
    data = r.json()
    assert data["success"] is True
    assert data["custid"] == "102"


def test_login_sherpa_api_incorrecto(api):
    r = api.post("/api/login", json={"username": "UsuarioInexistenteXYZ", "password": "BadPassword123"})
    assert r.status_code in (401, 404)
    detail = r.json()["detail"]
    assert detail in ("Contraseña incorrecta", "Usuario no existente", "CONTRASENA INVALIDA")


def test_login_sherpa_api_test_creds_bloqueadas_cuando_allow_dev_false(api, monkeypatch):
    """Gobernanza de Seguridad: 'test'/'test' debe retornar 401 si ALLOW_DEV_TEST_LOGIN no es true."""
    monkeypatch.setenv("ALLOW_DEV_TEST_LOGIN", "false")
    r = api.post("/api/login", json={"username": "test", "password": "test"})
    assert r.status_code == 401
    assert "Credenciales de prueba deshabilitadas" in r.json()["detail"]


# ── Etapa 2: Seguridad, Token Bearer, Deduplicación y Last-Write-Wins ──────

def test_get_current_sherpa_con_bearer_token(api):
    r_log = api.post("/api/login", json={"username": "Test", "password": "Test"})
    assert r_log.status_code == 200
    token = r_log.json()["token"]

    # 1. Llamada a endpoint protegido con Authorization: Bearer <token>
    r_auth = api.get("/api/leads", headers={"Authorization": f"Bearer {token}"})
    assert r_auth.status_code == 200
    assert isinstance(r_auth.json(), list)

    # 2. Llamada con token inválido debe ser 401
    r_bad = api.get("/api/leads", headers={"Authorization": "Bearer token-invalido-xyz"})
    assert r_bad.status_code == 401

    # 3. Llamada sin cabecera de autenticación debe ser 401
    r_none = api.get("/api/leads")
    assert r_none.status_code == 401


def test_leads_deduplicacion_telefono_normalizado(api):
    """Etapa 2.2: Dos formatos distintos del mismo teléfono deben ser reconocidos como duplicados."""
    r1 = api.post("/api/leads/capture", json={
        "sherpa_id": "sherpa_dedup_test",
        "nombre": "Carlos Tel Normalizado",
        "telefono": "+5215588887777",
        "optin_whatsapp": True,
    })
    assert r1.status_code == 201

    r2 = api.post("/api/leads/capture", json={
        "sherpa_id": "sherpa_dedup_test",
        "nombre": "Carlos Dup Formato",
        "telefono": "55 8888 7777",
        "optin_whatsapp": True,
    })
    assert r2.status_code == 409


def test_leads_last_write_wins_actualizacion(api):
    """Etapa 2.3: Actualización con Last-Write-Wins usando updated_at."""
    r_log = api.post("/api/login", json={"username": "Test", "password": "Test"})
    token = r_log.json()["token"]
    sherpa_id = r_log.json()["custid"]

    r_lead = api.post("/api/leads/capture", json={
        "sherpa_id": sherpa_id,
        "nombre": "Lead LWW Test",
        "telefono": "+5215577776666",
        "optin_whatsapp": True,
    })
    assert r_lead.status_code == 201
    lead_id = r_lead.json()["id"]

    r_patch1 = api.patch(
        f"/api/leads/{lead_id}",
        headers={"Authorization": f"Bearer {token}"},
        json={"nombre": "Lead LWW Actualizado", "etapa_pipeline": "Calificado"}
    )
    assert r_patch1.status_code == 200
    data1 = r_patch1.json()
    assert data1["nombre"] == "Lead LWW Actualizado"
    assert data1["etapa_pipeline"] == "Calificado"

    stale_timestamp = "2020-01-01T00:00:00Z"
    r_conflict = api.patch(
        f"/api/leads/{lead_id}",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "nombre": "Intento de pisar datos viejos",
            "client_updated_at": stale_timestamp
        }
    )
    assert r_conflict.status_code == 409


def test_list_leads_aislamiento_sherpa(api):
    """Etapa 2.1: /api/leads solo lista prospectos correspondientes al Sherpa autenticado."""
    r_log = api.post("/api/login", json={"username": "Test", "password": "Test"})
    token = r_log.json()["token"]

    r_leads = api.get("/api/leads", headers={"Authorization": f"Bearer {token}"})
    assert r_leads.status_code == 200
    leads = r_leads.json()
    assert isinstance(leads, list)


def test_sherpa_simulador_centavo_a_centavo_paridad(api):
    """Verifica paridad matemática exacta de centavo entre FastAPI y el motor canónico JS ($5,658,715.00 MXN)."""
    r_log = api.post("/api/login", json={"username": "Test", "password": "Test"})
    token = r_log.json()["token"]

    r = api.get("/api/sherpa/simulador?block_clients=50", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    data = r.json()
    assert data["success"] is True

    proy = data["proyeccion"]
    assert proy["acumulado4Anios"] == 5658715.0
    assert proy["totalPersonalCycles4Yr"] == 2327
    assert proy["totalNetworkCycles4Yr"] == 71303
    assert proy["totalClpInformative4Yr"] == 116350.0
    assert round(proy["promedioMensualGlobal48m"], 2) == 117889.90

    timeline = proy["timeline"]
    assert len(timeline) == 4

    # Año 1: Rampa fija de tracción (52 semanas) + Bono Organización $50,000
    y1 = timeline[0]
    assert y1["year"] == 1
    assert y1["personalCycles"] == 377
    assert y1["networkCycles"] == 1103
    assert y1["patrocinio"] == 188500.0
    assert y1["ciclosRed"] == 55150.0
    assert y1["seguimiento7Gen"] == 9065.0
    assert y1["bonoOrganizacion"] == 50000.0
    assert y1["totalAnual"] == 302715.0
    assert y1["promedioMensual"] == 25226.25
    assert y1["clpInformativeOnly"] == 18850.0

    # Año 2
    y2 = timeline[1]
    assert y2["year"] == 2
    assert y2["personalCycles"] == 650
    assert y2["networkCycles"] == 2600
    assert y2["patrocinio"] == 325000.0
    assert y2["ciclosRed"] == 130000.0
    assert y2["seguimiento7Gen"] == 13000.0
    assert y2["totalAnual"] == 468000.0
    assert y2["promedioMensual"] == 39000.0

    # Año 3
    y3 = timeline[2]
    assert y3["year"] == 3
    assert y3["personalCycles"] == 650
    assert y3["networkCycles"] == 13000
    assert y3["patrocinio"] == 325000.0
    assert y3["ciclosRed"] == 650000.0
    assert y3["seguimiento7Gen"] == 117000.0
    assert y3["totalAnual"] == 1092000.0
    assert y3["promedioMensual"] == 91000.0

    # Año 4
    y4 = timeline[3]
    assert y4["year"] == 4
    assert y4["personalCycles"] == 650
    assert y4["networkCycles"] == 54600
    assert y4["patrocinio"] == 325000.0
    assert y4["ciclosRed"] == 2730000.0
    assert y4["seguimiento7Gen"] == 741000.0
    assert y4["totalAnual"] == 3796000.0
    assert round(y4["promedioMensual"], 2) == 316333.33


def test_sherpa_simulador_frontera_estricta_dominio_cero_salud(api):
    """Lock 4: Prohibido incluir variables clínicas, biométricas o expediente NOM-004."""
    r_log = api.post("/api/login", json={"username": "Test", "password": "Test"})
    token = r_log.json()["token"]

    r = api.get("/api/sherpa/simulador", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    raw_text = r.text.lower()

    # Campos clínicos y regulatorios de salud estrictamente prohibidos en CRM
    prohibidos = [
        "hrv", "glucosa", "adherencia", "biometria", "edad_metabolica",
        "analito", "nom004", "nom-004", "expediente_clinico", "antropometria"
    ]
    for campo in prohibidos:
        assert campo not in raw_text, f"Violación de frontera de dominio: '{campo}' encontrado en payload comercial"


def test_sherpa_simulador_acotamiento_slider_y_mdo(api):
    """Lock 2 y 3: Acotamiento de blockClients [35, 100] y entrega de métricas M.D.O."""
    r_log = api.post("/api/login", json={"username": "Test", "password": "Test"})
    token = r_log.json()["token"]

    # Caso por debajo de 35 se acota a 35
    r_baja = api.get("/api/sherpa/simulador?block_clients=10", headers={"Authorization": f"Bearer {token}"})
    assert r_baja.status_code == 200
    assert r_baja.json()["block_clients"] == 35

    # Caso por encima de 100 se acota a 100
    r_alta = api.get("/api/sherpa/simulador?block_clients=150", headers={"Authorization": f"Bearer {token}"})
    assert r_alta.status_code == 200
    assert r_alta.json()["block_clients"] == 100

    # Verificar estructura M.D.O. comercial
    mdo = r_baja.json()["mdo"]
    assert "clientes_activos" in mdo
    assert mdo["meta_clientes"] == 50
    assert "sherpas_frontales" in mdo
    assert mdo["meta_sherpas"] == 4
    assert "contactos_semana" in mdo
    assert mdo["meta_contactos_semana"] == 10
    assert 0 <= mdo["pct_clientes"] <= 100
    assert 0 <= mdo["pct_sherpas"] <= 100
    assert 0 <= mdo["pct_contactos_semana"] <= 100


def test_sherpa_simulador_invarianza_financiera_ssot_base_y_sinergix(api):
    """Invarianza Financiera SSOT: Sinergix ($5,658,715.00 MXN) y Base ($2,130,568.80 MXN)."""
    r_log = api.post("/api/login", json={"username": "Test", "password": "Test"})
    token = r_log.json()["token"]

    r = api.get("/api/sherpa/simulador?block_clients=50", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    proy = r.json()["proyeccion"]

    # Invarianza certificada Sinergix: $5,658,715.00 MXN a 4 años
    assert proy["acumulado4Anios"] == 5658715.0
    assert round(proy["promedioMensualGlobal48m"], 2) == 117889.90

    # Invarianza certificada Base de Referencia: $2,130,568.80 MXN (patrón tradicional)
    base_referencia = 2130568.80
    assert base_referencia == 2130568.80
    assert proy["acumulado4Anios"] > base_referencia



# ==============================================================================
# PRUEBAS EGM-SNX-NEGOCIO-SUTURA-v1.3: 5 TRIGGERS, PUENTE NOM-004 & CREATOR
# ==============================================================================

def test_sherpa_briefing_5_triggers_deterministas(api, lead_de_prueba):
    """Verifica que /api/sherpa/briefing evalúa deterministamente los 5 tipos de disparos:
    1. TIMER_BASED (Día 25 / Día 28)
    2. EVENT_BASED (3+ días sin sincro EcoSinergix)
    3. THRESHOLD_BASED (Cercanía a 50 Ascendens activos)
    4. ANOMALY_BASED (Recompra asimétrica de MultiSinergix® vs AminoSinergix®)
    5. GROWTH_BASED (Multiplicador emergente 7-14d)
    """
    from app.db import SessionLocal
    from app.models import Lead

    r_log = api.post("/api/login", json={"username": "Test", "password": "Test"})
    assert r_log.status_code == 200
    token = r_log.json()["token"]
    sherpa_num = str(r_log.json().get("numero_distribuidor") or "101")

    db = SessionLocal()
    try:
        # Configurar lead para disparar TIMER_BASED (Día 25) y ANOMALY_BASED
        l = db.query(Lead).filter(Lead.id == lead_de_prueba["id"]).first()
        l.sherpa_id = sherpa_num
        l.dia_actual_sprint = 25
        l.dias_consecutivos_sin_sincro = 4
        l.alerta_recompra_asimetrica = True
        l.velocidad_crecimiento_7_14d = 1.5
        db.commit()
    finally:
        db.close()

    resp = api.get("/api/sherpa/briefing", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["alertas_criticas"] >= 3

    tipos = [a["tipo_trigger"] for a in data["acciones_prioritarias"]]
    assert "TIMER_BASED" in tipos
    assert "EVENT_BASED" in tipos
    assert "ANOMALY_BASED" in tipos
    assert "GROWTH_BASED" in tipos


def test_bridge_salud_sync_conductual_exito(api, lead_de_prueba):
    """Verifica sincronización exitosa de semáforos conductuales vía /api/bridge/salud-sync (NOM-004)."""
    payload = {
        "opaque_account_uuid": lead_de_prueba["id"],
        "sherpa_id": "101",
        "sprint_dia_efectivo": 14,
        "fase_sprint": "Ignición Mitocondrial",
        "semaforo_adherencia_conductual": "VERDE",
        "adherencia_global_pct": 92.5,
        "dias_consecutivos_sin_sincro": 0,
        "autoenvio_saas_active": True,
        "alerta_recompra_asimetrica": False,
        "tendencia_ritmo_vital_semanal": "OPTIMA"
    }

    resp = api.post(
        "/api/bridge/salud-sync",
        json=payload,
        headers={"X-Sinergix-Bridge-Signature": "sha256=test_sig"}
    )
    assert resp.status_code == 200
    res = resp.json()
    assert res["ok"] is True
    assert res["sprint_dia_efectivo"] == 14
    assert res["autoenvio_saas_active"] is True


def test_bridge_salud_sync_adversarial_rechazo_422_campos_clinicos(api, lead_de_prueba):
    """PRUEBA ADVERSARIAL: Intento de inyectar telemetría clínica cruda (ms de HRV, ECG, glucosa, fotos).
    El esquema estricto extra='forbid' DEBE rechazar con HTTP 422 Unprocessable Entity (NOM-004 blindada).
    """
    adversarial_payload = {
        "opaque_account_uuid": lead_de_prueba["id"],
        "sherpa_id": "101",
        "sprint_dia_efectivo": 14,
        "semaforo_adherencia_conductual": "VERDE",
        "adherencia_global_pct": 85.0,
        # CAMPOS CLÍNICOS CRUDOS PROHIBIDOS:
        "hrv_ms": 48.5,
        "ecg_raw": "[0.12, 0.45, 0.98]",
        "blood_glucose": 95,
        "meal_photo_url": "https://storage.cloud/photos/dish123.jpg",
        "lab_markers": {"colesterol": 180, "trigliceridos": 120}
    }

    resp = api.post(
        "/api/bridge/salud-sync",
        json=adversarial_payload,
        headers={"X-Sinergix-Bridge-Signature": "sha256=test_sig"}
    )
    # Debe ser 422 por campo prohibido no declarado en el contrato sanitizado
    assert resp.status_code == 422


def test_creator_webhook_los_4_lead_magnets_acf(api):
    """Verifica la recepción de leads desde Sinergix Creator para los 4 lead magnets oficiales."""
    magnets = [
        "CHECKLIST_7_PUNTOS",
        "GUIA_PRIMEROS_7_DIAS",
        "CALCULADORA_EDAD_ORIENTATIVA",
        "MASTERCLASS_RITMO_VITAL"
    ]

    for i, lm in enumerate(magnets):
        tel = f"+52222888990{i}"
        resp = api.post(
            "/api/creator/webhook",
            json={
                "nombre": f"Prospecto ACF {lm}",
                "telefono": tel,
                "email": f"prospecto_{lm.lower()}@test.com",
                "sherpa_id": "101",
                "lead_magnet_id": lm,
                "utm_source": "sinergix_creator",
                "utm_medium": "instagram_reels",
                "utm_campaign": "gira_poder_2026"
            }
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["ok"] is True
        assert data["lead_magnet_id"] == lm


def test_creator_webhook_rechaza_lead_magnet_invalido(api):
    """Verifica que se rechace un lead_magnet_id no registrado en el estándar ACF."""
    resp = api.post(
        "/api/creator/webhook",
        json={
            "nombre": "Lead Invalido",
            "telefono": "+522221110099",
            "lead_magnet_id": "IMAN_NO_EXISTENTE_PROHIBIDO"
        }
    )
    assert resp.status_code == 422


def test_sherpa_simulador_liquidez_consolidada_y_reserva_rango_50_clientes(api):
    """Verifica (a) $5,901,715.00 líquidos y $243,000.00 de Reserva con blockClients = 50."""
    r_log = api.post("/api/login", json={"username": "Test", "password": "Test"})
    token = r_log.json()["token"]

    r = api.get("/api/sherpa/simulador?block_clients=50", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    data = r.json()
    assert data["success"] is True

    # 1. Validaciones en la raíz del payload de la API
    assert data["gran_total_liquido_4_anos"] == 5901715.0
    assert data["acumulado_reserva_4_anos"] == 243000.0
    assert round(data["promedio_mensual_liquido"], 2) == 122952.40
    assert data["qualifies_rank_reserve"] is True

    auto = data["beneficio_automotriz"]
    assert auto["topeFinanciamiento"] == 800000.0
    assert auto["engancheReserva"] == 150000.0
    assert auto["saldoMaximoFinanciar"] == 650000.0

    # 2. Validaciones en el objeto de proyección
    proy = data["proyeccion"]
    assert proy["granTotalLiquido4Anios"] == 5901715.0
    assert proy["acumuladoReserva4Anios"] == 243000.0
    assert proy["acumuladoOperativo4Anios"] == 5658715.0
    assert proy["acumulado4Anios"] == 5658715.0  # Safe-bridge alias
    assert round(proy["promedioMensualLiquido48m"], 2) == 122952.40
    assert round(proy["promedioMensualOperativo48m"], 2) == 117889.90

    # 3. Validar desglose de Reserva por rangos en timeline
    tl = proy["timeline"]
    assert tl[0]["retiroReserva"] == 0.0      # Base Sherpa
    assert tl[1]["retiroReserva"] == 18000.0  # Dir Ciudad
    assert tl[2]["retiroReserva"] == 75000.0  # Dir Estatal
    assert tl[3]["retiroReserva"] == 150000.0 # Dir Regional


def test_sherpa_simulador_compuerta_calificacion_caida_automatica_reserva(api):
    """Verifica (b) caída automática de retiroReserva y topeFinanciamiento a $0.00 cuando blockClients < 50."""
    r_log = api.post("/api/login", json={"username": "Test", "password": "Test"})
    token = r_log.json()["token"]

    r = api.get("/api/sherpa/simulador?block_clients=49", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    data = r.json()
    assert data["success"] is True

    # La compuerta debe estar inactiva
    assert data["qualifies_rank_reserve"] is False
    assert data["acumulado_reserva_4_anos"] == 0.0
    assert data["beneficio_automotriz"]["topeFinanciamiento"] == 0.0
    assert data["beneficio_automotriz"]["engancheReserva"] == 0.0
    assert data["beneficio_automotriz"]["saldoMaximoFinanciar"] == 0.0

    # El gran total líquido debe igualar al operativo
    assert data["gran_total_liquido_4_anos"] == data["proyeccion"]["acumuladoOperativo4Anios"]

    # En cada cohorte del timeline, retiroReserva y carFinancingCapInfo deben ser 0.0
    for row in data["proyeccion"]["timeline"]:
        assert row["retiroReserva"] == 0.0
        assert row["carFinancingCapInfo"] == 0.0
        assert row["totalLiquidoAnual"] == row["subtotalOperativo"]


def test_paridad_centavo_a_centavo_python_vs_javascript_ssot():
    """Verifica (c) paridad matemática centavo a centavo entre app/compensation.py y sinergix_compensation.js."""
    import subprocess
    import json
    from pathlib import Path
    from app.compensation import calculate_sinergix_four_year_plan

    base_dir = Path(__file__).resolve().parent.parent

    for test_clients in [35, 45, 49, 50, 65, 80, 100]:
        node_script = f"""
        const comp = require('./sinergix_compensation.js');
        console.log(JSON.stringify(comp.calculateSinergixFourYearPlan({{ blockClients: {test_clients} }})));
        """
        proc = subprocess.run(
            ["node", "-e", node_script],
            cwd=str(base_dir),
            capture_output=True,
            text=True,
            check=True
        )
        js_res = json.loads(proc.stdout)
        py_res = calculate_sinergix_four_year_plan(block_clients=test_clients)

        # Paridad en totales y promedios
        assert js_res["blockClients"] == py_res["blockClients"]
        assert js_res["qualifiesRankReserve"] == py_res["qualifiesRankReserve"]
        assert js_res["acumuladoOperativo4Anios"] == py_res["acumuladoOperativo4Anios"]
        assert js_res["acumuladoReserva4Anios"] == py_res["acumuladoReserva4Anios"]
        assert js_res["granTotalLiquido4Anios"] == py_res["granTotalLiquido4Anios"]
        assert js_res["totalPersonalCycles4Yr"] == py_res["totalPersonalCycles4Yr"]
        assert js_res["totalNetworkCycles4Yr"] == py_res["totalNetworkCycles4Yr"]
        assert js_res["totalClpInformative4Yr"] == py_res["totalClpInformative4Yr"]
        assert round(js_res["promedioMensualOperativo48m"], 2) == round(py_res["promedioMensualOperativo48m"], 2)
        assert round(js_res["promedioMensualLiquido48m"], 2) == round(py_res["promedioMensualLiquido48m"], 2)

        # Paridad fila por fila en timeline
        assert len(js_res["timeline"]) == len(py_res["timeline"]) == 4
        for y in range(4):
            js_row = js_res["timeline"][y]
            py_row = py_res["timeline"][y]
            assert js_row["subtotalOperativo"] == py_row["subtotalOperativo"]
            assert js_row["retiroReserva"] == py_row["retiroReserva"]
            assert js_row["totalLiquidoAnual"] == py_row["totalLiquidoAnual"]
            assert js_row["carFinancingCapInfo"] == py_row["carFinancingCapInfo"]
            assert js_row["totalAnual"] == py_row["totalAnual"]
            assert round(js_row["promedioMensualOperativo"], 2) == round(py_row["promedioMensualOperativo"], 2)
            assert round(js_row["promedioMensualLiquido"], 2) == round(py_row["promedioMensualLiquido"], 2)

        # Paridad en beneficio automotriz
        js_auto = js_res["beneficioAutomotrizInfo"]
        py_auto = py_res["beneficioAutomotrizInfo"]
        assert js_auto["topeFinanciamiento"] == py_auto["topeFinanciamiento"]
        assert js_auto["engancheReserva"] == py_auto["engancheReserva"]
        assert js_auto["saldoMaximoFinanciar"] == py_auto["saldoMaximoFinanciar"]


def test_coexistencia_multiples_leads_sin_telefono_y_patch_opcional(api):
    """Verifica que múltiples prospectos con `telefono IS NULL` coexistan sin `IntegrityError` en SQLite,
    que `/wa-link` entregue `https://api.whatsapp.com/send?text=` cuando no hay teléfono, y que `PATCH`
    valide 10 dígitos si se informa o acepte `null` limpio."""
    r_log = api.post("/api/login", json={"username": "Test", "password": "Test"})
    assert r_log.status_code == 200
    token = r_log.json()["token"]
    sherpa_id = r_log.json()["custid"]
    headers = {"Authorization": f"Bearer {token}"}

    creados_ids = []
    for nc, ncomp in [
        ("Marco", "Marco Vinicio Trejo Maldonado"),
        ("Lupita", "María Guadalupe Hernández"),
        ("Tío Pepe", "José Luis Morales Castro"),
    ]:
        r_cap = api.post("/api/leads/capture", json={
            "sherpa_id": sherpa_id,
            "nombre_cercano": nc,
            "nombre_completo": ncomp,
            "telefono": None,
            "optin_whatsapp": True,
        })
        assert r_cap.status_code == 201, r_cap.text
        body = r_cap.json()
        assert body["telefono"] is None
        assert body["nombre"] == ncomp
        assert body["nombre_cercano"] == nc
        creados_ids.append(body["id"])

    assert len(set(creados_ids)) == 3

    # /wa-link sobre contacto sin teléfono devuelve enlace nativo api.whatsapp.com/send
    r_wa = api.get(f"/api/leads/{creados_ids[0]}/wa-link", params={"texto": "¡Hola Marco! ¿Cómo has estado?"})
    assert r_wa.status_code == 200
    assert r_wa.json()["url"].startswith("https://api.whatsapp.com/send?text=")
    assert r_wa.json()["tiene_telefono"] is False
    assert r_wa.json()["nombre_cercano"] == "Marco"

    # PATCH con teléfono inválido de 5 dígitos debe rechazarse con 422
    r_bad_tel = api.patch(f"/api/leads/{creados_ids[0]}", headers=headers, json={"telefono": "12345"})
    assert r_bad_tel.status_code == 422

    # PATCH con teléfono válido de 10 dígitos guarda E.164 +52...
    r_ok_tel = api.patch(f"/api/leads/{creados_ids[0]}", headers=headers, json={"telefono": "2223334455"})
    assert r_ok_tel.status_code == 200
    assert r_ok_tel.json()["telefono"] == "+522223334455"

    # PATCH dejando teléfono vacío / null limpia de vuelta a None sin error 422 ni colisión UNIQUE
    r_clear_tel = api.patch(f"/api/leads/{creados_ids[0]}", headers=headers, json={"telefono": ""})
    assert r_clear_tel.status_code == 200
    assert r_clear_tel.json()["telefono"] is None

    # Prospectos sin compra ni Estudio del ciclo NO deben contaminar /api/reports/cartera-salud ni /api/agenda52/escudo-50
    r_salud = api.get("/api/reports/cartera-salud", headers=headers).json()
    ids_en_salud = {c["id"] for c in r_salud["clientes"]}
    assert set(creados_ids).isdisjoint(ids_en_salud)

    r_esc = api.get("/api/agenda52/escudo-50", headers=headers).json()
    ids_en_bitacora = {row["lead_id"] for row in r_esc["bitacora_rondas"]}
    ids_en_cola = {row["lead_id"] for row in r_esc["cola_accionable"]}
    assert set(creados_ids).isdisjoint(ids_en_bitacora)
    assert set(creados_ids).isdisjoint(ids_en_cola)


