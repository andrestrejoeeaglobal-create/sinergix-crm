"""Suite Integral de Certificación `EGM-AGENDA52-BONO50K-UNIFIED-EXEC-v2.0`:
Verifica de extremo a extremo:
1. Primitivas calendáricas Domingo–Sábado (2026–2030, incluyendo las 53 semanas de 2028 sin colisión).
2. Horizonte Personal Móvil de 52 Semanas (`Semana 01..52 · Ciclo 01..13`, cruzando `Dom 29 Nov 2026 -> Sáb 27 Nov 2027` sin semanas fantasma).
3. Modelo Dual Semanal: 5 Anillos Laborales `Lun–Vie` (`5 × 2 = 10` contactos únicos por `lead_id`), deduplicación Paso 1 + Paso 2 mismo día, Sábado de recuperación y Domingo familiar sin presión + acreditación extra al contador semanal.
4. Guiones WhatsApp de 2 Pasos cálidos y humanos en `«tú»` por defecto + opción formal en `«usted»`.
5. Regla Inquebrantable de «Cero Omisión» para el Bono de Organización de `$50,000.00 MXN` (3 Rondas Consecutivas de 28 días: 2 cajas + Estudio del ciclo en cada ronda, alertas preventivas Días 21–28, reinicio a Ronda 1/3 por ruptura >28 días con relevo automático desde Reserva de Solidez 51+, y ventana natural de maduración +8 semanas).
6. Sesión real ID: 101 (`Lic. Andrés Trejo Maldonado`), aislamiento multi-tenant LFPDPPP, inmunidad léxica/UI (`0` `Sincronizar`, `0` `agenda52-select-anio`, `0` `Estudio T0`) y `ENABLE_DEMO_SEED = false`.
"""
from datetime import date, timedelta
from pathlib import Path
import re

from app.agenda52 import (
    calcular_semana_horizonte_personal,
    calcular_semana_institucional_dom_sab,
    generar_calendario_anual_dom_sab,
    generar_horizonte_personal_52_semanas,
)
from app.db import OFFICIAL_SHERPA_101_NAME, OFFICIAL_SHERPA_101_TOKEN


def test_regla_calendarica_domingo_a_sabado_2026_a_2030_sin_colision_2028():
    """Ningún año entre 2026 y 2030 presenta colisiones ni huecos,
    y 2028 preserva 2028-12-17 como Semana 52 y 2028-12-24 como Semana 53 (Ciclo 13)."""
    sem_52_2028 = calcular_semana_institucional_dom_sab(date(2028, 12, 17))
    sem_53_2028 = calcular_semana_institucional_dom_sab(date(2028, 12, 24))
    sem_01_2029 = calcular_semana_institucional_dom_sab(date(2028, 12, 31))

    assert sem_52_2028["anio"] == 2028
    assert sem_52_2028["semana_num"] == 52
    assert sem_52_2028["fecha_domingo"] == "2028-12-17"
    assert sem_52_2028["fecha_sabado"] == "2028-12-23"

    assert sem_53_2028["anio"] == 2028
    assert sem_53_2028["semana_num"] == 53
    assert sem_53_2028["ciclo_28_num"] == 13
    assert sem_53_2028["fecha_domingo"] == "2028-12-24"
    assert sem_53_2028["fecha_sabado"] == "2028-12-30"

    assert sem_01_2029["anio"] == 2029
    assert sem_01_2029["semana_num"] == 1
    assert sem_01_2029["fecha_domingo"] == "2028-12-31"

    conteo_esperado = {2026: 52, 2027: 52, 2028: 53, 2029: 52, 2030: 52}
    for anio, esperado in conteo_esperado.items():
        cal = generar_calendario_anual_dom_sab(anio)
        assert len(cal) == esperado
        domingos = [w["fecha_domingo"] for w in cal]
        assert len(set(domingos)) == len(domingos)
        for idx, w in enumerate(cal, start=1):
            assert w["semana_num"] == idx
            d0 = date.fromisoformat(w["fecha_domingo"])
            d6 = date.fromisoformat(w["fecha_sabado"])
            assert d0.weekday() == 6
            assert d6.weekday() == 5
            assert (d6 - d0) == timedelta(days=6)


def test_horizonte_personal_movil_52_semanas_sin_semanas_fantasma(api):
    """Un Sherpa que inicia el Domingo 29 de noviembre de 2026 arranca en Semana 01 de 52 (Ciclo 01/13)
    y recorre 364 días continuos hasta el Sábado 27 de noviembre de 2027 sin arrastrar Ene–Nov 2026."""
    dom_ancla = date(2026, 11, 29)
    horizonte = generar_horizonte_personal_52_semanas(dom_ancla)
    assert len(horizonte) == 52
    assert horizonte[0]["semana_num"] == 1
    assert horizonte[0]["ciclo_28_num"] == 1
    assert horizonte[0]["fecha_domingo"] == "2026-11-29"
    assert horizonte[0]["fecha_sabado"] == "2026-12-05"
    assert horizonte[-1]["semana_num"] == 52
    assert horizonte[-1]["ciclo_28_num"] == 13
    assert horizonte[-1]["fecha_domingo"] == "2027-11-21"
    assert horizonte[-1]["fecha_sabado"] == "2027-11-27"

    # Cruce de año civil en enero 2027 conserva continuidad exacta (Semana 06 de 52)
    sem_ene_2027 = calcular_semana_horizonte_personal(dom_ancla, date(2027, 1, 5))
    assert sem_ene_2027["semana_num"] == 6
    assert sem_ene_2027["ciclo_28_num"] == 2
    assert sem_ene_2027["anio_ruta"] == 1

    # Verificar vía endpoint con un Sherpa nuevo en Domingo 2026-11-29
    r_sync = api.post("/api/auth/session-sync", json={
        "custid": "205",
        "nombre": "Sherpa Horizonte Personal",
        "telefono": "+525500000205",
    })
    assert r_sync.status_code == 200
    headers_205 = {"Authorization": f"Bearer {r_sync.json()['token']}"}

    ov = api.get("/api/agenda52/overview?fecha_ref=2026-11-29", headers=headers_205).json()
    assert ov["modo_horizonte"] == "HORIZONTE_PERSONAL_52_SEMANAS"
    assert ov["semana_actual"]["semana_num"] == 1
    assert ov["semana_actual"]["ciclo_28_num"] == 1
    assert ov["total_semanas_horizonte"] == 52
    assert ov["semanas"][0]["fecha_domingo"] == "2026-11-29"
    assert ov["semanas"][-1]["fecha_sabado"] == "2027-11-27"
    assert ov["estado_dia_operativo"]["modo"] == "DOMINGO_FAMILIAR"
    assert ov["estado_dia_operativo"]["es_dia_laboral"] is False


