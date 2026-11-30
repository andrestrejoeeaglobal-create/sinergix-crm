"""Sinergix Negocio CRM — API FastAPI (Gobernanza G-nius · Agenda Viva 52 · Sprint 28).

Frontera regulatoria estricta Capa 2: 100 % comercial y conductual sanitizada (Cero analitos clínicos NOM-004).
"""
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import quote

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
import httpx

from .agenda52 import (
    acreditar_ronda_cero_omision,
    atender_accion_escudo,
    calcular_semana_horizonte_personal,
    calcular_termometro_bono_50k_sherpa,
    celebrar_nuevo_ascendens_congruente,
    clave_sherpa,
    construir_estado_dia_operativo,
    ejecutar_siembra_rapida,
    es_ascendens_en_ciclo_escudo,
    evaluar_continuidad_rondas_sherpa,
    hoy_mexico,
    limpiar_dependencias_baja_lead,
    obtener_escudo_conservacion_50,
    obtener_overview_agenda52,
    query_leads_sherpa,
    resolver_inicio_horizonte_52,
)
from .compensation import calculate_sinergix_four_year_plan, SINERGIX_COMPENSATION_SSOT
from .config import settings
from .corpus_rag import (
    extraer_estado_vivo_sherpa,
    obtener_reflexion_matutina_sherpa,
    procesar_consulta_cortex_rag,
)
from .db import (
    OFFICIAL_SHERPA_101_NAME,
    OFFICIAL_SHERPA_101_PHONE,
    OFFICIAL_SHERPA_101_TOKEN,
    get_db,
    init_db,
)
from .db_mongo import get_mongo_db, normalizar_telefono
from .identidad import (
    construir_enlace_whatsapp,
    derivar_nombre_cercano,
    limpiar_espacios_nombre,
    normalizar_clave_nombre_completo,
    resolver_identidad_dual,
    validar_y_normalizar_telefono_opcional,
)
from .integrations import biometria, chatwoot, cotizacion, pagos
from .integrations.auth_google import (
    authorization_url, exchange_code, listar_contactos, refresh_access_token, userinfo,
)
from .models import ClasificacionCincos, EventoSprint, Lead, LinkPago, Sherpa, WebhookPagoLog
from .safety import validar_optin_whatsapp, validate as safety_validate
from .salesbot import bloquear_y_alertar, enviar_plantilla
from .schemas import (
    AssistantChatRequest,
    AssistantChatResponse,
    AtenderEscudoIn,
    CelebrarAscendensIn,
    ClasificacionIn,
    CreatorLeadIn,
    DatosComerciales,
    ImportContacts,
    LeadCapture,
    LeadOut,
    LeadUpdateIn,
    SaludSyncIn,
    SessionSyncIn,
    SherpaLoginIn,
    SiembraRapidaIn,
)
from .sprint import procesar_noche

log = logging.getLogger("sinergix.main")

BASE_DIR = Path(__file__).resolve().parent.parent

app = FastAPI(title="Sinergix Negocio", version="2.0.0")

app.include_router(pagos.router)
app.include_router(chatwoot.router)

assets_path = BASE_DIR / "assets"
if assets_path.exists():
    app.mount("/assets", StaticFiles(directory=str(assets_path)), name="assets")

static_path = BASE_DIR / "static"
if static_path.exists():
    app.mount("/static", StaticFiles(directory=str(static_path)), name="static")


@app.on_event("startup")
def _startup() -> None:
    init_db()


NO_STORE_HEADERS = {
    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
    "Pragma": "no-cache",
    "Expires": "0",
}

SHERPA_101_DEFAULT_PASSWORD = os.getenv("SHERPA_101_MASTER_PASSWORD", "Sinergix2026!")

RESET_E2E_HTML = """<!DOCTYPE html>
<html lang="es" class="h-full bg-[#F8FAFC] text-[#0F172A]">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Sinergix Negocio — Puesta en Cero E2E</title>
  <style>
    body {
      margin: 0;
      min-height: 100vh;
      display: flex;
      align-items: center;
      justify-content: center;
      background: #F8FAFC;
      color: #0F172A;
      font-family: 'Inter', system-ui, -apple-system, sans-serif;
      padding: 24px;
    }
    .card {
      max-width: 440px;
      width: 100%;
      background: #FFFFFF;
      border: 1px solid #CBD5E1;
      border-radius: 24px;
      padding: 32px 28px;
      box-shadow: 0 12px 24px -4px rgba(15, 23, 42, 0.12);
      text-align: center;
    }
    .bar {
      height: 6px;
      border-radius: 999px;
      background: linear-gradient(90deg, #B70E0C 0%, #1C75BC 50%, #3AAA35 100%);
      margin-bottom: 20px;
    }
    h1 { font-size: 18px; font-weight: 800; margin: 0 0 8px; color: #0F172A; }
    p { font-size: 13px; font-weight: 600; color: #334155; margin: 0; line-height: 1.5; }
  </style>
</head>
<body>
  <main class="card">
    <div class="bar"></div>
    <h1>Puesta en Cero Ejecutiva · Sinergix Negocio</h1>
    <p id="reset-status">Limpiando Service Workers, CacheStorage, IndexedDB y sesión previa...</p>
  </main>
  <script>
    (async function ejecutarPurgaTotalE2E() {
      const setStatus = (msg) => {
        const el = document.getElementById('reset-status');
        if (el) el.textContent = msg;
      };
      try {
        if ('serviceWorker' in navigator) {
          const regs = await navigator.serviceWorker.getRegistrations();
          await Promise.all(regs.map(r => r.unregister().catch(() => {})));
        }
      } catch (e) {}

      try {
        if ('caches' in window) {
          const keys = await caches.keys();
          await Promise.all(keys.map(k => caches.delete(k).catch(() => {})));
        }
      } catch (e) {}

      try {
        const dbNames = new Set(['SinergixDB', 'CortexDB', 'sinergix', 'leads']);
        if (window.indexedDB && typeof window.indexedDB.databases === 'function') {
          const dbs = await window.indexedDB.databases();
          dbs.forEach(d => { if (d && d.name) dbNames.add(d.name); });
        }
        await Promise.all(Array.from(dbNames).map(name => new Promise((resolve) => {
          try {
            const req = window.indexedDB.deleteDatabase(name);
            const timer = setTimeout(() => resolve(false), 220);
            req.onsuccess = () => { clearTimeout(timer); resolve(true); };
            req.onerror = () => { clearTimeout(timer); resolve(false); };
            req.onblocked = () => { clearTimeout(timer); resolve(false); };
          } catch (err) { resolve(false); }
        })));
      } catch (e) {}

      try {
        localStorage.clear();
        sessionStorage.clear();
        localStorage.setItem('theme', 'light');
        document.documentElement.classList.remove('dark');
      } catch (e) {}

      setStatus('Estado Cero completado. Redirigiendo a Inicio de Sesión v2.2...');
      setTimeout(() => {
        window.location.replace('/?fresh=1');
      }, 500);
    })();
  </script>
</body>
</html>
"""


@app.get("/")
def read_root():
    path_index = BASE_DIR / "index.html"
    if path_index.exists():
        return FileResponse(str(path_index), headers=NO_STORE_HEADERS)
    return {"ok": True, "service": "sinergix-negocio", "version": "2.0.0"}


@app.get("/index.html")
def read_index_html():
    path_index = BASE_DIR / "index.html"
    if path_index.exists():
        return FileResponse(str(path_index), headers=NO_STORE_HEADERS)
    raise HTTPException(404, "index.html no encontrado")


@app.get("/sw.js")
def read_sw():
    path_sw = BASE_DIR / "sw.js"
    if path_sw.exists():
        return FileResponse(
            str(path_sw),
            media_type="application/javascript",
            headers=NO_STORE_HEADERS,
        )
    raise HTTPException(404, "sw.js no encontrado")


@app.get("/reset-e2e", response_class=HTMLResponse)
def reset_e2e_browser():
    """Purga integral del navegador en :8000 (Service Workers, CacheStorage, IndexedDB y Storage) y redirige a /?fresh=1."""
    return HTMLResponse(content=RESET_E2E_HTML, headers=NO_STORE_HEADERS)


@app.get("/sinergix_compensation.js")
def read_compensation_js():
    path_js = BASE_DIR / "sinergix_compensation.js"
    if path_js.exists():
        return FileResponse(str(path_js), media_type="application/javascript")
    raise HTTPException(404, "sinergix_compensation.js no encontrado")


@app.get("/health")
def health() -> dict:
    return {"ok": True, "service": "sinergix-negocio", "version": "2.0.0"}


@app.get("/manifest.json")
def get_manifest():
    for cand in (BASE_DIR / "manifest.json", BASE_DIR / "static" / "manifest.json"):
        if cand.exists():
            return FileResponse(str(cand), media_type="application/manifest+json")
    return {
        "name": "Sinergix Negocio · Equipo en Acción®",
        "short_name": "Sinergix",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#F8FAFC",
        "theme_color": "#1C75BC",
    }


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    for fav in (
        BASE_DIR / "assets" / "logos" / "logo_ea.png",
        BASE_DIR / "static" / "assets" / "logos" / "logo_ea.png",
    ):
        if fav.exists():
            return FileResponse(str(fav), media_type="image/png")
    return {"ok": True}


def _normalizar_identidad_sherpa(custid: str, raw_name: str) -> tuple[str, str]:
    """Regla Institucional Canónica: ID === '101' resuelve siempre a 'Lic. Andrés Trejo Maldonado'."""
    if str(custid).strip() == "101":
        return "Lic.", OFFICIAL_SHERPA_101_NAME
    clean = (raw_name or "").strip()
    if "," in clean:
        partes = [p.strip() for p in clean.split(",") if p.strip()]
        if len(partes) >= 2:
            clean = f"{partes[0]} {partes[1]}"
    clean = " ".join(w.capitalize() if w.lower() not in ("de", "del", "la", "los", "las", "y") else w.lower() for w in clean.split())
    return "", clean or f"Sherpa {custid}"


