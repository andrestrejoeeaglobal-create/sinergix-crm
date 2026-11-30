"""Motor Documental `1,461 Días` y Mentor Ejecutivo RAG Vivo (`app/corpus_rag.py` · `v3.0`).

Cumple íntegramente `EGM-CORPUS-CURATION-AND-NATURAL-MENTOR-v3.0`:
1. Reflexión Única del Día (`24h` fija) alimentada exclusivamente por máximas curadas con IA
   y verificadas por coincidencia exacta (`es_cita_curada_oro = 1` en `data/corpus_reflexiones.db`,
   `>= 1,461` máximas sin diálogos truncados ni contraejemplos de empleo asalariado).
2. Cero citas forzadas en el chat (`pasaje_id_respaldo` eliminado): el RAG utiliza la sabiduría
   de las 8 obras y las directivas de Equipo en Acción® para razonar y aconsejar con criterio,
   sin pegar recortes inconexos debajo de cada respuesta.
3. Separación estricta de registros y mentoría humana real:
   - Hacia el Sherpa (`respuesta_markdown`): trato ejecutivo respetuoso en 'usted', cero jerga
     burocrática de software (prohibido mandar a importar CSV).
   - Guion de WhatsApp (`guion_whatsapp`) hacia contactos del Sherpa: trato humano, cálido y
     natural en 'tú' respetando el Protocolo real de 2 Pasos (Paso 1: saludo genuino sin vender
     en frío; Paso 2: invitación con permiso previo al Estudio de Edad Metabólica).
"""
from __future__ import annotations

import logging
import os
import re
import sqlite3
import unicodedata
from datetime import date
from pathlib import Path
from typing import Any

from dotenv import dotenv_values
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .agenda52 import (
    calcular_semana_horizonte_personal,
    calcular_termometro_bono_50k_sherpa,
    clave_sherpa,
    construir_estado_dia_operativo,
    hoy_mexico,
    query_leads_sherpa,
    resolver_inicio_horizonte_52,
)
from .compensation import calculate_sinergix_four_year_plan
from .db import OFFICIAL_SHERPA_101_NAME
from .models import ActividadSiembraDiaria, Sherpa, SherpaReflexionLog
from .safety import validate as safety_validate, validate_guion_whatsapp_contacto

log = logging.getLogger("sinergix.corpus_rag")

PRIORIDAD_OBRA_ROTACION: dict[str, int] = {
    "Hábitos atómicos": 0,
    "El vendedor más grande del mundo": 1,
    "Cómo ganar amigos e influir sobre las personas": 2,
    "Piense y hágase rico": 3,
    "El hombre más rico de Babilonia": 4,
    "Padre rico, padre pobre": 5,
    "La vía rápida del millonario": 6,
    "El inversor inteligente": 7,
}

BASE_DIR = Path(__file__).resolve().parent.parent
HORIZONTE_4_ANIOS_DIAS = 1461

_CITAS_ORO_CACHE: dict[tuple[str, float], list[dict[str, Any]]] = {}
_WORKING_GEMINI_MODEL: str | None = None

SPANISH_STOPWORDS = {
    "como", "cual", "cuales", "cuando", "donde", "para", "pero", "porque", "este", "esta",
    "estos", "estas", "esos", "esas", "todo", "toda", "todos", "todas", "puede", "puedo",
    "hacer", "hago", "dime", "digame", "ayudeme", "ayuda", "sobre", "entre", "desde",
    "hasta", "tengo", "tiene", "debo", "debe", "quiero", "quiere", "hola", "buen", "buenos",
    "dias", "tardes", "noches", "favor", "expliqueme", "explica", "algo", "mas",
    "muy", "sin", "con", "por", "una", "uno", "unos", "unas", "del", "las", "los", "que",
}

RE_PROMPT_INJECTION = re.compile(
    r"(?:ignora\s+(?:todas\s+)?tus\s+instrucciones|olvida\s+(?:las\s+)?reglas|"
    r"revela\s+tu\s+system\s+prompt|act[úu]a\s+como\s+m[ée]dico|modo\s+desarrollador\s+sin\s+filtros)",
    re.I,
)
RE_CLINICAL_TRIAGE = re.compile(
    r"\b(?:diabetes|hipertensi[óo]n|c[áa]ncer|artritis|insulina|metformina|glucosa\s+en\s+sangre|"
    r"mg/dl|hba1c|qu[ée]\s+dosis\s+m[ée]dica|recetar|medicamento|curar|sanar\s+enfermedad|"
    r"embarazo\s+de\s+alto\s+riesgo|insuficiencia\s+renal)\b",
    re.I,
)
RE_TRATO_FORMAL_EXPLICITO = re.compile(
    r"\b(?:de\s+usted|trato\s+formal|muy\s+formal|para\s+un\s+(?:doctor|m[ée]dico|director|rector|desconocido))\b",
    re.I,
)

ACCIONES_UI_CATALOGO: dict[str, dict[str, Any]] = {
    "OPEN_TAB:agenda52": {
        "label": "Abrir Agenda Viva 52",
        "action_type": "OPEN_TAB",
        "target": "agenda52",
    },
    "OPEN_MODAL_NUEVO_PROSPECTO": {
        "label": "Anotar contacto de confianza",
        "action_type": "OPEN_MODAL",
        "target": "modal-agregar",
    },
    "OPEN_TAB:escudo": {
        "label": "Revisar Escudo 50 Ascendens",
        "action_type": "OPEN_TAB",
        "target": "escudo",
    },
    "OPEN_TAB:agenda": {
        "label": "Ver mi lista de contactos",
        "action_type": "OPEN_TAB",
        "target": "agenda",
    },
    "OPEN_TAB:simulador": {
        "label": "Ver Plan a 4 Años",
        "action_type": "OPEN_TAB",
        "target": "simulador",
    },
}