def test_sesion_oficial_101_y_aislamiento_multitenant_estricto(api):
    """ID 101 (Lic. Andrés Trejo Maldonado) responde 200 OK con su Bearer token oficial,
    y Sherpa 102 jamás ve leads de 101 en resumen-matutino, cartera-salud, leads ni agenda52."""
    r_cap = api.post("/api/leads/capture", json={
        "sherpa_id": "101",
        "nombre": "Prospecto Exclusivo 101",
        "telefono": "+522229990101",
        "optin_whatsapp": True,
    })
    assert r_cap.status_code in (201, 409)

    headers_101 = {"Authorization": f"Bearer {OFFICIAL_SHERPA_101_TOKEN}"}

    r_brief_101 = api.get("/api/sherpa/resumen-matutino?fecha=2026-11-29", headers=headers_101)
    assert r_brief_101.status_code == 200
    b101 = r_brief_101.json()
    assert b101["sherpa_nombre"] == OFFICIAL_SHERPA_101_NAME
    assert b101["total_prospectos"] >= 1
    assert "termometro_bono_50k" in b101

    r_ov_101 = api.get("/api/agenda52/overview?fecha_ref=2026-11-29", headers=headers_101)
    assert r_ov_101.status_code == 200
    assert r_ov_101.json()["sherpa_nombre"] == OFFICIAL_SHERPA_101_NAME

    r_log_102 = api.post("/api/login", json={"username": "Test", "password": "Test"})
    assert r_log_102.status_code == 200
    assert r_log_102.json()["numero_distribuidor"] == "102"
    headers_102 = {"Authorization": f"Bearer {r_log_102.json()['token']}"}

    leads_102 = api.get("/api/leads", headers=headers_102).json()
    assert all(l.get("sherpa_id") != "101" for l in leads_102)

    salud_102 = api.get("/api/reports/cartera-salud", headers=headers_102).json()
    assert all(c["nombre"] != "Prospecto Exclusivo 101" for c in salud_102["clientes"])
    for k in ("optimos", "riesgo_medio", "riesgo_alto_critico", "distribucion", "clientes"):
        assert k in salud_102


def test_5_anillos_lun_vie_deduplicacion_descanso_finde_y_guiones_en_tu(api):
    """Verifica:
    - 5 anillos exclusivos Lun–Vie (`meta_diaria = 2`: 1 contacto = 50% abierto, 2 únicos = 100% cerrado).
    - Deduplicación por `lead_id`: Paso 1 + Paso 2 al mismo prospecto el mismo día cuenta como 1 contacto único.
    - Domingo y Sábado NO tienen anillo de obligación; su actividad suma a `actividad_extra_fin_semana` y `contactos_semana`.
    - Guiones cálidos en 'tú' por defecto y variante formal en 'usted' bajo solicitud."""
    r_sync = api.post("/api/auth/session-sync", json={
        "custid": "206",
        "nombre": "Lic. Roberto Méndez",
        "telefono": "+525500000206",
    })
    headers = {"Authorization": f"Bearer {r_sync.json()['token']}"}

    # 1. Actividad extraordinaria en Domingo familiar (2026-11-29)
    r_dom = api.post("/api/agenda52/siembra-rapida", headers=headers, json={
        "nombre": "Mariana Solís",
        "telefono": "2227770101",
        "paso": 1,
        "sede_experiencia": "Centro de Experiencia Sinergix Puebla",
        "fecha_operativa": "2026-11-29",
    })
    assert r_dom.status_code == 200
    d_dom = r_dom.json()
    assert "¿Cómo has estado?" in d_dom["texto_whatsapp"]
    assert "estimado" not in d_dom["texto_whatsapp"].lower()
    assert len(d_dom["anillos_diarios_semana"]) == 5
    assert [a["letra"] for a in d_dom["anillos_diarios_semana"]] == ["Lun", "Mar", "Mié", "Jue", "Vie"]
    assert all(a["contactos"] == 0 and a["cerrado"] is False for a in d_dom["anillos_diarios_semana"])
    assert d_dom["actividad_extra_fin_semana"]["contactos_domingo"] == 1
    assert d_dom["actividad_extra_fin_semana"]["total_extra"] == 1
    assert d_dom["semana_actual"]["contactos_semana"] == 1
    assert d_dom["estado_dia_operativo"]["modo"] == "DOMINGO_FAMILIAR"

    # 2. Lunes laboral (2026-11-30): 1er contacto = 50% (1/2) + Paso 2 al MISMO contacto no infla a 2/2
    r_lun_1 = api.post("/api/agenda52/siembra-rapida", headers=headers, json={
        "nombre": "Carlos Rivera",
        "telefono": "2227770102",
        "paso": 1,
        "fecha_operativa": "2026-11-30",
    }).json()
    lun_ring = r_lun_1["anillos_diarios_semana"][0]
    assert lun_ring["letra"] == "Lun"
    assert lun_ring["contactos"] == 1
    assert lun_ring["progreso_ratio"] == 0.5
    assert lun_ring["cerrado"] is False

    # Paso 2 el mismo lunes al mismo Carlos Rivera -> sigue en 1/2 único!
    r_lun_dup = api.post("/api/agenda52/siembra-rapida", headers=headers, json={
        "nombre": "Carlos Rivera",
        "telefono": "2227770102",
        "paso": 2,
        "horario_cita": "5:30 PM",
        "fecha_operativa": "2026-11-30",
    }).json()
    assert r_lun_dup["etapa_pipeline"] == "Estudio Agendado"
    assert "invitarte" in r_lun_dup["texto_whatsapp"].lower()
    assert "t0" not in r_lun_dup["texto_whatsapp"].lower()
    assert r_lun_dup["anillos_diarios_semana"][0]["contactos"] == 1
    assert r_lun_dup["anillos_diarios_semana"][0]["cerrado"] is False

    # 2do prospecto distinto el mismo lunes (con trato_formal=True) -> cierra anillo Lunes (2/2 = 100%)
    r_lun_2 = api.post("/api/agenda52/siembra-rapida", headers=headers, json={
        "nombre": "Dr. Fernando Gómez",
        "telefono": "2227770103",
        "paso": 2,
        "trato_formal": True,
        "fecha_operativa": "2026-11-30",
    }).json()
    assert "invitarle" in r_lun_2["texto_whatsapp"].lower()
    assert r_lun_2["anillos_diarios_semana"][0]["contactos"] == 2
    assert r_lun_2["anillos_diarios_semana"][0]["progreso_ratio"] == 1.0
    assert r_lun_2["anillos_diarios_semana"][0]["cerrado"] is True
    # Total semanal único = Mariana (dom) + Carlos (lun) + Fernando (lun) = 3
    assert r_lun_2["semana_actual"]["contactos_semana"] == 3

    # 3. Sábado de recuperación (2026-12-05)
    ov_sab = api.get("/api/agenda52/overview?fecha_ref=2026-12-05", headers=headers).json()
    assert ov_sab["estado_dia_operativo"]["modo"] == "SABADO_RECUPERACION"
    assert ov_sab["estado_dia_operativo"]["es_dia_laboral"] is False