# ── Autenticación API Sherpa (Equipo en Acción®) ────────────────

def _ejecutar_login_sherpa(u: str, p: str, db: Session) -> dict:
    if not u or not p:
        raise HTTPException(400, "Usuario y contraseña requeridos")

    username = u.strip()
    password = p.strip()

    # Autenticación maestra verificada para Cuenta Oficial ID: 101 (Lic. Andrés Trejo Maldonado)
    if username.lower() in ("101", "andres.trejo@equipoenaccion.net") and hmac.compare_digest(
        password, os.getenv("SHERPA_101_MASTER_PASSWORD", SHERPA_101_DEFAULT_PASSWORD)
    ):
        sherpa_101 = db.query(Sherpa).filter(
            (Sherpa.numero_distribuidor == "101") | (Sherpa.google_sub == "ea_101")
        ).first()
        if not sherpa_101:
            sherpa_101 = Sherpa(
                google_sub="ea_101",
                email="andres.trejo@equipoenaccion.net",
                titulo_honorifico="Lic.",
                nombre=OFFICIAL_SHERPA_101_NAME,
                telefono_whatsapp=OFFICIAL_SHERPA_101_PHONE,
                api_token=OFFICIAL_SHERPA_101_TOKEN,
                numero_distribuidor="101",
                meta_contactos_semana=10,
                meta_ascendens_activos=50,
            )
            db.add(sherpa_101)
            db.commit()
            db.refresh(sherpa_101)
        else:
            sherpa_101.titulo_honorifico = "Lic."
            sherpa_101.nombre = OFFICIAL_SHERPA_101_NAME
            sherpa_101.numero_distribuidor = "101"
            if not sherpa_101.api_token:
                sherpa_101.api_token = OFFICIAL_SHERPA_101_TOKEN
            if not sherpa_101.telefono_whatsapp:
                sherpa_101.telefono_whatsapp = OFFICIAL_SHERPA_101_PHONE
            db.commit()
            db.refresh(sherpa_101)

        user_101 = {
            "token": sherpa_101.api_token,
            "legacy_id": "101",
            "custid": "101",
            "numero_distribuidor": "101",
            "name": OFFICIAL_SHERPA_101_NAME,
            "sherpa_nombre": OFFICIAL_SHERPA_101_NAME,
            "titulo_honorifico": "Lic.",
            "email": sherpa_101.email or "andres.trejo@equipoenaccion.net",
            "phone": sherpa_101.telefono_whatsapp or OFFICIAL_SHERPA_101_PHONE,
            "nickname": "ANDRES101",
        }
        return {
            "success": True,
            "ok": True,
            "user": user_101,
            "token": sherpa_101.api_token,
            "sherpa_id": sherpa_101.id,
            "sherpa_nombre": OFFICIAL_SHERPA_101_NAME,
            "sherpa_celular": sherpa_101.telefono_whatsapp or OFFICIAL_SHERPA_101_PHONE,
            "custid": "101",
            "legacy_id": "101",
            "numero_distribuidor": "101",
            "nickname": "ANDRES101",
        }

    # Bypass modo test/desarrollo (estrictamente condicionado a ALLOW_DEV_TEST_LOGIN=true)
    if username.lower() == "test" and password.lower() == "test":
        env_val = os.getenv("ALLOW_DEV_TEST_LOGIN")
        if env_val is not None:
            allow_test = env_val.strip().lower() in ("true", "1", "yes")
        else:
            allow_test = getattr(settings, "allow_dev_test_login", False)
        if not allow_test:
            raise HTTPException(401, "Credenciales de prueba deshabilitadas en este entorno.")
        mock_token = "47886D49-0E71-4DA5-84AD-FC3E4A103467"
        sherpa = db.query(Sherpa).filter_by(google_sub="ea_102").first()
        if not sherpa:
            sherpa = Sherpa(
                google_sub="ea_102",
                email="holadenuevo@gmail.com",
                nombre="Edgar Arturo Frieventh Mondragón",
                api_token=mock_token,
                numero_distribuidor="102",
            )
            db.add(sherpa)
            db.commit()
            db.refresh(sherpa)

        user_obj = {
            "token": sherpa.api_token,
            "legacy_id": "102",
            "custid": "102",
            "numero_distribuidor": "102",
            "name": sherpa.nombre,
            "sherpa_nombre": sherpa.nombre,
            "email": "holadenuevo@gmail.com",
            "phone": "+527223961746",
            "nickname": "EDG102",
        }

        return {
            "success": True,
            "ok": True,
            "user": user_obj,
            "token": sherpa.api_token,
            "sherpa_id": sherpa.id,
            "sherpa_nombre": sherpa.nombre,
            "sherpa_celular": "+527223961746",
            "custid": "102",
            "legacy_id": "102",
            "numero_distribuidor": "102",
            "nickname": "EDG102",
        }

    urls = [
        f"https://equipoenaccion.net/ea_crm_app.asp?action=USERSINGIN&User={quote(username)}&Password={quote(password)}",
        f"https://equipoenaccion.app/ea_lab_login.asp?action=SINGIN&User={quote(username)}&Password={quote(password)}",
    ]

    for url_api in urls:
        try:
            resp = httpx.get(url_api, timeout=5)
            if resp.status_code == 200:
                data = resp.json()
                dataset = data.get("dataSet", [])
                if dataset and isinstance(dataset, list) and len(dataset) > 0:
                    first_item = dataset[0]
                    status_val = first_item.get("status")

                    if status_val == 2 or first_item.get("respuesta") == "CONTRASENA INVALIDA":
                        raise HTTPException(401, "Contraseña incorrecta")
                    if status_val == 3:
                        raise HTTPException(404, "Usuario no existente")

                    if status_val == 0 or "custid" in first_item or first_item.get("code") == "0":
                        custid = str(first_item.get("custid") or first_item.get("legacy_id") or username).strip()
                        raw_name = (
                            first_item.get("customerName")
                            or first_item.get("name")
                            or first_item.get("firstname")
                            or username
                        )
                        titulo, nombre_canonico = _normalizar_identidad_sherpa(custid, raw_name)
                        email = first_item.get("mail") or first_item.get("email") or ""
                        phone = first_item.get("phone") or (OFFICIAL_SHERPA_101_PHONE if custid == "101" else "")
                        upstream_token = first_item.get("token") or ""
                        nickname = first_item.get("nickname") or ""
                        url_foto = first_item.get("urlFoto") or ""

                        if phone and not phone.startswith("+"):
                            phone = f"+52{phone}"

                        sherpa = db.query(Sherpa).filter(
                            (Sherpa.numero_distribuidor == custid)
                            | ((Sherpa.email == email) & (Sherpa.email != ""))
                        ).first()

                        if not sherpa:
                            tok_nuevo = (
                                OFFICIAL_SHERPA_101_TOKEN
                                if custid == "101"
                                else (upstream_token or secrets.token_urlsafe(32))
                            )
                            sherpa = Sherpa(
                                google_sub=f"ea_{custid}",
                                email=email,
                                titulo_honorifico=titulo,
                                nombre=nombre_canonico,
                                telefono_whatsapp=phone,
                                api_token=tok_nuevo,
                                numero_distribuidor=custid,
                            )
                            db.add(sherpa)
                        else:
                            sherpa.titulo_honorifico = titulo
                            sherpa.nombre = nombre_canonico
                            sherpa.numero_distribuidor = custid
                            if phone:
                                sherpa.telefono_whatsapp = phone
                            if upstream_token and custid != "101":
                                sherpa.api_token = upstream_token
                            elif not sherpa.api_token:
                                sherpa.api_token = OFFICIAL_SHERPA_101_TOKEN if custid == "101" else secrets.token_urlsafe(32)
                        db.commit()
                        db.refresh(sherpa)

                        user_obj = {
                            "token": sherpa.api_token,
                            "legacy_id": custid,
                            "custid": custid,
                            "numero_distribuidor": custid,
                            "name": sherpa.nombre,
                            "sherpa_nombre": sherpa.nombre,
                            "titulo_honorifico": sherpa.titulo_honorifico,
                            "email": sherpa.email,
                            "phone": phone,
                            "urlFoto": url_foto,
                            "nickname": nickname,
                        }

                        return {
                            "success": True,
                            "ok": True,
                            "user": user_obj,
                            "token": sherpa.api_token,
                            "sherpa_id": sherpa.id,
                            "sherpa_nombre": sherpa.nombre,
                            "sherpa_celular": phone,
                            "custid": custid,
                            "legacy_id": custid,
                            "numero_distribuidor": custid,
                            "nickname": nickname,
                        }
        except HTTPException:
            raise
        except Exception as exc:
            log.warning("Fallo al conectar con URL %s: %s", url_api, exc)

    raise HTTPException(401, "Contraseña incorrecta")


@app.post("/api/auth/login")
@app.post("/api/login")
def login_sherpa_post(payload: SherpaLoginIn, db: Session = Depends(get_db)):
    u = payload.user or payload.User or payload.username or payload.Username
    p = payload.password or payload.Password
    return _ejecutar_login_sherpa(u, p, db)


@app.get("/api/auth/login")
@app.get("/api/login")
def login_sherpa_get(
    user: str = "",
    password: str = "",
    User: str = "",
    Password: str = "",
    username: str = "",
    db: Session = Depends(get_db),
):
    u = user or User or username
    p = password or Password
    return _ejecutar_login_sherpa(u, p, db)


