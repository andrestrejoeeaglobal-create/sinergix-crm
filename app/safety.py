"""SafetyEngine COFEPRIS & Meta Opt-In Guard — middleware de inmunidad normativa para todo mensaje saliente.

Separa estrictamente los dos registros lingüísticos institucionales:
- Plataforma y Asistente hacia el Sherpa: registro ejecutivo respetuoso en 'usted'.
- Guiones de WhatsApp del Sherpa hacia sus contactos cercanos: registro humano, cálido y natural en 'tú'
  (salvo solicitud explícita de trato formal), bloqueando fórmulas acartonadas de spam corporativo.
"""
import re
from typing import Any

# (patrón, severidad, categoría, sustitución segura)
REGLAS = [
    (re.compile(r"\bcura(?:r|s|n)?\b", re.I), "alta", "atribución terapéutica", "apoya el bienestar"),
    (
        re.compile(
            r"\b(?:tratamiento[s]?|trata(?:r|s|n)?\s+(?:la|el|las|los|su|sus|una|un)?\s*"
            r"(?:enfermedad(?:es)?|padecimiento[s]?|diabetes|hipertensi[óo]n|artritis|c[áa]ncer|colesterol|s[íi]ntoma[s]?))\b",
            re.I,
        ),
        "alta",
        "vocabulario clínico",
        "acompaña el proceso de bienestar",
    ),
    (re.compile(r"\bpaciente[s]?\b", re.I), "alta", "vocabulario clínico", "Ascendens"),
    (re.compile(r"\bascendans?\b", re.I), "media", "nomenclatura institucional", "Ascendens"),
    (re.compile(r"\bconsultas?\s+cl[ií]nicas?\b", re.I), "alta", "vocabulario clínico", "Estudio de Edad Metabólica"),
    (re.compile(r"\benfermedad(?:es)?\b", re.I), "alta", "mención de enfermedad", "desafío de bienestar"),
    (re.compile(r"\bdiagnóstic[oa]s?\b", re.I), "alta", "vocabulario clínico", "evaluación de bienestar"),
    (re.compile(r"\breceta[s]?\b", re.I), "alta", "vocabulario clínico", "plan nutricional"),
    (re.compile(r"\bquema(?:r|s|n)?\s+(la\s+)?grasa\b", re.I), "alta", "promesa de pérdida", "apoya la composición corporal"),
    (re.compile(r"\b(?:pierde|baja|adelgaz)\w*\s+(de\s+)?(peso|kilos)\b", re.I), "alta", "promesa de pérdida", "apoya sus metas de bienestar"),
    (re.compile(r"\belimina\w*\b", re.I), "media", "resultado garantizado", "se reduce"),
    (re.compile(r"\bgarantizamos?\b", re.I), "alta", "garantía de resultados", "buscamos que"),
    (re.compile(r"\b100%\s+(eficaz|garantizado|seguro)\b", re.I), "alta", "garantía de resultados", "con constancia y seguimiento"),
    (re.compile(r"\bdiabetes|hipertensión|cáncer|cancer|colesterol\b", re.I), "alta", "mención de enfermedad", "condición de bienestar"),
    (re.compile(r"\bantes\s+y\s+después\b", re.I), "media", "imagen antes/después", "comparativa de indicadores personales"),
    (re.compile(r"\bdesaparec\w+\b", re.I), "media", "resultado garantizado", "se reduce"),
]

REGLAS_ANTISPAM_WHATSAPP_TU = [
    (re.compile(r"^\s*¡?Estimad[oa](?:\([oa]\))?[,:\s]+", re.I), "¡Hola! "),
    (re.compile(r"\bespero\s+(?:que\s+)?se\s+encuentre\s+(?:muy\s+)?bien\b", re.I), "¿cómo has estado?"),
    (re.compile(r"\ble\s+escribo\s+porque\s+he\s+iniciado\s+una\s+nueva\s+etapa\s+profesional\b", re.I), "me acordé de ti y quise saludarte"),
    (re.compile(r"\bhe\s+iniciado\s+una\s+nueva\s+etapa\s+profesional\b", re.I), "estoy impulsando un proyecto enfocado en bienestar y energía diaria"),
    (re.compile(r"\bmetodolog[íi]a\s+de\s+optimizaci[óo]n\s+metab[óo]lica\b", re.I), "experiencia de bienestar integral"),
]

