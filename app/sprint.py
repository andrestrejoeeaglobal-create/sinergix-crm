"""Motor del Sprint 28 (EcoSinergix) — máquina de estados de 28 días con plan adaptativo y renovación.

Nomenclatura canónica: Sprint 28 · Banda biométrica oficial: EcoSinergix ("mi Eco").
Los 6 hitos de seguimiento ejecutivo del Sprint 28: Días 1, 7, 14, 21, 25 y 28.
"""
from dataclasses import dataclass

FASES = [
    (1, 7, "Reset"),
    (8, 14, "Ignicion"),
    (15, 21, "Ingenieria"),
    (22, 28, "Cierre"),
]

HITOS_COMPLETOS = (1, 7, 14, 21, 25, 28)

# Hitos nocturnos del Sprint 28 → plantilla que dispara (Día 1 se dispara al activar el Sprint)
HITOS = {
    7: "SPR_02",   # fin de Reset Metabólico
    14: "SPR_03",  # evaluación intermedia de Ignición Mitocondrial
    21: "SPR_04",  # Ingeniería Tisular — acompañamiento de hábitos
    25: "SPR_05",  # pre-renovación + cita de Estudio de Edad Metabólica
    28: "DIA_28",  # cierre de Sprint 28 + transición a Renovación Pendiente
}

UMBRAL_ADHERENCIA_DIA7 = 60.0


@dataclass
class EstadoNoche:
    dia_calendario: int
    dia_efectivo: int
    fase: str
    registrado: bool
    reconstruccion: bool
    adherencia_dia: float
    hitos_disparados: list
    estado_renovacion: str  # "al_dia" | "renovacion_pendiente"


def fase_por_dia(dia_efectivo: int) -> str:
    if dia_efectivo <= 0:
        return FASES[0][2]
    for inicio, fin, nombre in FASES:
        if inicio <= dia_efectivo <= fin:
            return nombre
    return "Cierre" if dia_efectivo > 28 else FASES[0][2]


def dia_efectivo(dia_calendario: int, reconstrucciones: int) -> int:
    return max(0, dia_calendario - reconstrucciones)


def hitos_en(dia_efectivo: int) -> list[str]:
    return [nombre for dia_base, nombre in HITOS.items() if dia_base == dia_efectivo]


def evaluar_estado_renovacion(dia_efectivo: int, ciclo_dias: int = 90) -> str:
    """Al completar los 28 días del Sprint 28, pasa a 'renovacion_pendiente'."""
    if dia_efectivo >= 28:
        return "renovacion_pendiente"
    return "al_dia"


def procesar_noche(dia_calendario: int, reconstrucciones: int, resumen: dict) -> EstadoNoche:
    """Procesa una noche del Sprint 28 con resumen conductual sanitizado de EcoSinergix."""
    registrado = bool(resumen.get("registrado", False))
    efectivo = dia_efectivo(dia_calendario, reconstrucciones)
    hubo_reconstruccion = not registrado
    if hubo_reconstruccion:
        efectivo = dia_efectivo(dia_calendario, reconstrucciones + 1)

    estado_renovacion = evaluar_estado_renovacion(efectivo)

    return EstadoNoche(
        dia_calendario=dia_calendario,
        dia_efectivo=efectivo,
        fase=fase_por_dia(efectivo),
        registrado=registrado,
        reconstruccion=hubo_reconstruccion,
        adherencia_dia=float(resumen.get("adherencia_dia", 0.0)) * 100,
        hitos_disparados=hitos_en(efectivo),
        estado_renovacion=estado_renovacion,
    )