@app.post("/api/auth/session-sync")
def sync_active_sherpa_session(
    payload: SessionSyncIn,
    request: Request,
    db: Session = Depends(get_db),
):
    """Sincroniza en SQLite una sesión activa autenticada en el cliente (ej. ID: 101 tras login legado EEA),
    entregando su Bearer token real persistido en BD para erradicar cualquier HTTP 401 en recargas."""
    client_host = (request.client.host if request.client else "") or ""
    if client_host not in ("127.0.0.1", "::1", "localhost", "testclient"):
        raise HTTPException(403, "Sincronización local restringida al entorno autorizado.")

    custid = str(payload.custid).strip()
    titulo, nombre_canonico = _normalizar_identidad_sherpa(custid, payload.nombre)
    tel = payload.telefono.strip() or (OFFICIAL_SHERPA_101_PHONE if custid == "101" else "")

    sherpa = db.query(Sherpa).filter(
        (Sherpa.numero_distribuidor == custid) | (Sherpa.google_sub == f"ea_{custid}")
    ).first()
    if not sherpa:
        tok = OFFICIAL_SHERPA_101_TOKEN if custid == "101" else secrets.token_urlsafe(32)
        sherpa = Sherpa(
            google_sub=f"ea_{custid}",
            email=payload.email or f"sherpa{custid}@equipoenaccion.net",
            titulo_honorifico=titulo,
            nombre=nombre_canonico,
            telefono_whatsapp=tel,
            api_token=tok,
            numero_distribuidor=custid,
        )
        db.add(sherpa)
        db.commit()
        db.refresh(sherpa)
    else:
        if custid == "101" and sherpa.nombre != OFFICIAL_SHERPA_101_NAME:
            sherpa.nombre = OFFICIAL_SHERPA_101_NAME
            sherpa.titulo_honorifico = "Lic."
            db.commit()
            db.refresh(sherpa)

    return {
        "ok": True,
        "custid": custid,
        "numero_distribuidor": custid,
        "sherpa_id": sherpa.id,
        "sherpa_nombre": sherpa.nombre,
        "titulo_honorifico": sherpa.titulo_honorifico,
        "sherpa_celular": sherpa.telefono_whatsapp or tel,
        "token": sherpa.api_token,
    }


# ── Autenticación Google (Sherpas) + contactos ────────────────

_estados_oauth: dict[str, bool] = {}


@app.get("/api/auth/google/login")
def google_login():
    state = secrets.token_urlsafe(24)
    _estados_oauth[state] = True
    return {"authorization_url": authorization_url(state), "state": state}


@app.get("/api/auth/google/callback")
def google_callback(code: str = "", state: str = "", error: str = "", db: Session = Depends(get_db)):
    if error:
        raise HTTPException(400, f"Autorización denegada por Google: {error}")
    if state not in _estados_oauth:
        raise HTTPException(400, "State OAuth inválido o expirado")
    del _estados_oauth[state]

    tokens = exchange_code(code)
    info = userinfo(tokens["access_token"])

    sherpa = db.query(Sherpa).filter_by(google_sub=info["sub"]).first()
    if not sherpa:
        sherpa = Sherpa(
            google_sub=info["sub"],
            email=info.get("email", ""),
            nombre=info.get("name", ""),
            api_token=secrets.token_urlsafe(32),
        )
    sherpa.google_refresh_token = tokens.get("refresh_token") or sherpa.google_refresh_token
    sherpa.google_access_token = tokens.get("access_token")
    db.add(sherpa)
    db.commit()
    db.refresh(sherpa)
    return {
        "sherpa_id": sherpa.id,
        "email": sherpa.email,
        "nombre": sherpa.nombre,
        "api_token": sherpa.api_token,
        "acceso_contactos": sherpa.google_refresh_token is not None,
    }


def get_current_sherpa(
    authorization: str = Header(default=""),
    x_sherpa_token: str = Header(default=""),
    x_api_token: str = Header(default=""),
    db: Session = Depends(get_db),
) -> Sherpa:
    """Valida estrictamente el Bearer token del Sherpa contra SQLite / Mongo."""
    token = ""
    if authorization:
        parts = authorization.strip().split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            token = parts[1]
        elif len(parts) == 1:
            token = parts[0]
    if not token and x_sherpa_token:
        token = x_sherpa_token.strip()
    if not token and x_api_token:
        token = x_api_token.strip()

    if not token:
        raise HTTPException(401, "Token de autorización requerido (Authorization: Bearer <token>)")

    sherpa = db.query(Sherpa).filter_by(api_token=token).first()
    if not sherpa:
        mongo_db = get_mongo_db()
        if mongo_db is not None:
            s_doc = mongo_db.sherpas.find_one({"api_token": token})
            if s_doc:
                sherpa = Sherpa(
                    id=str(s_doc.get("_id", s_doc.get("id"))),
                    google_sub=s_doc.get("google_sub", ""),
                    email=s_doc.get("email", ""),
                    nombre=s_doc.get("nombre", ""),
                    api_token=s_doc.get("api_token", token),
                    numero_distribuidor=s_doc.get("numero_distribuidor"),
                )
    if not sherpa:
        raise HTTPException(401, "Token de Sherpa inválido")
    return sherpa


def _sherpa_por_token(db: Session, x_api_token: str) -> Sherpa:
    return get_current_sherpa(x_api_token=x_api_token, db=db)


def _resolver_lead_por_id_flexible(db: Session, lead_id: str) -> Lead | None:
    """Resuelve IDs canónicos (`lead_101_001`) y llaves previas sin relleno (`lead_101_1`)."""
    lead = db.get(Lead, lead_id)
    if lead:
        return lead
    m = re.match(r"^lead_(\d+)_(\d+)$", str(lead_id).strip())
    if m:
        sh_part, num_part = m.group(1), int(m.group(2))
        padded = f"lead_{sh_part}_{num_part:03d}"
        lead = db.get(Lead, padded)
        if lead:
            return lead
    return None


# ── Endpoints «Agenda Viva 52 · El Camino a los 50 Ascendens» ────────────────

@app.get("/api/agenda52/overview")
def api_agenda52_overview(
    anio: int | None = None,
    fecha_ref: date | None = None,
    current_sherpa: Sherpa = Depends(get_current_sherpa),
    db: Session = Depends(get_db),
):
    return obtener_overview_agenda52(db, current_sherpa, anio=anio, fecha_ref=fecha_ref)


@app.post("/api/agenda52/siembra-rapida")
@app.post("/api/sherpa/agenda52/siembra-rapida")
def api_agenda52_siembra_rapida(
    payload: SiembraRapidaIn,
    current_sherpa: Sherpa = Depends(get_current_sherpa),
    db: Session = Depends(get_db),
):
    return ejecutar_siembra_rapida(db, current_sherpa, payload)


@app.post("/api/agenda52/celebrar-ascendens/{lead_id}")
@app.post("/api/agenda52/acreditar-ronda/{lead_id}")
def api_agenda52_celebrar_ascendens(
    lead_id: str,
    payload: CelebrarAscendensIn,
    current_sherpa: Sherpa = Depends(get_current_sherpa),
    db: Session = Depends(get_db),
):
    resolved = _resolver_lead_por_id_flexible(db, lead_id)
    target_id = resolved.id if resolved else lead_id
    return celebrar_nuevo_ascendens_congruente(db, current_sherpa, target_id, payload)


@app.get("/api/agenda52/escudo-50")
def api_agenda52_escudo_50(
    fecha_ref: date | None = None,
    current_sherpa: Sherpa = Depends(get_current_sherpa),
    db: Session = Depends(get_db),
):
    return obtener_escudo_conservacion_50(db, current_sherpa, fecha_ref=fecha_ref)


@app.post("/api/agenda52/evaluar-continuidad")
def api_agenda52_evaluar_continuidad(
    fecha_ref: date | None = None,
    current_sherpa: Sherpa = Depends(get_current_sherpa),
    db: Session = Depends(get_db),
):
    return evaluar_continuidad_rondas_sherpa(db, sherpa=current_sherpa, fecha_evaluacion=fecha_ref)


@app.post("/api/agenda52/escudo-50/{lead_id}/atender")
def api_agenda52_atender_escudo(
    lead_id: str,
    payload: AtenderEscudoIn,
    current_sherpa: Sherpa = Depends(get_current_sherpa),
    db: Session = Depends(get_db),
):
    resolved = _resolver_lead_por_id_flexible(db, lead_id)
    target_id = resolved.id if resolved else lead_id
    return atender_accion_escudo(db, current_sherpa, target_id, payload)


# ── Importación y Contactos ──────────────────────────────────────────────────

@app.get("/api/auth/google/contacts")
def google_contacts(
    x_api_token: str = Header(default=""),
    page_token: str = "",
    db: Session = Depends(get_db),
):
    sherpa = _sherpa_por_token(db, x_api_token)
    if not sherpa.google_refresh_token:
        raise HTTPException(409, "Este Sherpa aún no autorizó el acceso a sus contactos")
    access = refresh_access_token(sherpa.google_refresh_token)
    data = listar_contactos(access, page_token=page_token or None)
    return {"sherpa": sherpa.email, **data}


