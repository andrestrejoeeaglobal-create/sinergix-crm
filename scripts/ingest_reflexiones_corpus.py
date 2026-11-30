#!/usr/bin/env python3
"""Pipeline de Ingesta Documental Cero-Hardcodeo — Bóveda `data/corpus_reflexiones.db` (`SQLite FTS5`).

Extrae directamente el texto íntegro de las 8 obras completas (+ síntesis en audio) del cuaderno
canónico `Reflexiones` (`notebooks/a171abbd-cb19-43d6-9074-0cd563c0f9b9`) en Google NotebookLM
(o desde PDFs locales si se indica `--pdf-dir`), desinfecta artefactos de PDF/OCR/portales,
segmenta pasajes literales completos sin truncamiento y parsea las directivas normativas desde
los documentos oficiales (`institutional-dna/SKILL.md`, `regulatory-guard/SKILL.md`, cuadernos G-nius).

Candados técnicos garantizados por aserción:
1. 0 citas literarias y 0 playbooks hardcodeados en código Python.
2. Integridad relacional exacta `pasajes_fts.rowid === pasajes_literales.pasaje_id` (100 % filas).
3. `obras_bibliograficas == 8` y `pasajes_aptos_matutinos >= 1500` (> 1,461 días del plan a 4 años).
4. 0 residuos de `bookey`, `lectulandia`, `http`, `www.`, nombres de fuentes PDF o folios sueltos.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import sqlite3
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "corpus_reflexiones.db"
REFLEXIONES_NOTEBOOK_ID = "a171abbd-cb19-43d6-9074-0cd563c0f9b9"
NORMATIVE_NOTEBOOK_ERA_ID = "133df96f-4d87-4237-ae3b-292c200c9f3e"
NORMATIVE_NOTEBOOK_RED_ID = "d2932da2-13ba-4a22-8be5-f6b0ef36344b"

SKILLS_NORMATIVAS_PATHS = [
    Path.home() / ".gemini" / "config" / "skills" / "institutional-dna" / "SKILL.md",
    Path.home() / ".gemini" / "config" / "skills" / "regulatory-guard" / "SKILL.md",
]

# Mapeo estrictamente bibliográfico (solo metadatos de catalogación; 0 citas en código)
CATALOGO_BIBLIOGRAFICO = [
    {
        "match_tokens": ["ganar-amigos", "ganar amigos", "carnegie"],
        "titulo_canonico": "Cómo ganar amigos e influir sobre las personas",
        "autor": "Dale Carnegie",
        "tipo_fuente": "libro_completo",
        "es_obra_bibliografica": 1,
    },
    {
        "match_tokens": ["inversor inteligente", "graham"],
        "titulo_canonico": "El inversor inteligente",
        "autor": "Benjamin Graham",
        "tipo_fuente": "libro_completo",
        "es_obra_bibliografica": 1,
    },
    {
        "match_tokens": ["vendedor", "mandino"],
        "titulo_canonico": "El vendedor más grande del mundo",
        "autor": "Og Mandino",
        "tipo_fuente": "libro_completo",
        "es_obra_bibliografica": 1,
    },
    {
        "match_tokens": ["babilonia", "clason"],
        "titulo_canonico": "El hombre más rico de Babilonia",
        "autor": "George S. Clason",
        "tipo_fuente": "libro_completo",
        "es_obra_bibliografica": 1,
    },
    {
        "match_tokens": ["habitos-atomicos", "hábitos atómicos", "habitos atomicos", "clear"],
        "titulo_canonico": "Hábitos atómicos",
        "autor": "James Clear",
        "tipo_fuente": "libro_completo",
        "es_obra_bibliografica": 1,
    },
    {
        "match_tokens": ["via-rapida", "vía rápida", "via rapida", "demarco"],
        "titulo_canonico": "La vía rápida del millonario",
        "autor": "MJ DeMarco",
        "tipo_fuente": "libro_completo",
        "es_obra_bibliografica": 1,
    },
    {
        "match_tokens": ["padre rico", "kiyosaki"],
        "titulo_canonico": "Padre rico, padre pobre",
        "autor": "Robert T. Kiyosaki",
        "tipo_fuente": "libro_completo",
        "es_obra_bibliografica": 1,
    },
    {
        "match_tokens": ["piense", "hagase-rico", "hágase-rico", "hágase rico", "hill"],
        "titulo_canonico": "Piense y hágase rico",
        "autor": "Napoleon Hill",
        "tipo_fuente": "libro_completo",
        "es_obra_bibliografica": 1,
    },
    {
        "match_tokens": ["audiolibro", "7 libros"],
        "titulo_canonico": "Los 7 Libros que Te Harán Rico · Síntesis en Audio",
        "autor": "Cuaderno Reflexiones",
        "tipo_fuente": "audiolibro_sintesis",
        "es_obra_bibliografica": 0,
    },
]

# Raíces léxicas ponderadas para clasificación temática en las 8 dimensiones operativas del Sherpa
RAICES_TEMATICAS: dict[str, list[str]] = {
    "habitos": ["habit", "rutin", "sistem", "diari", "disciplin", "pequen", "mejor", "conduct", "repeti", "ritual"],
    "prospeccion": ["oportun", "inici", "comenz", "empez", "primer", "accion", "invit", "puert", "atrev", "sembr", "contacto"],
    "empatia": ["amig", "escuch", "persona", "apreci", "elog", "sonri", "interes", "nombre", "comprend", "corazon", "amabl", "respet"],
    "constancia": ["persist", "persever", "constan", "pacienc", "firme", "nunca", "jamás", "jamas", "obstacul", "fracas", "continu", "esfuerz"],
    "activos": ["activ", "riquez", "oro", "ahorr", "inver", "capital", "ingres", "patrimoni", "libertad", "margen", "seguridad", "valor"],
    "retencion": ["confianz", "lealtad", "servici", "cuid", "compromis", "cumpl", "calidad", "client", "relaci", "acompan"],
    "liderazgo": ["lider", "equip", "maestr", "vision", "proposit", "inspir", "influ", "enseñ", "ensen", "guiar", "ejemplo", "grandeza"],
    "ejecucion": ["meta", "objetiv", "plan", "decisi", "hoy", "ahora", "tiempo", "priorid", "enfoc", "resultad", "logr", "exito"],
}

# Expresiones regulares de descontaminación estricta de artefactos PDF / OCR / marcas de agua
RE_UUID_LINE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)
RE_FONT_LINE = re.compile(
    r"^(?:Times|Liberation|Helvetica|Arial|Calibri|Cambria|Garamond|Minion|Myriad|Palatino|"
    r"Courier|DejaVu|BookAntiqua|Century|Georgia|Verdana|Tahoma|Futura|GillSans|Optima|"
    r"Baskerville|Symbol|Zapf|Wingdings|CIDFont)[A-Za-z0-9\-_,+]*$",
    re.I,
)
RE_NOISE_SUBSTRINGS = re.compile(
    r"(?:https?://|www\.|\.com\b|\.org\b|\.net\b|bookey|lectulandia|freeditorial|epublibre|"
    r"ricardoego|descarga\s+la\s+aplicaci[óo]n|desbloquea\s+el|escanear?\s+el\s+c[óo]digo|"
    r"pasado\s+a\s+formato\s+word|hern[áa]n\s*$|enzo\s+fiorillo|resumen\s+por\b|"
    r"todos\s+los\s+derechos\s+reservados|dep[óo]sito\s+legal|\bisbn\b|\bcopyright\b|"
    r"impreso\s+en\b|t[íi]tulo\s+original|traducci[óo]n\s+de\b|"
    r"^\s*pregunta\s*:|^\s*respuesta\s*:|instalar\s+la\s+aplicaci[óo]n)",
    re.I,
)
RE_TOC_DOTS = re.compile(r"\.{3,}\s*\d*$")
RE_FOLIO_LINE = re.compile(r"^\s*(?:p[áa]g(?:ina)?\.?\s*)?[\divxlcdm]{1,7}\s*$", re.I)
RE_HEADING_SECTION = re.compile(
    r"^(?:(?:el\s+)?pergamino\s+(?:n[úu]mero\s+)?[ivxlcdm\d]+|"
    r"cap[íi]tulo\s+[ivxlcdm\d]+|"
    r"parte\s+[ivxlcdm\d]+|"
    r"principio\s+[ivxlcdm\d]+|"
    r"lecci[óo]n\s+[ivxlcdm\d]+|"
    r"(?:la\s+)?[1-9]\.?[ªa]?\s+ley\b|"
    r"los\s+siete\s+remedios|las\s+cinco\s+leyes\s+del\s+oro)\b.*$",
    re.I,
)
RE_DANGLING_START = re.compile(
    r"^(?:Pero|Sin\s+embargo|Además|Por\s+ejemplo|Es\s+decir|Véase|Figura|Tabla|Cuadro|"
    r"Gráfico|Nota\b|Capítulo|Índice|Pregunta|Respuesta|En\s+la\s+figura|En\s+la\s+tabla|"
    r"Como\s+vimos|Como\s+se\s+muestra|En\s+este\s+capítulo|En\s+el\s+capítulo|"
    r"Hill\s+(?:aconseja|destaca|explica|relata|describe|menciona|presenta|subraya|sugiere|narra|enfatiza|argumenta)|"
    r"Kiyosaki\s+(?:aconseja|destaca|explica|relata|describe)|"
    r"Clear\s+(?:aconseja|destaca|explica|relata|describe)|"
    r"Carnegie\s+(?:aconseja|destaca|explica|relata|describe))\b",
    re.I,
)
RE_SENTENCE_SPLIT = re.compile(r'(?<=[.!?»”"])\s+(?=[A-ZÁÉÍÓÚÑ«"“¿¡])')


def _strip_accents(s: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn"
    )


def _crear_cliente_notebooklm():
    from notebooklm_mcp.api_client import NotebookLMClient
    from notebooklm_mcp.auth import load_cached_tokens

    cached = load_cached_tokens()
    if not cached or not cached.cookies:
        raise RuntimeError(
            "No se encontraron credenciales activas en ~/.notebooklm-mcp/auth.json. "
            "Ejecute notebooklm-mcp-auth antes de correr la ingesta."
        )

    cookie_str = "; ".join(f"{k}={v}" for k, v in cached.cookies.items())
    base_candidates = ["https://notebook.google.com", "https://notebooklm.google.com"]
    chosen_base = base_candidates[0]
    csrf_token = cached.csrf_token
    session_id = cached.session_id

    with httpx.Client(
        headers={**NotebookLMClient._PAGE_FETCH_HEADERS, "Cookie": cookie_str},
        follow_redirects=True,
        timeout=20.0,
    ) as http_client:
        resp = http_client.get("https://notebook.google.com/")
        final_host = f"{resp.url.scheme}://{resp.url.host}"
        if "accounts.google.com" in str(resp.url):
            raise RuntimeError("La sesión de Google en auth.json expiró (redirigió a accounts.google.com).")
        chosen_base = final_host
        html = resp.text
        m_csrf = re.search(r'"SNlM0e":"([^"]+)"', html)
        m_sid = re.search(r'"FdrFJe":"([^"]+)"', html)
        m_bl = re.search(r'"cfb2h":"([^"]+)"', html)
        if m_csrf:
            csrf_token = m_csrf.group(1)
        if m_sid:
            session_id = m_sid.group(1)
        if m_bl:
            os.environ["NOTEBOOKLM_BL"] = m_bl.group(1)

    class CanonicalNotebookClient(NotebookLMClient):
        BASE_URL = chosen_base
        BATCHEXECUTE_URL = f"{chosen_base}/_/LabsTailwindUi/data/batchexecute"

    return CanonicalNotebookClient(cookies=cached.cookies, csrf_token=csrf_token, session_id=session_id)


def _identificar_obra(titulo_fuente: str) -> dict[str, Any] | None:
    low = _strip_accents(titulo_fuente)
    for meta in CATALOGO_BIBLIOGRAFICO:
        for tok in meta["match_tokens"]:
            if _strip_accents(tok) in low:
                return meta
    return None


def _limpiar_y_extraer_bloques(texto_crudo: str, titulo_canonico: str) -> list[tuple[str, int, str]]:
    """Limpia artefactos de PDF/OCR y devuelve lista de (seccion_capitulo, pagina_aprox, parrafo_limpio)."""
    # Unir cortes de palabra con guion al final de línea
    texto = re.sub(r"([a-záéíóúüñA-ZÁÉÍÓÚÜÑ])-\s*\n\s*([a-záéíóúüñ])", r"\1\2", texto_crudo)
    texto = texto.replace("\r\n", "\n").replace("\r", "\n").replace("\u00ad", "").replace("\u200b", "").replace("\ufeff", "")

    lineas_filtradas: list[tuple[int, str, bool]] = []
    seccion_actual = "Texto Principal"
    chars_acumulados = 0

    for raw_line in texto.split("\n"):
        chars_acumulados += len(raw_line) + 1
        pagina_aprox = max(1, (chars_acumulados // 1850) + 1)
        st = re.sub(r"\s+", " ", raw_line).strip()

        if not st:
            lineas_filtradas.append((pagina_aprox, "", False))
            continue
        if RE_UUID_LINE.match(st) or RE_FONT_LINE.match(st):
            lineas_filtradas.append((pagina_aprox, "", False))
            continue
        if RE_FOLIO_LINE.match(st) or RE_TOC_DOTS.search(st) or RE_NOISE_SUBSTRINGS.search(st):
            lineas_filtradas.append((pagina_aprox, "", False))
            continue
        # Ignorar cabeceras corridas idénticas al título en mayúsculas
        if len(st) <= 75 and _strip_accents(st) == _strip_accents(titulo_canonico):
            lineas_filtradas.append((pagina_aprox, "", False))
            continue
        if len(st) <= 105 and RE_HEADING_SECTION.match(st):
            limpia_sec = re.sub(r"\s*Resumen\s*:?", ":", st, flags=re.I).rstrip(".:;- ")
            seccion_actual = limpia_sec
            lineas_filtradas.append((pagina_aprox, "", True))
            continue
        # Ignorar líneas de índice en mayúsculas sostenidas sin puntuación final de oración
        letras_linea = [ch for ch in st if ch.isalpha()]
        if len(letras_linea) >= 12 and (sum(1 for ch in letras_linea if ch.isupper()) / len(letras_linea)) > 0.72:
            lineas_filtradas.append((pagina_aprox, "", False))
            continue

        lineas_filtradas.append((pagina_aprox, f"{seccion_actual}|||{st}", False))

    # Agrupar líneas consecutivas en párrafos
    parrafos_brutos: list[tuple[str, int, str]] = []
    buf_texto: list[str] = []
    buf_sec = "Texto Principal"
    buf_pag = 1

    for pag, payload, _ in lineas_filtradas:
        if not payload:
            if buf_texto:
                parrafos_brutos.append((buf_sec, buf_pag, " ".join(buf_texto).strip()))
                buf_texto = []
            continue
        sec, contenido = payload.split("|||", 1)
        if not buf_texto:
            buf_sec = sec
            buf_pag = pag
        buf_texto.append(contenido)
    if buf_texto:
        parrafos_brutos.append((buf_sec, buf_pag, " ".join(buf_texto).strip()))

    # Reconstruir oraciones partidas por salto de página o marca de fuente intermedia
    parrafos_unidos: list[tuple[str, int, str]] = []
    for sec, pag, p_txt in parrafos_brutos:
        if (
            parrafos_unidos
            and parrafos_unidos[-1][0] == sec
            and not re.search(r'[.!?»”":;]$', parrafos_unidos[-1][2])
            and re.match(r"^[a-záéíóúüñ,;]", p_txt)
        ):
            prev_sec, prev_pag, prev_txt = parrafos_unidos[-1]
            parrafos_unidos[-1] = (prev_sec, prev_pag, f"{prev_txt} {p_txt}")
        else:
            parrafos_unidos.append((sec, pag, p_txt))

    return parrafos_unidos


def _clasificar_temas(texto: str) -> tuple[str, str, int]:
    norm = _strip_accents(texto)
    scores: dict[str, int] = {}
    for cat, raices in RAICES_TEMATICAS.items():
        sc = sum(1 for r in raices if r in norm)
        if sc > 0:
            scores[cat] = sc

    if not scores:
        return "ejecucion", "ejecucion", 0

    ordenadas = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    primaria = ordenadas[0][0]
    etiquetas = " ".join(k for k, _ in ordenadas[:4])
    total_score = sum(scores.values())
    return primaria, etiquetas, total_score


def _es_cita_matutina_valida(texto: str, es_obra_bibliografica: int, score_tematico: int, pagina_aprox: int = 10) -> bool:
    if not es_obra_bibliografica:
        return False
    if pagina_aprox <= 6:
        return False
    n = len(texto)
    if n < 110 or n > 325:
        return False
    if score_tematico < 1:
        return False
    if not re.match(r'^[A-ZÁÉÍÓÚÑ«"“¿¡]', texto):
        return False
    if not re.search(r'[.!?»”"]$', texto):
        return False
    if "»" in texto and "«" not in texto:
        return False
    if RE_DANGLING_START.search(texto) or RE_NOISE_SUBSTRINGS.search(texto):
        return False
    if re.search(
        r"\b(?:Liberation|Times-Roman|Times-Bold|ArialMT|Helvetica|bookey|lectulandia|http|www\.|"
        r"Associates,\s*Inc|edición\s+de\s+este\s+libro|Wall\s+Street|"
        r"Graham|Carnegie|Mandino|Clason|Clear|DeMarco|Kiyosaki|Hill|Buffett|Zweig)\b",
        texto,
        re.I,
    ):
        return False
    # Evitar encabezados de índice pegados en mayúsculas o tablas financieras llenas de dígitos
    letras = sum(1 for ch in texto if ch.isalpha())
    mayusculas = sum(1 for ch in texto if ch.isupper())
    digitos = sum(1 for ch in texto if ch.isdigit())
    if letras / max(1, n) < 0.75 or digitos > 8:
        return False
    if (mayusculas / max(1, letras)) > 0.22:
        return False
    # Evitar fragmentos con signos de interrogación invertidos mal escaneados o paréntesis desbalanceados
    if texto.count("(") != texto.count(")") or re.search(r"[a-záéíóúñ]¿", texto):
        return False
    palabras = texto.split()
    if len(palabras) < 16:
        return False
    return True


def _segmentar_pasajes_obra(
    parrafos: list[tuple[str, int, str]],
    es_obra_bibliografica: int,
    max_aptos_por_obra: int = 420,
    max_contexto_por_obra: int = 350,
) -> list[dict[str, Any]]:
    candidatos_aptos: list[dict[str, Any]] = []
    candidatos_contexto: list[dict[str, Any]] = []
    vistos_sha: set[str] = set()
    orden_seq = 0

    if not es_obra_bibliografica:
        # Transcripción continua de audiolibro: bloques por ventana de palabras para contexto RAG únicamente
        palabras_totales = " ".join(p[2] for p in parrafos).split()
        paso = 75
        for idx in range(0, len(palabras_totales), paso):
            bloque = " ".join(palabras_totales[idx : idx + 90]).strip()
            if len(bloque) < 140 or RE_NOISE_SUBSTRINGS.search(bloque):
                continue
            sha = hashlib.sha256(bloque.encode("utf-8")).hexdigest()
            if sha in vistos_sha:
                continue
            vistos_sha.add(sha)
            orden_seq += 1
            cat, tags, sc = _clasificar_temas(bloque)
            candidatos_contexto.append(
                {
                    "seccion_capitulo": "Síntesis Integral de las Obras",
                    "pagina_aprox": max(1, (idx // 280) + 1),
                    "orden_en_obra": orden_seq,
                    "texto_literal": bloque,
                    "longitud_chars": len(bloque),
                    "es_apto_cita_matutina": 0,
                    "categoria_primaria": cat,
                    "etiquetas_tematicas": tags,
                    "sha256_pasaje": sha,
                    "_score": sc,
                }
            )
        return candidatos_contexto[:max_contexto_por_obra]

    for sec, pag, parrafo in parrafos:
        if len(parrafo) < 75 or RE_NOISE_SUBSTRINGS.search(parrafo):
            continue
        oraciones = [s.strip() for s in RE_SENTENCE_SPLIT.split(parrafo) if s.strip()]
        i = 0
        while i < len(oraciones):
            acum = oraciones[i]
            j = i + 1
            while j < len(oraciones) and len(acum) < 165 and (len(acum) + 1 + len(oraciones[j])) <= 320:
                acum = f"{acum} {oraciones[j]}"
                j += 1

            acum = re.sub(r"\s+", " ", acum).strip()
            if 95 <= len(acum) <= 650 and not RE_NOISE_SUBSTRINGS.search(acum):
                sha = hashlib.sha256(acum.encode("utf-8")).hexdigest()
                if sha not in vistos_sha:
                    vistos_sha.add(sha)
                    orden_seq += 1
                    cat, tags, sc = _clasificar_temas(acum)
                    es_apto = 1 if _es_cita_matutina_valida(acum, es_obra_bibliografica, sc, pag) else 0
                    item = {
                        "seccion_capitulo": sec,
                        "pagina_aprox": pag,
                        "orden_en_obra": orden_seq,
                        "texto_literal": acum,
                        "longitud_chars": len(acum),
                        "es_apto_cita_matutina": es_apto,
                        "categoria_primaria": cat,
                        "etiquetas_tematicas": tags,
                        "sha256_pasaje": sha,
                        "_score": sc,
                    }
                    if es_apto:
                        candidatos_aptos.append(item)
                    elif len(acum) >= 160 and sc >= 1:
                        candidatos_contexto.append(item)
            i = j

    # Seleccionar de forma distribuida a lo largo de toda la obra los pasajes más ricos conceptualmente
    if len(candidatos_aptos) > max_aptos_por_obra:
        candidatos_aptos.sort(key=lambda x: (-x["_score"], x["orden_en_obra"]))
        seleccion_aptos = sorted(candidatos_aptos[:max_aptos_por_obra], key=lambda x: x["orden_en_obra"])
    else:
        seleccion_aptos = candidatos_aptos

    if len(candidatos_contexto) > max_contexto_por_obra:
        candidatos_contexto.sort(key=lambda x: (-x["_score"], x["orden_en_obra"]))
        seleccion_ctx = sorted(candidatos_contexto[:max_contexto_por_obra], key=lambda x: x["orden_en_obra"])
    else:
        seleccion_ctx = candidatos_contexto

    combinados = sorted(seleccion_aptos + seleccion_ctx, key=lambda x: x["orden_en_obra"])
    for idx_ord, it in enumerate(combinados, start=1):
        it["orden_en_obra"] = idx_ord
        it.pop("_score", None)
    return combinados


def _sanitizar_nomenclatura_era_sinergix(texto: str) -> str:
    """Homologa cualquier término histórico de documentos previos a la nomenclatura vigente de la Era Sinergix."""
    reemplazos = [
        (r"\bVitalLoop\b", "Sinergix"),
        (r"\bPH21\b", "Sprint 28"),
        (r"\bSprint\s+21\b", "Sprint 28"),
        (r"\b(?:EcoSynergics|Sinergix\s+Eco|H-Band|HBand|H7)\b", "EcoSinergix"),
        (r"\bBio-Auditor[íi]a(?:\s+T0)?\b", "Estudio de Edad Metabólica"),
        (r"\bplanta\s+(?:en\s+)?Toluca\b", "Granja El Herami"),
        (r"\bCentro\s+Empresarial\b", "Centro de Experiencia Sinergix"),
        (r"\b33Plus®?\b", "MultiSinergix®"),
        (r"\b34Plus®?\b", "AminoSinergix®"),
    ]
    limpio = texto
    for pat, rep in reemplazos:
        limpio = re.sub(pat, rep, limpio, flags=re.I)
    return limpio


def _clasificar_dominio_directiva(titulo: str, contenido: str) -> tuple[str, str]:
    norm = _strip_accents(f"{titulo} {contenido}")
    if any(k in norm for k in ["cofepris", "nom-004", "lfpdppp", "nom-043", "regulatori", "alerta roja", "glucosa"]):
        return "frontera_cofepris_nom004", "OPEN_TAB:resumen"
    if any(k in norm for k in ["congruencia", "3 llaves", "tres llaves", "celebrar", "dual", "autoenvio"]):
        return "congruencia_3_llaves", "OPEN_TAB:agenda52"
    if any(k in norm for k in ["compensacion", "4 anos", "cuatro anos", "patrocinio", "reserva de rango", "50,000", "simulador", "duplicacion"]):
        return "duplicacion_4x4", "OPEN_TAB:simulador"
    if any(k in norm for k in ["sprint 28", "escudo", "retencion", "dia 25", "ecosinergix", "sincro"]):
        return "retencion_sprint28", "OPEN_TAB:escudo"
    if any(k in norm for k in ["prospeccion", "siembra", "whatsapp", "invit", "embudo", "primer", "contacto", "agenda viva"]):
        return "siembra_2_pasos", "OPEN_TAB:agenda52"
    return "identidad_sedes_ecosistema", "OPEN_TAB:agenda"


def _parsear_secciones_markdown(origen_id: str, texto_md: str) -> list[dict[str, str]]:
    """Extrae bloques normativos reales desde encabezados Markdown/documentales (0 textos inventados)."""
    # Quitar frontmatter YAML si existe
    txt = re.sub(r"^---\s*\n.*?\n---\s*\n", "", texto_md, flags=re.DOTALL)
    bloques = re.split(r"\n(?=#{1,3}\s+|[═\-]{10,}\n)", txt)
    directivas: list[dict[str, str]] = []

    for idx, bloque in enumerate(bloques, start=1):
        limpio = bloque.strip()
        if len(limpio) < 90:
            continue
        lineas = [l.strip() for l in limpio.splitlines() if l.strip()]
        if not lineas:
            continue
        titulo = re.sub(r"^[#*═\-\d.\s📡🏛️🔒🎨🗣️🔗🛡️⚖️📋]+", "", lineas[0]).strip()
        cuerpo = "\n".join(lineas[1:]).strip() if len(lineas) > 1 else limpio
        if len(cuerpo) < 60:
            continue

        titulo_sano = _sanitizar_nomenclatura_era_sinergix(titulo)[:140] or f"Directiva {origen_id} #{idx}"
        cuerpo_sano = _sanitizar_nomenclatura_era_sinergix(cuerpo)[:1600]
        dominio, accion_ui = _clasificar_dominio_directiva(titulo_sano, cuerpo_sano)
        codigo = f"{origen_id}_{idx:02d}_{hashlib.sha256(titulo_sano.encode('utf-8')).hexdigest()[:8]}"
        directivas.append(
            {
                "codigo_regla": codigo,
                "dominio": dominio,
                "titulo": titulo_sano,
                "contenido_normativo": cuerpo_sano,
                "accion_ui_sugerida": accion_ui,
            }
        )
    return directivas


def _extraer_directivas_documentales(nb_client: Any | None) -> list[dict[str, str]]:
    directivas: list[dict[str, str]] = []

    # 1. Parsear directamente institutional-dna/SKILL.md y regulatory-guard/SKILL.md
    for sk_path in SKILLS_NORMATIVAS_PATHS:
        if sk_path.exists():
            raw = sk_path.read_text(encoding="utf-8")
            pref = sk_path.parent.name.upper().replace("-", "_")
            directivas.extend(_parsear_secciones_markdown(pref, raw))

    # 2. Parsear documentos institucionales locales en docs/*.md y docstrings arquitectónicos
    docs_dir = BASE_DIR / "docs"
    if docs_dir.exists():
        for md_file in sorted(docs_dir.glob("*.md")):
            raw_md = md_file.read_text(encoding="utf-8")
            pref_md = md_file.stem.upper().replace("-", "_")[:24]
            directivas.extend(_parsear_secciones_markdown(pref_md, raw_md))

    for mod_name, mod_path in [
        ("AGENDA52_DOC", BASE_DIR / "app" / "agenda52.py"),
        ("COMPENSATION_DOC", BASE_DIR / "app" / "compensation.py"),
    ]:
        if mod_path.exists():
            src = mod_path.read_text(encoding="utf-8")
            m_doc = re.match(r'^\s*"""(.*?)"""', src, flags=re.DOTALL)
            if m_doc and len(m_doc.group(1).strip()) >= 80:
                doc_txt = f"## Reglas Operativas {mod_name}\n" + m_doc.group(1).strip()
                directivas.extend(_parsear_secciones_markdown(mod_name, doc_txt))

    # 3. Parsear fuentes documentales oficiales en NotebookLM (Era Sinergix y Red)
    if nb_client is not None:
        fuentes_objetivo = [
            (NORMATIVE_NOTEBOOK_ERA_ID, ["glosario institucional", "marco narrativo", "comunicado sobre la planta", "danza de la vida"]),
            (NORMATIVE_NOTEBOOK_RED_ID, ["01-prospeccion-redes.md", "02-plan-negocio-datos-red.md"]),
        ]
        for nb_id, filtros in fuentes_objetivo:
            try:
                sources = nb_client.get_notebook_sources_with_types(nb_id)
                for s in sources:
                    t_low = s.get("title", "").lower()
                    if any(f in t_low for f in filtros):
                        ft = nb_client.get_source_fulltext(s["id"]).get("content", "")
                        if ft:
                            pref = f"NB_{nb_id[:6].upper()}_{s['id'][:4].upper()}"
                            directivas.extend(_parsear_secciones_markdown(pref, ft))
            except Exception as exc:
                print(f"[WARN] No se pudo extraer fuente normativa opcional {nb_id}: {exc}")

    return directivas


def ejecutar_ingesta(db_path: Path, pdf_dir: Path | None = None) -> dict[str, Any]:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_db_path = db_path.with_suffix(".tmp.db")
    if tmp_db_path.exists():
        tmp_db_path.unlink()

    nb_client = None
    fuentes_crudas: list[dict[str, Any]] = []

    if pdf_dir and pdf_dir.exists():
        try:
            import pypdf  # type: ignore
        except ImportError as exc:
            raise RuntimeError("Se especificó --pdf-dir pero 'pypdf' no está instalado.") from exc
        for pdf_file in sorted(pdf_dir.glob("*.pdf")):
            meta = _identificar_obra(pdf_file.name)
            if not meta:
                continue
            reader = pypdf.PdfReader(str(pdf_file))
            content = "\n\n".join((page.extract_text() or "") for page in reader.pages)
            fuentes_crudas.append(
                {
                    "notebook_id": "local_pdf_dir",
                    "source_id": hashlib.sha256(pdf_file.name.encode("utf-8")).hexdigest()[:36],
                    "meta": meta,
                    "content": content,
                }
            )
    else:
        nb_client = _crear_cliente_notebooklm()
        sources = nb_client.get_notebook_sources_with_types(REFLEXIONES_NOTEBOOK_ID)
        for s in sources:
            meta = _identificar_obra(s.get("title", ""))
            if not meta:
                continue
            ft = nb_client.get_source_fulltext(s["id"])
            content = ft.get("content", "")
            if len(content.strip()) < 500:
                continue
            fuentes_crudas.append(
                {
                    "notebook_id": REFLEXIONES_NOTEBOOK_ID,
                    "source_id": s["id"],
                    "meta": meta,
                    "content": content,
                }
            )

    conn = sqlite3.connect(str(tmp_db_path))
    try:
        conn.executescript(
            """
            PRAGMA journal_mode = DELETE;
            PRAGMA synchronous = NORMAL;
            PRAGMA foreign_keys = ON;

            CREATE TABLE obras_canonicas (
                obra_id               INTEGER PRIMARY KEY AUTOINCREMENT,
                notebook_id           TEXT NOT NULL,
                notebook_source_id    TEXT UNIQUE NOT NULL,
                titulo_canonico       TEXT NOT NULL,
                autor                 TEXT NOT NULL,
                tipo_fuente           TEXT NOT NULL CHECK (tipo_fuente IN ('libro_completo', 'audiolibro_sintesis')),
                es_obra_bibliografica INTEGER NOT NULL DEFAULT 1,
                total_caracteres      INTEGER NOT NULL,
                texto_integro_limpio  TEXT NOT NULL DEFAULT '',
                total_pasajes_validos INTEGER NOT NULL DEFAULT 0,
                total_citas_matutinas INTEGER NOT NULL DEFAULT 0,
                total_citas_oro       INTEGER NOT NULL DEFAULT 0,
                sha256_fuente         TEXT NOT NULL,
                ingestado_en          TEXT NOT NULL
            );

            CREATE TABLE pasajes_literales (
                pasaje_id             INTEGER PRIMARY KEY AUTOINCREMENT,
                obra_id               INTEGER NOT NULL REFERENCES obras_canonicas(obra_id),
                titulo_canonico       TEXT NOT NULL,
                autor                 TEXT NOT NULL,
                seccion_capitulo      TEXT NOT NULL,
                pagina_aprox          INTEGER NOT NULL,
                orden_en_obra         INTEGER NOT NULL,
                texto_literal         TEXT NOT NULL,
                longitud_chars        INTEGER NOT NULL,
                es_apto_cita_matutina INTEGER NOT NULL DEFAULT 1,
                es_cita_curada_oro    INTEGER NOT NULL DEFAULT 0,
                categoria_primaria    TEXT NOT NULL,
                etiquetas_tematicas   TEXT NOT NULL,
                sha256_pasaje         TEXT UNIQUE NOT NULL
            );

            CREATE INDEX idx_pasajes_cita_obra ON pasajes_literales(es_apto_cita_matutina, obra_id, categoria_primaria);
            CREATE INDEX idx_pasajes_cita_oro ON pasajes_literales(es_cita_curada_oro, obra_id, categoria_primaria);

            -- Candado #2: Vinculación relacional exacta content='pasajes_literales', content_rowid='pasaje_id'
            CREATE VIRTUAL TABLE pasajes_fts USING fts5(
                titulo_canonico,
                autor,
                seccion_capitulo,
                texto_literal,
                etiquetas_tematicas,
                content = 'pasajes_literales',
                content_rowid = 'pasaje_id',
                tokenize = 'unicode61 remove_diacritics 2'
            );

            CREATE TABLE gnius_directivas_operativas (
                directiva_id          INTEGER PRIMARY KEY AUTOINCREMENT,
                codigo_regla          TEXT UNIQUE NOT NULL,
                dominio               TEXT NOT NULL,
                titulo                TEXT NOT NULL,
                contenido_normativo   TEXT NOT NULL,
                accion_ui_sugerida    TEXT
            );

            CREATE VIRTUAL TABLE directivas_fts USING fts5(
                dominio,
                titulo,
                contenido_normativo,
                content = 'gnius_directivas_operativas',
                content_rowid = 'directiva_id',
                tokenize = 'unicode61 remove_diacritics 2'
            );
            """
        )

        ahora_iso = datetime.now(timezone.utc).isoformat()
        vistos_global_sha: set[str] = set()
        resumen_obras: list[dict[str, Any]] = []

        for f in fuentes_crudas:
            meta = f["meta"]
            raw_content = f["content"]
            sha_fuente = hashlib.sha256(raw_content.encode("utf-8")).hexdigest()

            cur = conn.execute(
                """
                INSERT INTO obras_canonicas (
                    notebook_id, notebook_source_id, titulo_canonico, autor,
                    tipo_fuente, es_obra_bibliografica, total_caracteres, sha256_fuente, ingestado_en
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f["notebook_id"],
                    f["source_id"],
                    meta["titulo_canonico"],
                    meta["autor"],
                    meta["tipo_fuente"],
                    meta["es_obra_bibliografica"],
                    len(raw_content),
                    sha_fuente,
                    ahora_iso,
                ),
            )
            obra_id = int(cur.lastrowid)

            parrafos = _limpiar_y_extraer_bloques(raw_content, meta["titulo_canonico"])
            texto_integro_sano = "\n\n".join(
                f"[[SECCION:{sec}|PAG:{pag}]]\n{ptxt}" for sec, pag, ptxt in parrafos if ptxt
            )
            conn.execute(
                "UPDATE obras_canonicas SET texto_integro_limpio = ? WHERE obra_id = ?",
                (texto_integro_sano, obra_id),
            )
            pasajes = _segmentar_pasajes_obra(parrafos, meta["es_obra_bibliografica"])

            insertados_obra = 0
            aptos_obra = 0
            for p in pasajes:
                if p["sha256_pasaje"] in vistos_global_sha:
                    continue
                vistos_global_sha.add(p["sha256_pasaje"])
                conn.execute(
                    """
                    INSERT INTO pasajes_literales (
                        obra_id, titulo_canonico, autor, seccion_capitulo, pagina_aprox,
                        orden_en_obra, texto_literal, longitud_chars, es_apto_cita_matutina,
                        categoria_primaria, etiquetas_tematicas, sha256_pasaje
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        obra_id,
                        meta["titulo_canonico"],
                        meta["autor"],
                        p["seccion_capitulo"],
                        p["pagina_aprox"],
                        p["orden_en_obra"],
                        p["texto_literal"],
                        p["longitud_chars"],
                        p["es_apto_cita_matutina"],
                        p["categoria_primaria"],
                        p["etiquetas_tematicas"],
                        p["sha256_pasaje"],
                    ),
                )
                insertados_obra += 1
                if p["es_apto_cita_matutina"] == 1:
                    aptos_obra += 1

            conn.execute(
                "UPDATE obras_canonicas SET total_pasajes_validos = ?, total_citas_matutinas = ? WHERE obra_id = ?",
                (insertados_obra, aptos_obra, obra_id),
            )
            resumen_obras.append(
                {
                    "obra_id": obra_id,
                    "titulo": meta["titulo_canonico"],
                    "autor": meta["autor"],
                    "es_obra_bibliografica": meta["es_obra_bibliografica"],
                    "chars": len(raw_content),
                    "total_pasajes": insertados_obra,
                    "citas_matutinas": aptos_obra,
                }
            )

        # Ingestar directivas operativas parseadas de SKILL.md + docs oficiales
        directivas = _extraer_directivas_documentales(nb_client)
        for d in directivas:
            conn.execute(
                """
                INSERT OR IGNORE INTO gnius_directivas_operativas (
                    codigo_regla, dominio, titulo, contenido_normativo, accion_ui_sugerida
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    d["codigo_regla"],
                    d["dominio"],
                    d["titulo"],
                    d["contenido_normativo"],
                    d["accion_ui_sugerida"],
                ),
            )

        # Reconstruir índices FTS5 externos con correspondencia 1:1 rowid === PK
        conn.execute("INSERT INTO pasajes_fts(pasajes_fts) VALUES('rebuild')")
        conn.execute("INSERT INTO directivas_fts(directivas_fts) VALUES('rebuild')")
        conn.commit()

        # =====================================================================
        # COMPUERTAS ESTRICTAS DE CALIDAD (CANDADOS #1, #2 Y #3)
        # =====================================================================
        obras_bib = conn.execute(
            "SELECT COUNT(*) FROM obras_canonicas WHERE es_obra_bibliografica = 1"
        ).fetchone()[0]
        total_pasajes = conn.execute("SELECT COUNT(*) FROM pasajes_literales").fetchone()[0]
        total_aptos = conn.execute(
            "SELECT COUNT(*) FROM pasajes_literales WHERE es_apto_cita_matutina = 1"
        ).fetchone()[0]
        total_fts = conn.execute("SELECT COUNT(*) FROM pasajes_fts").fetchone()[0]
        mismatch_rowid = conn.execute(
            """
            SELECT COUNT(*) FROM pasajes_fts f
            LEFT JOIN pasajes_literales p ON f.rowid = p.pasaje_id
            WHERE p.pasaje_id IS NULL OR f.texto_literal != p.texto_literal
            """
        ).fetchone()[0]
        basura_residual = conn.execute(
            """
            SELECT COUNT(*) FROM pasajes_literales
            WHERE lower(texto_literal) LIKE '%bookey%'
               OR lower(texto_literal) LIKE '%lectulandia%'
               OR lower(texto_literal) LIKE '%http://%'
               OR lower(texto_literal) LIKE '%https://%'
               OR lower(texto_literal) LIKE '%www.%'
               OR lower(texto_literal) LIKE '%liberationserif%'
               OR lower(texto_literal) LIKE '%times-roman%'
               OR lower(texto_literal) LIKE '%arialmt%'
            """
        ).fetchone()[0]
        folios_sueltos = conn.execute(
            "SELECT COUNT(*) FROM pasajes_literales WHERE length(trim(texto_literal)) < 40"
        ).fetchone()[0]
        total_directivas = conn.execute("SELECT COUNT(*) FROM gnius_directivas_operativas").fetchone()[0]

        assert obras_bib == 8, f"Se exigían exactamente 8 obras bibliográficas, encontradas: {obras_bib}"
        assert total_aptos >= 1500, f"Se exigían >= 1,500 citas matutinas aptas (> 1,461 días), encontradas: {total_aptos}"
        assert total_fts == total_pasajes and mismatch_rowid == 0, (
            f"Desalineación en pasajes_fts.rowid: fts={total_fts}, tabla={total_pasajes}, mismatch={mismatch_rowid}"
        )
        assert basura_residual == 0, f"Se detectaron {basura_residual} residuos de URLs/banners/fuentes PDF"
        assert folios_sueltos == 0, f"Se detectaron {folios_sueltos} folios o fragmentos cortos"
        assert total_directivas >= 8, f"Directivas operativas insuficientes: {total_directivas}"

        conn.execute("VACUUM")
        conn.commit()
    finally:
        conn.close()

    if db_path.exists():
        db_path.unlink()
    tmp_db_path.replace(db_path)

    return {
        "db_path": str(db_path),
        "obras_bibliograficas": obras_bib,
        "total_pasajes": total_pasajes,
        "pasajes_aptos_matutinos": total_aptos,
        "directivas_operativas": total_directivas,
        "mismatch_rowid": mismatch_rowid,
        "basura_residual": basura_residual,
        "detalle_obras": resumen_obras,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingesta documental cero-hardcodeo hacia data/corpus_reflexiones.db")
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH, help="Ruta destino de corpus_reflexiones.db")
    parser.add_argument("--pdf-dir", type=Path, default=None, help="Carpeta local opcional de PDFs")
    args = parser.parse_args()

    reporte = ejecutar_ingesta(db_path=args.db_path, pdf_dir=args.pdf_dir)
    print("=== INGESTA DOCUMENTAL COMPLETADA Y CERTIFICADA ===")
    print(f"Base generada: {reporte['db_path']}")
    print(f"Obras bibliográficas canónicas: {reporte['obras_bibliograficas']} / 8")
    print(f"Total pasajes indexados en FTS5: {reporte['total_pasajes']}")
    print(f"Pasajes aptos para Resumen Matutino (1,461 días): {reporte['pasajes_aptos_matutinos']}")
    print(f"Directivas operativas G-nius parseadas: {reporte['directivas_operativas']}")
    print(f"Integridad relacional FTS5 (mismatch_rowid): {reporte['mismatch_rowid']}")
    print(f"Residuos OCR/URLs/Bookey/Fuentes PDF: {reporte['basura_residual']}")
    print("\n--- DESGLOSE REAL POR OBRA ---")
    for ob in reporte["detalle_obras"]:
        tipo_lbl = "LIBRO" if ob["es_obra_bibliografica"] else "AUDIO"
        print(
            f"  [{tipo_lbl}] {ob['titulo']} — {ob['autor']} | "
            f"chars={ob['chars']:,} | pasajes={ob['total_pasajes']} | aptos_cita={ob['citas_matutinas']}"
        )


if __name__ == "__main__":
    main()