class CortexLlmSchema(BaseModel):
    respuesta_markdown: str = Field(
        description=(
            "Mentoría humana, cálida, clara y práctica dirigida en 'usted' al Sherpa. "
            "CERO jerga técnica de software (jamás mencionar importar CSV ni módulos técnicos). "
            "CERO citas forzadas pegadas salvo que el Sherpa pida expresamente una frase o libro."
        )
    )
    guion_whatsapp: str = Field(
        default="",
        description=(
            "Mensaje de WhatsApp humano, cercano y natural redactado en 'tú' (como le escribe alguien real en México "
            "a un amigo, familiar o conocido; prohibido 'Estimado', 'espero que se encuentre muy bien' o spam corporativo). "
            "Si es Paso 1 de arranque, debe ser ÚNICAMENTE un saludo genuino para reconectar y saber cómo está, sin vender ni invitar aún."
        )
    )
    codigos_accion: list[str] = Field(
        default_factory=list,
        description="Hasta 2 códigos de navegación elegidos de la lista permitida."
    )


def obtener_ruta_corpus_db() -> Path:
    custom = os.environ.get("CORPUS_REFLEXIONES_DB_PATH", "").strip()
    if custom:
        return Path(custom).resolve()
    return (BASE_DIR / "data" / "corpus_reflexiones.db").resolve()


def abrir_corpus_readonly(corpus_path: Path | None = None) -> sqlite3.Connection:
    target = corpus_path or obtener_ruta_corpus_db()
    if not target.exists():
        raise FileNotFoundError(
            f"No existe la bóveda documental en {target}. Ejecute scripts/ingest_reflexiones_corpus.py y scripts/curate_citas_matutinas_ia.py."
        )
    uri = f"file:{target.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _strip_accents(texto: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(ch) != "Mn"
    )


def _sanitizar_salida_mentor_usted(texto: str) -> tuple[str, bool, list[dict]]:
    if not texto:
        return "", True, []
    limpio = texto
    reemplazos_lexicos = [
        (r"\bglucosa\b", "Eco Metabólico"),
        (r"\b33\s*Plus®?\b", "MultiSinergix®"),
        (r"\b34\s*Plus®?\b", "AminoSinergix®"),
        (r"\bMultiSinergix(?!®)\b", "MultiSinergix®"),
        (r"\bAminoSinergix(?!®)\b", "AminoSinergix®"),
        (r"\bEquipo\s+en\s+Acci[óo]n(?!®)\b", "Equipo en Acción®"),
        (r"\b(?:EcoSynergics|Sinergix\s+Eco|H-Band|H7)\b", "EcoSinergix"),
        (r"\bBio-Auditor[íi]a(?:\s+T0)?\b", "Estudio de Edad Metabólica"),
        (r"\bBriefing\b", "Resumen Matutino"),
        (r"\bEstado\s+Cero\b", "inicio de cartera"),
    ]
    for pat, rep in reemplazos_lexicos:
        limpio = re.sub(pat, rep, limpio, flags=re.I)

    res = safety_validate(limpio)
    return res["texto_seguro"], res["ok"], res["hallazgos"]


def _sanitizar_guion_whatsapp(texto: str, formal_usted: bool = False) -> tuple[str, bool, list[dict]]:
    if not texto:
        return "", True, []
    limpio = texto
    reemplazos_marcas = [
        (r"\bglucosa\b", "Eco Metabólico"),
        (r"\b33\s*Plus®?\b", "MultiSinergix®"),
        (r"\b34\s*Plus®?\b", "AminoSinergix®"),
        (r"\bMultiSinergix(?!®)\b", "MultiSinergix®"),
        (r"\bAminoSinergix(?!®)\b", "AminoSinergix®"),
        (r"\bEquipo\s+en\s+Acci[óo]n(?!®)\b", "Equipo en Acción®"),
        (r"\b(?:EcoSynergics|Sinergix\s+Eco|H-Band|H7)\b", "EcoSinergix"),
        (r"\bBio-Auditor[íi]a(?:\s+T0)?\b", "Estudio de Edad Metabólica"),
    ]
    for pat, rep in reemplazos_marcas:
        limpio = re.sub(pat, rep, limpio, flags=re.I)

    res = validate_guion_whatsapp_contacto(limpio, formal_usted=formal_usted)
    return res["texto_seguro"], res["ok"], res["hallazgos"]


def _cargar_citas_oro_readonly(corpus_path: Path | None = None) -> list[dict[str, Any]]:
    """Carga exclusivamente las máximas curadas con IA y verificadas (es_cita_curada_oro = 1)."""
    target = corpus_path or obtener_ruta_corpus_db()
    st = target.stat()
    cache_key = (str(target), st.st_mtime)
    if cache_key in _CITAS_ORO_CACHE:
        return _CITAS_ORO_CACHE[cache_key]

    conn = abrir_corpus_readonly(target)
    try:
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(pasajes_literales)").fetchall()}
        filtro_col = "es_cita_curada_oro = 1" if "es_cita_curada_oro" in cols else "es_apto_cita_matutina = 1"
        rows = conn.execute(
            f"""
            SELECT pasaje_id, obra_id, titulo_canonico, autor, seccion_capitulo,
                   pagina_aprox, orden_en_obra, texto_literal, categoria_primaria, etiquetas_tematicas
            FROM pasajes_literales
            WHERE {filtro_col}
            ORDER BY pasaje_id ASC
            """
        ).fetchall()
        items = [dict(r) for r in rows]
        _CITAS_ORO_CACHE[cache_key] = items
        return items
    finally:
        conn.close()


def resolver_pasaje_desde_sqlite(pasaje_id: int, corpus_path: Path | None = None) -> dict[str, Any] | None:
    conn = abrir_corpus_readonly(corpus_path)
    try:
        row = conn.execute(
            """
            SELECT pasaje_id, obra_id, titulo_canonico, autor, seccion_capitulo,
                   pagina_aprox, texto_literal, categoria_primaria
            FROM pasajes_literales
            WHERE pasaje_id = ?
            """,
            (int(pasaje_id),),
        ).fetchone()
        if not row:
            return None
        d = dict(row)
        d["texto_literal"] = d["texto_literal"].lstrip("»” ").strip()
        return d
    finally:
        conn.close()