@app.post("/api/leads/import-contacts")
@app.post("/api/leads/batch-import")
def import_contacts(
    payload: ImportContacts,
    authorization: str = Header(default=""),
    x_sherpa_token: str = Header(default=""),
    x_api_token: str = Header(default=""),
    db: Session = Depends(get_db),
):
    sherpa = get_current_sherpa(authorization=authorization, x_sherpa_token=x_sherpa_token, x_api_token=x_api_token, db=db)
    sk = clave_sherpa(sherpa)
    creados, duplicados = 0, 0
    now_utc = datetime.now(timezone.utc)
    for contacto in payload.contactos:
        ncomp, nc = resolver_identidad_dual(
            nombre=contacto.nombre,
            nombre_cercano=contacto.nombre_cercano,
            nombre_completo=contacto.nombre_completo,
        )
        try:
            tel_p, tel_norm = validar_y_normalizar_telefono_opcional(contacto.telefono, preservar_prefijo_mas=True)
        except ValueError:
            tel_p = str(contacto.telefono or "").strip() or None
            tel_norm = normalizar_telefono(tel_p or "")
            if not tel_norm:
                tel_p = None

        if not ncomp and not tel_p:
            continue

        if tel_p is not None:
            existe = db.query(Lead).filter(
                (Lead.telefono == tel_p)
                | (Lead.telefono == contacto.telefono)
                | ((Lead.sherpa_id.in_([sk, sherpa.id])) & (Lead.telefono_normalizado == tel_norm) & (Lead.telefono_normalizado != ""))
            ).first()
            if existe:
                duplicados += 1
                continue
        else:
            clave_nom = normalizar_clave_nombre_completo(ncomp)
            existe_nom = any(
                normalizar_clave_nombre_completo(l.nombre) == clave_nom
                for l in query_leads_sherpa(db, sherpa).filter(Lead.is_cancelled == False).all()  # noqa: E712
            )
            if existe_nom:
                duplicados += 1
                continue

        db.add(
            Lead(
                sherpa_id=sk,
                nombre=ncomp or (tel_p or "Contacto"),
                nombre_cercano=nc or derivar_nombre_cercano(ncomp),
                telefono=tel_p,
                telefono_normalizado=tel_norm if tel_p else "",
                email=contacto.email or "",
                canal_captacion="importacion_contactos",
                optin_whatsapp=False,
                creado_en=now_utc,
                actualizado_en=now_utc,
            )
        )
        creados += 1
    db.commit()
    return {
        "ok": True,
        "importados": creados,
        "duplicados_omitidos": duplicados,
        "nota": "Importados sin opt-in: contacto manual vía /api/leads/{id}/wa-link",
    }


@app.get("/api/leads/{lead_id}/wa-link")
def wa_link(lead_id: str, texto: str = "", db: Session = Depends(get_db)):
    lead = _resolver_lead_por_id_flexible(db, lead_id)
    if not lead:
        raise HTTPException(404, "Lead no encontrado")
    texto_limpio = safety_validate(texto)["texto_seguro"] if texto else ""
    url = construir_enlace_whatsapp(lead.telefono, texto_limpio)
    return {
        "url": url,
        "lead_id": lead.id,
        "tiene_telefono": bool(lead.telefono),
        "nombre_cercano": lead.nombre_cercano or derivar_nombre_cercano(lead.nombre),
        "optin_whatsapp": lead.optin_whatsapp,
        "aviso": "Contacto manual desde el WhatsApp personal del Sherpa.",
    }


# ── Captación, Consulta y Aislamiento Multi-Tenant Estricto (Enmienda 4 / LFPDPPP) ──

@app.get("/api/leads", response_model=list[LeadOut])
def list_leads(
    current_sherpa: Sherpa = Depends(get_current_sherpa),
    db: Session = Depends(get_db),
):
    """Consulta centralizada de prospectos del Sherpa autenticado con aislamiento multi-tenant estricto."""
    return query_leads_sherpa(db, current_sherpa).filter(Lead.is_cancelled == False).all()  # noqa: E712


@app.get("/api/sherpa/simulador")
def get_sherpa_simulador(
    block_clients: int = 50,
    current_sherpa: Sherpa = Depends(get_current_sherpa),
    db: Session = Depends(get_db),
):
    """Simulador Financiero & Bono de Seguimiento (10 % hasta 7.ª generación) (SSOT Canónico).
    Frontera de Dominio: Estrictamente comercial y financiero (Cero variables clínicas / NOM-004).
    """
    block_clients = max(35, min(100, block_clients))
    proyeccion = calculate_sinergix_four_year_plan(block_clients=block_clients)

    leads_sherpa = query_leads_sherpa(db, current_sherpa).all()
    clientes_activos = sum(1 for l in leads_sherpa if not getattr(l, "is_cancelled", False))

    now_utc = datetime.now(timezone.utc)
    hace_7d = now_utc.timestamp() - (7 * 86400)
    contactos_semana = 0
    for l in leads_sherpa:
        creado = getattr(l, "creado_en", None)
        if creado:
            ts = creado.timestamp() if hasattr(creado, "timestamp") else 0
            if ts >= hace_7d:
                contactos_semana += 1
    if contactos_semana == 0 and clientes_activos > 0:
        contactos_semana = min(clientes_activos, 10)

    sherpas_frontales = 0
    if current_sherpa.numero_distribuidor:
        sub_count = db.query(Sherpa).filter(
            Sherpa.numero_distribuidor != current_sherpa.numero_distribuidor,
            Sherpa.numero_distribuidor.isnot(None),
        ).count()
        sherpas_frontales = min(sub_count, 4)

    sk = clave_sherpa(current_sherpa)
    sherpa_display = OFFICIAL_SHERPA_101_NAME if sk == "101" else current_sherpa.nombre

    mdo = {
        "clientes_activos": clientes_activos,
        "meta_clientes": 50,
        "pct_clientes": round(min(100.0, (clientes_activos / 50.0) * 100), 1),
        "sherpas_frontales": sherpas_frontales,
        "meta_sherpas": 4,
        "pct_sherpas": round(min(100.0, (sherpas_frontales / 4.0) * 100), 1),
        "contactos_semana": contactos_semana,
        "meta_contactos_semana": 10,
        "pct_contactos_semana": round(min(100.0, (contactos_semana / 10.0) * 100), 1),
        "habito_semanal_label": "10 Contactos / 1 Ascendens por semana",
    }

    timeline = proyeccion["timeline"]
    y1 = timeline[0]
    y2 = timeline[1]

    return {
        "success": True,
        "sherpa_id": current_sherpa.id,
        "sherpa_nombre": sherpa_display,
        "block_clients": block_clients,
        "cycles_per_year": 13,
        "mdo": mdo,
        "proyeccion": proyeccion,
        "mrr_actual": y1["promedioMensual"],
        "proyeccion_4_sherpas": y2["promedioMensual"],
        "matching_bonus_10pct": sum(r["seguimiento7Gen"] for r in timeline),
        "patrimonio_5_anos": proyeccion["acumulado4Anios"],
        "total_acumulado_4_anos": proyeccion["acumulado4Anios"],
        "promedio_mensual_global": proyeccion["promedioMensualGlobal48m"],
        "clp_informativo_acumulado": proyeccion["totalClpInformative4Yr"],
        "gran_total_liquido_4_anos": proyeccion["granTotalLiquido4Anios"],
        "promedio_mensual_liquido": proyeccion["promedioMensualLiquido48m"],
        "acumulado_reserva_4_anos": proyeccion["acumuladoReserva4Anios"],
        "beneficio_automotriz": proyeccion["beneficioAutomotrizInfo"],
        "qualifies_rank_reserve": proyeccion["qualifiesRankReserve"],
        "upper_horizons_2030": proyeccion["upperHorizons2030"],
    }


