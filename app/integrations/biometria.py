"""Adaptador Conductual Sanitizado hacia EcoSinergix / Sinergix Salud (NOM-004 Compliant).

Cero telemetría clínica cruda en el CRM comercial: únicamente estado de sincronización,
tendencia sintética de Ritmo Vital y porcentaje de adherencia conductual del Sprint 28.
"""
import logging
import random
from datetime import datetime, timezone

import httpx

from ..config import settings

log = logging.getLogger("sinergix.biometria")

_RNG = random.Random(42)


def registrar_ascendens(ascendens_id: str, perfil: dict) -> dict:
    """Registra el vínculo conductual sanitizado del Ascendens con EcoSinergix."""
    if not settings.biometria_url:
        log.info("[MOCK EcoSinergix] vínculo conductual creado para %s", ascendens_id)
        return {"ok": True, "mock": True, "ascendens_id": ascendens_id}
    resp = httpx.post(
        f"{settings.biometria_url}/ascendens",
        headers={"Authorization": f"Bearer {settings.biometria_token}"},
        json={"ascendens_id": ascendens_id, **perfil},
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()


def get_resumen(ascendens_id: str, dia: int) -> dict:
    """Resumen conductual sanitizado del día para el motor del Sprint 28 (cero analitos crudos)."""
    if not settings.biometria_url:
        registrado = _RNG.random() > 0.12
        adherencia = round(_RNG.uniform(0.65, 1.0), 2) if registrado else 0.0
        tendencia = "OPTIMA" if adherencia >= 0.80 else ("ESTABLE" if adherencia >= 0.60 else "REQUIERE_ATENCION")
        return {
            "mock": True,
            "ascendens_id": ascendens_id,
            "dia": dia,
            "registrado": registrado,
            "tendencia_ritmo_vital": tendencia,
            "adherencia_dia": adherencia,
        }
    resp = httpx.get(
        f"{settings.biometria_url}/conductual/{ascendens_id}/resumen",
        headers={"Authorization": f"Bearer {settings.biometria_token}"},
        params={"dia": dia},
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()


def ahora() -> datetime:
    return datetime.now(timezone.utc)