def test_candados_cero_omision_1_caja_sin_estudio_secuencia_y_alertas_dias_21_28(api):
    """Verifica que:
    - Comprar 1 sola caja o carecer del Estudio del ciclo rechaza con 409 en acreditación estricta.
    - Un registro parcial (2 cajas pagadas sin Estudio) NO acredita la ronda y en el Día 22 dispara
      `OMISION_ESTUDIO_CICLO` en `Escudo 50` y `Resumen Matutino`.
    - Intentar saltar de Ronda 1/3 a Ronda 3/3 sin completar Ronda 2/3 falla con 409 `SECUENCIA_RONDAS_INVALIDA`."""
    r_sync = api.post("/api/auth/session-sync", json={
        "custid": "207",
        "nombre": "Sherpa Auditor Omisión",
        "telefono": "+525500000207",
    })
    headers = {"Authorization": f"Bearer {r_sync.json()['token']}"}

    lead = api.post("/api/leads/capture", json={
        "sherpa_id": "207",
        "nombre": "Patricia Luna",
        "telefono": "+522226660207",
        "optin_whatsapp": True,
    }).json()

    # 1. Rechazo 409 al intentar acreditar con 1 sola caja (asimétrica)
    r_1caja = api.post(
        f"/api/agenda52/acreditar-ronda/{lead['id']}",
        headers=headers,
        json={
            "ronda_num": 1,
            "cajas_multisinergix": 1,
            "cajas_aminosinergix": 0,
            "estudio_edad_metabolica_ciclo": True,
            "autoenvio_saas_active": True,
            "fecha_operacion": "2026-11-29",
        },
    )
    assert r_1caja.status_code == 409
    assert r_1caja.json()["detail"]["codigo"] == "CANDADO_CERO_OMISION_INCOMPLETO"

    # 2. Registro parcial: pagó sus 2 cajas el 2026-11-29 pero aún NO realiza su Estudio del ciclo
    r_parcial = api.post(
        f"/api/agenda52/acreditar-ronda/{lead['id']}",
        headers=headers,
        json={
            "ronda_num": 1,
            "cajas_multisinergix": 1,
            "cajas_aminosinergix": 1,
            "estudio_edad_metabolica_ciclo": False,
            "autoenvio_saas_active": True,
            "permitir_registro_parcial": True,
            "fecha_operacion": "2026-11-29",
        },
    )
    assert r_parcial.status_code == 200
    assert r_parcial.json()["ronda_completada"] is False
    assert r_parcial.json()["es_ascendens_consolidado"] is False

    # En el Día 22 del ciclo (2026-12-20), Escudo 50 dispara Alerta Preventiva OMISION_ESTUDIO_CICLO
    escudo_d22 = api.get("/api/agenda52/escudo-50?fecha_ref=2026-12-20", headers=headers).json()
    codigos_cola = [it["codigo_alerta"] for it in escudo_d22["cola_accionable"] if it["lead_id"] == lead["id"]]
    assert "OMISION_ESTUDIO_CICLO" in codigos_cola

    # Completar el Estudio el Día 23 (2026-12-21) cierra limpiamente la Ronda 1/3 e ilumina la semana
    r_r1_ok = api.post(
        f"/api/agenda52/acreditar-ronda/{lead['id']}",
        headers=headers,
        json={
            "ronda_num": 1,
            "estudio_edad_metabolica_ciclo": True,
            "fecha_operacion": "2026-12-21",
        },
    )
    assert r_r1_ok.status_code == 200
    d_r1 = r_r1_ok.json()
    assert d_r1["ronda_completada"] is True
    assert d_r1["rondas_consecutivas_completadas"] == 1
    assert d_r1["es_ascendens_consolidado"] is False
    assert d_r1["termometro_bono_50k"]["slots_bono_ocupados"] == 0
    assert d_r1["termometro_bono_50k"]["en_ronda_1_de_3"] == 1

    # 3. Prohibido saltar de Ronda 1/3 directamente a Ronda 3/3 -> 409 SECUENCIA_RONDAS_INVALIDA
    r_salto = api.post(
        f"/api/agenda52/acreditar-ronda/{lead['id']}",
        headers=headers,
        json={
            "ronda_num": 3,
            "cajas_multisinergix": 1,
            "cajas_aminosinergix": 1,
            "estudio_edad_metabolica_ciclo": True,
            "fecha_operacion": "2027-01-10",
        },
    )
    assert r_salto.status_code == 409
    assert r_salto.json()["detail"]["codigo"] == "SECUENCIA_RONDAS_INVALIDA"