def _construir_resumen_matutino_payload(
    current_sherpa: Sherpa,
    db: Session,
    fecha_iso: str | None = None,
) -> dict:
    """Resumen Matutino comercial sanitizado con 5 Triggers Deterministas, Regla de Cero Omisión (3 rondas),
    reflexión única del día (24h fija · 1,461 días) y aislamiento multi-tenant estricto."""
    fecha_op = date.fromisoformat(fecha_iso) if fecha_iso else hoy_mexico()
    dom_ancla = resolver_inicio_horizonte_52(db, current_sherpa, fecha_ref=fecha_op)
    sem_hoy = calcular_semana_horizonte_personal(dom_ancla, fecha_op)
    estado_dia = construir_estado_dia_operativo(sem_hoy["dia_semana_dom0"])
    termometro = calcular_termometro_bono_50k_sherpa(db, current_sherpa, dom_inicio_ruta=dom_ancla)

    leads = query_leads_sherpa(db, current_sherpa).all()
    activos = [l for l in leads if not bool(getattr(l, "is_cancelled", False))]
    total_prospectos = len(activos)
    pendientes = len([l for l in activos if not bool(getattr(l, "respondio", False))])

    acciones = []
    alertas_criticas = 0

    # 1. TIMER_BASED (Día 25, Día 28 y Ventana Preventiva Cero Omisión Días 21–28)
    for l in activos:
        dia_sprint = int(getattr(l, "dia_actual_sprint", 0) or 0)
        consolidado = bool(getattr(l, "es_ascendens_consolidado", False))
        rondas_ok = int(getattr(l, "rondas_consecutivas_completadas", 0) or 0)
        ronda_curso = 3 if consolidado else max(1, min(3, int(getattr(l, "ronda_actual_en_curso", 0) or (rondas_ok + 1))))
        compra_ok = True if consolidado else bool(getattr(l, "compra_dual_ciclo_actual", False))
        estudio_ok = True if consolidado else bool(getattr(l, "estudio_metabolico_ciclo_actual", False))

        if dia_sprint == 25:
            alertas_criticas += 1
            acciones.append({
                "lead_id": str(l.id),
                "nombre": l.nombre or "Ascendens",
                "tipo_trigger": "TIMER_BASED",
                "badge": f"Día 25 · Ronda {ronda_curso}/3",
                "mensaje": f"Atención prioritaria: {l.nombre} cursa el Día 25. Confirmar sus 2 cajas (MultiSinergix® + AminoSinergix®) y su Estudio de Edad Metabólica del ciclo.",
                "boton_label": "Confirmar Renovación WhatsApp",
            })
        elif dia_sprint == 28:
            alertas_criticas += 1
            acciones.append({
                "lead_id": str(l.id),
                "nombre": l.nombre or "Ascendens",
                "tipo_trigger": "TIMER_BASED",
                "badge": f"Día 28 · Cierre Ronda {ronda_curso}/3",
                "mensaje": f"Hito Día 28: {l.nombre} cierra ciclo de 28 días. Verificar su Estudio de Edad Metabólica y sus 2 cajas en Centro de Experiencia Sinergix.",
                "boton_label": "Agendar Estudio del Ciclo",
            })
        elif (not consolidado) and (21 <= dia_sprint <= 27) and (not compra_ok or not estudio_ok) and (
            rondas_ok >= 1 or compra_ok or estudio_ok or bool(getattr(l, "es_ascendens_congruente", False))
        ):
            alertas_criticas += 1
            faltante_lbl = "Estudio de Edad Metabólica" if (compra_ok and not estudio_ok) else (
                "compra de 2 cajas" if (estudio_ok and not compra_ok) else "2 cajas + Estudio del ciclo"
            )
            acciones.append({
                "lead_id": str(l.id),
                "nombre": l.nombre or "Ascendens",
                "tipo_trigger": "TIMER_BASED",
                "badge": f"Cero Omisión · R{ronda_curso}/3",
                "mensaje": f"Ventana preventiva Día {dia_sprint}/28: {l.nombre} requiere verificar {faltante_lbl} para no perder continuidad hacia su Ronda {ronda_curso}/3.",
                "boton_label": "Cuidar Continuidad 3/3",
            })

    # 2. EVENT_BASED (dias_consecutivos_sin_sincro >= 3)
    for l in activos:
        sin_sincro = getattr(l, "dias_consecutivos_sin_sincro", 0) or 0
        if sin_sincro >= 3:
            alertas_criticas += 1
            acciones.append({
                "lead_id": str(l.id),
                "nombre": l.nombre or "Ascendens",
                "tipo_trigger": "EVENT_BASED",
                "badge": f"{sin_sincro}d Sin Sincro",
                "mensaje": f"{l.nombre} registra {sin_sincro} días sin sincronizar su banda EcoSinergix. Brindar seguimiento ejecutivo de hábitos.",
                "boton_label": "Recordar Sincronización EcoSinergix",
            })

    # 3. THRESHOLD_BASED (Cercanía a 50 Ascendens hacia Bono de Organización $50,000.00 MXN)
    consolidados_50 = termometro["slots_bono_ocupados"]
    en_seg_activo = termometro["en_seguimiento_activo"]
    activos_count = len(activos)
    if consolidados_50 >= 40 or (consolidados_50 + en_seg_activo) >= 40 or activos_count >= 40:
        faltantes = termometro["faltantes_bono"]
        acciones.append({
            "lead_id": None,
            "nombre": "Meta Bono de Organización",
            "tipo_trigger": "THRESHOLD_BASED",
            "badge": f"Consolidados {consolidados_50}/50",
            "mensaje": (
                f"Registra {consolidados_50}/50 Ascendens Consolidados (3/3 rondas) y {en_seg_activo} en seguimiento activo "
                f"({faltantes} consolidaciones restantes hacia el Bono de Organización de $50,000.00 MXN)."
            ),
            "boton_label": "Abrir Agenda Viva 52",
        })

    # 4. ANOMALY_BASED (Recompra Asimétrica MultiSinergix® vs AminoSinergix®)
    for l in activos:
        if getattr(l, "alerta_recompra_asimetrica", False):
            alertas_criticas += 1
            acciones.append({
                "lead_id": str(l.id),
                "nombre": l.nombre or "Ascendens",
                "tipo_trigger": "ANOMALY_BASED",
                "badge": "Falta 2.ª Caja · Cero Omisión",
                "mensaje": f"Alerta de protocolo: {l.nombre} adquirió solo 1 caja. Se requiere el par MultiSinergix® + AminoSinergix® para validar su ronda de 28 días.",
                "boton_label": "Restaurar Par de 2 Cajas",
            })

    # 5. GROWTH_BASED (Multiplicador Emergente en Ventana 7–14 Días)
    for l in activos:
        vel = float(getattr(l, "velocidad_crecimiento_7_14d", 0) or 0)
        if vel > 0:
            acciones.append({
                "lead_id": str(l.id),
                "nombre": l.nombre or "Sherpa en Crecimiento",
                "tipo_trigger": "GROWTH_BASED",
                "badge": f"Aceleración +{vel:.1f}x",
                "mensaje": f"Multiplicador emergente: {l.nombre} registra tracción sostenida en ventana de 7–14 días. Agendar sesión de liderazgo.",
                "boton_label": "Agendar Sesión de Liderazgo",
            })

    # Fallback determinista hacia prospectos pendientes de Estudio de Edad Metabólica
    if not acciones:
        for l in activos:
            if not bool(getattr(l, "respondio", False)):
                acciones.append({
                    "lead_id": str(l.id),
                    "nombre": l.nombre or "Prospecto",
                    "tipo_trigger": "GROWTH_BASED",
                    "badge": "Estudio Pendiente",
                    "mensaje": f"Invitar con cercanía a {l.nombre} a su Estudio de Edad Metabólica en el Centro de Experiencia Sinergix.",
                    "boton_label": "Invitar por WhatsApp",
                })
            if len(acciones) >= 4:
                break

    sk = clave_sherpa(current_sherpa)
    sherpa_nom = OFFICIAL_SHERPA_101_NAME if sk == "101" else (current_sherpa.nombre or f"Sherpa {sk}")
    if total_prospectos == 0:
        if estado_dia["modo"] == "DOMINGO_FAMILIAR":
            resumen_txt = (
                f"¡Feliz domingo familiar, {sherpa_nom}!\n"
                f"Hoy es día dedicado a su familia y descanso en Equipo en Acción®. "
                f"Sus 5 anillos laborales (Lun–Vie · Semana {sem_hoy['semana_num']:02d} de 52) inician mañana lunes en Agenda Viva 52."
            )
        elif estado_dia["modo"] == "SABADO_RECUPERACION":
            resumen_txt = (
                f"¡Buen sábado de recuperación, {sherpa_nom}!\n"
                f"Sus 5 días de hábito laboral concluyeron el viernes; cualquier contacto opcional hoy suma a su Semana {sem_hoy['semana_num']:02d} de 52."
            )
        else:
            resumen_txt = (
                f"¡Buen día, {sherpa_nom}!\n"
                f"Su Semana {sem_hoy['semana_num']:02d} de 52 está lista para sembrar hoy sus 2 conversaciones cercanas en Agenda Viva 52."
            )
    else:
        lbl_reg = "1 registro activo" if total_prospectos == 1 else f"{total_prospectos} registros activos"
        lbl_atn = "1 atención prioritaria" if alertas_criticas == 1 else f"{alertas_criticas} atenciones prioritarias"
        resumen_txt = (
            f"¡Buen día, {sherpa_nom}!\n"
            f"Cuenta con {lbl_reg} en su cartera "
            f"({consolidados_50}/50 Consolidados 3/3, {en_seg_activo} en seguimiento de rondas y {lbl_atn})."
        )

    reflexion_dia = None
    try:
        estado_vivo = extraer_estado_vivo_sherpa(db, current_sherpa, fecha_ref=fecha_op)
        reflexion_dia = obtener_reflexion_matutina_sherpa(
            db=db,
            sherpa=current_sherpa,
            fecha_operativa=fecha_op,
            estado_precalculado=estado_vivo,
        )
    except Exception as exc:
        log.warning("Aviso al recuperar reflexión matutina documental: %s", exc)

    return {
        "ok": True,
        "sherpa_id": current_sherpa.id,
        "numero_distribuidor": sk,
        "sherpa_nombre": sherpa_nom,
        "resumen_texto": resumen_txt,
        "total_prospectos": total_prospectos,
        "pendientes_encuesta": pendientes,
        "alertas_criticas": alertas_criticas,
        "acciones_prioritarias": acciones,
        "reflexion_del_dia": reflexion_dia,
        "termometro_bono_50k": termometro,
        "semana_operativa": {
            "semana_num": sem_hoy["semana_num"],
            "ciclo_28_num": sem_hoy["ciclo_28_num"],
            "modo_dia": estado_dia["modo"],
            "etiqueta_dia": estado_dia["etiqueta"],
        },
    }


@app.get("/api/sherpa/resumen-matutino")
def get_sherpa_resumen_matutino(
    fecha: str | None = None,
    current_sherpa: Sherpa = Depends(get_current_sherpa),
    db: Session = Depends(get_db),
):
    """Endpoint canónico del Resumen Matutino 8:00 AM con la cita única verificada del día (24h fija · ciclo 1,461 días)."""
    return _construir_resumen_matutino_payload(current_sherpa, db, fecha_iso=fecha)


@app.get("/api/sherpa/briefing")
def get_sherpa_briefing(
    fecha: str | None = None,
    current_sherpa: Sherpa = Depends(get_current_sherpa),
    db: Session = Depends(get_db),
):
    """Alias retrocompatible hacia Resumen Matutino para suites de integración previas."""
    return _construir_resumen_matutino_payload(current_sherpa, db, fecha_iso=fecha)


@app.post("/api/sherpa/assistant/chat", response_model=AssistantChatResponse)
def post_sherpa_assistant_chat(
    payload: AssistantChatRequest,
    current_sherpa: Sherpa = Depends(get_current_sherpa),
    db: Session = Depends(get_db),
):
    """Cortex Ejecutivo RAG Vivo (Estado SQLite + FTS5 BM25 + Gemini en caliente + SafetyEngine COFEPRIS)."""
    historial_dicts = [t.model_dump() for t in (payload.historial or [])]
    return procesar_consulta_cortex_rag(
        db=db,
        sherpa=current_sherpa,
        mensaje=payload.mensaje,
        historial=historial_dicts,
    )


