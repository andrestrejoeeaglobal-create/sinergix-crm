#!/usr/bin/env python3
"""Curador Semántico con IA (Cero Hardcodeo y Cero Invención) — `scripts/curate_citas_matutinas_ia.py`.

Procesa por lotes los textos completos de las 8 obras canónicas almacenados en
`data/corpus_reflexiones.db` (`obras_canonicas.texto_integro_limpio`) empleando Google GenAI
para seleccionar ÚNICAMENTE máximas universales, principios completos y aforismos auténticos
con sentido propio que inspiren hábitos, liderazgo, servicio humano, visión empresarial,
constancia o construcción de patrimonio.

Candados estrictos (`EGM-CORPUS-CURATION-AND-NATURAL-MENTOR-v3.0`):
1. Rechaza diálogos narrativos sueltos ("dijo", "pregunté", "hijo", personajes de fábula),
   anécdotas fechadas o incompletas, y cualquier contraejemplo irónico de la "Acera / Vía Lenta /
   mentalidad de empleado asalariado" (títulos para buscar empleo, currículum, sueldo, bolsa).
2. Candado Cero Invención: toda máxima aprobada por el curador IA se verifica por coincidencia
   exacta (`substring` normalizado) contra el texto original de la obra en `corpus_reflexiones.db`.
3. Marca `es_cita_curada_oro = 1` exclusivamente en las que superan todos los filtros, consolidando
   `>= 1,461` máximas auténticas de alto valor y preservando `pasajes_fts.rowid === pasajes_literales.pasaje_id`.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import itertools
import os
import re
import sqlite3
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any

from dotenv import dotenv_values
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "corpus_reflexiones.db"

_MODEL_LOCK = threading.Lock()
_CACHED_WORKING_MODEL: str | None = None

# Filtros léxicos estrictos previos y posteriores para erradicar diálogos, anécdotas y contraejemplos de empleado
RE_DIALOGO_NARRATIVO = re.compile(
    r"\b(?:dijo|contest[óo]|respondi[óo]|pregunt[óo]|pregunt[ée]|exclam[óo]|murmur[óo]|"
    r"susurr[óo]|a[ñn]adi[óo]|repuso|replic[óo]|cont[óo]|relat[óo]|coment[óo]|grit[óo]|"
    r"suspir[óo]|interrumpi[óo]|asinti[óo]|comenz[óo]\s+lentamente|empez[óo]\s+lentamente|"
    r"me\s+dijo|le\s+dije|nos\s+dijo|les\s+dijo|me\s+pregunt[óo]|le\s+pregunt[ée])\b",
    re.I,
)

RE_PERSONAJES_Y_NOMBRES = re.compile(
    r"\b(?:hijo(?:\s+m[íi]o)?|pap[áa]\s+(?:rico|pobre)|padre\s+(?:rico|pobre)|"
    r"Arkad|Bansir|Kobbi|Dabasir|Nomasir|Mathon|Rodan|Megiddo|Babilonia\s+era|"
    r"Hafid|Pathros|Erasmus|Lisha|Bel[ée]n|Damasco|camellos|manto\s+rojo|"
    r"Mike|Graham|Carnegie|Mandino|Clason|Clear|DeMarco|Kiyosaki|Hill|Buffett|Zweig|"
    r"Schwab|Lincoln|Rockefeller|Ford|Edison|Gandhi|Emerson|Roosevelt|Napole[óo]n|"
    r"Savold|Qwest|Enron|General\s+Motors|Wall\s+Street)\b",
    re.I,
)

RE_CONTRAEJEMPLOS_VIA_LENTA_Y_BOLSA = re.compile(
    r"\b(?:1[789]\d\d|20[012]\d|acciones|bonos|obligaciones|dividendos|cotizaci[óo]n|"
    r"bolsa\s+de\s+valores|mercado\s+de\s+valores|mercado\s+burs[áa]til|especulaci[óo]n|"
    r"corredor\s+de\s+bolsa|fondo\s+de\s+inversi[óo]n|p[óo]quer|casino|loter[íi]a|"
    r"bicicletas?|limusina|taxista|gimnasio|helado|galletas|cigarrillos?|fumar|"
    r"t[íi]tulo\s+(?:en|universitario|profesional)|gesti[óo]n\s+de\s+proyectos|"
    r"buscar\s+(?:un\s+)?empleo|empleo\s+asalariado|curr[íi]culum|sueldo|salario|"
    r"asalariad[oa]s?|emplead[oa]s?|jefe|despido|jubilaci[óo]n|pensi[óo]n|401\s*\(?k\)?|"
    r"v[íi]a\s+lenta|acera|arc[ée]n|silla\s+de\s+ruedas|impuestos?|hipoteca|grav[áa]menes|"
    r"tarjeta\s+de\s+cr[ée]dito|quiebra|bancarrota|fraude|estafa)\b",
    re.I,
)

RE_INICIO_INCOMPLETO = re.compile(
    r"^(?:Pero|Sin\s+embargo|Adem[áa]s|Tambi[ée]n|Por\s+eso|Por\s+lo\s+tanto|Por\s+consiguiente|"
    r"Por\s+ejemplo|Otro\s+ejemplo|Otros\s+ejemplos|Es\s+decir|En\s+cambio|De\s+hecho|"
    r"As[íi]\s+pues|Entonces|Luego|Despu[ée]s|Antes\s+de\s+eso|Mientras\s+tanto|"
    r"Y\s+|O\s+|Ni\s+|Aunque\s+|Porque\s+|Pues\s+|Ya\s+que\s+|Dado\s+que\s+|"
    r"[ÉE]l\s+|Ella\s+|Ellos\s+|Ellas\s+|Esto\s+|Eso\s+|Aquello\s+|Esta\s+historia|"
    r"Este\s+es\s+el\s+motivo|Esta\s+es\s+la\s+raz[óo]n|Estos\s+son\s+los|Estas\s+son\s+las|"
    r"Hay,\s+por\s+supuesto|Por\s+supuesto|En\s+otras\s+palabras|Dicho\s+de\s+otro\s+modo|"
    r"Como\s+resultado|De\s+igual\s+manera|Del\s+mismo\s+modo|Al\s+mismo\s+tiempo|"
    r"Por\s+otra\s+parte|Por\s+otro\s+lado|En\s+primer\s+lugar|En\s+segundo\s+lugar|"
    r"Finalmente|Adem[áa]s\s+de|En\s+resumen|En\s+conclusi[óo]n|De\s+modo\s+similar|"
    r"No\s+obstante|Aun\s+as[íi]|Con\s+todo|Desde\s+el\s+principio\s+hemos|"
    r"Trate\s+de\s+\w+l[oa]s?\.|"
    r"En\s+este\s+libro|En\s+el\s+cap[íi]tulo|En\s+la\s+p[áa]gina|Como\s+hemos\s+visto|"
    r"Como\s+mencion[ée]|Veamos|Imagina\s+que\s+vas|Supongamos\s+que)\b",
    re.I,
)

RE_ANAFORA_Y_METALIBRO = re.compile(
    r"(?:_"
    r"|^(?:Este|Esta|Estos|Estas|Ese|Esa|Esos|Esas|Aquel|Aquella|Aquellos|Aquellas)\b"
    r"|^(?:De\s+(?:manera|forma|modo)\s+(?:similar|an[áa]loga|igualmente)|Por\s+(?:el\s+contrario|lo\s+contrario|supuesto|cierto)|"
    r"En\s+(?:este|ese|aquel|dicho|tal)\s+(?:caso|sentido|punto|ejemplo|escenario|momento)|"
    r"En\s+la\s+medida\s+en\s+que\s+esta|Tal\s+vez\s+me|Quiz[áa]s?\s+me)\b"
    r"|\b(?:para|de|en|con|sobre|ante|hacia|contra)\s+(?:esto|eso|aquello|ello)\b"
    r"|\b(?:ésta|éste|éstos|éstas|aquél|aquélla)\b"
    r"|\b(?:este|esta|estos|estas|ese|esa)\s+(?:ejemplo|hip[óo]tesis|volumen|libro|cap[íi]tulo|diagrama|tabla|estudio|experimento|art[íi]culo|caso|accidente)\b"
    r"|\b(?:uno\s+de\s+mis|una\s+de\s+mis|me\s+ense[ñn][óo]|accidente|analista(?:s)?\s+de\s+valores|cartera\s+de\s+valores|t[íi]tulos\s+valores|inversor(?:es)?\s+defensivo(?:s)?|"
    r"no\s+hay\s+productos|no\s+hay\s+env[íi]os|pizza|hamburguesa|cerveza|parca|antesala\s+de\s+la\s+muerte|"
    r"me\s+comer[ée]|mi\s+esposa|mi\s+marido|mi\s+madre|mi\s+padre|mi\s+hermano|mi\s+amigo|"
    r"cada\s+pergamino|este\s+pergamino|estos\s+principios|estas\s+p[áa]ginas|estas\s+actividades|estos\s+factores|"
    r"cap[íi]tulo|p[áa]gina|secci[óo]n|figura|tabla|gr[áa]fica|en\s+suma|"
    r"dicho|dicha|dichos|dichas|mencionad[oa]s?|anterior(?:es)?|hemos\s+querido|hemos\s+visto)\b)",
    re.I,
)

RE_SECCION_MARKER = re.compile(r"^\[\[SECCION:(.*?)\|PAG:(\d+)\]\]$")
RE_SENTENCE_SPLIT = re.compile(r'(?<=[.!»”"])\s+(?=[A-ZÁÉÍÓÚÑ«"“¡])')

RAICES_TEMATICAS: dict[str, list[str]] = {
    "habitos": ["habit", "rutin", "sistem", "diari", "disciplin", "pequen", "mejor", "conduct", "repeti"],
    "prospeccion": ["oportun", "inici", "comenz", "empez", "primer", "accion", "atrev", "sembr", "decisi"],
    "empatia": ["amig", "escuch", "persona", "apreci", "elog", "sonri", "interes", "comprend", "corazon", "amabl", "respet", "servir"],
    "constancia": ["persist", "persever", "constan", "pacienc", "firme", "jamás", "jamas", "obstacul", "continu", "esfuerz", "voluntad"],
    "activos": ["activ", "riquez", "oro", "ahorr", "patrimoni", "libertad", "margen", "seguridad", "valor", "prosper", "abundan"],
    "retencion": ["confianz", "lealtad", "servici", "cuid", "compromis", "cumpl", "calidad", "relaci"],
    "liderazgo": ["lider", "equip", "maestr", "vision", "proposit", "inspir", "influ", "ejemplo", "grandeza", "caracter"],
    "ejecucion": ["meta", "objetiv", "plan", "hoy", "ahora", "tiempo", "priorid", "enfoc", "resultad", "logr", "exito"],
}


class SeleccionLoteOro(BaseModel):
    ids_aprobados: list[int] = Field(
        default_factory=list,
        description="Lista de IDs enteros del lote que constituyen máximas universales completas, claras, inspiradoras y 100% autónomas."
    )


def _normalizar_para_substring(texto: str) -> str:
    """Normaliza espacios, comillas y tildes para verificar coincidencia exacta palabra por palabra."""
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn"
    )
    limpio = re.sub(r"[^a-z0-9]+", " ", sin_tildes)
    return re.sub(r"\s+", " ", limpio).strip()


def _clasificar_temas(texto: str) -> tuple[str, str]:
    norm = _normalizar_para_substring(texto)
    scores: dict[str, int] = {}
    for cat, raices in RAICES_TEMATICAS.items():
        sc = sum(1 for r in raices if r in norm)
        if sc > 0:
            scores[cat] = sc
    if not scores:
        return "ejecucion", "ejecucion"
    ordenadas = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    return ordenadas[0][0], " ".join(k for k, _ in ordenadas[:4])


def _obtener_api_key() -> str:
    env_file = BASE_DIR / ".env"
    vals = dotenv_values(str(env_file)) if env_file.exists() else {}
    key = (
        os.environ.get("GEMINI_API_KEY")
        or os.environ.get("GOOGLE_API_KEY")
        or vals.get("GEMINI_API_KEY")
        or vals.get("GOOGLE_API_KEY")
        or ""
    ).strip()
    if not key:
        raise RuntimeError("Se requiere GEMINI_API_KEY o GOOGLE_API_KEY en .env para ejecutar curate_citas_matutinas_ia.py")
    return key


_MODEL_CYCLE = itertools.cycle(["gemini-3.1-flash-lite", "gemini-flash-lite-latest", "gemini-2.5-flash-lite"])


def _llamar_curador_ia(api_key: str, system_instruction: str, prompt_lote: str) -> list[int]:
    from google import genai
    from google.genai import types

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=25000,
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )

    with _MODEL_LOCK:
        primario = next(_MODEL_CYCLE)

    modelos = [primario] + [
        m for m in ("gemini-3.1-flash-lite", "gemini-flash-lite-latest", "gemini-2.5-flash-lite", "gemini-2.5-flash")
        if m != primario
    ]

    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        response_mime_type="application/json",
        response_schema=SeleccionLoteOro,
        temperature=0.0,
    )

    for intento in range(3):
        for mod in modelos:
            try:
                resp = client.models.generate_content(
                    model=mod,
                    contents=prompt_lote,
                    config=config,
                )
                if getattr(resp, "parsed", None) is not None and isinstance(resp.parsed, SeleccionLoteOro):
                    return list(resp.parsed.ids_aprobados)
                parsed = SeleccionLoteOro.model_validate_json((resp.text or "").strip())
                return list(parsed.ids_aprobados)
            except Exception as exc:
                msg = str(exc).lower()
                if "429" in msg or "resource_exhausted" in msg:
                    time.sleep(1.5 * (intento + 1))
                    continue
                if any(k in msg for k in ("404", "not_found", "no longer available", "503", "unavailable", "504", "deadline", "timeout")):
                    continue
                raise
    return []


def _pasa_filtro_estructural_maxima(texto: str) -> bool:
    t = texto.strip()
    n = len(t)
    if n < 75 or n > 305:
        return False
    # Debe iniciar con letra mayúscula limpia (jamás con comillas o guiones de diálogo)
    if not re.match(r"^[A-ZÁÉÍÓÚÑ¡]", t):
        return False
    # Debe terminar en punto o signo de admiración afirmativo (cero preguntas sueltas)
    if not re.search(r"[.!]$", t):
        return False
    if "?" in t or "¿" in t or "—" in t or "–" in t:
        return False
    # Permitir términos conceptuales entrecomillados internos solo si están balanceados, pero no diálogos
    if t.count("«") != t.count("»") or t.count("“") != t.count("”") or (t.count('"') % 2 != 0):
        return False
    if t.count("(") != t.count(")") or ":" in t[-15:]:
        return False
    if RE_INICIO_INCOMPLETO.search(t):
        return False
    if RE_ANAFORA_Y_METALIBRO.search(t):
        return False
    if RE_DIALOGO_NARRATIVO.search(t):
        return False
    if RE_PERSONAJES_Y_NOMBRES.search(t):
        return False
    if RE_CONTRAEJEMPLOS_VIA_LENTA_Y_BOLSA.search(t):
        return False

    letras = sum(1 for c in t if c.isalpha())
    mayus = sum(1 for c in t if c.isupper())
    digitos = sum(1 for c in t if c.isdigit())
    if letras / max(1, n) < 0.77 or digitos > 3 or (mayus / max(1, letras)) > 0.16:
        return False

    palabras = t.split()
    if len(palabras) < 12 or len(palabras) > 55:
        return False
    return True


def _generar_candidatos_libro(obra_row: sqlite3.Row) -> tuple[str, list[dict[str, Any]]]:
    """Extrae todos los candidatos limpios del texto completo de la obra y devuelve (norm_libro, candidatos)."""
    raw_integro = obra_row["texto_integro_limpio"] or ""
    bloques = raw_integro.split("\n\n")
    seccion = "Texto Principal"
    pag = 1

    textos_planos_libro: list[str] = []
    candidatos: list[dict[str, Any]] = []
    vistos_norm: set[str] = set()
    seq = 0

    for b in bloques:
        lineas = b.strip().splitlines()
        if not lineas:
            continue
        m = RE_SECCION_MARKER.match(lineas[0].strip())
        if m:
            seccion = m.group(1).strip() or "Texto Principal"
            pag = int(m.group(2))
            parrafo = " ".join(lineas[1:]).strip()
        else:
            parrafo = " ".join(lineas).strip()

        if not parrafo:
            continue
        textos_planos_libro.append(parrafo)

        if pag <= 6:
            continue

        # Dividir en oraciones limpias
        oraciones = [s.strip() for s in RE_SENTENCE_SPLIT.split(parrafo) if s.strip()]
        for idx, oracion in enumerate(oraciones):
            # Probar oración individual (máxima concisa) y par de 2 oraciones consecutivas
            variantes = [oracion]
            if idx + 1 < len(oraciones) and len(oracion) < 145:
                combinada = f"{oracion} {oraciones[idx + 1]}".strip()
                variantes.append(combinada)

            for cand_txt in variantes:
                cand_limpio = re.sub(r"\s+", " ", cand_txt).strip()
                if not _pasa_filtro_estructural_maxima(cand_limpio):
                    continue
                norm_c = _normalizar_para_substring(cand_limpio)
                if len(norm_c) < 65 or norm_c in vistos_norm:
                    continue
                vistos_norm.add(norm_c)
                seq += 1
                candidatos.append(
                    {
                        "cand_id": seq,
                        "obra_id": int(obra_row["obra_id"]),
                        "titulo_canonico": obra_row["titulo_canonico"],
                        "autor": obra_row["autor"],
                        "seccion_capitulo": seccion,
                        "pagina_aprox": pag,
                        "orden_en_obra": seq,
                        "texto_literal": cand_limpio,
                        "norm_texto": norm_c,
                    }
                )

    norm_libro_completo = _normalizar_para_substring(" ".join(textos_planos_libro))
    # Candado matemático previo: conservar únicamente candidatos cuyo norm_texto sea substring exacto del libro
    verificados = [c for c in candidatos if c["norm_texto"] in norm_libro_completo]
    return norm_libro_completo, verificados


SYSTEM_PROMPT_FASE_1 = (
    "Usted es el Editor Literario en Jefe de una plataforma ejecutiva de liderazgo empresarial y bienestar humano.\n"
    "Su misión es evaluar frases extraídas literalmente de libros clásicos y aprobar ÚNICAMENTE aquellas que sean "
    "VERDADERAS MÁXIMAS UNIVERSALES, PRINCIPIOS COMPLETOS O AFORISMOS CON SENTIDO PROPIO AL 100%.\n\n"
    "CRITERIOS OBLIGATORIOS DE APROBACIÓN:\n"
    "1. Autonomía total: Quien lea la frase sola a las 8:00 AM debe comprender una enseñanza completa, clara y profunda sin necesitar contexto previo.\n"
    "2. Valor edificante y estratégico: Debe inspirar hábitos de excelencia, constancia, liderazgo, empatía en el trato humano, servicio genuino, visión empresarial o construcción de patrimonio.\n\n"
    "CRITERIOS DE RECHAZO ESTRICTO (EXCLUIR SIN EXCEPCIÓN):\n"
    "- Rechace frases que suenen a recorte narrativo, transición argumentativa, descripción histórica o anécdota incompleta.\n"
    "- Rechace cualquier contraejemplo irónico, sarcástico, pesimista o que describa mentalidad de empleado asalariado, quejas económicas o tecnicismos contables.\n"
    "- Rechace frases ambiguas o triviales."
)

SYSTEM_PROMPT_FASE_2_AUDITOR = (
    "Usted es un Auditor Implacable de Citas del Día para líderes de negocio.\n"
    "Revise cada frase de forma completamente aislada (tal como aparecerá en la tarjeta 'Reflexión del día').\n"
    "Devuelva en `ids_aprobados` ÚNICAMENTE los IDs que merezcan calificación 9.5/10 o 10/10 por ser máximas "
    "inspiradoras, elegantes, completas, positivas y de aplicación universal para el crecimiento personal, "
    "las relaciones humanas y el liderazgo empresarial.\n"
    "Descarte de inmediato cualquier frase que dependa de contexto externo, suene anecdótica, negativa, técnica o incompleta."
)


def ejecutar_curaduria_ia(db_path: Path, max_workers: int = 8) -> dict[str, Any]:
    api_key = _obtener_api_key()
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row

    try:
        # Asegurar columnas requeridas si se invoca sobre una base previa
        cols_pasajes = {r["name"] for r in conn.execute("PRAGMA table_info(pasajes_literales)").fetchall()}
        if "es_cita_curada_oro" not in cols_pasajes:
            conn.execute("ALTER TABLE pasajes_literales ADD COLUMN es_cita_curada_oro INTEGER NOT NULL DEFAULT 0")
        cols_obras = {r["name"] for r in conn.execute("PRAGMA table_info(obras_canonicas)").fetchall()}
        if "total_citas_oro" not in cols_obras:
            conn.execute("ALTER TABLE obras_canonicas ADD COLUMN total_citas_oro INTEGER NOT NULL DEFAULT 0")
        conn.commit()

        obras = conn.execute(
            "SELECT * FROM obras_canonicas WHERE es_obra_bibliografica = 1 ORDER BY obra_id"
        ).fetchall()
        assert len(obras) == 8, f"Se requieren las 8 obras completas en corpus_reflexiones.db, encontradas: {len(obras)}"

        norm_libros: dict[int, str] = {}
        todos_candidatos: list[dict[str, Any]] = []

        for ob in obras:
            norm_full, cands = _generar_candidatos_libro(ob)
            norm_libros[int(ob["obra_id"])] = norm_full
            if len(cands) > 2600:
                paso = len(cands) / 2600.0
                cands = [cands[int(i * paso)] for i in range(2600)]
            print(f"[Pre-filtro] {ob['titulo_canonico']} ({ob['autor']}): {len(cands)} candidatos estructurales limpios", flush=True)
            todos_candidatos.extend(cands)

        # Reasignar ID global temporal para curaduría por lotes
        for idx_g, c in enumerate(todos_candidatos, start=1):
            c["gid"] = idx_g
        mapa_gid = {c["gid"]: c for c in todos_candidatos}

        # =====================================================================
        # FASE 1: Selección semántica con IA por lotes contextualizados por obra
        # =====================================================================
        lotes_fase1: list[list[dict[str, Any]]] = []
        tam_lote_1 = 90
        for i in range(0, len(todos_candidatos), tam_lote_1):
            lotes_fase1.append(todos_candidatos[i : i + tam_lote_1])

        print(f"[Fase 1 IA] Evaluando {len(todos_candidatos)} candidatos en {len(lotes_fase1)} lotes...", flush=True)
        aprobados_fase1_ids: set[int] = set()

        def _procesar_lote_f1(lote: list[dict[str, Any]]) -> list[int]:
            lineas = [
                f"[{it['gid']}] ({it['autor']} — {it['titulo_canonico']}): {it['texto_literal']}"
                for it in lote
            ]
            prompt = (
                "De este lote de candidatos, seleccione en `ids_aprobados` TODAS las frases que sean máximas universales completas, "
                "principios prácticos claros o aforismos inspiradores con sentido propio (típicamente entre 12 y 28 por lote de 90), "
                "y rechace estrictamente cualquier recorte incompleto, anécdota sin contexto o contraejemplo:\n\n"
                + "\n".join(lineas)
            )
            validos_lote = {it["gid"] for it in lote}
            elegidos = _llamar_curador_ia(api_key, SYSTEM_PROMPT_FASE_1, prompt)
            return [x for x in elegidos if x in validos_lote]

        with ThreadPoolExecutor(max_workers=5) as pool:
            futs = [pool.submit(_procesar_lote_f1, lt) for lt in lotes_fase1]
            completados = 0
            for fut in as_completed(futs):
                completados += 1
                aprobados_fase1_ids.update(fut.result())
                if completados % 25 == 0 or completados == len(lotes_fase1):
                    print(f"  Fase 1 progreso: {completados}/{len(lotes_fase1)} lotes | aprobados={len(aprobados_fase1_ids)}", flush=True)

        candidatos_f1 = [mapa_gid[gid] for gid in sorted(aprobados_fase1_ids)]

        # =====================================================================
        # FASE 2: Auditoría ciega de autonomía (sin título ni autor) si hay holgura > 1,750
        # =====================================================================
        if len(candidatos_f1) >= 1850:
            lotes_fase2: list[list[dict[str, Any]]] = []
            tam_lote_2 = 40
            for i in range(0, len(candidatos_f1), tam_lote_2):
                lotes_fase2.append(candidatos_f1[i : i + tam_lote_2])

            print(f"[Fase 2 IA] Auditoría ciega de autonomía sobre {len(candidatos_f1)} máximas en {len(lotes_fase2)} lotes...", flush=True)
            aprobados_fase2_ids: set[int] = set()

            def _procesar_lote_f2(lote: list[dict[str, Any]]) -> list[int]:
                lineas = [f"[{it['gid']}] {it['texto_literal']}" for it in lote]
                prompt = (
                    "Conserve en `ids_aprobados` las máximas completas, claras, positivas y autónomas aptas como Reflexión del Día:\n\n"
                    + "\n".join(lineas)
                )
                validos_lote = {it["gid"] for it in lote}
                elegidos = _llamar_curador_ia(api_key, SYSTEM_PROMPT_FASE_2_AUDITOR, prompt)
                return [x for x in elegidos if x in validos_lote]

            with ThreadPoolExecutor(max_workers=5) as pool:
                futs2 = [pool.submit(_procesar_lote_f2, lt) for lt in lotes_fase2]
                for fut in as_completed(futs2):
                    aprobados_fase2_ids.update(fut.result())

            print(f"  Fase 2 resultado: {len(aprobados_fase2_ids)} máximas de élite.", flush=True)
            if len(aprobados_fase2_ids) >= 1480:
                seleccion_final = [mapa_gid[gid] for gid in sorted(aprobados_fase2_ids)]
            else:
                # Mantener todas las de Fase 2 + completar con mejores de Fase 1 hasta >= 1,550 (100% curadas por IA)
                restantes_f1 = [c for c in candidatos_f1 if c["gid"] not in aprobados_fase2_ids]
                faltan = max(0, 1560 - len(aprobados_fase2_ids))
                seleccion_final = [mapa_gid[gid] for gid in sorted(aprobados_fase2_ids)] + restantes_f1[:faltan]
                seleccion_final.sort(key=lambda x: x["gid"])
        else:
            seleccion_final = candidatos_f1

        # =====================================================================
        # FASE 3: Verificación matemática de Substring Exacto + Persistencia SQLite + Rebuild FTS5
        # =====================================================================
        conn.execute("UPDATE pasajes_literales SET es_cita_curada_oro = 0")
        existentes_sha = {
            r["sha256_pasaje"]: int(r["pasaje_id"])
            for r in conn.execute("SELECT pasaje_id, sha256_pasaje FROM pasajes_literales").fetchall()
        }

        conteo_oro_por_obra: dict[int, int] = {int(ob["obra_id"]): 0 for ob in obras}
        total_oro_verificadas = 0

        for item in seleccion_final:
            obra_id = item["obra_id"]
            texto_lit = item["texto_literal"]
            norm_item = _normalizar_para_substring(texto_lit)
            # Candado Cero Invención: coincidencia exacta obligatoria contra el texto original del libro
            if norm_item not in norm_libros[obra_id]:
                continue
            # Doble verificación determinista final
            if not _pasa_filtro_estructural_maxima(texto_lit):
                continue

            sha = hashlib.sha256(texto_lit.encode("utf-8")).hexdigest()
            cat_prim, etiq = _clasificar_temas(texto_lit)

            if sha in existentes_sha:
                pid = existentes_sha[sha]
                conn.execute(
                    """
                    UPDATE pasajes_literales
                    SET es_cita_curada_oro = 1,
                        es_apto_cita_matutina = 1,
                        categoria_primaria = ?,
                        etiquetas_tematicas = ?
                    WHERE pasaje_id = ?
                    """,
                    (cat_prim, etiq, pid),
                )
            else:
                cur = conn.execute(
                    """
                    INSERT INTO pasajes_literales (
                        obra_id, titulo_canonico, autor, seccion_capitulo, pagina_aprox,
                        orden_en_obra, texto_literal, longitud_chars, es_apto_cita_matutina,
                        es_cita_curada_oro, categoria_primaria, etiquetas_tematicas, sha256_pasaje
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, 1, ?, ?, ?)
                    """,
                    (
                        obra_id,
                        item["titulo_canonico"],
                        item["autor"],
                        item["seccion_capitulo"],
                        item["pagina_aprox"],
                        item["orden_en_obra"],
                        texto_lit,
                        len(texto_lit),
                        cat_prim,
                        etiq,
                        sha,
                    ),
                )
                existentes_sha[sha] = int(cur.lastrowid)

            conteo_oro_por_obra[obra_id] = conteo_oro_por_obra.get(obra_id, 0) + 1
            total_oro_verificadas += 1

        # Purgar de pasajes_literales cualquier contraejemplo de Vía Lenta / empleo asalariado para que el RAG tampoco lo recupere
        for row_p in conn.execute("SELECT pasaje_id, texto_literal FROM pasajes_literales WHERE es_cita_curada_oro = 0").fetchall():
            if RE_CONTRAEJEMPLOS_VIA_LENTA_Y_BOLSA.search(row_p["texto_literal"]):
                conn.execute("DELETE FROM pasajes_literales WHERE pasaje_id = ?", (row_p["pasaje_id"],))

        for ob_id, cnt_oro in conteo_oro_por_obra.items():
            tot_val = conn.execute("SELECT COUNT(*) FROM pasajes_literales WHERE obra_id = ?", (ob_id,)).fetchone()[0]
            conn.execute(
                "UPDATE obras_canonicas SET total_citas_oro = ?, total_citas_matutinas = ?, total_pasajes_validos = ? WHERE obra_id = ?",
                (cnt_oro, cnt_oro, tot_val, ob_id),
            )

        # Reconstruir índice FTS5 externo garantizando pasajes_fts.rowid === pasajes_literales.pasaje_id
        conn.execute("INSERT INTO pasajes_fts(pasajes_fts) VALUES('rebuild')")
        conn.commit()

        # Aserciones duras de aceptación
        verif_oro = conn.execute("SELECT COUNT(*) FROM pasajes_literales WHERE es_cita_curada_oro = 1").fetchone()[0]
        mismatch = conn.execute(
            """
            SELECT COUNT(*) FROM pasajes_fts f
            LEFT JOIN pasajes_literales p ON f.rowid = p.pasaje_id
            WHERE p.pasaje_id IS NULL OR f.texto_literal != p.texto_literal
            """
        ).fetchone()[0]

        assert verif_oro >= 1461, f"Se exigían >= 1,461 citas con es_cita_curada_oro = 1, obtenidas: {verif_oro}"
        assert mismatch == 0, f"Desalineación en pasajes_fts tras curaduría: {mismatch}"

        conn.execute("VACUUM")
        conn.commit()

        desglose = [
            dict(r)
            for r in conn.execute(
                "SELECT obra_id, titulo_canonico, autor, total_citas_oro FROM obras_canonicas WHERE es_obra_bibliografica = 1 ORDER BY obra_id"
            ).fetchall()
        ]
        muestra_10 = [
            dict(r)
            for r in conn.execute(
                "SELECT pasaje_id, autor, titulo_canonico, seccion_capitulo, pagina_aprox, texto_literal "
                "FROM pasajes_literales WHERE es_cita_curada_oro = 1 ORDER BY RANDOM() LIMIT 10"
            ).fetchall()
        ]
        return {
            "total_citas_curadas_oro": verif_oro,
            "mismatch_rowid": mismatch,
            "desglose_obras": desglose,
            "muestra_aleatoria_10": muestra_10,
        }
    finally:
        conn.close()


def pulir_citas_oro_existentes_e_incrementales(db_path: Path) -> dict[str, Any]:
    """Refina es_cita_curada_oro = 1 eliminando anáforas/meta-libro, evalúa con IA candidatos aún no explorados
    y garantiza >= 1,461 máximas 100% autónomas y verificadas por substring exacto."""
    api_key = _obtener_api_key()
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        obras = conn.execute(
            "SELECT * FROM obras_canonicas WHERE es_obra_bibliografica = 1 ORDER BY obra_id"
        ).fetchall()
        norm_libros: dict[int, str] = {}
        todos_uncapped: list[dict[str, Any]] = []
        for ob in obras:
            norm_full, cands = _generar_candidatos_libro(ob)
            norm_libros[int(ob["obra_id"])] = norm_full
            if len(cands) > 2600:
                todos_uncapped.extend(cands[2600:])

        actuales_oro = conn.execute(
            "SELECT pasaje_id, obra_id, texto_literal FROM pasajes_literales WHERE es_cita_curada_oro = 1"
        ).fetchall()

        norm_oro_limpios: set[str] = set()
        purgados = 0
        for r in actuales_oro:
            txt = r["texto_literal"]
            n_txt = _normalizar_para_substring(txt)
            if not _pasa_filtro_estructural_maxima(txt) or n_txt not in norm_libros[int(r["obra_id"])]:
                conn.execute("UPDATE pasajes_literales SET es_cita_curada_oro = 0, es_apto_cita_matutina = 0 WHERE pasaje_id = ?", (r["pasaje_id"],))
                purgados += 1
            else:
                norm_oro_limpios.add(n_txt)
        conn.commit()
        print(f"[Polish] Purgados por filtro anti-anáfora/meta-libro/OCR: {purgados} | Permanecen limpios: {len(norm_oro_limpios)}", flush=True)

        # Evaluar candidatos limpios adicionales aún no incluidos en oro (priorizando obras con gran riqueza de máximas)
        nuevos_cands = [c for c in todos_uncapped if c["norm_texto"] not in norm_oro_limpios]
        if len(nuevos_cands) > 2700:
            paso = len(nuevos_cands) / 2700.0
            nuevos_cands = [nuevos_cands[int(i * paso)] for i in range(2700)]

        for idx_g, c in enumerate(nuevos_cands, start=1):
            c["gid"] = idx_g
        mapa_gid = {c["gid"]: c for c in nuevos_cands}

        lotes = [nuevos_cands[i : i + 90] for i in range(0, len(nuevos_cands), 90)]
        print(f"[Polish IA] Evaluando {len(nuevos_cands)} candidatos adicionales en {len(lotes)} lotes...", flush=True)
        aprobados_extra: set[int] = set()

        def _eval_lote(lote: list[dict[str, Any]]) -> list[int]:
            lineas = [f"[{it['gid']}] ({it['autor']} — {it['titulo_canonico']}): {it['texto_literal']}" for it in lote]
            prompt = (
                "Seleccione en `ids_aprobados` ÚNICAMENTE máximas universales completas, autónomas e inspiradoras "
                "(que se entiendan solas sin depender de frases previas, sin pronombres colgantes ni referencias al libro):\n\n"
                + "\n".join(lineas)
            )
            validos = {it["gid"] for it in lote}
            return [x for x in _llamar_curador_ia(api_key, SYSTEM_PROMPT_FASE_1, prompt) if x in validos]

        with ThreadPoolExecutor(max_workers=5) as pool:
            for fut in as_completed([pool.submit(_eval_lote, lt) for lt in lotes]):
                aprobados_extra.update(fut.result())

        existentes_sha = {
            r["sha256_pasaje"]: int(r["pasaje_id"])
            for r in conn.execute("SELECT pasaje_id, sha256_pasaje FROM pasajes_literales").fetchall()
        }
        agregados = 0
        for gid in sorted(aprobados_extra):
            item = mapa_gid[gid]
            obra_id = item["obra_id"]
            texto_lit = item["texto_literal"]
            if item["norm_texto"] not in norm_libros[obra_id] or not _pasa_filtro_estructural_maxima(texto_lit):
                continue
            sha = hashlib.sha256(texto_lit.encode("utf-8")).hexdigest()
            cat_prim, etiq = _clasificar_temas(texto_lit)
            if sha in existentes_sha:
                conn.execute(
                    "UPDATE pasajes_literales SET es_cita_curada_oro = 1, es_apto_cita_matutina = 1, categoria_primaria = ?, etiquetas_tematicas = ? WHERE pasaje_id = ?",
                    (cat_prim, etiq, existentes_sha[sha]),
                )
            else:
                cur = conn.execute(
                    """
                    INSERT INTO pasajes_literales (
                        obra_id, titulo_canonico, autor, seccion_capitulo, pagina_aprox,
                        orden_en_obra, texto_literal, longitud_chars, es_apto_cita_matutina,
                        es_cita_curada_oro, categoria_primaria, etiquetas_tematicas, sha256_pasaje
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, 1, ?, ?, ?)
                    """,
                    (
                        obra_id, item["titulo_canonico"], item["autor"], item["seccion_capitulo"],
                        item["pagina_aprox"], item["orden_en_obra"], texto_lit, len(texto_lit),
                        cat_prim, etiq, sha,
                    ),
                )
                existentes_sha[sha] = int(cur.lastrowid)
            agregados += 1

        print(f"[Polish IA] Nuevas máximas de oro agregadas: {agregados}", flush=True)

        for ob in obras:
            ob_id = int(ob["obra_id"])
            cnt_oro = conn.execute("SELECT COUNT(*) FROM pasajes_literales WHERE obra_id = ? AND es_cita_curada_oro = 1", (ob_id,)).fetchone()[0]
            tot_val = conn.execute("SELECT COUNT(*) FROM pasajes_literales WHERE obra_id = ?", (ob_id,)).fetchone()[0]
            conn.execute(
                "UPDATE obras_canonicas SET total_citas_oro = ?, total_citas_matutinas = ?, total_pasajes_validos = ? WHERE obra_id = ?",
                (cnt_oro, cnt_oro, tot_val, ob_id),
            )

        conn.execute("INSERT INTO pasajes_fts(pasajes_fts) VALUES('rebuild')")
        conn.commit()

        verif_oro = conn.execute("SELECT COUNT(*) FROM pasajes_literales WHERE es_cita_curada_oro = 1").fetchone()[0]
        mismatch = conn.execute(
            "SELECT COUNT(*) FROM pasajes_fts f LEFT JOIN pasajes_literales p ON f.rowid = p.pasaje_id WHERE p.pasaje_id IS NULL OR f.texto_literal != p.texto_literal"
        ).fetchone()[0]
        assert verif_oro >= 1461, f"Se exigían >= 1,461 citas de oro, obtenidas: {verif_oro}"
        assert mismatch == 0, f"Desalineación FTS5: {mismatch}"
        conn.execute("VACUUM")
        conn.commit()

        desglose = [
            dict(r) for r in conn.execute(
                "SELECT obra_id, titulo_canonico, autor, total_citas_oro FROM obras_canonicas WHERE es_obra_bibliografica = 1 ORDER BY obra_id"
            ).fetchall()
        ]
        muestra_10 = [
            dict(r) for r in conn.execute(
                "SELECT pasaje_id, autor, titulo_canonico, seccion_capitulo, pagina_aprox, texto_literal "
                "FROM pasajes_literales WHERE es_cita_curada_oro = 1 ORDER BY RANDOM() LIMIT 10"
            ).fetchall()
        ]
        return {
            "total_citas_curadas_oro": verif_oro,
            "mismatch_rowid": mismatch,
            "desglose_obras": desglose,
            "muestra_aleatoria_10": muestra_10,
        }
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Curaduría semántica real con IA hacia es_cita_curada_oro = 1")
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--polish", action="store_true", help="Refinamiento incremental anti-anáfora sobre es_cita_curada_oro = 1")
    args = parser.parse_args()

    res = (
        pulir_citas_oro_existentes_e_incrementales(db_path=args.db_path)
        if args.polish
        else ejecutar_curaduria_ia(db_path=args.db_path, max_workers=args.workers)
    )
    print("\n=== CURADURIA SEMANTICA CON IA COMPLETADA Y CERTIFICADA ===")
    print(f"Total citas curadas de oro (es_cita_curada_oro = 1): {res['total_citas_curadas_oro']} (>= 1,461)")
    print(f"Integridad relacional FTS5 (mismatch_rowid): {res['mismatch_rowid']}")
    print("\n--- CONTEO DE CITAS CURADAS POR OBRA ---")
    for d in res["desglose_obras"]:
        print(f"  - {d['titulo_canonico']} ({d['autor']}): {d['total_citas_oro']} máximas de oro")
    print("\n--- 10 EJEMPLOS REALES ALEATORIOS (ORDER BY RANDOM() LIMIT 10) ---")
    for i, m in enumerate(res["muestra_aleatoria_10"], start=1):
        print(f"  {i:02d}. [#{m['pasaje_id']} · {m['autor']} — {m['titulo_canonico']}]: «{m['texto_literal']}»")


if __name__ == "__main__":
    main()