def test_regla_3_rondas_52_ascendens_ruptura_relevo_reserva_y_consolidacion_bono_50k(api):
    """Certificación integral de los 50 Ascendens Consolidados (3/3 rondas) para el Bono de $50,000.00 MXN:
    1. En Ronda 1/3 con 52 inscritos: ilumina semana (+52), coloca #51 y #52 en Reserva de Solidez,
       PERO mantiene `slots_bono_ocupados == 0` y `califica_bono_organizacion is False`!
    2. Si #01 y #02 rompen continuidad (> 28 días sin completar Ronda 2/3): se reinician a Ronda 1/3 (serie 2)
       y #51 y #52 suben automáticamente de Reserva de Solidez al bloque principal 1..50!
    3. Al completar Ronda 2/3 y Ronda 3/3 para los 50 Ascendens continuos (incluyendo inscritos de Semana 52
       dentro de la ventana de maduración +8 semanas), `slots_bono_ocupados == 50` y `califica_bono_organizacion is True`."""
    r_log = api.post("/api/auth/session-sync", json={
        "custid": "199",
        "nombre": "Sherpa Consolidación 3 Rondas",
        "telefono": "+525500000199",
    })
    assert r_log.status_code == 200
    headers_199 = {"Authorization": f"Bearer {r_log.json()['token']}"}

    lead_ids: list[str] = []
    # 50 inscritos en Semana 01 (2026-11-30) y 2 inscritos en Semana 52 (2027-11-22) para probar también ventana +8 semanas
    for i in range(1, 53):
        tel = f"+52559199{i:04d}"
        lead = api.post("/api/leads/capture", json={
            "sherpa_id": "199",
            "nombre": f"Ascendens Red {i:02d}",
            "telefono": tel,
            "optin_whatsapp": True,
        }).json()
        lead_ids.append(lead["id"])

        fecha_r1 = "2026-11-30" if i <= 50 else "2027-11-22"
        r_r1 = api.post(
            f"/api/agenda52/celebrar-ascendens/{lead['id']}",
            headers=headers_199,
            json={
                "ronda_num": 1,
                "cajas_multisinergix": 1,
                "cajas_aminosinergix": 1,
                "estudio_edad_metabolica_ciclo": True,
                "autoenvio_saas_active": True,
                "fecha_operacion": fecha_r1,
            },
        )
        assert r_r1.status_code == 200, r_r1.text

    # Verificar que en Ronda 1/3 NINGUNO computa aún como Consolidado 3/3 para el Bono de $50,000.00 MXN
    escudo_r1 = api.get("/api/agenda52/escudo-50?fecha_ref=2027-11-23", headers=headers_199).json()
    assert escudo_r1["slots_ocupados_50"] == 50
    assert escudo_r1["reserva_solidez_count"] == 2
    assert escudo_r1["consolidados_3_de_3"] == 0
    assert escudo_r1["en_seguimiento_r1_r2"] == 52
    assert escudo_r1["termometro_bono_50k"]["slots_bono_ocupados"] == 0
    assert escudo_r1["termometro_bono_50k"]["califica_bono_organizacion"] is False

    bono_rep_r1 = api.get("/api/reports/bono-retiro", headers=headers_199).json()
    assert bono_rep_r1["avance_personal"] == 0
    assert bono_rep_r1["en_seguimiento_activo"] == 52
    assert bono_rep_r1["califica_bono_organizacion"] is False

    # Completar Ronda 2/3 para #03..#50 (en 2026-12-28), dejando que #01 y #02 rompan su ciclo de 28 días!
    for lid in lead_ids[2:50]:
        r_r2 = api.post(
            f"/api/agenda52/acreditar-ronda/{lid}",
            headers=headers_199,
            json={
                "ronda_num": 2,
                "cajas_multisinergix": 1,
                "cajas_aminosinergix": 1,
                "estudio_edad_metabolica_ciclo": True,
                "fecha_operacion": "2026-12-28",
            },
        )
        assert r_r2.status_code == 200

    # Evaluar continuidad en 2027-01-30 (> Día 56 para #01 y #02 sin Ronda 2):
    # #01 y #02 se reinician a Ronda 1/3 y #51 y #52 son promovidos desde Reserva de Solidez a posiciones <= 50!
    r_eval = api.post(
        "/api/agenda52/evaluar-continuidad?fecha_ref=2027-01-30",
        headers=headers_199,
    ).json()
    assert set(lead_ids[0:2]).issubset(set(r_eval["reiniciados_por_omision"]))
    assert set(lead_ids[50:52]).issubset(set(r_eval["promovidos_desde_reserva_51"]))

    perfil_roto = api.get(f"/api/leads/{lead_ids[0]}", headers=headers_199).json()
    assert perfil_roto["rondas_consecutivas_completadas"] == 0
    assert perfil_roto["intento_consolidacion_serie"] == 2
    assert perfil_roto["es_ascendens_consolidado"] is False

    # Completar Ronda 3/3 para #03..#50 (48 consolidados en 2027-01-25)
    for lid in lead_ids[2:50]:
        r_r3 = api.post(
            f"/api/agenda52/acreditar-ronda/{lid}",
            headers=headers_199,
            json={
                "ronda_num": 3,
                "cajas_multisinergix": 1,
                "cajas_aminosinergix": 1,
                "estudio_edad_metabolica_ciclo": True,
                "fecha_operacion": "2027-01-25",
            },
        )
        assert r_r3.status_code == 200

    # Con 48 consolidados y 2 en Ronda 1 (#51, #52 inscritos en Semana 52), aún faltan 2 consolidaciones:
    bono_48 = api.get("/api/reports/bono-retiro", headers=headers_199).json()
    assert bono_48["avance_personal"] == 48
    assert bono_48["faltantes"] == 2
    assert bono_48["califica_bono_organizacion"] is False

    # Ahora #51 y #52 (inscritos en Semana 52: 2027-11-22) completan sus Rondas 2/3 (2027-12-20) y 3/3 (2028-01-17)
    # dentro de la ventana natural de maduración (+8 semanas tras Semana 52):
    for lid in lead_ids[50:52]:
        r2_late = api.post(
            f"/api/agenda52/acreditar-ronda/{lid}",
            headers=headers_199,
            json={
                "ronda_num": 2,
                "cajas_multisinergix": 1,
                "cajas_aminosinergix": 1,
                "estudio_edad_metabolica_ciclo": True,
                "fecha_operacion": "2027-12-20",
            },
        )
        assert r2_late.status_code == 200
        r3_late = api.post(
            f"/api/agenda52/acreditar-ronda/{lid}",
            headers=headers_199,
            json={
                "ronda_num": 3,
                "cajas_multisinergix": 1,
                "cajas_aminosinergix": 1,
                "estudio_edad_metabolica_ciclo": True,
                "fecha_operacion": "2028-01-17",
            },
        )
        assert r3_late.status_code == 200

    # ¡50 Ascendens Consolidados (3/3 rondas) cumplidos sin omisión -> Bono de $50,000.00 MXN CALIFICADO!
    ov_final = api.get("/api/agenda52/overview?fecha_ref=2028-01-18", headers=headers_199).json()
    term_final = ov_final["termometro_bono_50k"]
    assert term_final["ascendens_consolidados_3_de_3"] == 50
    assert term_final["slots_bono_ocupados"] == 50
    assert term_final["pct_bono"] == 100.0
    assert term_final["califica_bono_organizacion"] is True

    bono_50 = api.get("/api/reports/bono-retiro", headers=headers_199).json()
    assert bono_50["avance_personal"] == 50
    assert bono_50["consolidados_3_de_3"] == 50
    assert bono_50["califica_bono_organizacion"] is True


def test_cotizador_dual_sinergix_e_inmunidad_lexica_y_ui_v20(api):
    """Verifica Cotizador Dual, eliminación de Sincronizar / selector anual / Estudio T0, e inmunidad NOM-004."""
    lead = api.post("/api/leads/capture", json={
        "sherpa_id": "101",
        "nombre": "Cliente Cotizador Dual",
        "telefono": "+522224440101",
        "optin_whatsapp": True,
    }).json()

    r_cot = api.post(f"/api/leads/{lead['id']}/cotizar-dual", json={
        "calle": "Av. Juárez",
        "numero_exterior": "2104",
        "colonia": "La Paz",
        "codigo_postal": "72160",
        "ciudad_municipio": "Puebla",
        "estado": "Puebla",
        "distribuidor_patrocinador_id": "101",
        "posicion_red": "izquierdo",
    })
    assert r_cot.status_code == 200
    body = r_cot.json()
    assert body["ok"] is True
    assert "MultiSinergix®" in body["protocolo"]
    assert "AminoSinergix®" in body["protocolo"]
    assert body["link"]["checkout_url"].startswith("https://")

    base_dir = Path(__file__).resolve().parent.parent
    html_text = (base_dir / "index.html").read_text(encoding="utf-8")
    assert '<i class="fa-' not in html_text
    assert "font-awesome" not in html_text
    assert "33Plus" not in html_text
    assert "34Plus" not in html_text
    assert "agenda52-select-anio" not in html_text
    assert "<span>Sincronizar</span>" not in html_text
    assert "Estudio T0" not in html_text
    assert "siembra-trato-formal" in html_text
    assert "btn-trato-tu" in html_text
    assert "btn-trato-usted" in html_text
    assert "btn-dir-trato-tu" not in html_text
    assert "btn-dir-trato-usted" not in html_text
    assert "Cálido en «tú»" not in html_text
    assert "Actualizado en tiempo real" not in html_text
    assert "EcoSinergix Live" not in html_text
    assert "Actualizar Escudo" not in html_text
    assert "Actualizar datos" not in html_text
    assert "Nuevo contacto" not in html_text
    assert "ag52-bono-seguimiento" in html_text

    for py_name in ("models.py", "salesbot.py", "sprint.py", "safety.py", "agenda52.py"):
        py_txt = (base_dir / "app" / py_name).read_text(encoding="utf-8")
        assert not re.search(r"\bHRV\b", py_txt)
        assert "Sinergix Eco" not in py_txt
        assert "33Plus" not in py_txt
        assert "34Plus" not in py_txt