@app.get("/api/reports/cartera-salud")
def get_cartera_salud(
    current_sherpa: Sherpa = Depends(get_current_sherpa),
    db: Session = Depends(get_db),
):
    """Reporte del Escudo 50 Ascendens & Retención (3 Rondas Cero Omisión) con contrato JSON 1:1 y aislamiento estricto.
    Excluye estrictamente a prospectos sin compra verificada ni Estudio de Edad Metabólica iniciado."""
    leads = query_leads_sherpa(db, current_sherpa).all()
    activos = [l for l in leads if es_ascendens_en_ciclo_escudo(l)]

    optimos = 0
    riesgo_medio = 0
    riesgo_alto_critico = 0
    distribucion = {"verde": 0, "amarillo": 0, "rojo": 0}
    items = []

    for l in activos:
        adh = round(float(getattr(l, "adherencia_acumulada", 0) or 0), 1)
        dia = max(1, int(getattr(l, "dia_actual_sprint", 1) or 1))
        sin_sincro = int(getattr(l, "dias_consecutivos_sin_sincro", 0) or 0)
        asim = bool(getattr(l, "alerta_recompra_asimetrica", False))
        consolidado = bool(getattr(l, "es_ascendens_consolidado", False))
        rondas_ok = int(getattr(l, "rondas_consecutivas_completadas", 0) or 0)
        ronda_curso = 3 if consolidado else max(1, min(3, int(getattr(l, "ronda_actual_en_curso", 0) or (rondas_ok + 1))))
        compra_ok = True if consolidado else bool(getattr(l, "compra_dual_ciclo_actual", False))
        estudio_ok = True if consolidado else bool(getattr(l, "estudio_metabolico_ciclo_actual", False))
        omision_ventana = (not consolidado) and (21 <= dia <= 28) and (not compra_ok or not estudio_ok)

        if not asim and sin_sincro < 3 and not omision_ventana and (consolidado or rondas_ok >= 1):
            optimos += 1
            sem = "verde"
        elif not asim and not (omision_ventana and dia >= 25):
            riesgo_medio += 1
            sem = "amarillo"
        else:
            riesgo_alto_critico += 1
            sem = "rojo"
        distribucion[sem] += 1

        if asim:
            accion = f"Cero Omisión (Ronda {ronda_curso}/3): completar 2.ª caja del par MultiSinergix® + AminoSinergix®"
        elif omision_ventana and compra_ok and not estudio_ok:
            accion = f"Cero Omisión (Ronda {ronda_curso}/3): realizar {ronda_curso}.º Estudio de Edad Metabólica antes del Día 28"
        elif omision_ventana and not compra_ok and estudio_ok:
            accion = f"Cero Omisión (Ronda {ronda_curso}/3): verificar compra de 2 cajas antes del Día 28"
        elif dia == 25:
            accion = f"Confirmar continuidad de 2 cajas y Estudio de Edad Metabólica (Ronda {ronda_curso}/3)"
        elif dia >= 28:
            accion = f"Cerrar Ronda {ronda_curso}/3 con Estudio de Edad Metabólica en Centro de Experiencia Sinergix"
        elif sin_sincro >= 3:
            accion = f"Recordar sincronización de banda EcoSinergix ({sin_sincro} días sin registro)"
        else:
            accion = (
                "Consolidado 3/3 firme para Bono de Organización"
                if consolidado
                else f"Seguimiento activo · Ronda {max(1, rondas_ok)}/3"
            )

        alerta_abandono = bool(asim or sin_sincro >= 3 or omision_ventana)
        items.append({
            "id": str(l.id),
            "nombre": l.nombre or "Ascendens",
            "nombre_cercano": l.nombre_cercano or derivar_nombre_cercano(l.nombre),
            "telefono": l.telefono,
            "dia_sprint": dia,
            "sprint_dia": dia,
            "adherencia_pct": adh,
            "adherencia_porcentaje": adh,
            "semaforo": sem,
            "alerta_abandono": alerta_abandono,
            "accion_sugerida": accion,
            "posicion_escudo": l.posicion_escudo,
            "es_ascendens_congruente": bool(l.es_ascendens_congruente),
            "es_ascendens_consolidado": consolidado,
            "compra_dual_ciclo": compra_ok,
            "estudio_ciclo": estudio_ok,
            "rondas_completadas": 3 if consolidado else rondas_ok,
            "ronda_en_curso": ronda_curso,
            "etapa_pipeline": getattr(l, "etapa_pipeline", "Sprint Activo"),
        })

    return {
        "ok": True,
        "total_activos": len(activos),
        "optimos": optimos,
        "riesgo_medio": riesgo_medio,
        "riesgo_alto_critico": riesgo_alto_critico,
        "distribucion": distribucion,
        "clientes": items,
    }


@app.get("/api/reports/bono-retiro")
def get_bono_retiro(
    current_sherpa: Sherpa = Depends(get_current_sherpa),
    db: Session = Depends(get_db),
):
    """Avance hacia el Bono de Organización ($50,000.00 MXN) bajo Regla de Cero Omisión (3 Rondas 3/3)."""
    dom_ancla = resolver_inicio_horizonte_52(db, current_sherpa)
    term = calcular_termometro_bono_50k_sherpa(db, current_sherpa, dom_inicio_ruta=dom_ancla)
    avance = term["slots_bono_ocupados"]
    return {
        "ok": True,
        "avance_personal": avance,
        "consolidados_3_de_3": term["ascendens_consolidados_3_de_3"],
        "en_seguimiento_activo": term["en_seguimiento_activo"],
        "en_ronda_1_de_3": term["en_ronda_1_de_3"],
        "en_ronda_2_de_3": term["en_ronda_2_de_3"],
        "meta_personal": 50,
        "faltantes": term["faltantes_bono"],
        "porcentaje_personal": term["pct_bono"],
        "califica_bono_organizacion": term["califica_bono_organizacion"],
        "reserva_solidez_51_plus": term["reserva_solidez_51_plus"],
        "lideres_directos": [],
    }


@app.get("/api/reports/radar-multiplicadores")
def get_radar_multiplicadores(
    current_sherpa: Sherpa = Depends(get_current_sherpa),
    db: Session = Depends(get_db),
):
    """Radar de Multiplicadores Emergentes (+3 registros en 14 días) con aislamiento estricto."""
    leads = query_leads_sherpa(db, current_sherpa).filter(Lead.is_cancelled == False).all()  # noqa: E712
    emergentes = []
    for l in leads:
        vel = float(getattr(l, "velocidad_crecimiento_7_14d", 0.0) or 0.0)
        if vel >= 1.5:
            emergentes.append({
                "lead_id": str(l.id),
                "nombre": l.nombre or "Ascendens",
                "nivel": 1,
                "reclutas_ultimos_14_dias": max(3, int(round(vel * 2))),
                "insignia": f"Aceleración +{vel:.1f}x",
            })
    return {
        "ok": True,
        "total_emergentes": len(emergentes),
        "lideres_emergentes": emergentes,
    }


@app.post("/api/leads/capture", response_model=LeadOut, status_code=201)
@app.post("/api/leads", response_model=LeadOut, status_code=201)
def capture(
    payload: LeadCapture,
    authorization: str = Header(default=""),
    x_sherpa_token: str = Header(default=""),
    x_api_token: str = Header(default=""),
    db: Session = Depends(get_db),
):
    sherpa_owner_id = (payload.sherpa_id or "").strip()
    if not sherpa_owner_id and (authorization or x_sherpa_token or x_api_token):
        sherpa_auth = get_current_sherpa(
            authorization=authorization,
            x_sherpa_token=x_sherpa_token,
            x_api_token=x_api_token,
            db=db,
        )
        sherpa_owner_id = clave_sherpa(sherpa_auth)
    if not sherpa_owner_id:
        raise HTTPException(422, "sherpa_id o token de Sherpa requerido")

    tel_p = payload.telefono
    tel_norm = normalizar_telefono(tel_p) if tel_p else ""
    if tel_p is not None:
        existente = db.query(Lead).filter(
            (Lead.telefono == tel_p)
            | ((Lead.sherpa_id == sherpa_owner_id) & (Lead.telefono_normalizado == tel_norm) & (Lead.telefono_normalizado != ""))
        ).first()
        if existente:
            raise HTTPException(409, "El teléfono ya está registrado en el CRM")

    now_utc = datetime.now(timezone.utc)
    ncomp = payload.nombre_completo or payload.nombre or ""
    nc = payload.nombre_cercano or derivar_nombre_cercano(ncomp)
    lead = Lead(
        sherpa_id=sherpa_owner_id,
        nombre=ncomp,
        nombre_cercano=nc,
        telefono=tel_p,
        telefono_normalizado=tel_norm,
        email=payload.email or "",
        sede_experiencia=payload.sede_experiencia or "Centro de Experiencia Sinergix Puebla",
        canal_captacion=payload.canal_captacion,
        utm_source=payload.utm_source,
        utm_medium=payload.utm_medium,
        utm_campaign=payload.utm_campaign,
        landing_id=payload.landing_id,
        optin_whatsapp=payload.optin_whatsapp,
        optin_fecha=now_utc if payload.optin_whatsapp else None,
        optin_origen="landing" if payload.canal_captacion == "landing" else payload.canal_captacion,
        creado_en=now_utc,
        actualizado_en=now_utc,
    )
    db.add(lead)
    db.commit()
    db.refresh(lead)

    mongo_db = get_mongo_db()
    if mongo_db is not None:
        try:
            mongo_db.leads.insert_one({
                "id": lead.id,
                "sherpa_id": lead.sherpa_id,
                "nombre": lead.nombre,
                "nombre_cercano": lead.nombre_cercano,
                "telefono": lead.telefono,
                "telefono_normalizado": tel_norm,
                "email": lead.email,
                "optin_whatsapp": lead.optin_whatsapp,
                "creado_en": now_utc.isoformat(),
                "updated_at": now_utc.isoformat(),
                "etapa_pipeline": "Lead",
            })
        except Exception as e:
            log.warning("No se pudo insertar lead en MongoDB: %s", e)

    return lead


@app.get("/api/leads/{lead_id}", response_model=LeadOut)
def get_lead(
    lead_id: str,
    authorization: str = Header(default=""),
    x_sherpa_token: str = Header(default=""),
    x_api_token: str = Header(default=""),
    db: Session = Depends(get_db),
):
    lead = _resolver_lead_por_id_flexible(db, lead_id)
    if not lead:
        raise HTTPException(404, "Lead no encontrado")

    token = ""
    if authorization:
        parts = authorization.strip().split()
        token = parts[1] if len(parts) == 2 and parts[0].lower() == "bearer" else parts[0]
    token = token or x_sherpa_token.strip() or x_api_token.strip()

    if token:
        sherpa = db.query(Sherpa).filter_by(api_token=token).first()
        if sherpa and lead.sherpa_id not in (sherpa.id, sherpa.numero_distribuidor) and sherpa.numero_distribuidor != "admin":
            raise HTTPException(403, "Acceso no autorizado a los datos de este registro (Aislamiento Sherpa)")

    return lead


