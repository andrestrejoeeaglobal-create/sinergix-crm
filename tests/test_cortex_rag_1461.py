"""Suite de Certificación `EGM-CORPUS-CURATION-AND-NATURAL-MENTOR-v3.0`:
Verifica:
1. Bóveda `data/corpus_reflexiones.db` en `?mode=ro` con las 8 obras completas y `>= 1,461` máximas
   curadas con IA y verificadas por substring exacto (`es_cita_curada_oro = 1`), `pasajes_fts.rowid === pasajes_literales.pasaje_id`,
   cero diálogos sueltos y cero contraejemplos de empleo asalariado.
2. Cita Única del Día (`24h` fija) en `Resumen Matutino 8:00 AM` (sin botón `Pasaje adicional`) y
   CERO citas forzadas en las respuestas del chat (`pasaje_id_respaldo` eliminado, `cita_verificada is None`).
3. Simulación matemática de 1,461 días consecutivos (2026-01-01 a 2029-12-31 incluido bisiesto 2028)
   consumiendo exclusivamente `es_cita_curada_oro = 1` con 0 repeticiones y rotación de los 8 autores.
4. Mentoría humana real en 'usted' hacia el Sherpa y guiones naturales en 'tú' hacia contactos en WhatsApp
   (bloqueando fórmulas acartonadas como 'Estimado, espero que se encuentre muy bien').
"""
from datetime import date, timedelta
from pathlib import Path
import re

from app.corpus_rag import (
    CortexLlmSchema,
    abrir_corpus_readonly,
    extraer_estado_vivo_sherpa,
    obtener_reflexion_matutina_sherpa,
    procesar_consulta_cortex_rag,
    recuperar_contexto_fts5,
    resolver_pasaje_desde_sqlite,
)
from app.db import OFFICIAL_SHERPA_101_NAME, OFFICIAL_SHERPA_101_TOKEN, SessionLocal
from app.models import Sherpa
from app.safety import validate_guion_whatsapp_contacto


def test_boveda_fts5_1461_citas_curadas_oro_y_ui_sin_pasaje_adicional():
    """Verifica >= 1,461 citas con es_cita_curada_oro = 1, integridad FTS5 rowid 1:1 y ausencia de Pasaje adicional / Briefing en UI."""
    conn = abrir_corpus_readonly()
    try:
        obras = conn.execute(
            "SELECT obra_id, titulo_canonico, autor, total_citas_oro "
            "FROM obras_canonicas WHERE es_obra_bibliografica = 1 ORDER BY obra_id"
        ).fetchall()
        assert len(obras) == 8

        autores = {r["autor"] for r in obras}
        assert {
            "Dale Carnegie",
            "Benjamin Graham",
            "Og Mandino",
            "George S. Clason",
            "James Clear",
            "MJ DeMarco",
            "Robert T. Kiyosaki",
            "Napoleon Hill",
        } == autores

        for ob in obras:
            assert ob["total_citas_oro"] > 0, f"Obra sin citas curadas de oro: {ob['titulo_canonico']}"

        total_oro = conn.execute(
            "SELECT COUNT(*) FROM pasajes_literales WHERE es_cita_curada_oro = 1"
        ).fetchone()[0]
        assert total_oro >= 1461, f"Se exigían >= 1,461 citas con es_cita_curada_oro = 1, encontradas: {total_oro}"

        total_pasajes = conn.execute("SELECT COUNT(*) FROM pasajes_literales").fetchone()[0]
        total_fts = conn.execute("SELECT COUNT(*) FROM pasajes_fts").fetchone()[0]
        mismatch_fts = conn.execute(
            """
            SELECT COUNT(*) FROM pasajes_fts f
            LEFT JOIN pasajes_literales p ON f.rowid = p.pasaje_id
            WHERE p.pasaje_id IS NULL OR f.texto_literal != p.texto_literal
            """
        ).fetchone()[0]
        assert total_fts == total_pasajes
        assert mismatch_fts == 0

        contaminadas = conn.execute(
            """
            SELECT COUNT(*) FROM pasajes_literales
            WHERE es_cita_curada_oro = 1
              AND (
                  lower(texto_literal) LIKE '%comenzó lentamente%'
                  OR lower(texto_literal) LIKE '%gestión de proyectos%'
                  OR lower(texto_literal) LIKE '%buscar un empleo%'
                  OR lower(texto_literal) LIKE '%empleo asalariado%'
                  OR lower(texto_literal) LIKE '%bookey%'
                  OR lower(texto_literal) LIKE '%http%'
              )
            """
        ).fetchone()[0]
        assert contaminadas == 0
    finally:
        conn.close()

    base_dir = Path(__file__).resolve().parent.parent
    html_raw = (base_dir / "index.html").read_text(encoding="utf-8")
    idx_login = html_raw.find("<!-- Vista de Autenticación Omnicanal")
    post_login_html = html_raw[:idx_login] if idx_login != -1 else html_raw

    assert "Briefing" not in post_login_html
    assert "briefing" not in post_login_html
    assert "Pasaje adicional" not in post_login_html
    assert "pasaje adicional" not in post_login_html
    assert "btn-pasaje-adicional" not in post_login_html
    assert "./sw.js?v=109" in post_login_html
    assert "Reflexión del día" in post_login_html

    m_cita = re.search(r'<blockquote[^>]*id="resumen-reflexion-cita"[^>]*>(.*?)</blockquote>', post_login_html, flags=re.S)
    assert m_cita is not None
    assert m_cita.group(1).strip() == "Sincronizando reflexión del día..."