def test_reset_e2e_headers_login_101_y_semilla_desactivada(api):
    """GET /reset-e2e, /, /index.html y /sw.js emiten Cache-Control: no-store y ENABLE_DEMO_SEED = false."""
    for ruta in ("/", "/index.html", "/sw.js", "/reset-e2e"):
        resp = api.get(ruta)
        assert resp.status_code == 200, f"Fallo en {ruta}: {resp.status_code}"
        cc = resp.headers.get("cache-control", "")
        assert "no-store" in cc and "no-cache" in cc

    r_login_101 = api.post("/api/login", json={"user": "101", "password": "Sinergix2026!"})
    assert r_login_101.status_code == 200
    body_101 = r_login_101.json()
    assert body_101["custid"] == "101"
    assert body_101["sherpa_nombre"] == OFFICIAL_SHERPA_101_NAME
    assert body_101["token"] == OFFICIAL_SHERPA_101_TOKEN

    base_dir = Path(__file__).resolve().parent.parent
    html_text = (base_dir / "index.html").read_text(encoding="utf-8")
    assert "const ENABLE_DEMO_SEED = false;" in html_text
    assert "siembra-nombre-cercano" in html_text
    assert "siembra-nombre-completo" in html_text
    assert "siembra-cartera-datalist" in html_text
    assert "snx-sticky-toast" in html_text


def test_siembra_identidad_dual_sin_telefono_marco_paso1_y_paso2_deduplica_1_de_2(api):
    """Certificación E2E `SNX-DUAL-NAME-IDENTITY-AND-ZERO-RESET-v105`:
    1. Siembra Paso 1 + Paso 2 sin teléfono (`telefono=None`) con `nombre_cercano='Marco'` y
       `nombre_completo='Marco Vinicio Trejo Maldonado'` saluda solo con 'Marco', genera URL
       `https://api.whatsapp.com/send?text=`, resuelve el mismo `lead_id` y mantiene el anillo Lunes en `1/2` (`0.5`).
    2. Segundo prospecto sin teléfono (`Dr. Edgar` / `Dr. Edgar Arturo Frieventh`, `trato_formal=True`)
       coexiste con `telefono IS NULL` sin `IntegrityError`, no duplica vocativos y cierra el anillo `2/2` (`1.0`)."""
    r_sync = api.post("/api/auth/session-sync", json={
        "custid": "208",
        "nombre": "Lic. Andrés Mentor",
        "telefono": "+525500000208",
    })
    assert r_sync.status_code == 200
    headers = {"Authorization": f"Bearer {r_sync.json()['token']}"}

    # Paso 1 sin teléfono el lunes 2026-11-30
    r_p1 = api.post("/api/agenda52/siembra-rapida", headers=headers, json={
        "nombre_cercano": "Marco",
        "nombre_completo": "Marco Vinicio Trejo Maldonado",
        "telefono": None,
        "paso": 1,
        "sede_experiencia": "Centro de Experiencia Sinergix Puebla",
        "fecha_operativa": "2026-11-30",
    })
    assert r_p1.status_code == 200, r_p1.text
    d1 = r_p1.json()
    assert d1["nombre"] == "Marco Vinicio Trejo Maldonado"
    assert d1["nombre_completo"] == "Marco Vinicio Trejo Maldonado"
    assert d1["nombre_cercano"] == "Marco"
    assert d1["telefono"] is None
    assert d1["tiene_telefono"] is False
    assert "¡Hola Marco!" in d1["texto_whatsapp"]
    assert "Trejo" not in d1["texto_whatsapp"]
    assert "Maldonado" not in d1["texto_whatsapp"]
    assert d1["wa_url"].startswith("https://api.whatsapp.com/send?text=")
    assert d1["anillos_diarios_semana"][0]["contactos"] == 1
    assert d1["anillos_diarios_semana"][0]["progreso_ratio"] == 0.5
    assert d1["anillos_diarios_semana"][0]["cerrado"] is False

    # Paso 2 el mismo lunes al mismo prospecto (incluso con variación de mayúsculas/espacios/acentos)
    r_p2 = api.post("/api/agenda52/siembra-rapida", headers=headers, json={
        "nombre_cercano": "Marco",
        "nombre_completo": "  márCo   vinicio trejo maldonado ",
        "paso": 2,
        "horario_cita": "5:30 PM",
        "fecha_operativa": "2026-11-30",
    })
    assert r_p2.status_code == 200, r_p2.text
    d2 = r_p2.json()
    assert d2["lead_id"] == d1["lead_id"]
    assert d2["etapa_pipeline"] == "Estudio Agendado"
    assert "¡Qué gusto leerte, Marco!" in d2["texto_whatsapp"]
    assert "Trejo" not in d2["texto_whatsapp"]
    assert "como te platicaba" not in d2["texto_whatsapp"].lower()
    assert "— " not in d2["texto_whatsapp"]
    assert d2["wa_url"].startswith("https://api.whatsapp.com/send?text=")
    # Deduplicación exacta: sigue siendo 1 contacto único en el anillo Lunes (1/2)
    assert d2["anillos_diarios_semana"][0]["contactos"] == 1
    assert d2["anillos_diarios_semana"][0]["progreso_ratio"] == 0.5
    assert d2["anillos_diarios_semana"][0]["cerrado"] is False

    # 2.º prospecto distinto también SIN teléfono y con trato formal ('Dr. Edgar') -> coexiste sin IntegrityError y cierra 2/2
    r_formal = api.post("/api/agenda52/siembra-rapida", headers=headers, json={
        "nombre_cercano": "Dr. Edgar",
        "nombre_completo": "Dr. Edgar Arturo Frieventh",
        "telefono": None,
        "paso": 1,
        "trato_formal": True,
        "fecha_operativa": "2026-11-30",
    })
    assert r_formal.status_code == 200, r_formal.text
    df = r_formal.json()
    assert df["lead_id"] != d1["lead_id"]
    assert df["telefono"] is None
    assert df["texto_whatsapp"].startswith("Buen día, Dr. Edgar.")
    assert "Dr. Dr." not in df["texto_whatsapp"]
    assert "Frieventh" not in df["texto_whatsapp"]
    assert df["wa_url"].startswith("https://api.whatsapp.com/send?text=")
    assert df["anillos_diarios_semana"][0]["contactos"] == 2
    assert df["anillos_diarios_semana"][0]["progreso_ratio"] == 1.0
    assert df["anillos_diarios_semana"][0]["cerrado"] is True

    # Acreditar Ronda 1/3 a Marco conserva Nombre Completo en Escudo 50 y nombre_cercano en guion de seguimiento
    r_cel = api.post(
        f"/api/agenda52/acreditar-ronda/{d1['lead_id']}",
        headers=headers,
        json={
            "ronda_num": 1,
            "cajas_multisinergix": 1,
            "cajas_aminosinergix": 1,
            "estudio_edad_metabolica_ciclo": True,
            "autoenvio_saas_active": True,
            "fecha_operacion": "2026-11-30",
        },
    )
    assert r_cel.status_code == 200, r_cel.text
    escudo = api.get("/api/agenda52/escudo-50?fecha_ref=2026-11-30", headers=headers).json()
    slot_1 = escudo["slots_50"][0]
    assert slot_1["nombre"] == "Marco Vinicio Trejo Maldonado"
    assert slot_1["nombre_cercano"] == "Marco"
    cola_marco = [it for it in escudo["cola_accionable"] if it["lead_id"] == d1["lead_id"]]
    assert cola_marco
    assert "¡Hola Marco!" in cola_marco[0]["mensaje_whatsapp"]
    assert cola_marco[0]["wa_url"].startswith("https://api.whatsapp.com/send?text=")


