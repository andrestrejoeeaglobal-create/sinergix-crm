"""Primitivas Canónicas de Identidad Dual Omnicanal («Nombre cercano» + «Nombre completo»)
y Enlace Nativo de WhatsApp sin Teléfono Obligatorio (`SNX-DUAL-NAME-IDENTITY-AND-ZERO-RESET-v105`).
"""
from __future__ import annotations

import re
import unicodedata
from urllib.parse import quote

TITULOS_PREFIJO_RE = re.compile(
    r"^(?:(?:Lic|Dr|Dra|Ing|Mtro|Mtra|Prof|Profa|Sr|Sra|Srita|Arq|C\.P|Q\.F\.B|M\.C)\.?\s+)+",
    re.I,
)

TIENE_TITULO_INICIAL_RE = re.compile(
    r"^(?:Lic|Dr|Dra|Ing|Mtro|Mtra|Prof|Profa|Sr|Sra|Srita|Arq|C\.P|Q\.F\.B|M\.C)\.?\b",
    re.I,
)


def limpiar_espacios_nombre(valor: str | None) -> str:
    """Colapsa espacios múltiples y recorta extremos."""
    if not valor:
        return ""
    return " ".join(str(valor).strip().split())


def derivar_nombre_cercano(nombre_completo: str | None) -> str:
    """Deriva automáticamente el primer nombre propio ignorando títulos honoríficos/profesionales."""
    limpio = limpiar_espacios_nombre(nombre_completo)
    if not limpio:
        return ""
    sin_titulo = TITULOS_PREFIJO_RE.sub("", limpio).strip()
    base = sin_titulo if sin_titulo else limpio
    partes = base.split()
    return partes[0] if partes else ""


def resolver_identidad_dual(
    nombre: str | None = None,
    nombre_cercano: str | None = None,
    nombre_completo: str | None = None,
) -> tuple[str, str]:
    """Resuelve (nombre_completo_canonico, nombre_cercano_canonico) manteniendo retrocompatibilidad total."""
    nc = limpiar_espacios_nombre(nombre_cercano)
    ncomp = limpiar_espacios_nombre(nombre_completo) or limpiar_espacios_nombre(nombre)

    if not ncomp and nc:
        ncomp = nc
    if not nc and ncomp:
        nc = derivar_nombre_cercano(ncomp) or ncomp

    return ncomp, nc


def normalizar_clave_nombre_completo(nombre_completo: str | None) -> str:
    """Normaliza nombre completo (casefold + sin diacríticos + espacios colapsados) para deduplicación."""
    limpio = limpiar_espacios_nombre(nombre_completo)
    if not limpio:
        return ""
    sin_acentos = "".join(
        ch for ch in unicodedata.normalize("NFD", limpio) if unicodedata.category(ch) != "Mn"
    )
    return " ".join(sin_acentos.casefold().split())


def validar_y_normalizar_telefono_opcional(
    telefono: str | None,
    preservar_prefijo_mas: bool = True,
) -> tuple[str | None, str]:
    """Valida teléfono opcional:
    - Si es None o cadena vacía: retorna (None, '') para coexistencia limpia en SQLite UNIQUE sin IntegrityError.
    - Si se informa: exige exactamente 10 dígitos nacionales (aceptando prefijo +52 o +521) y retorna (tel_persistido, nac10).
    """
    if telefono is None:
        return None, ""
    raw = str(telefono).strip()
    if not raw:
        return None, ""

    digitos = re.sub(r"\D", "", raw)
    if len(digitos) == 13 and digitos.startswith("521"):
        nac10 = digitos[3:]
    elif len(digitos) == 12 and digitos.startswith("52"):
        nac10 = digitos[2:]
    elif len(digitos) == 10:
        nac10 = digitos
    else:
        raise ValueError("El teléfono opcional debe contener exactamente 10 dígitos.")

    if preservar_prefijo_mas and raw.startswith("+"):
        persistido = "+" + digitos
    else:
        persistido = f"+52{nac10}"
    return persistido, nac10


def formatear_vocativo_contacto(
    nombre_cercano: str | None,
    nombre_completo: str | None = None,
    trato_formal: bool = False,
) -> str:
    """Devuelve el vocativo limpio para el guion de WhatsApp:
    - Siempre usa `nombre_cercano` (nunca el nombre legal completo con apellidos).
    - Si `nombre_cercano` ya incluye título ('Dr. Edgar', 'Lic. Laura'), lo preserva sin duplicar vocativos.
    """
    nc = limpiar_espacios_nombre(nombre_cercano)
    if nc:
        nc = re.sub(r"^(?:estimad[oa](?:\(a\))?\s+)+", "", nc, flags=re.I).strip()
    if not nc and nombre_completo:
        nc = derivar_nombre_cercano(nombre_completo)

    if not nc:
        return "estimado(a)" if trato_formal else "hola"

    return nc


def construir_enlace_whatsapp(telefono: str | None, texto: str = "") -> str:
    """Construye la URL nativa de WhatsApp:
    - Con teléfono de 10 dígitos: https://wa.me/52{nac10}?text={quote(texto)}
    - Sin teléfono (None): https://api.whatsapp.com/send?text={quote(texto)}
    """
    raw_tel = str(telefono or "").strip()
    digitos = re.sub(r"\D", "", raw_tel)
    nac10 = digitos[-10:] if len(digitos) >= 10 else ""

    if len(nac10) == 10:
        wa_dest = raw_tel.lstrip("+") if raw_tel.startswith("+") else f"52{nac10}"
        if texto:
            return f"https://wa.me/{wa_dest}?text={quote(texto)}"
        return f"https://wa.me/{wa_dest}"

    if texto:
        return f"https://api.whatsapp.com/send?text={quote(texto)}"
    return "https://api.whatsapp.com/send"