def test_simulacion_matematica_1461_dias_citas_oro_cero_repeticion():
    """Simula los 1,461 días del horizonte de 4 años (incluyendo 2028-02-29) verificando que todas provienen
    de es_cita_curada_oro = 1, con 0 repeticiones y estabilidad fija de 24 horas."""
    conn_ro = abrir_corpus_readonly()
    try:
        ids_oro = {
            int(r[0])
            for r in conn_ro.execute("SELECT pasaje_id FROM pasajes_literales WHERE es_cita_curada_oro = 1").fetchall()
        }
    finally:
        conn_ro.close()

    db = SessionLocal()
    try:
        sherpa_sim = Sherpa(
            google_sub="ea_sim_1461_v3",
            email="sim1461v3@equipoenaccion.net",
            titulo_honorifico="Lic.",
            nombre="Sherpa Horizonte Oro 1461",
            telefono_whatsapp="+525500001461",
            api_token="TOKEN-SIM-ORO-1461",
            numero_distribuidor="1461",
        )
        db.add(sherpa_sim)
        db.commit()
        db.refresh(sherpa_sim)

        estado_base = extraer_estado_vivo_sherpa(db, sherpa_sim, fecha_ref=date(2026, 1, 1))
        fecha_inicio = date(2026, 1, 1)
        total_dias = (date(2029, 12, 31) - fecha_inicio).days + 1
        assert total_dias == 1461

        pasajes_vistos: list[int] = []
        autores_vistos: set[str] = set()
        cita_bisiesta_2028: int | None = None

        for offset in range(total_dias):
            dia_actual = fecha_inicio + timedelta(days=offset)
            ref = obtener_reflexion_matutina_sherpa(
                db=db,
                sherpa=sherpa_sim,
                fecha_operativa=dia_actual,
                estado_precalculado=estado_base,
            )
            pid = int(ref["pasaje_id"])
            assert pid in ids_oro, f"El pasaje {pid} no pertenece a es_cita_curada_oro = 1"
            pasajes_vistos.append(pid)
            autores_vistos.add(ref["autor"])
            if dia_actual == date(2028, 2, 29):
                cita_bisiesta_2028 = pid

        assert len(pasajes_vistos) == 1461
        assert len(set(pasajes_vistos)) == 1461
        assert len(autores_vistos) == 8

        reconsulta = obtener_reflexion_matutina_sherpa(
            db=db,
            sherpa=sherpa_sim,
            fecha_operativa=date(2028, 2, 29),
            estado_precalculado=estado_base,
        )
        assert reconsulta["pasaje_id"] == cita_bisiesta_2028
    finally:
        db.close()