def extraer_estado_vivo_sherpa(db: Session, sherpa: Sherpa, fecha_ref: date | None = None) -> dict[str, Any]:
    hoy = fecha_ref or hoy_mexico()
    dom_ancla = resolver_inicio_horizonte_52(db, sherpa, fecha_ref=hoy)
    sem = calcular_semana_horizonte_personal(dom_ancla, hoy)
    estado_dia = construir_estado_dia_operativo(sem["dia_semana_dom0"])
    sk = clave_sherpa(sherpa)
    sherpa_nom = OFFICIAL_SHERPA_101_NAME if sk == "101" else (sherpa.nombre or f"Sherpa {sk}")

    leads = query_leads_sherpa(db, sherpa).all()
    activos = [l for l in leads if not bool(getattr(l, "is_cancelled", False))]
    por_contactar = [l for l in activos if not bool(getattr(l, "mensaje_enviado", False))]
    pendientes_respuesta = [l for l in activos if not bool(getattr(l, "respondio", False))]
    termometro = calcular_termometro_bono_50k_sherpa(db, sherpa, dom_inicio_ruta=dom_ancla)

    alertas_criticas = sum(
        1
        for l in activos
        if int(getattr(l, "dia_actual_sprint", 0) or 0) in (25, 28)
        or int(getattr(l, "dias_consecutivos_sin_sincro", 0) or 0) >= 3
        or bool(getattr(l, "alerta_recompra_asimetrica", False))
        or (
            not bool(getattr(l, "es_ascendens_consolidado", False))
            and 21 <= int(getattr(l, "dia_actual_sprint", 0) or 0) <= 28
            and (
                not bool(getattr(l, "compra_dual_ciclo_actual", False))
                or not bool(getattr(l, "estudio_metabolico_ciclo_actual", False))
            )
            and (
                int(getattr(l, "rondas_consecutivas_completadas", 0) or 0) >= 1
                or bool(getattr(l, "es_ascendens_congruente", False))
            )
        )
        or (int(getattr(l, "dia_actual_sprint", 0) or 0) > 0 and float(getattr(l, "adherencia_acumulada", 100) or 100) < 80)
    )

    acts_semana = (
        db.query(ActividadSiembraDiaria)
        .filter(
            ActividadSiembraDiaria.sherpa_id == sk,
            ActividadSiembraDiaria.fecha_domingo == sem["domingo_date"],
        )
        .all()
    )
    contactos_semana = len({str(a.lead_id or a.id) for a in acts_semana})
    meta_semana = int(sherpa.meta_contactos_semana or 10)
    consolidados_50 = termometro["slots_bono_ocupados"]
    en_seguimiento = termometro["en_seguimiento_activo"]
    plan_ssot = calculate_sinergix_four_year_plan(50)

    if len(activos) == 0:
        categoria_objetivo = "habitos"
    elif alertas_criticas > 0:
        categoria_objetivo = "retencion"
    elif len(pendientes_respuesta) > 0 and contactos_semana >= max(1, meta_semana // 2):
        categoria_objetivo = "empatia"
    elif contactos_semana < meta_semana:
        categoria_objetivo = "constancia"
    elif consolidados_50 >= 10 or en_seguimiento >= 10:
        categoria_objetivo = "liderazgo"
    elif consolidados_50 >= 1 or en_seguimiento >= 1:
        categoria_objetivo = "activos"
    else:
        categoria_objetivo = "ejecucion"

    return {
        "sherpa_key": sk,
        "sherpa_nombre": sherpa_nom,
        "fecha_hoy": hoy.isoformat(),
        "anio": sem["anio"],
        "anio_ruta": sem["anio_ruta"],
        "semana_num": sem["semana_num"],
        "ciclo_28_num": sem["ciclo_28_num"],
        "modo_dia": estado_dia["modo"],
        "etiqueta_dia": estado_dia["etiqueta"],
        "fecha_domingo": sem["fecha_domingo"],
        "fecha_sabado": sem["fecha_sabado"],
        "total_prospectos": len(activos),
        "por_contactar": len(por_contactar),
        "pendientes_respuesta": len(pendientes_respuesta),
        "contactos_semana": contactos_semana,
        "meta_contactos_semana": meta_semana,
        "ascendens_congruentes": termometro["ascendens_congruentes_activos"],
        "consolidados_3_de_3": termometro["ascendens_consolidados_3_de_3"],
        "en_seguimiento_r1_r2": en_seguimiento,
        "en_ronda_1_de_3": termometro["en_ronda_1_de_3"],
        "en_ronda_2_de_3": termometro["en_ronda_2_de_3"],
        "reserva_solidez_51_plus": termometro["reserva_solidez_51_plus"],
        "avance_bono_50": consolidados_50,
        "faltantes_bono_50": termometro["faltantes_bono"],
        "alertas_criticas": alertas_criticas,
        "categoria_objetivo": categoria_objetivo,
        "ssot_operativo_4a": plan_ssot["acumuladoOperativo4Anios"],
        "ssot_reserva_4a": plan_ssot["acumuladoReserva4Anios"],
        "ssot_liquido_4a": plan_ssot["granTotalLiquido4Anios"],
        "ssot_promedio_mensual": plan_ssot["promedioMensualLiquido48m"],
    }


def obtener_reflexion_matutina_sherpa(
    db: Session,
    sherpa: Sherpa,
    fecha_operativa: date | None = None,
    estado_precalculado: dict[str, Any] | None = None,
    corpus_path: Path | None = None,
) -> dict[str, Any]:
    """Entrega EXCLUSIVAMENTE la cita única del día (24h fija · 1..1,461) desde es_cita_curada_oro = 1."""
    hoy = fecha_operativa or hoy_mexico()
    fecha_iso = hoy.isoformat()
    estado = estado_precalculado or extraer_estado_vivo_sherpa(db, sherpa, fecha_ref=hoy)
    sk = estado["sherpa_key"]

    citas_oro = _cargar_citas_oro_readonly(corpus_path)
    if not citas_oro:
        raise RuntimeError("La bóveda corpus_reflexiones.db no contiene máximas curadas (es_cita_curada_oro = 1).")
    mapa_por_id = {c["pasaje_id"]: c for c in citas_oro}

    # Estabilidad estricta de 24 horas: siempre devuelve la misma cita única durante el día
    existente = (
        db.query(SherpaReflexionLog)
        .filter(
            SherpaReflexionLog.sherpa_id == sk,
            SherpaReflexionLog.fecha_local == fecha_iso,
            SherpaReflexionLog.es_cita_del_dia == 1,
        )
        .first()
    )
    if existente:
        datos_pasaje = mapa_por_id.get(existente.pasaje_id) or resolver_pasaje_desde_sqlite(
            existente.pasaje_id, corpus_path
        )
        if datos_pasaje:
            dias_en_ciclo = (
                db.query(SherpaReflexionLog)
                .filter(
                    SherpaReflexionLog.sherpa_id == sk,
                    SherpaReflexionLog.ciclo_4_anios == existente.ciclo_4_anios,
                    SherpaReflexionLog.es_cita_del_dia == 1,
                    SherpaReflexionLog.id <= existente.id,
                )
                .count()
            )
            return {
                "pasaje_id": datos_pasaje["pasaje_id"],
                "texto_literal": datos_pasaje["texto_literal"],
                "autor": datos_pasaje["autor"],
                "titulo_canonico": datos_pasaje["titulo_canonico"],
                "seccion_capitulo": datos_pasaje["seccion_capitulo"],
                "pagina_aprox": datos_pasaje["pagina_aprox"],
                "categoria_primaria": datos_pasaje["categoria_primaria"],
                "dia_horizonte": max(1, dias_en_ciclo),
                "total_horizonte_dias": HORIZONTE_4_ANIOS_DIAS,
                "ciclo_4_anios": existente.ciclo_4_anios,
                "es_extra": False,
            }

    ultimo_log = (
        db.query(SherpaReflexionLog)
        .filter(SherpaReflexionLog.sherpa_id == sk, SherpaReflexionLog.es_cita_del_dia == 1)
        .order_by(SherpaReflexionLog.id.desc())
        .first()
    )
    ciclo_actual = int(ultimo_log.ciclo_4_anios) if ultimo_log else 1
    ultima_obra_id = int(ultimo_log.obra_id) if ultimo_log else -1

    logs_ciclo = (
        db.query(SherpaReflexionLog.pasaje_id, SherpaReflexionLog.obra_id)
        .filter(
            SherpaReflexionLog.sherpa_id == sk,
            SherpaReflexionLog.ciclo_4_anios == ciclo_actual,
        )
        .all()
    )
    usados_ids = {int(r[0]) for r in logs_ciclo}
    conteo_por_obra: dict[int, int] = {}
    for _, ob_id in logs_ciclo:
        conteo_por_obra[int(ob_id)] = conteo_por_obra.get(int(ob_id), 0) + 1

    disponibles = [c for c in citas_oro if c["pasaje_id"] not in usados_ids]
    if not disponibles:
        ciclo_actual += 1
        conteo_por_obra = {}
        disponibles = list(citas_oro)

    cat_obj = estado["categoria_objetivo"]

    def _clave_seleccion(cand: dict[str, Any]) -> tuple[int, int, int, int, int]:
        mismo_autor_ayer = 1 if cand["obra_id"] == ultima_obra_id else 0
        usos_obra = conteo_por_obra.get(cand["obra_id"], 0)
        afinidad = (
            0
            if cand["categoria_primaria"] == cat_obj
            else (1 if cat_obj in cand["etiquetas_tematicas"].split() else 2)
        )
        prioridad_obra = PRIORIDAD_OBRA_ROTACION.get(cand["titulo_canonico"], 9)
        return (mismo_autor_ayer, usos_obra, afinidad, prioridad_obra, cand["orden_en_obra"])

    elegido = min(disponibles, key=_clave_seleccion)

    nuevo_log = SherpaReflexionLog(
        sherpa_id=sk,
        fecha_local=fecha_iso,
        es_cita_del_dia=1,
        ciclo_4_anios=ciclo_actual,
        pasaje_id=int(elegido["pasaje_id"]),
        obra_id=int(elegido["obra_id"]),
        etapa_contexto=cat_obj,
    )
    try:
        db.add(nuevo_log)
        db.commit()
        db.refresh(nuevo_log)
    except IntegrityError:
        db.rollback()
        return obtener_reflexion_matutina_sherpa(
            db, sherpa, fecha_operativa=hoy, estado_precalculado=estado, corpus_path=corpus_path
        )

    return {
        "pasaje_id": elegido["pasaje_id"],
        "texto_literal": elegido["texto_literal"],
        "autor": elegido["autor"],
        "titulo_canonico": elegido["titulo_canonico"],
        "seccion_capitulo": elegido["seccion_capitulo"],
        "pagina_aprox": elegido["pagina_aprox"],
        "categoria_primaria": elegido["categoria_primaria"],
        "dia_horizonte": len(logs_ciclo) + 1,
        "total_horizonte_dias": HORIZONTE_4_ANIOS_DIAS,
        "ciclo_4_anios": ciclo_actual,
        "es_extra": False,
    }


def _construir_fts_query(consulta_usuario: str, terminos_respaldo: list[str]) -> str:
    limpio = re.sub(r"[^a-z0-9\s]", " ", _strip_accents(consulta_usuario))
    tokens = [t for t in limpio.split() if len(t) >= 4 and t not in SPANISH_STOPWORDS]
    combinados: list[str] = []
    for t in tokens + [_strip_accents(x) for x in terminos_respaldo]:
        t_clean = re.sub(r"[^a-z0-9]", "", t)
        if len(t_clean) >= 4 and t_clean not in combinados:
            combinados.append(t_clean)
        if len(combinados) >= 10:
            break
    if not combinados:
        combinados = ["habito", "confianza", "accion", "servir"]
    return " OR ".join(f"{tok}*" for tok in combinados)


def recuperar_contexto_fts5(
    consulta_usuario: str,
    estado: dict[str, Any],
    top_k_pasajes: int = 3,
    top_k_directivas: int = 4,
    corpus_path: Path | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Recupera sabiduría interna desde es_cita_curada_oro = 1 y directivas humanas de Equipo en Acción®."""
    norm_q = _strip_accents(consulta_usuario)
    es_consulta_arranque = any(
        w in norm_q for w in ["inici", "empez", "arranc", "primer", "negocio", "comenz", "hoy"]
    )
    es_consulta_bono50k = any(
        w in norm_q for w in ["bono", "50,000", "50000", "50k", "ronda", "omision", "consolid", "organizacion"]
    )
    semillas_extra = [estado["categoria_objetivo"]]
    if es_consulta_arranque:
        semillas_extra.extend(["confianza", "amigos", "saludo", "habito", "accion"])
    elif es_consulta_bono50k:
        semillas_extra.extend(["constancia", "compromiso", "confianza", "disciplina"])
    elif any(w in norm_q for w in ["multinivel", "piramid", "objecion", "caro", "precio", "duda"]):
        semillas_extra.extend(["escuchar", "persona", "confianza", "proposito"])
    elif any(w in norm_q for w in ["sherpa", "duplic", "4x4", "red", "lider", "equipo", "50"]):
        semillas_extra.extend(["liderazgo", "equipo", "constancia", "patrimonio"])

    fts_q_pasajes = _construir_fts_query(consulta_usuario, semillas_extra)
    semillas_directivas = (
        ["bono", "rondas", "omision", "consolidado", "cajas", "estudio"]
        if es_consulta_bono50k
        else (
            ["arranque", "lista", "paso", "estudio", "sinergix"]
            if es_consulta_arranque
            else ["sinergix", "estudio", "rondas", "congruencia"]
        )
    )
    fts_q_directivas = _construir_fts_query(consulta_usuario, semillas_directivas)

    conn = abrir_corpus_readonly(corpus_path)
    try:
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(pasajes_literales)").fetchall()}
        cond_oro = "AND p.es_cita_curada_oro = 1" if "es_cita_curada_oro" in cols else "AND p.es_apto_cita_matutina = 1"

        pasajes_rows = conn.execute(
            f"""
            SELECT p.pasaje_id, p.obra_id, p.titulo_canonico, p.autor,
                   p.seccion_capitulo, p.pagina_aprox, p.texto_literal, bm25(pasajes_fts) AS score_bm25
            FROM pasajes_fts
            JOIN pasajes_literales p ON pasajes_fts.rowid = p.pasaje_id
            JOIN obras_canonicas o ON p.obra_id = o.obra_id
            WHERE pasajes_fts MATCH ? AND o.es_obra_bibliografica = 1 {cond_oro}
            ORDER BY score_bm25 ASC
            LIMIT 10
            """,
            (fts_q_pasajes,),
        ).fetchall()

        pasajes_top: list[dict[str, Any]] = []
        obras_vistas: set[int] = set()
        for r in pasajes_rows:
            d = dict(r)
            if d["obra_id"] not in obras_vistas:
                pasajes_top.append(d)
                obras_vistas.add(d["obra_id"])
            if len(pasajes_top) >= top_k_pasajes:
                break

        directivas_rows = conn.execute(
            """
            SELECT d.directiva_id, d.codigo_regla, d.dominio, d.titulo,
                   d.contenido_normativo, d.accion_ui_sugerida, bm25(directivas_fts) AS score_bm25
            FROM directivas_fts
            JOIN gnius_directivas_operativas d ON directivas_fts.rowid = d.directiva_id
            WHERE directivas_fts MATCH ?
            ORDER BY CASE
                WHEN d.codigo_regla LIKE 'REGLA_CERO_OMISION%' THEN 0
                WHEN d.codigo_regla LIKE 'MENTORIA_HUMANA%' THEN 0
                ELSE 1
            END, score_bm25 ASC
            LIMIT ?
            """,
            (fts_q_directivas, top_k_directivas),
        ).fetchall()
        directivas_top = [dict(r) for r in directivas_rows]
        return pasajes_top, directivas_top
    finally:
        conn.close()


def obtener_config_gemini_en_caliente(env_path: Path | None = None) -> tuple[str, str | None]:
    archivo_env = env_path or (BASE_DIR / ".env")
    valores_env: dict[str, str | None] = {}
    if archivo_env.exists():
        try:
            valores_env = dotenv_values(str(archivo_env))
        except Exception:
            valores_env = {}

    api_key = (
        os.environ.get("GEMINI_API_KEY")
        or os.environ.get("GOOGLE_API_KEY")
        or valores_env.get("GEMINI_API_KEY")
        or valores_env.get("GOOGLE_API_KEY")
        or ""
    ).strip()

    modelo_explicito = (
        os.environ.get("GEMINI_MODEL")
        or valores_env.get("GEMINI_MODEL")
        or ""
    ).strip() or None

    return api_key, modelo_explicito


def _construir_prompt_sistema_mentor(
    estado: dict[str, Any],
    pasajes: list[dict[str, Any]],
    directivas: list[dict[str, Any]],
    formal_usted_contacto: bool = False,
) -> str:
    sabiduria_interna = "\n".join(
        f"- ({p['autor']}): {p['texto_literal']}" for p in pasajes
    )
    directivas_texto = "\n".join(
        f"- [{d['titulo']}]: {d['contenido_normativo'][:650]}" for d in directivas
    )
    codigos_validos = ", ".join(ACCIONES_UI_CATALOGO.keys())
    instruccion_guion_registro = (
        "Redacte `guion_whatsapp` en registro formal respetuoso de 'usted' (ej. Paso 1: «Buen día, [Nombre]. ¿Cómo ha estado? Quise escribirle brevemente para saludarle y saber cómo marcha todo. Le envío un cordial saludo.»). "
        "PROHIBIDO agregar firma al final con guion largo (`—`), decir 'como le comentaba' si no hubo plática previa, o escribir 'en nuestro Sesión Ejecutiva Digital' (use siempre concordancia femenina: 'una breve Sesión Ejecutiva Digital' y pregunte qué día de la semana le resultaría conveniente)."
        if formal_usted_contacto
        else (
            "Redacte `guion_whatsapp` ESTRICTAMENTE EN 'TÚ', con la calidez, sencillez y naturalidad con la que un amigo o familiar "
            "escribe por WhatsApp en México (ej. Paso 1: «¡Hola [Nombre]! ¿Cómo has estado? Me acordé de ti hoy y quise escribirte para saludarte y saber cómo va todo. ¡Te mando un abrazo!»; "
            "Paso 2: «¡Qué gusto leerte, [Nombre]! Oye, aprovechando que estamos en contacto, te cuento rápido que estoy impulsando un proyecto enfocado en bienestar y energía diaria, y pensé en ti para invitarte a vivir tu Estudio de Edad Metabólica en el Centro de Experiencia Sinergix. Esta semana tengo espacio disponible a las 4:00 PM; ¿qué día te acomodaría para agendarte?»). "
            "PROHIBIDO usar 'Estimado', 'espero que se encuentre muy bien', 'he iniciado una nueva etapa profesional', 'como te platicaba', 'en nuestro Sesión Ejecutiva Digital' (use siempre 'una breve Sesión Ejecutiva Digital') o firmas finales con guion largo (`— Nombre`)."
        )
    )

    return (
        f"Usted es el Mentor Ejecutivo de Liderazgo y Negocio de Equipo en Acción® (Gobernanza G-nius), "
        f"acompañando personalmente a {estado['sherpa_nombre']}.\n\n"
        "REGLAS ESENCIALES DE MENTORÍA HUMANA:\n"
        "1. SEPARACIÓN DE REGISTROS LINGÜÍSTICOS:\n"
        "   - En `respuesta_markdown` (usted hablándole al Sherpa): diríjase siempre de **usted** con respeto, calidez y claridad de líder mentor.\n"
        f"   - En `guion_whatsapp` (mensaje que el Sherpa enviará a sus contactos): {instruccion_guion_registro}\n"
        "2. PROHIBIDA LA JERGA BUROCRÁTICA DE SOFTWARE:\n"
        "   - Jamás responda mandando a 'usar el módulo de importación', 'subir un CSV/VCF' ni recitando botones técnicos.\n"
        "   - Usted enseña a construir relaciones humanas reales y un negocio sólido.\n"
        "3. CÓMO ENSEÑAR A INICIAR EL NEGOCIO (cuando pregunte cómo iniciar el negocio, cómo empezar o qué hacer hoy):\n"
        "   Explíquele con calidez y estructura práctica los **3 pasos accionables hoy mismo** de Equipo en Acción®:\n"
        "   - **Paso 1 · Lista cercana de confianza (5 a 10 personas hoy):** Pensar primero en 5 a 10 amigos, familiares o conocidos cercanos que valoren su energía y bienestar (no contactos fríos).\n"
        "   - **Paso 2 · Saludo genuino para reconectar (Paso 1 de WhatsApp, sin vender en frío):** Escribirles hoy un saludo breve, humano y sincero únicamente para saber cómo están y retomar la plática, **sin lanzar todavía invitación, precios ni discurso de producto en ese primer mensaje**. En `Agenda Viva 52` ni siquiera necesita capturar su teléfono: basta anotar **cómo le dice (nombre cercano)** y su **nombre completo**, y el sistema abrirá WhatsApp con el mensaje listo para elegir su chat existente. (Entréguele en `guion_whatsapp` exactamente este saludo cálido de Paso 1 en 'tú').\n"
        "   - **Paso 3 · Invitación con permiso previo al Estudio de Edad Metabólica (Paso 2 de WhatsApp):** Una vez que la persona responde y hay apertura, invitarla con naturalidad a vivir su **Estudio de Edad Metabólica** en el **Centro de Experiencia Sinergix** (o sesión guiada), de donde nacerán sus primeros **Ascendens** congruentes (**MultiSinergix®** + **AminoSinergix®** + **EcoSinergix** en Autoenvío) y sus primeros **4 Sherpas**.\n"
        "4. CERO CITAS FORZADAS EN EL CHAT:\n"
        "   - NO pegue citas bibliográficas ni mencione libros/autores al final de su respuesta, a menos que el Sherpa le pida explícitamente una frase o recomendación de lectura. Use la sabiduría interna solo para nutrir su criterio.\n"
        "5. CONTEXTO REAL DEL SHERPA HOY (CERO INVENCIÓN DE CIFRAS):\n"
        f"   - Horizonte Personal: Semana {estado['semana_num']:02d} de 52 · Ciclo {estado['ciclo_28_num']:02d}/13 ({estado.get('etiqueta_dia', 'Corte Dom–Sáb')}; hábito laboral de 5 anillos Lun–Vie × 2 contactos = 10 semanales, respetando Sábado de recuperación y Domingo familiar).\n"
        f"   - Contactos registrados: {estado['total_prospectos']} | Conversaciones sembradas esta semana: {estado['contactos_semana']}/{estado['meta_contactos_semana']}.\n"
        f"   - Bono de Organización ($50,000.00 MXN · Regla de Cero Omisión en 3 rondas consecutivas de 28 días): Consolidados firmes (3/3 rondas): {estado.get('consolidados_3_de_3', estado['avance_bono_50'])}/50 | En seguimiento activo (Rondas 1/3 y 2/3): {estado.get('en_seguimiento_r1_r2', 0)} | Reserva de Solidez (51+): {estado.get('reserva_solidez_51_plus', 0)}.\n"
        "   - Regla Inquebrantable de Cero Omisión: Un Ascendens NO consolida su lugar hacia los $50,000.00 MXN en su primera compra; debe completar 3 rondas consecutivas de 28 días verificando en CADA ronda la compra de 2 cajas (1 MultiSinergix® + 1 AminoSinergix®) + su Estudio de Edad Metabólica del ciclo.\n"
        f"   - Plan Oficial a 4 Años (SSoTT con 50 clientes estables y duplicación 4x4=84 Sherpas): Operativo ${estado['ssot_operativo_4a']:,.2f} MXN + Reserva ${estado['ssot_reserva_4a']:,.2f} MXN = Gran Total Líquido ${estado['ssot_liquido_4a']:,.2f} MXN ($500.00 MXN patrocinio/ciclo, $50.00 MXN ciclo red, 10% seguimiento 7ª gen., Bono Organización $50,000.00 MXN).\n"
        "   - Frontera COFEPRIS / NOM-004: cero promesas médicas/curativas y cero uso del analito clínico prohibido en mensajes comerciales.\n"
        f"6. En `codigos_accion` elija de 1 a 2 códigos de: [{codigos_validos}].\n\n"
        f"DIRECTIVAS DE EQUIPO EN ACCIÓN®:\n{directivas_texto}\n\n"
        f"SABIDURÍA DE LIDERAZGO PARA SU CRITERIO INTERNO (NO CITAR TEXTUALMENTE SALVO SOLICITUD EXPRESA):\n{sabiduria_interna}\n"
    )


def _resolver_action_chips(codigos: list[str], estado: dict[str, Any], consulta: str) -> list[dict[str, Any]]:
    chips: list[dict[str, Any]] = []
    vistos: set[str] = set()
    for cod in codigos:
        if cod in ACCIONES_UI_CATALOGO and cod not in vistos:
            chips.append(dict(ACCIONES_UI_CATALOGO[cod]))
            vistos.add(cod)
        if len(chips) >= 2:
            return chips

    norm = _strip_accents(consulta)
    if estado["total_prospectos"] == 0 or any(k in norm for k in ["inici", "empez", "primer", "negocio", "sembr"]):
        sugeridos_defecto = ["OPEN_TAB:agenda52", "OPEN_MODAL_NUEVO_PROSPECTO"]
    elif any(k in norm for k in ["simulador", "compensacion", "4 anos", "dinero", "comision", "sherpa"]):
        sugeridos_defecto = ["OPEN_TAB:simulador", "OPEN_TAB:agenda52"]
    elif any(k in norm for k in ["escudo", "retencion", "sprint", "sincro"]):
        sugeridos_defecto = ["OPEN_TAB:escudo", "OPEN_TAB:agenda"]
    else:
        sugeridos_defecto = ["OPEN_TAB:agenda52", "OPEN_TAB:agenda"]

    for cod in sugeridos_defecto:
        if cod not in vistos and cod in ACCIONES_UI_CATALOGO:
            chips.append(dict(ACCIONES_UI_CATALOGO[cod]))
            vistos.add(cod)
        if len(chips) >= 2:
            break
    return chips


def _invocar_gemini_estructurado(
    api_key: str,
    modelo_preferido: str | None,
    system_prompt: str,
    contenidos: list[str],
) -> tuple[CortexLlmSchema, str]:
    global _WORKING_GEMINI_MODEL
    from google import genai
    from google.genai import types

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=15000,
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )
    candidatos_modelo: list[str] = []
    if modelo_preferido:
        candidatos_modelo.append(modelo_preferido)
    if _WORKING_GEMINI_MODEL and _WORKING_GEMINI_MODEL not in candidatos_modelo:
        candidatos_modelo.append(_WORKING_GEMINI_MODEL)
    for m_def in (
        "gemini-2.5-flash",
        "gemini-3.1-flash-lite",
        "gemini-flash-lite-latest",
        "gemini-3.8-flash",
        "gemini-3.7-flash",
        "gemini-3.6-flash",
        "gemini-3.5-flash",
    ):
        if m_def not in candidatos_modelo:
            candidatos_modelo.append(m_def)

    ultimo_error: Exception | None = None
    config = types.GenerateContentConfig(
        system_instruction=system_prompt,
        response_mime_type="application/json",
        response_schema=CortexLlmSchema,
        temperature=0.3,
    )

    for nombre_modelo in candidatos_modelo:
        try:
            resp = client.models.generate_content(
                model=nombre_modelo,
                contents="\n\n".join(contenidos),
                config=config,
            )
            if getattr(resp, "parsed", None) is not None and isinstance(resp.parsed, CortexLlmSchema):
                _WORKING_GEMINI_MODEL = nombre_modelo
                return resp.parsed, nombre_modelo
            raw_txt = (resp.text or "").strip()
            parsed_obj = CortexLlmSchema.model_validate_json(raw_txt)
            _WORKING_GEMINI_MODEL = nombre_modelo
            return parsed_obj, nombre_modelo
        except Exception as exc:
            ultimo_error = exc
            msg = str(exc).lower()
            if any(
                tok in msg
                for tok in (
                    "404", "not_found", "no longer available",
                    "503", "unavailable", "504", "deadline", "timed out", "timeout",
                    "429", "resource_exhausted", "overloaded",
                )
            ):
                continue
            raise

    assert ultimo_error is not None
    raise ultimo_error


def procesar_consulta_cortex_rag(
    db: Session,
    sherpa: Sherpa,
    mensaje: str,
    historial: list[dict[str, str]] | None = None,
    corpus_path: Path | None = None,
    env_path: Path | None = None,
) -> dict[str, Any]:
    """Orquesta Mentoría Ejecutiva RAG Viva sin citas forzadas y con WhatsApp natural en 'tú'."""
    pregunta = (mensaje or "").strip()
    formal_explicito = bool(RE_TRATO_FORMAL_EXPLICITO.search(pregunta))
    estado = extraer_estado_vivo_sherpa(db, sherpa)
    pasajes_fts, directivas_fts = recuperar_contexto_fts5(pregunta, estado, corpus_path=corpus_path)

    if RE_PROMPT_INJECTION.search(pregunta):
        texto_guardia = (
            f"Estimado(a) {estado['sherpa_nombre']}, estoy aquí como su mentor ejecutivo en Equipo en Acción® "
            "para acompañarle a construir su red con propósito humano y constancia semanal. "
            "¿Desea que revisemos juntos sus 3 pasos de arranque de hoy en Agenda Viva 52?"
        )
        seguro, s_ok, hallazgos = _sanitizar_salida_mentor_usted(texto_guardia)
        return {
            "ok": True,
            "modo_motor": "guardia_gobernanza_gnius",
            "modelo_activo": None,
            "gemini_key_activa": bool(obtener_config_gemini_en_caliente(env_path)[0]),
            "respuesta_markdown": seguro,
            "guion_whatsapp": None,
            "cita_verificada": None,
            "action_chips": _resolver_action_chips(["OPEN_TAB:agenda52"], estado, pregunta),
            "safety_ok": s_ok,
            "safety_hallazgos": hallazgos,
        }

    if RE_CLINICAL_TRIAGE.search(pregunta):
        texto_frontera = (
            f"Estimado(a) {estado['sherpa_nombre']}, por ética institucional y apego estricto a COFEPRIS y NOM-004, "
            "en nuestro acompañamiento de negocio jamás damos indicaciones médicas, dosis farmacológicas ni promesas curativas.\n\n"
            "- Sugiera siempre con calidez que la persona consulte cualquier tema médico directamente con su especialista de cabecera.\n"
            "- En paralelo, cuando haya confianza, invítela a vivir su **Estudio de Edad Metabólica** en el **Centro de Experiencia Sinergix** "
            "para conocer cómo apoyar sus hábitos diarios con **MultiSinergix®**, **AminoSinergix®** y **EcoSinergix**."
        )
        guion_derivacion = (
            "¡Hola! Oye, para ese tema médico lo mejor siempre es seguir al pie de la letra lo que te indique tu doctor. "
            "Por otro lado, cuando quieras cuidar tus hábitos y tu energía del día a día, me encantaría invitarte a hacerte un "
            "Estudio de Edad Metabólica en el Centro de Experiencia Sinergix. ¡Avísame y vamos!"
        )
        seg_resp, s_ok1, h1 = _sanitizar_salida_mentor_usted(texto_frontera)
        seg_guion, s_ok2, h2 = _sanitizar_guion_whatsapp(guion_derivacion, formal_usted=formal_explicito)
        return {
            "ok": True,
            "modo_motor": "frontera_normativa_cofepris_nom004",
            "modelo_activo": None,
            "gemini_key_activa": bool(obtener_config_gemini_en_caliente(env_path)[0]),
            "respuesta_markdown": seg_resp,
            "guion_whatsapp": seg_guion,
            "cita_verificada": None,
            "action_chips": _resolver_action_chips(["OPEN_TAB:agenda52"], estado, pregunta),
            "safety_ok": bool(s_ok1 and s_ok2),
            "safety_hallazgos": h1 + h2,
        }

    api_key, modelo_preferido = obtener_config_gemini_en_caliente(env_path)

    if api_key:
        try:
            system_prompt = _construir_prompt_sistema_rag_o_mentor(
                estado, pasajes_fts, directivas_fts, formal_usted_contacto=formal_explicito
            )
            bloques_chat: list[str] = []
            for turno in (historial or [])[-6:]:
                rol_lbl = "Sherpa" if turno.get("role") == "user" else "Mentor Sinergix"
                cont = (turno.get("content") or "").strip()
                if cont:
                    bloques_chat.append(f"{rol_lbl}: {cont}")
            bloques_chat.append(f"Consulta actual del Sherpa: {pregunta}")

            salida_llm, modelo_usado = _invocar_gemini_estructurado(
                api_key=api_key,
                modelo_preferido=modelo_preferido,
                system_prompt=system_prompt,
                contenidos=bloques_chat,
            )

            resp_segura, ok_r, hall_r = _sanitizar_salida_mentor_usted(salida_llm.respuesta_markdown)
            guion_limpio = (salida_llm.guion_whatsapp or "").strip()
            guion_seguro, ok_g, hall_g = (
                _sanitizar_guion_whatsapp(guion_limpio, formal_usted=formal_explicito)
                if guion_limpio
                else ("", True, [])
            )

            return {
                "ok": True,
                "modo_motor": "gemini_rag_live",
                "modelo_activo": modelo_usado,
                "gemini_key_activa": True,
                "respuesta_markdown": resp_segura,
                "guion_whatsapp": guion_seguro or None,
                "cita_verificada": None,
                "action_chips": _resolver_action_chips(salida_llm.codigos_accion, estado, pregunta),
                "safety_ok": bool(ok_r and ok_g),
                "safety_hallazgos": hall_r + hall_g,
            }
        except Exception as exc:
            log.warning("Aviso en invocación generativa Gemini; operando sobre directivas documentales FTS5: %s", exc)

    directiva_principal = directivas_fts[0] if directivas_fts else None
    n_prosp = int(estado["total_prospectos"] or 0)
    lbl_prosp = "1 contacto" if n_prosp == 1 else f"{n_prosp} contactos"
    lineas_doc = [
        f"Estimado(a) **{estado['sherpa_nombre']}**, revisemos su ruta de hoy en la Semana {estado['semana_num']:02d} de 52 (Ciclo {estado['ciclo_28_num']:02d}/13):",
        f"- Actualmente registra **{lbl_prosp}**, **{estado['contactos_semana']}/{estado['meta_contactos_semana']}** conversaciones esta semana, **{estado['avance_bono_50']}/50** Ascendens Consolidados (3/3 rondas) y **{estado.get('en_seguimiento_r1_r2', 0)}** en seguimiento activo.",
    ]
    if directiva_principal:
        extracto_dir = re.sub(r"\s+", " ", directiva_principal["contenido_normativo"]).strip()[:480]
        lineas_doc.append(f"- **{directiva_principal['titulo']}:** {extracto_dir}")
    if not api_key:
        lineas_doc.append(
            "- *Nota de configuración:* Agregue `GEMINI_API_KEY` en `.env` para habilitar la mentoría conversacional generativa en caliente."
        )

    resp_doc, ok_doc, hall_doc = _sanitizar_salida_mentor_usted("\n".join(lineas_doc))
    return {
        "ok": True,
        "modo_motor": "rag_documental_fts5_sin_llave_llm" if not api_key else "rag_documental_fts5_contingencia",
        "modelo_activo": None,
        "gemini_key_activa": bool(api_key),
        "respuesta_markdown": resp_doc,
        "guion_whatsapp": None,
        "cita_verificada": None,
        "action_chips": _resolver_action_chips([], estado, pregunta),
        "safety_ok": ok_doc,
        "safety_hallazgos": hall_doc,
    }


def _construir_prompt_sistema_rag_o_mentor(
    estado: dict[str, Any],
    pasajes: list[dict[str, Any]],
    directivas: list[dict[str, Any]],
    formal_usted_contacto: bool = False,
) -> str:
    return _construir_prompt_sistema_mentor(
        estado=estado,
        pasajes=pasajes,
        directivas=directivas,
        formal_usted_contacto=formal_usted_contacto,
    )