def test_retrocompatibilidad_alias_sherpa_siembra_y_post_leads(api):
    """Verifica que `POST /api/sherpa/agenda52/siembra-rapida` y `POST /api/leads` acepten tanto
    el contrato legado (`nombre` + `telefono`) como el modelo de Identidad Dual."""
    r_sync = api.post("/api/auth/session-sync", json={
        "custid": "209",
        "nombre": "Sherpa Compatibilidad",
        "telefono": "+525500000209",
    })
    headers = {"Authorization": f"Bearer {r_sync.json()['token']}"}

    r_leg = api.post("/api/sherpa/agenda52/siembra-rapida", headers=headers, json={
        "nombre": "Lic. Laura Méndez Soto",
        "telefono": "2228889909",
        "paso": 1,
        "fecha_operativa": "2026-11-30",
    })
    assert r_leg.status_code == 200, r_leg.text
    d_leg = r_leg.json()
    assert d_leg["nombre_completo"] == "Lic. Laura Méndez Soto"
    assert d_leg["nombre_cercano"] == "Laura"
    assert "¡Hola Laura!" in d_leg["texto_whatsapp"]
    assert d_leg["wa_url"].startswith("https://wa.me/522228889909?text=")

    r_post_lead = api.post("/api/leads", headers=headers, json={
        "nombre": "Dr. Roberto Ruiz",
        "telefono": "+522228889910",
        "optin_whatsapp": True,
    })
    assert r_post_lead.status_code == 201, r_post_lead.text
    lead_j = r_post_lead.json()
    assert lead_j["nombre"] == "Dr. Roberto Ruiz"
    assert lead_j["nombre_completo"] == "Dr. Roberto Ruiz"
    assert lead_j["nombre_cercano"] == "Roberto"


def test_seis_variantes_canonicas_guiones_whatsapp_v106(api):
    """Certificación carácter por carácter de las 6 variantes canónicas `SNX-COHERENT-WHATSAPP-THREAD-v106`
    (Paso 1 tú/usted, Paso 2A sede presencial tú/usted, Paso 2B Sesión Ejecutiva Digital tú/usted)
    y erradicación absoluta de 'nuestro Sesión', 'como te platicaba', 'como le comentaba', 'en el el ' y firmas '— '."""
    from app.agenda52 import construir_guion_2_pasos

    # 1. Modo Cercano («tú») — Paso 1
    g_tu_p1 = construir_guion_2_pasos(
        nombre_prospecto="Marco Vinicio Trejo Maldonado",
        nombre_cercano="Marco",
        paso=1,
        sede_experiencia="Centro de Experiencia Sinergix Puebla",
        horario_cita="4:00 PM",
        trato_formal=False,
    )
    assert g_tu_p1 == (
        "¡Hola Marco! ¿Cómo has estado? Me acordé de ti hoy y quise escribirte "
        "para saludarte y saber cómo va todo. ¡Te mando un abrazo!"
    )

    # 2. Modo Cercano («tú») — Paso 2A (Sede presencial)
    g_tu_p2_pres = construir_guion_2_pasos(
        nombre_prospecto="Marco Vinicio Trejo Maldonado",
        nombre_cercano="Marco",
        paso=2,
        sede_experiencia="Centro de Experiencia Sinergix Puebla",
        horario_cita="4:00 PM",
        trato_formal=False,
    )
    assert g_tu_p2_pres == (
        "¡Qué gusto leerte, Marco! Oye, aprovechando que estamos en contacto, te cuento rápido que estoy "
        "impulsando un proyecto enfocado en bienestar y energía diaria, y pensé en ti para invitarte a vivir tu "
        "Estudio de Edad Metabólica en el Centro de Experiencia Sinergix Puebla. "
        "Esta semana tengo espacio disponible a las 4:00 PM; ¿qué día te acomodaría para agendarte?"
    )

    # 3. Modo Cercano («tú») — Paso 2B (Sesión Ejecutiva Digital)
    g_tu_p2_dig = construir_guion_2_pasos(
        nombre_prospecto="Marco Vinicio Trejo Maldonado",
        nombre_cercano="Marco",
        paso=2,
        sede_experiencia="Sesión Ejecutiva Digital",
        horario_cita="5:30 PM",
        trato_formal=False,
    )
    assert g_tu_p2_dig == (
        "¡Qué gusto leerte, Marco! Oye, aprovechando que estamos en contacto, te cuento rápido que estoy "
        "impulsando un proyecto enfocado en bienestar y energía diaria, y pensé en ti para invitarte a una breve "
        "Sesión Ejecutiva Digital y platicarte sobre nuestro Estudio de Edad Metabólica. "
        "Esta semana tengo espacio disponible a las 5:30 PM; ¿qué día te acomodaría para conectarnos?"
    )

    # 4. Modo Formal («usted») — Paso 1
    g_ust_p1 = construir_guion_2_pasos(
        nombre_prospecto="Dr. Edgar Arturo Frieventh",
        nombre_cercano="Dr. Edgar",
        paso=1,
        sede_experiencia="Centro de Experiencia Sinergix Puebla",
        horario_cita="4:00 PM",
        trato_formal=True,
    )
    assert g_ust_p1 == (
        "Buen día, Dr. Edgar. ¿Cómo ha estado? Quise escribirle brevemente para saludarle "
        "y saber cómo marcha todo. Le envío un cordial saludo."
    )

    # 5. Modo Formal («usted») — Paso 2A (Sede presencial + sanitización de artículo repetido 'El ')
    g_ust_p2_pres = construir_guion_2_pasos(
        nombre_prospecto="Dr. Edgar Arturo Frieventh",
        nombre_cercano="Dr. Edgar",
        paso=2,
        sede_experiencia="El Centro de Experiencia Sinergix Puebla",
        horario_cita="4:00 PM",
        trato_formal=True,
    )
    assert g_ust_p2_pres == (
        "Qué gusto saber de usted, Dr. Edgar. Aprovechando el contacto, le comparto que estoy desarrollando "
        "una iniciativa enfocada en bienestar y energía diaria, y me daría mucho gusto invitarle a realizar su "
        "Estudio de Edad Metabólica en el Centro de Experiencia Sinergix Puebla. "
        "Esta semana cuento con espacio a las 4:00 PM; ¿qué día le resultaría conveniente?"
    )

    # 6. Modo Formal («usted») — Paso 2B (Sesión Ejecutiva Digital)
    g_ust_p2_dig = construir_guion_2_pasos(
        nombre_prospecto="Dr. Edgar Arturo Frieventh",
        nombre_cercano="Dr. Edgar",
        paso=2,
        sede_experiencia="Sesión Ejecutiva Digital",
        horario_cita="11:00 AM",
        trato_formal=True,
    )
    assert g_ust_p2_dig == (
        "Qué gusto saber de usted, Dr. Edgar. Aprovechando el contacto, le comparto que estoy desarrollando "
        "una iniciativa enfocada en bienestar y energía diaria, y me daría mucho gusto invitarle a una breve "
        "Sesión Ejecutiva Digital para mostrarle nuestro Estudio de Edad Metabólica. "
        "Esta semana cuento con espacio a las 11:00 AM; ¿qué día le resultaría conveniente?"
    )

    for variante in (g_tu_p1, g_tu_p2_pres, g_tu_p2_dig, g_ust_p1, g_ust_p2_pres, g_ust_p2_dig):
        assert "nuestro Sesión" not in variante
        assert "nuestro sesión" not in variante.lower()
        assert "como te platicaba" not in variante.lower()
        assert "como le comentaba" not in variante.lower()
        assert "en el el " not in variante.lower()
        assert "— " not in variante
        assert " —" not in variante