RE_FIRMA_ARTIFICIAL_FINAL = re.compile(r"\s+[—–]\s*[A-ZÁÉÍÓÚÑa-záéíóúñ][A-ZÁÉÍÓÚÑa-záéíóúñ.\s]{1,40}\s*$")
RE_DISCORDANCIA_SESION_DIGITAL = re.compile(
    r"\b(?:en\s+nuestro|en\s+el|nuestro)\s+(Sesión\s+Ejecutiva\s+Digital|Sesion\s+Ejecutiva\s+Digital)\b",
    re.I,
)


def validate(texto: str) -> dict:
    """Audita un texto bajo normas COFEPRIS / Gobernanza G-nius. Devuelve {ok, hallazgos, texto_seguro}."""
    hallazgos = []
    texto_seguro = texto
    for patron, severidad, categoria, sustituto in REGLAS:
        m = patron.search(texto_seguro)
        if m:
            hallazgos.append({"termino": m.group(0), "severidad": severidad, "categoria": categoria})
            texto_seguro = patron.sub(sustituto, texto_seguro)
    return {"ok": not hallazgos, "hallazgos": hallazgos, "texto_seguro": texto_seguro}


def validate_guion_whatsapp_contacto(texto: str, formal_usted: bool = False) -> dict:
    """Valida bajo COFEPRIS, corrige discordancias de modalidad/firma artificial y asegura naturalidad en 'tú' o 'usted'."""
    base = validate(texto)
    limpio = base["texto_seguro"]
    hallazgos = list(base["hallazgos"])

    # Sanitizar discordancia gramatical femenina en Sesión Ejecutiva Digital y firmas artificiales con raya '—'
    if RE_DISCORDANCIA_SESION_DIGITAL.search(limpio):
        limpio = RE_DISCORDANCIA_SESION_DIGITAL.sub("una breve Sesión Ejecutiva Digital", limpio)
    if RE_FIRMA_ARTIFICIAL_FINAL.search(limpio):
        limpio = RE_FIRMA_ARTIFICIAL_FINAL.sub("", limpio)

    if not formal_usted:
        for pat, rep in REGLAS_ANTISPAM_WHATSAPP_TU:
            m = pat.search(limpio)
            if m:
                hallazgos.append({"termino": m.group(0), "severidad": "media", "categoria": "tono_corporativo_acartonado"})
                limpio = pat.sub(rep, limpio)

    limpio = re.sub(r"\s{2,}", " ", limpio).strip()
    return {"ok": not hallazgos, "hallazgos": hallazgos, "texto_seguro": limpio}


def assert_seguro(texto: str) -> str:
    """Devuelve el texto seguro o lanza ValueError si tiene hallazgos de severidad alta."""
    r = validate(texto)
    altas = [h for h in r["hallazgos"] if h["severidad"] == "alta"]
    if altas:
        raise ValueError(f"Mensaje bloqueado por SafetyEngine: {altas}")
    return r["texto_seguro"]


def validar_optin_whatsapp(lead_dict_o_obj: Any) -> bool:
    """Valida que el prospecto cuente con consentimiento explícito de WhatsApp (Enmienda 3)."""
    if isinstance(lead_dict_o_obj, dict):
        optin = lead_dict_o_obj.get("consentimiento_whatsapp")
        if optin is None:
            optin = lead_dict_o_obj.get("optin_whatsapp", False)
    else:
        optin = getattr(lead_dict_o_obj, "consentimiento_whatsapp", None)
        if optin is None:
            optin = getattr(lead_dict_o_obj, "optin_whatsapp", False)

    if not optin:
        raise ValueError("Envío de WhatsApp bloqueado: El prospecto no cuenta con consentimiento explícito (opt-in registrado).")

    return True