@app.patch("/api/leads/{lead_id}", response_model=LeadOut)
def update_lead(
    lead_id: str,
    payload: LeadUpdateIn,
    current_sherpa: Sherpa = Depends(get_current_sherpa),
    db: Session = Depends(get_db),
):
    """Actualiza un registro del Sherpa autenticado con verificación de estampa temporal."""
    lead = _resolver_lead_por_id_flexible(db, lead_id)
    if not lead:
        raise HTTPException(404, "Lead no encontrado")

    if lead.sherpa_id not in (current_sherpa.id, current_sherpa.numero_distribuidor) and current_sherpa.numero_distribuidor != "admin":
        raise HTTPException(403, "Acceso no autorizado a este registro")

    now_utc = datetime.now(timezone.utc)

    if payload.client_updated_at is not None and lead.actualizado_en is not None:
        client_ts = payload.client_updated_at if payload.client_updated_at.tzinfo else payload.client_updated_at.replace(tzinfo=timezone.utc)
        server_ts = lead.actualizado_en if lead.actualizado_en.tzinfo else lead.actualizado_en.replace(tzinfo=timezone.utc)
        if client_ts < server_ts:
            raise HTTPException(409, f"Conflicto de sincronización: el registro en el servidor fue actualizado previamente ({server_ts.isoformat()})")

    update_data = payload.model_dump(exclude_unset=True, exclude={"client_updated_at"})
    if "nombre_completo" in update_data or "nombre" in update_data:
        nuevo_nom = limpiar_espacios_nombre(update_data.get("nombre_completo") or update_data.get("nombre"))
        if nuevo_nom:
            lead.nombre = nuevo_nom
        update_data.pop("nombre_completo", None)
        update_data.pop("nombre", None)

    if "nombre_cercano" in update_data:
        nc_val = limpiar_espacios_nombre(update_data.pop("nombre_cercano"))
        lead.nombre_cercano = nc_val or derivar_nombre_cercano(lead.nombre)
    elif not getattr(lead, "nombre_cercano", None):
        lead.nombre_cercano = derivar_nombre_cercano(lead.nombre)

    if "telefono" in update_data:
        tel_val = update_data.pop("telefono")
        if tel_val is None:
            lead.telefono = None
            lead.telefono_normalizado = ""
        else:
            colision = db.query(Lead).filter(Lead.id != lead.id, Lead.telefono == tel_val).first()
            if colision:
                raise HTTPException(409, "Este número telefónico ya está registrado en otro contacto.")
            lead.telefono = tel_val
            lead.telefono_normalizado = normalizar_telefono(tel_val)

    for field, val in update_data.items():
        if hasattr(lead, field):
            setattr(lead, field, val)

    lead.actualizado_en = now_utc
    db.commit()
    db.refresh(lead)
    return lead


@app.delete("/api/leads/{lead_id}")
def delete_lead(
    lead_id: str,
    current_sherpa: Sherpa = Depends(get_current_sherpa),
    db: Session = Depends(get_db),
):
    lead = _resolver_lead_por_id_flexible(db, lead_id)
    if not lead:
        raise HTTPException(404, "Registro no encontrado")
    if lead.sherpa_id not in (current_sherpa.id, current_sherpa.numero_distribuidor):
        raise HTTPException(403, "Acceso no autorizado")
    limpieza = limpiar_dependencias_baja_lead(db, current_sherpa, lead)
    db.commit()
    return {"ok": True, "id": lead.id, "is_cancelled": True, **limpieza}


@app.post("/api/leads/{lead_id}/marcar-enviado")
@app.post("/api/app/leads/{lead_id}/marcar-enviado")
def marcar_lead_enviado(
    lead_id: str,
    current_sherpa: Sherpa = Depends(get_current_sherpa),
    db: Session = Depends(get_db),
):
    lead = _resolver_lead_por_id_flexible(db, lead_id)
    if not lead:
        raise HTTPException(404, "Registro no encontrado")
    if lead.sherpa_id not in (current_sherpa.id, current_sherpa.numero_distribuidor):
        raise HTTPException(403, "Acceso no autorizado")
    lead.mensaje_enviado = True
    if lead.etapa_pipeline in ("Lead", "", None):
        lead.etapa_pipeline = "Paso 1 Enviado"
    lead.actualizado_en = datetime.now(timezone.utc)
    db.commit()
    return {"ok": True, "id": lead.id, "mensaje_enviado": True, "etapa_pipeline": lead.etapa_pipeline}


@app.post("/api/leads/{lead_id}/marcar-respondio")
@app.post("/api/app/leads/{lead_id}/marcar-respondio")
async def marcar_lead_respondio(
    lead_id: str,
    request: Request,
    current_sherpa: Sherpa = Depends(get_current_sherpa),
    db: Session = Depends(get_db),
):
    lead = _resolver_lead_por_id_flexible(db, lead_id)
    if not lead:
        raise HTTPException(404, "Registro no encontrado")
    if lead.sherpa_id not in (current_sherpa.id, current_sherpa.numero_distribuidor):
        raise HTTPException(403, "Acceso no autorizado")
    try:
        body = await request.json()
        val = bool(body.get("respondio", True))
    except Exception:
        val = True
    lead.respondio = val
    lead.actualizado_en = datetime.now(timezone.utc)
    db.commit()
    return {"ok": True, "id": lead.id, "respondio": lead.respondio}


@app.post("/api/leads/{lead_id}/classify")
def classify(lead_id: str, payload: ClasificacionIn, db: Session = Depends(get_db)):
    lead = _resolver_lead_por_id_flexible(db, lead_id)
    if not lead:
        raise HTTPException(404, "Lead no encontrado")
    reg = ClasificacionCincos(lead_id=lead.id, lista=payload.lista, nota=payload.nota)
    db.add(reg)
    db.commit()
    return {"ok": True, "lista": payload.lista}


# ── Cotizador Dual Sinergix & Link de Pago (CotizacionAPI → WhatsApp) ─────────

@app.post("/api/leads/{lead_id}/send-to-external")
@app.post("/api/leads/{lead_id}/cotizar-dual")
def send_to_external(
    lead_id: str, datos: DatosComerciales, db: Session = Depends(get_db)
):
    lead = _resolver_lead_por_id_flexible(db, lead_id)
    if not lead:
        raise HTTPException(404, "Lead no encontrado")

    validar_optin_whatsapp(lead)

    key = cotizacion.nuevo_idempotency_key()
    payload_externo = {
        "nombre": lead.nombre,
        "apellido1": lead.apellido1,
        "apellido2": lead.apellido2,
        "telefono": lead.telefono,
        "email": lead.email,
        "protocolo": "DUAL_MULTISINERGIX_AMINOSINERGIX_ECOSINERGIX",
        **datos.model_dump(),
    }
    try:
        respuesta = cotizacion.solicitar_link_pago(payload_externo, key, tipo="primera_compra")
    except Exception as exc:
        raise HTTPException(502, f"Sistema externo de cotización no disponible: {exc}") from exc

    link = LinkPago(
        lead_id=lead.id,
        tipo="primera_compra",
        checkout_url=respuesta["checkout_url"],
        estado="enviado",
        idempotency_key=key,
    )
    db.add(link)
    db.flush()

    lead.link_pago_activo_id = link.id
    lead.etapa_pipeline = "Datos Enviados"
    lead.protocolo_dual_sinergix_activo = True
    lead.calle = datos.calle
    lead.numero_exterior = datos.numero_exterior
    lead.numero_interior = datos.numero_interior
    lead.colonia = datos.colonia
    lead.codigo_postal = datos.codigo_postal
    lead.ciudad_municipio = datos.ciudad_municipio
    lead.estado = datos.estado
    lead.pais = datos.pais
    lead.distribuidor_patrocinador_id = datos.distribuidor_patrocinador_id
    lead.posicion_red = datos.posicion_red
    db.commit()
    db.refresh(lead)

    envio = enviar_plantilla(db, lead, "LINK_PAGO", {"link": link.checkout_url}, dia=0)
    db.commit()

    wa_url = construir_enlace_whatsapp(lead.telefono, envio["texto"])

    return {
        "ok": True,
        "protocolo": "MultiSinergix® + AminoSinergix® + EcoSinergix (Autoenvío)",
        "link": {"id": link.id, "checkout_url": link.checkout_url, "estado": link.estado},
        "wa_url": wa_url,
        "mensaje_whatsapp": envio["texto"],
    }


# ── Webhook de pagos (firma HMAC + idempotencia) ────────────────