def test_escudo50_v107_separacion_estricta_prospecto_vs_ascendens_y_limpieza_lexica(api):
    """Certificación E2E `SNX-ESCUDO50-COHERENCE-CLEANUP-v107`:
    1. Prospecto sembrado sin compra (`Marco` en Paso 1/2) aparece en `Agenda Viva 52` y `Directorio` (`/api/leads`),
       pero JAMÁS aparece en `Escudo 50 Ascendens` (`/api/agenda52/escudo-50`) ni en `/api/reports/cartera-salud`
       con `Día 0/28`, `0%` ni `Atención prioritaria`.
    2. Al acreditar Ronda 1/3 (`2 cajas + Estudio`), ingresa de inmediato a `bitacora_rondas`, `slots_50` y `cartera-salud`.
    3. `index.html` y `sw.js` (`v107`) carecen al 100 % de `Ir a Agenda Viva 52`, `Cola Accionable`, `1 toque`,
       `acción(es)`, `$50k` y `80%`, e incorporan los 5 KPIs simétricos y título dinámico."""
    r_sync = api.post("/api/auth/session-sync", json={
        "custid": "217",
        "nombre": "Lic. Andrés Auditor v107",
        "telefono": "+525500000217",
    })
    assert r_sync.status_code == 200
    headers = {"Authorization": f"Bearer {r_sync.json()['token']}"}

    # 1. Sembrar prospecto sin compra en Paso 1 y Paso 2
    r_p1 = api.post("/api/agenda52/siembra-rapida", headers=headers, json={
        "nombre_cercano": "Marco",
        "nombre_completo": "Marco Vinicio Trejo Maldonado",
        "telefono": None,
        "paso": 1,
        "fecha_operativa": "2026-11-30",
    })
    assert r_p1.status_code == 200
    lead_id = r_p1.json()["lead_id"]

    r_p2 = api.post("/api/agenda52/siembra-rapida", headers=headers, json={
        "nombre_cercano": "Marco",
        "nombre_completo": "Marco Vinicio Trejo Maldonado",
        "telefono": None,
        "paso": 2,
        "horario_cita": "4:00 PM",
        "fecha_operativa": "2026-11-30",
    })
    assert r_p2.status_code == 200

    # Debe existir en Directorio (/api/leads) y Agenda Viva 52 (/api/agenda52/overview)
    leads_dir = api.get("/api/leads", headers=headers).json()
    assert len(leads_dir) == 1
    assert leads_dir[0]["id"] == lead_id
    ov = api.get("/api/agenda52/overview?fecha_ref=2026-11-30", headers=headers).json()
    assert ov["semana_actual"]["contactos_semana"] == 1

    # PROHIBIDO aparecer en Escudo 50 o en Cartera-Salud mientras no tenga compra ni Estudio del ciclo
    esc_vacio = api.get("/api/agenda52/escudo-50?fecha_ref=2026-11-30", headers=headers).json()
    assert esc_vacio["slots_ocupados_50"] == 0
    assert esc_vacio["consolidados_en_50"] == 0
    assert esc_vacio["en_ronda_1_de_3"] == 0
    assert esc_vacio["en_ronda_2_de_3"] == 0
    assert esc_vacio["alertas_cero_omision"] == 0
    assert esc_vacio["reserva_solidez_count"] == 0
    assert esc_vacio["cola_accionable"] == []
    assert esc_vacio["bitacora_rondas"] == []

    salud_vacia = api.get("/api/reports/cartera-salud", headers=headers).json()
    assert salud_vacia["clientes"] == []
    assert salud_vacia["riesgo_alto_critico"] == 0
    assert salud_vacia["distribucion"] == {"verde": 0, "amarillo": 0, "rojo": 0}

    # 2. Al acreditar Ronda 1/3 (2 cajas MultiSinergix® + AminoSinergix® + Estudio), ingresa legítimamente a Escudo 50
    r_r1 = api.post(
        f"/api/agenda52/acreditar-ronda/{lead_id}",
        headers=headers,
        json={
            "ronda_num": 1,
            "cajas_multisinergix": 1,
            "cajas_aminosinergix": 1,
            "estudio_edad_metabolica_ciclo": True,
            "autoenvio_saas_active": True,
            "fecha_operacion": "2026-11-30",
        },
    )
    assert r_r1.status_code == 200
    esc_activo = api.get("/api/agenda52/escudo-50?fecha_ref=2026-11-30", headers=headers).json()
    assert esc_activo["slots_ocupados_50"] == 1
    assert esc_activo["en_ronda_1_de_3"] == 1
    assert esc_activo["slots_50"][0]["etiqueta_ronda"] == "Ronda 1/3"
    assert len(esc_activo["bitacora_rondas"]) == 1
    bit_row = esc_activo["bitacora_rondas"][0]
    assert bit_row["nombre"] == "Marco Vinicio Trejo Maldonado"
    assert bit_row["nombre_cercano"] == "Marco"
    assert bit_row["etiqueta_ronda"] == "Ronda 1/3"
    assert bit_row["dia_ciclo"] == 1
    assert bit_row["compra_dual_ciclo"] is True
    assert bit_row["estudio_ciclo"] is True
    assert "¡Hola Marco!" in bit_row["mensaje_whatsapp"]

    # 3. Verificación estática de index.html y sw.js (v108+)
    base_dir = Path(__file__).resolve().parent.parent
    html_text = (base_dir / "index.html").read_text(encoding="utf-8")
    sw_text = (base_dir / "sw.js").read_text(encoding="utf-8")
    assert "sinergix-negocio-v109" in sw_text
    assert "./sw.js?v=109" in html_text
    assert "Seguimientos Pendientes de Hoy" in html_text
    assert "Sin pendientes hoy" in html_text
    assert "Bitácora de Rondas de 28 Días (Cero Omisión)" in html_text
    assert "Consolidados (3/3 rondas)" in html_text
    assert "En Ronda 2 de 3" in html_text
    assert "En Ronda 1 de 3" in html_text
    assert "escudo-bitacora-body" in html_text
    assert "document.title = `Sinergix Negocio · " in html_text

    post_login_html = html_text.split("<!-- Vista de Autenticación Omnicanal")[0]
    for cadena_prohibida in (
        "Ir a Agenda Viva 52",
        "Ver Escudo 50 Ascendens",
        "Cola Accionable",
        "1 toque",
        "acción(es)",
        "$50k",
        "80%",
        "Constancia",
    ):
        assert cadena_prohibida not in post_login_html, f"Residuo detectado: {cadena_prohibida}"


