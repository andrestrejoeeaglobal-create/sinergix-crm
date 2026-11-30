"""Salesbot — orquesta plantillas ejecutivas en registro 'Usted Global' + SafetyEngine + Chatwoot.

Cero analitos clínicos crudos (NOM-004) y cero tuteo.
100 % Era Sinergix: Protocolo Dual MultiSinergix® + AminoSinergix® + EcoSinergix.
"""
from sqlalchemy.orm import Session

from .integrations.chatwoot import client as chatwoot
from .models import EventoSprint, Lead
from .safety import validate


TEMPLATES = {
    "SPR_01": (
        "¡Estimado(a) {nombre}, le damos la bienvenida al Sprint 28! Hoy inician sus 28 días. "
        "Su Protocolo Dual: MultiSinergix® por la mañana y AminoSinergix® antes de dormir. "
        "Porte su banda EcoSinergix continuamente para registrar su Ritmo Vital. ¿Tiene todo listo para iniciar?"
    ),
    "SPR_02": (
        "{nombre}, ha completado la Semana 1 (fase de Reset Metabólico) con {adherencia}% de "
        "adherencia conductual en su protocolo Sinergix. Agendemos su seguimiento ejecutivo de "
        "la Semana 2, ¿le resulta conveniente {fecha_sugerida}?"
    ),
    "SPR_03": (
        "{nombre}, ha llegado a la mitad del Sprint 28 (Día 14 · Ignición Mitocondrial). "
        "Su constancia en Ritmo Vital refleja progreso sostenido. Recuerde mantener su sinergia "
        "diurna con MultiSinergix® y su toma nocturna de AminoSinergix®."
    ),
    "SPR_04": (
        "{nombre}, inicia su última semana en fase de Ingeniería Tisular (Día 21). Durante su "
        "descanso nocturno, AminoSinergix® apoya la recuperación de sus tejidos en sinergia con "
        "MultiSinergix®. ¿Cómo ha percibido su energía y bienestar esta semana?"
    ),
    "SPR_05": (
        "{nombre}, restan 3 días para concluir su Sprint 28 (Día 25 · Pre-Renovación). Su cita "
        "comparativa del Estudio de Edad Metabólica en el Centro de Experiencia Sinergix es el "
        "{fecha_dia28}. ¿Confirmamos su asistencia y la continuidad de su Autoenvío?"
    ),
    "DIA_28": (
        "¡Felicidades {nombre}, completó los 28 días de su Sprint 28! Sus indicadores comparativos "
        "del Estudio de Edad Metabólica ya están listos. ¿Confirmamos la renovación de su siguiente "
        "ciclo de Autoenvío? {link_renovacion}"
    ),
    "CIE_03": (
        "Estimado(a) {nombre}, le saludamos con gusto. Sostener la sinergia de MultiSinergix® y "
        "AminoSinergix® preserva el Ritmo Vital alcanzado. Si desea retomar su acompañamiento "
        "activo, contamos con atención preferente para su reingreso: {link_renovacion}"
    ),
    "SYNC_RECORDATORIO": (
        "{nombre}, recordatorio ejecutivo amable: le invitamos a sincronizar su banda EcoSinergix "
        "hoy para mantener al día el acompañamiento conductual de su Sprint 28."
    ),
    "LINK_PAGO": (
        "¡Estimado(a) {nombre}! Aquí tiene su enlace de pago personalizado para su Protocolo Dual "
        "MultiSinergix® + AminoSinergix®: {link}. Sus datos de envío están listos para su confirmación."
    ),
}


def enviar_plantilla(
    db: Session, lead: Lead, plantilla: str, variables: dict | None = None, dia: int = 0
) -> dict:
    """Valida con SafetyEngine y envía por Chatwoot (mock/live), registrando EventoSprint."""
    texto = TEMPLATES[plantilla].format(**{**{"nombre": lead.nombre}, **(variables or {})})
    chequeo = validate(texto)
    texto_final = chequeo["texto_seguro"]

    resultado_envio = chatwoot.send_text(lead.telefono, texto_final, plantilla=plantilla)

    db.add(
        EventoSprint(
            lead_id=lead.id,
            dia=dia,
            tipo_evento="mensaje",
            plantilla=plantilla,
            payload={
                "variables": variables or {},
                "safety_ok": chequeo["ok"],
                "hallazgos": chequeo["hallazgos"],
                "modo": resultado_envio.get("modo", "mock"),
            },
        )
    )
    return {"ok": True, "safety": chequeo, "envio": resultado_envio, "texto": texto_final}


def bloquear_y_alertar(db: Session, lead: Lead, motivo: str, dia: int) -> None:
    """Registra alerta crítica con SLA de llamada directa del Sherpa (Día 7 / Día 25)."""
    db.add(
        EventoSprint(
            lead_id=lead.id,
            dia=dia,
            tipo_evento="alerta",
            payload={"motivo": motivo, "sla": "llamada_directa"},
        )
    )