@app.post("/api/payments/webhook-confirmation")
async def webhook_confirmation(
    request: Request,
    x_sinergix_signature: str = Header(default=""),
    db: Session = Depends(get_db),
):
    raw = await request.body()

    esperada = hmac.new(
        settings.payment_webhook_secret.encode(), raw, hashlib.sha256
    ).hexdigest()
    firma_valida = hmac.compare_digest(esperada, x_sinergix_signature)
    payload_hash = hashlib.sha256(raw).hexdigest()

    if db.query(WebhookPagoLog).filter_by(payload_hash=payload_hash).first():
        return {"status": "duplicate", "ignored": True}

    db.add(WebhookPagoLog(firma_valida=firma_valida, payload_hash=payload_hash))
    db.commit()

    if not firma_valida:
        raise HTTPException(401, "Firma del webhook inválida")

    data = json.loads(raw)
    telefono = data.get("telefono", "")
    tipo = data.get("tipo", "primera_compra")
    cajas_multi = int(data.get("cajas_multisinergix", 1))
    cajas_amino = int(data.get("cajas_aminosinergix", 1))
    par_dual_completo = cajas_multi >= 1 and cajas_amino >= 1

    lead = db.query(Lead).filter_by(telefono=telefono).first()
    if not lead:
        raise HTTPException(404, "Lead no encontrado para el teléfono del webhook")

    if lead.link_pago_activo_id:
        link = db.get(LinkPago, lead.link_pago_activo_id)
        if link:
            link.estado = "pagado"
            link.fecha_pagado = datetime.now(timezone.utc)

    lead.puntos_adquiridos += settings.puntos_por_plan
    lead.protocolo_dual_sinergix_activo = par_dual_completo
    lead.autoenvio_saas_active = True

    sherpa_obj = (
        db.query(Sherpa)
        .filter((Sherpa.numero_distribuidor == lead.sherpa_id) | (Sherpa.id == lead.sherpa_id))
        .first()
        if lead.sherpa_id
        else None
    )
    estudio_previo_r1 = (
        True
        if (int(lead.rondas_consecutivas_completadas or 0) == 0 and bool(lead.estudio_edad_metabolica_t0))
        else None
    )
    acreditar_ronda_cero_omision(
        db=db,
        sherpa=sherpa_obj,
        lead=lead,
        payload=CelebrarAscendensIn(
            cajas_multisinergix=cajas_multi,
            cajas_aminosinergix=cajas_amino,
            estudio_edad_metabolica_ciclo=estudio_previo_r1,
            autoenvio_saas_active=True,
            permitir_registro_parcial=True,
        ),
        desde_webhook=True,
        referencia_pago_id=str(lead.link_pago_activo_id or payload_hash[:16]),
    )

    if tipo == "renovacion":
        lead.etapa_pipeline = "Renovación"
        lead.ciclos_renovados += 1
        lead.dia_actual_sprint = 0
        lead.sprint_reconstrucciones = 0
        enviar_plantilla(db, lead, "DIA_28", {"link_renovacion": ""}, dia=28)
        db.commit()
        return {"status": "processed", "accion": "renovacion_registrada", "lead": lead.id}

    lead.etapa_pipeline = "Sprint Activo"
    lead.dia_actual_sprint = 1
    lead.fase_actual = "Reset"
    lead.sprint_inicio = datetime.now(timezone.utc)

    biometria.registrar_ascendens(
        lead.id,
        {"nombre": lead.nombre, "telefono": lead.telefono, "sherpa_id": lead.sherpa_id},
    )

    lead.ultima_sincronizacion_biometrica = biometria.ahora()

    enviar_plantilla(db, lead, "SPR_01", dia=1)
    db.commit()
    db.refresh(lead)
    return {"status": "processed", "accion": "sprint_inicializado", "lead": lead.id}


# ── Cron nocturno del Sprint 28 ─────────────────────────────────────

@app.post("/api/sprint/nightly")
def nightly(
    fecha_ref: date | None = None,
    x_cron_token: str = Header(default=""),
    db: Session = Depends(get_db),
):
    if settings.cron_token and x_cron_token != settings.cron_token:
        raise HTTPException(401, "Token de cron inválido")

    activos = db.query(Lead).filter(Lead.etapa_pipeline == "Sprint Activo").all()
    resultado = []
    for lead in activos:
        if not lead.sprint_inicio:
            continue
        inicio = lead.sprint_inicio
        if inicio.tzinfo is None:
            inicio = inicio.replace(tzinfo=timezone.utc)
        dias_calendario = (datetime.now(timezone.utc) - inicio).days + 1
        lead.dia_actual_sprint = dias_calendario

        resumen = biometria.get_resumen(lead.id, dia=dias_calendario)
        estado = procesar_noche(dias_calendario, lead.sprint_reconstrucciones, resumen)

        if estado.reconstruccion:
            lead.sprint_reconstrucciones += 1
            db.add(
                EventoSprint(
                    lead_id=lead.id,
                    dia=dias_calendario,
                    tipo_evento="reconstruccion",
                    payload={"motivo": "sin sincronización de banda EcoSinergix del día"},
                )
            )
        lead.fase_actual = estado.fase
        lead.adherencia_acumulada = round(
            float(lead.adherencia_acumulada or 0) * 0.7 + estado.adherencia_dia * 0.3, 2
        )
        lead.ultima_sincronizacion_biometrica = biometria.ahora()

        if 7 in estado.hitos_disparados and lead.adherencia_acumulada < 60:
            bloquear_y_alertar(db, lead, "adherencia<60% en Día 7 — intervención directa del Sherpa", dia=7)
            resultado.append({"lead": lead.id, "evento": "alerta_dia7"})
            continue

        if not estado.registrado and dias_calendario % 2 == 0:
            enviar_plantilla(db, lead, "SYNC_RECORDATORIO", dia=dias_calendario)

        for hito_dia, plantilla in {
            7: "SPR_02", 14: "SPR_03", 21: "SPR_04", 25: "SPR_05"
        }.items():
            if hito_dia in estado.hitos_disparados:
                variables = {
                    "adherencia": f"{lead.adherencia_acumulada:.0f}",
                    "fecha_sugerida": "mañana",
                    "fecha_dia28": "este sábado",
                    "link_renovacion": "",
                }
                enviar_plantilla(db, lead, plantilla, variables, dia=hito_dia)
                resultado.append({"lead": lead.id, "hito": hito_dia, "plantilla": plantilla})

        if 28 in estado.hitos_disparados:
            key = cotizacion.nuevo_idempotency_key()
            resp = cotizacion.solicitar_link_pago(
                {"telefono": lead.telefono, "nombre": lead.nombre}, key, tipo="renovacion"
            )
            link = LinkPago(
                lead_id=lead.id,
                tipo="renovacion",
                checkout_url=resp["checkout_url"],
                estado="enviado",
                idempotency_key=key,
            )
            db.add(link)
            db.flush()
            lead.link_pago_activo_id = link.id
            lead.etapa_pipeline = "Renovación Pendiente"
            enviar_plantilla(db, lead, "DIA_28", {"link_renovacion": link.checkout_url}, dia=28)
            resultado.append({"lead": lead.id, "evento": "link_renovacion_generado", "renovacion": "pendiente"})

        db.commit()

    continuidad = evaluar_continuidad_rondas_sherpa(db, fecha_evaluacion=fecha_ref)
    return {"status": "ok", "procesados": len(activos), "eventos": resultado, "continuidad_rondas": continuidad}


@app.post("/api/bridge/salud-sync")
def sync_salud_bridge(
    payload: SaludSyncIn,
    signature: str | None = Header(None, alias="X-Sinergix-Bridge-Signature"),
    db: Session = Depends(get_db),
):
    """Puente Sanitizado Sinergix Salud Companion -> Sinergix Negocio (NOM-004 / LFPDPPP)."""
    lead = db.query(Lead).filter(
        (Lead.opaque_account_uuid == payload.opaque_account_uuid)
        | (Lead.id == payload.opaque_account_uuid)
    ).first()

    if not lead:
        lead = db.query(Lead).filter(Lead.sherpa_id == payload.sherpa_id).first()

    if lead:
        lead.dia_actual_sprint = payload.sprint_dia_efectivo
        lead.adherencia_acumulada = payload.adherencia_global_pct
        if payload.fase_sprint:
            lead.fase_sprint_label = payload.fase_sprint
            lead.fase_actual = payload.fase_sprint
        lead.dias_consecutivos_sin_sincro = payload.dias_consecutivos_sin_sincro
        lead.autoenvio_saas_active = payload.autoenvio_saas_active
        lead.alerta_recompra_asimetrica = payload.alerta_recompra_asimetrica
        lead.opaque_account_uuid = payload.opaque_account_uuid
        db.commit()

    return {
        "ok": True,
        "mensaje": "Sincronización conductual sanitizada procesada correctamente (NOM-004 compliant)",
        "opaque_account_uuid": payload.opaque_account_uuid,
        "autoenvio_saas_active": payload.autoenvio_saas_active,
        "alerta_recompra_asimetrica": payload.alerta_recompra_asimetrica,
        "sprint_dia_efectivo": payload.sprint_dia_efectivo,
    }


@app.post("/api/creator/webhook", status_code=201)
def creator_webhook(
    payload: CreatorLeadIn,
    db: Session = Depends(get_db),
):
    """Webhook ACF desde Sinergix Creator para los 4 Lead Magnets oficiales."""
    tel_norm = re.sub(r"\D", "", payload.telefono)[-10:]
    lead = db.query(Lead).filter(
        (Lead.telefono_normalizado == tel_norm)
        | (Lead.telefono == payload.telefono)
    ).first()

    if not lead:
        lead = Lead(
            nombre=payload.nombre,
            nombre_cercano=derivar_nombre_cercano(payload.nombre),
            telefono=payload.telefono,
            telefono_normalizado=tel_norm,
            email=payload.email or "",
            sherpa_id=payload.sherpa_id or "101",
            etapa_pipeline="Lead",
            canal_captacion=payload.utm_source or "sinergix_creator",
            lead_magnet_id=payload.lead_magnet_id,
            landing_id=payload.lead_magnet_id,
            utm_source=payload.utm_source,
            utm_medium=payload.utm_medium,
            utm_campaign=payload.utm_campaign,
            optin_whatsapp=True,
            optin_origen="sinergix_creator",
            optin_fecha=datetime.now(timezone.utc),
        )
        db.add(lead)
    else:
        lead.lead_magnet_id = payload.lead_magnet_id
        lead.optin_whatsapp = True
        if payload.utm_source:
            lead.utm_source = payload.utm_source

    db.commit()
    db.refresh(lead)

    return {
        "ok": True,
        "lead_id": lead.id,
        "lead_magnet_id": payload.lead_magnet_id,
        "mensaje": "Prospecto registrado desde Sinergix Creator con trazabilidad ACF",
    }