def test_cierre_integral_5_pestanas_v108_header_directorio_y_simulador(api):
    """Certificación E2E `SNX-FINAL-5TABS-POLISH-v108`:
    1. `<header>` y `<nav>` libres de `(ID: 101)`, `ID:`, `Resumen & Asistente` y `Directorio & Siembra`.
    2. `Directorio` sin la barra duplicada de 4 controles de siembra ni `Respaldar JSON`, con `Exportar CSV` (UTF-8 BOM),
       5 filtros claros (`Todos`, `Por saludar`, `Saludados`, `Invitados al Estudio`, `Ascendens en ciclo`),
       placeholder `Buscar por nombre o WhatsApp...` y acciones directas `Saludar · Paso 1` / `Invitar · Paso 2`.
    3. `Simulador 4 Años` como calculadora financiera pura sin anillos operativos `0%`, con botón inteligente
       `Restaurar meta oficial (50)`, cifras separadas por comas, moneda sin abreviaturas `$18k`/`$75k`/`$150k`,
       desglose de `CLP` y hash `SHA-256` intacto de `sinergix_compensation.js`."""
    import hashlib

    base_dir = Path(__file__).resolve().parent.parent
    html_text = (base_dir / "index.html").read_text(encoding="utf-8")
    post_login_html = html_text.split("<!-- Vista de Autenticación Omnicanal")[0]

    comp_sha = hashlib.sha256((base_dir / "sinergix_compensation.js").read_bytes()).hexdigest().upper()
    assert comp_sha == "130A3EA0C1A456EBA51BCF97D894DCFBC411450A4F4142F9D333373629D33B5E"

    for prohibido in (
        "(ID: 101)",
        "(ID:",
        "ID:",
        "Directorio & Siembra",
        "Directorio &amp; Siembra",
        "Resumen & Asistente",
        "Resumen &amp; Asistente",
        "Respaldar JSON",
        "Ascendens congruentes",
        "Google Sheets",
        "$18k",
        "$75k",
        "$150k",
        "$800k",
        "select-sede-global",
        "select-guion-paso",
        "select-horario-mesa",
    ):
        assert prohibido not in post_login_html, f"Cadena prohibida detectada en v108: {prohibido}"

    for requerido in (
        "Resumen y Asistente",
        "<span>Directorio</span>",
        "btn-exportar-csv-main",
        "Exportar CSV",
        "Saludar · Paso 1",
        "Invitar · Paso 2",
        "Todos (<span id=\"count-todos\">0</span>)",
        "Por saludar (<span id=\"count-no-enviados\">0</span>)",
        "Saludados (<span id=\"count-enviados\">0</span>)",
        "Invitados al Estudio (<span id=\"count-responded\">0</span>)",
        "Ascendens en ciclo (<span id=\"count-ascendens\">0</span>)",
        'placeholder="Buscar por nombre o WhatsApp..."',
        "Google Contacts, CSV o VCF.",
        "Simulador Financiero y Plan de Compensación a 4 Años",
        "Meta oficial activa (50 Ascendens)",
        "Restaurar meta oficial (50)",
        "$18,000 Ciudad · $75,000 Estatal · $150,000 Regional",
        "Esquema Base sin Duplicación 4×4:",
        "Ciclos por Consumo Personal del Sherpa",
        "Ascendens en red",
    ):
        assert requerido in post_login_html, f"Etiqueta requerida ausente en v108: {requerido}"


def test_egm_crm_integridad_sqlite_fk_baja_sin_huerfanos_y_pwa_v109(api):
    """Certificación EGM `SNX-EGM-CRM-EXPERT-AUDIT-v108` (`v109`):
    1. `PRAGMA foreign_keys == 1` activo en cada conexión SQLAlchemy + índice compuesto `ix_leads_sherpa_cancelled`.
    2. Baja de contacto (`DELETE /api/leads/{id}`) limpia `ActividadSiembraDiaria` (cero conteos fantasma en anillos Lun–Vie
       y meta semanal), cancela rondas abiertas en `RondaAscendensCiclo`, libera `posicion_escudo` y compacta posiciones.
    3. `/manifest.json` y `/favicon.ico` responden `200 OK` con tipos MIME oficiales."""
    from sqlalchemy import text
    from app.db import SessionLocal
    from app.models import ActividadSiembraDiaria, RondaAscendensCiclo

    with SessionLocal() as db:
        fk_on = db.execute(text("PRAGMA foreign_keys")).scalar()
        assert fk_on == 1
        idxs = [r[1] for r in db.execute(text("PRAGMA index_list(leads)")).fetchall()]
        assert "ix_leads_sherpa_cancelled" in idxs

    r_man = api.get("/manifest.json")
    assert r_man.status_code == 200
    assert "application/manifest+json" in r_man.headers.get("content-type", "")
    man_j = r_man.json()
    assert man_j["short_name"] == "Sinergix"
    assert len(man_j.get("icons", [])) >= 2

    r_fav = api.get("/favicon.ico")
    assert r_fav.status_code == 200
    assert "image/png" in r_fav.headers.get("content-type", "")

    r_sync = api.post("/api/auth/session-sync", json={
        "custid": "219",
        "nombre": "Lic. Andrés Auditor v109",
        "telefono": "+525500000219",
    })
    assert r_sync.status_code == 200
    headers = {"Authorization": f"Bearer {r_sync.json()['token']}"}

    # Sembrar 2 contactos el lunes 2026-11-30 y acreditar Ronda 1/3 en ambos (#01 y #02)
    ids = []
    for nc, ncomp in [("ContactoUno", "Contacto Uno Integridad"), ("ContactoDos", "Contacto Dos Integridad")]:
        r_s = api.post("/api/agenda52/siembra-rapida", headers=headers, json={
            "nombre_cercano": nc,
            "nombre_completo": ncomp,
            "telefono": None,
            "paso": 1,
            "fecha_operativa": "2026-11-30",
        })
        assert r_s.status_code == 200
        lid = r_s.json()["lead_id"]
        ids.append(lid)
        r_ac = api.post(f"/api/agenda52/acreditar-ronda/{lid}", headers=headers, json={
            "ronda_num": 1,
            "cajas_multisinergix": 1,
            "cajas_aminosinergix": 1,
            "estudio_edad_metabolica_ciclo": True,
            "autoenvio_saas_active": True,
            "fecha_operacion": "2026-11-30",
        })
        assert r_ac.status_code == 200

    ov_before = api.get("/api/agenda52/overview?fecha_ref=2026-11-30", headers=headers).json()
    assert ov_before["anillos_diarios_semana"][0]["contactos"] == 2
    assert ov_before["semana_actual"]["contactos_semana"] == 2

    # Eliminar el contacto #01: el anillo debe bajar a 1/2, sin huérfanos, y ContactoDos debe compactarse a #01
    r_del = api.delete(f"/api/leads/{ids[0]}", headers=headers)
    assert r_del.status_code == 200
    assert r_del.json()["actividades_limpiadas"] == 1
    assert r_del.json()["rondas_canceladas"] == 1

    with SessionLocal() as db:
        act_rest = db.query(ActividadSiembraDiaria).filter_by(lead_id=ids[0]).count()
        rondas_en_curso = db.query(RondaAscendensCiclo).filter_by(lead_id=ids[0], estado_ronda="EN_CURSO").count()
        assert act_rest == 0
        assert rondas_en_curso == 0

    ov_after = api.get("/api/agenda52/overview?fecha_ref=2026-11-30", headers=headers).json()
    assert ov_after["anillos_diarios_semana"][0]["contactos"] == 1
    assert ov_after["semana_actual"]["contactos_semana"] == 1

    esc_after = api.get("/api/agenda52/escudo-50?fecha_ref=2026-11-30", headers=headers).json()
    assert esc_after["slots_ocupados_50"] == 1
    assert esc_after["slots_50"][0]["lead_id"] == ids[1]
    assert esc_after["slots_50"][0]["slot"] == 1