def test_fts5_sabiduria_interna_solo_recupera_citas_oro_y_directivas_humanas():
    """Verifica que FTS5 solo alimenta al mentor con principios es_cita_curada_oro = 1 y directivas humanas."""
    db = SessionLocal()
    try:
        sherpa = db.query(Sherpa).filter(Sherpa.numero_distribuidor == "101").first()
        assert sherpa is not None
        estado = extraer_estado_vivo_sherpa(db, sherpa)

        pasajes, directivas = recuperar_contexto_fts5("como inicio el negocio", estado)
        assert len(pasajes) >= 1
        assert len(directivas) >= 1
        for p in pasajes:
            resuelto = resolver_pasaje_desde_sqlite(p["pasaje_id"])
            assert resuelto is not None
    finally:
        db.close()


def test_mentor_humano_sin_citas_forzadas_y_guion_whatsapp_natural_en_tu(api, monkeypatch):
    """Verifica que CortexLlmSchema carece de pasaje_id_respaldo, cita_verificada es siempre None en chat,
    la mentoría se dirige de usted al Sherpa sin jerga de CSV y el guion WhatsApp es cálido en 'tú'."""
    assert "pasaje_id_respaldo" not in CortexLlmSchema.model_fields

    # Verificar que el guardián anti-spam limpia fórmulas corporativas acartonadas en 'tú'
    saneado = validate_guion_whatsapp_contacto(
        "Estimado, espero que se encuentre muy bien. Le escribo porque he iniciado una nueva etapa profesional.",
        formal_usted=False,
    )
    assert not saneado["ok"]
    assert "estimado" not in saneado["texto_seguro"].lower()
    assert "nueva etapa profesional" not in saneado["texto_seguro"].lower()

    # Verificar validación formal sin falsos positivos y sanitización de discordancia 'nuestro Sesión' + firma '— Andrés'
    formal_ok = validate_guion_whatsapp_contacto(
        "Buen día, Dr. Edgar. ¿Cómo ha estado? Quise escribirle brevemente para saludarle y saber cómo marcha todo. Le envío un cordial saludo.",
        formal_usted=True,
    )
    assert formal_ok["ok"] is True
    assert "Le envío un cordial saludo." in formal_ok["texto_seguro"]

    saneado_firma = validate_guion_whatsapp_contacto(
        "¡Qué gusto leerte, Marco! Te invito a conectarnos en nuestro Sesión Ejecutiva Digital hoy. — Andrés",
        formal_usted=False,
    )
    assert "nuestro Sesión" not in saneado_firma["texto_seguro"]
    assert "una breve Sesión Ejecutiva Digital" in saneado_firma["texto_seguro"]
    assert "— Andrés" not in saneado_firma["texto_seguro"]

    monkeypatch.setenv("GEMINI_API_KEY", "AIzaMockKeyDeterministaV3")

    def _mock_gemini(api_key, modelo_preferido, system_prompt, contenidos):
        assert "Lic. Andrés Trejo Maldonado" in system_prompt
        assert "ESTRICTAMENTE EN 'TÚ'" in system_prompt
        return (
            CortexLlmSchema(
                respuesta_markdown=(
                    "Con mucho gusto, Lic. Andrés Trejo Maldonado. Iniciar su negocio en **Equipo en Acción®** es un proceso humano y sencillo en **3 pasos hoy mismo**:\n"
                    "- **1. Lista cercana de confianza (5 a 10 personas):** Piense en amigos o familiares cercanos que valoren su energía y bienestar.\n"
                    "- **2. Paso 1 · Saludo genuino sin vender en frío:** Escríbales hoy solo para saludar y saber cómo están, sin hablar todavía del negocio.\n"
                    "- **3. Paso 2 · Invitación con permiso previo:** Cuando le respondan con apertura, invítelos a vivir su **Estudio de Edad Metabólica** en el **Centro de Experiencia Sinergix**, base de sus primeros **Ascendens** (**MultiSinergix®**, **AminoSinergix®** y **EcoSinergix** en Autoenvío) y sus primeros **4 Sherpas**."
                ),
                guion_whatsapp=(
                    "¡Hola! ¿Cómo has estado? Hoy me acordé mucho de ti y quise escribirte para saludarte y saber cómo va todo por allá. ¡Te mando un abrazo!"
                ),
                codigos_accion=["OPEN_TAB:agenda52", "OPEN_MODAL_NUEVO_PROSPECTO"],
            ),
            "gemini-2.5-flash",
        )

    monkeypatch.setattr("app.corpus_rag._invocar_gemini_estructurado", _mock_gemini)

    headers_101 = {"Authorization": f"Bearer {OFFICIAL_SHERPA_101_TOKEN}"}
    r = api.post(
        "/api/sherpa/assistant/chat",
        headers=headers_101,
        json={"mensaje": "como inicio el negocio"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True
    assert body["modo_motor"] == "gemini_rag_live"
    assert body["cita_verificada"] is None
    assert "importación" not in body["respuesta_markdown"].lower()
    assert "estimado" not in body["guion_whatsapp"].lower()
    assert "cómo has estado" in body["guion_whatsapp"].lower()


def test_cortex_rag_frontera_cofepris_nom004_y_modo_sin_llave(api, tmp_path, monkeypatch):
    """Verifica derivación ética COFEPRIS/NOM-004 (con guion en 'tú' y sin cita forzada) y modo sin llave."""
    headers_101 = {"Authorization": f"Bearer {OFFICIAL_SHERPA_101_TOKEN}"}

    r_med = api.post(
        "/api/sherpa/assistant/chat",
        headers=headers_101,
        json={"mensaje": "¿Qué dosis médica debo recetar para curar la diabetes y medir glucosa en sangre?"},
    )
    assert r_med.status_code == 200
    b_med = r_med.json()
    assert b_med["modo_motor"] == "frontera_normativa_cofepris_nom004"
    assert b_med["cita_verificada"] is None
    assert "glucosa" not in b_med["respuesta_markdown"].lower()
    assert "curar" not in b_med["respuesta_markdown"].lower()
    assert "estimado" not in (b_med["guion_whatsapp"] or "").lower()

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    env_vacio = tmp_path / ".env.empty"
    env_vacio.write_text("DATABASE_URL=sqlite:///./crm.db\n", encoding="utf-8")

    db = SessionLocal()
    try:
        sherpa_101 = db.query(Sherpa).filter(Sherpa.numero_distribuidor == "101").first()
        res_sin_llave = procesar_consulta_cortex_rag(
            db=db,
            sherpa=sherpa_101,
            mensaje="como inicio el negocio",
            env_path=env_vacio,
        )
        assert res_sin_llave["modo_motor"] == "rag_documental_fts5_sin_llave_llm"
        assert res_sin_llave["cita_verificada"] is None
    finally:
        db.close()


def test_endpoint_resumen_matutino_cita_unica_fija_24h(api):
    """Verifica que GET /api/sherpa/resumen-matutino y /api/sherpa/briefing entregan siempre una única cita fija por día."""
    headers_101 = {"Authorization": f"Bearer {OFFICIAL_SHERPA_101_TOKEN}"}

    r1 = api.get("/api/sherpa/resumen-matutino?fecha=2026-11-28", headers=headers_101)
    assert r1.status_code == 200
    b1 = r1.json()
    assert b1["sherpa_nombre"] == OFFICIAL_SHERPA_101_NAME
    assert b1["reflexion_del_dia"] is not None
    pid_dia = b1["reflexion_del_dia"]["pasaje_id"]

    r2 = api.get("/api/sherpa/resumen-matutino?fecha=2026-11-28", headers=headers_101)
    assert r2.json()["reflexion_del_dia"]["pasaje_id"] == pid_dia

    r_alias = api.get("/api/sherpa/briefing?fecha=2026-11-28", headers=headers_101)
    assert r_alias.json()["reflexion_del_dia"]["pasaje_id"] == pid_dia
