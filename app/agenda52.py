"""Motor Central «Agenda Viva 52 · El Camino a los 50 Ascendens» (Gobernanza G-nius · v2.0).

Unifica las Directivas Oficiales `EGM-AGENDA52-BONO50K-UNIFIED-EXEC-v2.0`:
1. Modelo Dual Semanal: Corte administrativo `Domingo -> Sábado` en base de datos + **5 Anillos Laborales**
   (`Lun · Mar · Mié · Jue · Vie`, `meta_diaria = 2` contactos únicos por `lead_id` = `10` semanales),
   respetando el **Sábado de recuperación** y el **Domingo familiar** sin presión y acreditando cualquier
   actividad extraordinaria de fin de semana al contador semanal.
2. Horizonte Personal Móvil de 52 Semanas (`Semana 01 a 52 · Ciclo 01 a 13`, `364` días exactos desde
   `Sherpa.fecha_inicio_agenda`, cruzando limpiamente `2026 -> 2027` sin semanas fantasma previas).
3. Regla Inquebrantable de «Cero Omisión» para el Bono de Organización de `$50,000.00 MXN`:
   Consolidación estricta en **3 rondas consecutivas de 4 semanas (28 días naturales cada una)** exigiendo
   en cada ronda **compra verificada de 2 cajas (1 MultiSinergix® + 1 AminoSinergix®)** + **Estudio de Edad
   Metabólica del ciclo** (`100 %` libre de biomarcadores clínicos conforme a `NOM-004`), con ventana natural
   de maduración de `+8 semanas` para incorporaciones de las Semanas `45–52` y relevo automático desde la
   **Reserva de Solidez (`51+`)** si un ciclo se interrumpe.
4. Guiones de Siembra de 2 Pasos cálidos y humanos en `«tú»` por defecto (con opción formal en `«usted»`).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import re
from urllib.parse import quote
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .db import OFFICIAL_SHERPA_101_NAME, get_db
from .db_mongo import normalizar_telefono
from .identidad import (
    construir_enlace_whatsapp,
    derivar_nombre_cercano,
    formatear_vocativo_contacto,
    limpiar_espacios_nombre,
    normalizar_clave_nombre_completo,
    resolver_identidad_dual,
    validar_y_normalizar_telefono_opcional,
)
from .models import (
    ActividadSiembraDiaria,
    AgendaSemana52,
    EventoSprint,
    Lead,
    RondaAscendensCiclo,
    Sherpa,
)
from .safety import validate, validate_guion_whatsapp_contacto
from .salesbot import enviar_plantilla
from .schemas import AtenderEscudoIn, CelebrarAscendensIn, SiembraRapidaIn

router = APIRouter(prefix="/api/agenda52", tags=["Agenda Viva 52"])

DIAS_SEMANA_DOM_SAB = [
    (0, "Dom", "Domingo"),
    (1, "Lun", "Lunes"),
    (2, "Mar", "Martes"),
    (3, "Mié", "Miércoles"),
    (4, "Jue", "Jueves"),
    (5, "Vie", "Viernes"),
    (6, "Sáb", "Sábado"),
]

DIAS_LABORALES_LUN_VIE = [
    (1, "Lun", "Lunes"),
    (2, "Mar", "Martes"),
    (3, "Mié", "Miércoles"),
    (4, "Jue", "Jueves"),
    (5, "Vie", "Viernes"),
]


def hoy_mexico() -> date:
    try:
        return datetime.now(ZoneInfo("America/Mexico_City")).date()
    except Exception:
        return (datetime.now(timezone.utc) - timedelta(hours=6)).date()


def calcular_semana_institucional_dom_sab(fecha: date) -> dict:
    """Primitiva calendárica administrativa invariable:
    La semana inicia en Domingo (día 0) y cierra en Sábado (día 6).
    El año civil operativo de la semana lo determina su Sábado de cierre (`sabado_fin.year`),
    garantizando partición biyectiva sin huecos ni colisiones (52 semanas, o 53 en 2028 dentro de Ciclo 13).
    """
    offset_domingo = (fecha.weekday() + 1) % 7
    domingo_inicio = fecha - timedelta(days=offset_domingo)
    sabado_fin = domingo_inicio + timedelta(days=6)

    anio_operativo = sabado_fin.year
    jan1 = date(anio_operativo, 1, 1)
    domingo_sem_01 = jan1 - timedelta(days=(jan1.weekday() + 1) % 7)

    semana_num = ((domingo_inicio - domingo_sem_01).days // 7) + 1
    ciclo_28_num = min(13, ((semana_num - 1) // 4) + 1)
    trimestre = min(4, ((ciclo_28_num - 1) // 3) + 1) if ciclo_28_num < 13 else 4

    return {
        "anio": anio_operativo,
        "semana_num": semana_num,
        "ciclo_28_num": ciclo_28_num,
        "trimestre": trimestre,
        "dia_semana_dom0": offset_domingo,
        "fecha_domingo": domingo_inicio.isoformat(),
        "fecha_sabado": sabado_fin.isoformat(),
        "domingo_date": domingo_inicio,
        "sabado_date": sabado_fin,
    }


def generar_calendario_anual_dom_sab(anio: int) -> list[dict]:
    """Genera las 52 o 53 semanas Domingo–Sábado pertenecientes al año civil `anio`."""
    jan1 = date(anio, 1, 1)
    cursor_domingo = jan1 - timedelta(days=(jan1.weekday() + 1) % 7)
    semanas = []
    while True:
        sabado = cursor_domingo + timedelta(days=6)
        if sabado.year > anio:
            break
        if sabado.year == anio:
            info = calcular_semana_institucional_dom_sab(cursor_domingo)
            semanas.append(info)
        cursor_domingo += timedelta(days=7)
    return semanas


def clave_sherpa(sherpa: Sherpa) -> str:
    return str(sherpa.numero_distribuidor or sherpa.id)


def query_leads_sherpa(db: Session, sherpa: Sherpa):
    if sherpa.numero_distribuidor:
        return db.query(Lead).filter(
            (Lead.sherpa_id == sherpa.numero_distribuidor) | (Lead.sherpa_id == sherpa.id)
        )
    return db.query(Lead).filter(Lead.sherpa_id == sherpa.id)


def resolver_inicio_horizonte_52(db: Session, sherpa: Sherpa, fecha_ref: date | None = None) -> date:
    """Resuelve de forma determinista y sin efectos secundarios en GET el domingo de la Semana 01 del Sherpa."""
    hoy = fecha_ref or hoy_mexico()
    dom_ref = calcular_semana_institucional_dom_sab(hoy)["domingo_date"]

    if getattr(sherpa, "fecha_inicio_agenda", None):
        return calcular_semana_institucional_dom_sab(sherpa.fecha_inicio_agenda)["domingo_date"]

    sk = clave_sherpa(sherpa)
    candidatos: list[date] = []

    min_act = (
        db.query(ActividadSiembraDiaria.fecha_domingo)
        .filter(ActividadSiembraDiaria.sherpa_id == sk)
        .order_by(ActividadSiembraDiaria.fecha_domingo.asc())
        .first()
    )
    if min_act and min_act[0]:
        candidatos.append(min_act[0])

    min_sem = (
        db.query(AgendaSemana52.fecha_domingo)
        .filter(AgendaSemana52.sherpa_id == sk)
        .order_by(AgendaSemana52.fecha_domingo.asc())
        .first()
    )
    if min_sem and min_sem[0]:
        candidatos.append(min_sem[0])

    leads_conv = (
        query_leads_sherpa(db, sherpa)
        .filter(Lead.is_cancelled == False, Lead.semana_conversion_domingo.isnot(None))  # noqa: E712
        .all()
    )
    for l in leads_conv:
        if l.semana_conversion_domingo:
            candidatos.append(l.semana_conversion_domingo)

    if candidatos:
        return calcular_semana_institucional_dom_sab(min(candidatos))["domingo_date"]

    return dom_ref


def _asegurar_ancla_inicio_agenda_en_escritura(db: Session, sherpa: Sherpa | None, domingo_op: date) -> date:
    """Sella o retrotrae Sherpa.fecha_inicio_agenda en escrituras reales para que ningún dato quede antes de Sem 01."""
    if not sherpa:
        return domingo_op
    actual = getattr(sherpa, "fecha_inicio_agenda", None)
    if actual is None:
        dom_hist = resolver_inicio_horizonte_52(db, sherpa, fecha_ref=domingo_op)
        nuevo = min(dom_hist, domingo_op)
        sherpa.fecha_inicio_agenda = nuevo
        return nuevo
    dom_actual = calcular_semana_institucional_dom_sab(actual)["domingo_date"]
    if domingo_op < dom_actual:
        sherpa.fecha_inicio_agenda = domingo_op
        return domingo_op
    return dom_actual


def calcular_semana_horizonte_personal(domingo_ancla: date, fecha: date) -> dict:
    """Mapea cualquier `fecha` al Horizonte Personal Móvil de 52 Semanas (13 Ciclos de 28 días = 364 días)."""
    sem_inst = calcular_semana_institucional_dom_sab(fecha)
    dom_f = sem_inst["domingo_date"]
    sab_f = sem_inst["sabado_date"]

    if dom_f < domingo_ancla:
        domingo_ancla = dom_f

    diff_semanas = (dom_f - domingo_ancla).days // 7
    anio_ruta = (diff_semanas // 52) + 1
    semana_personal = (diff_semanas % 52) + 1
    ciclo_personal = ((semana_personal - 1) // 4) + 1
    trimestre_personal = ((semana_personal - 1) // 13) + 1

    dom_inicio_ruta = domingo_ancla + timedelta(days=(anio_ruta - 1) * 364)
    sab_fin_ruta = dom_inicio_ruta + timedelta(days=363)

    return {
        "anio": sab_f.year,
        "anio_ruta": anio_ruta,
        "semana_num": semana_personal,
        "semana_calendario_civil": sem_inst["semana_num"],
        "ciclo_28_num": ciclo_personal,
        "trimestre": trimestre_personal,
        "dia_semana_dom0": sem_inst["dia_semana_dom0"],
        "fecha_domingo": dom_f.isoformat(),
        "fecha_sabado": sab_f.isoformat(),
        "domingo_date": dom_f,
        "sabado_date": sab_f,
        "dom_inicio_ruta": dom_inicio_ruta,
        "sab_fin_ruta": sab_fin_ruta,
    }


def generar_horizonte_personal_52_semanas(dom_inicio_ruta: date) -> list[dict]:
    """Genera exactamente las 52 semanas (13 ciclos × 4 semanas = 364 días) del bloque activo del Sherpa."""
    semanas = []
    for k in range(1, 53):
        dom_k = dom_inicio_ruta + timedelta(days=(k - 1) * 7)
        sab_k = dom_k + timedelta(days=6)
        ciclo_k = ((k - 1) // 4) + 1
        trim_k = ((k - 1) // 13) + 1
        semanas.append(
            {
                "anio": sab_k.year,
                "semana_num": k,
                "ciclo_28_num": ciclo_k,
                "trimestre": trim_k,
                "dia_semana_dom0": 0,
                "fecha_domingo": dom_k.isoformat(),
                "fecha_sabado": sab_k.isoformat(),
                "domingo_date": dom_k,
                "sabado_date": sab_k,
            }
        )
    return semanas


def construir_estado_dia_operativo(dia_semana_dom0: int) -> dict:
    if dia_semana_dom0 == 0:
        return {
            "modo": "DOMINGO_FAMILIAR",
            "es_dia_laboral": False,
            "etiqueta": "Domingo familiar · Descanso y recarga",
            "mensaje": (
                "Hoy es día dedicado a su familia y bienestar en Equipo en Acción®. "
                "Sus 5 anillos laborales (Lun–Vie · 2 contactos diarios) inician mañana lunes."
            ),
        }
    if dia_semana_dom0 == 6:
        return {
            "modo": "SABADO_RECUPERACION",
            "es_dia_laboral": False,
            "etiqueta": "Sábado de recuperación · Seguimiento opcional",
            "mensaje": (
                "Sus 5 días de hábito laboral concluyeron el viernes. Hoy priorice su recuperación física; "
                "cualquier seguimiento opcional suma íntegramente a su meta semanal."
            ),
        }
    return {
        "modo": "HABITO_LABORAL_ACTIVO",
        "es_dia_laboral": True,
        "etiqueta": "Hábito ejecutivo Lunes a Viernes",
        "mensaje": "Meta diaria de lunes a viernes: 2 contactos cercanos al día para completar sus 10 semanales.",
    }


def es_sesion_ejecutiva_digital(sede_experiencia: str | None) -> bool:
    """Detecta si la modalidad seleccionada corresponde a una Sesión Ejecutiva Digital."""
    raw = (sede_experiencia or "").strip().lower()
    return any(tok in raw for tok in ("digital", "sesión", "sesion"))


def normalizar_sede_presencial(sede_experiencia: str | None) -> str:
    """Normaliza el nombre del Centro de Experiencia físico evitando duplicar artículos ('en el el ...' / 'en el Otro ...')."""
    raw = " ".join((sede_experiencia or "Centro de Experiencia Sinergix Puebla").strip().split())
    if not raw:
        return "Centro de Experiencia Sinergix Puebla"
    limpia = re.sub(r"^(?:en\s+el|en\s+nuestro|nuestro|otro|el)\s+", "", raw, flags=re.I).strip()
    return limpia or "Centro de Experiencia Sinergix Puebla"


def construir_guion_2_pasos(
    nombre_prospecto: str,
    nombre_sherpa: str = "",
    paso: int = 1,
    sede_experiencia: str = "Centro de Experiencia Sinergix Puebla",
    horario_cita: str = "4:00 PM",
    trato_formal: bool = False,
    nombre_cercano: str | None = None,
) -> str:
    """Genera las 6 plantillas canónicas de coherencia conversacional (`SNX-COHERENT-WHATSAPP-THREAD-v106`):
    - Cero falsas referencias previas ('como te platicaba'), cero dobles saludos, cero firmas con guion ('— Andrés').
    - Distinción gramatical exacta entre Centro de Experiencia físico y Sesión Ejecutiva Digital, preguntando siempre el día.
    """
    vocativo = formatear_vocativo_contacto(
        nombre_cercano=nombre_cercano,
        nombre_completo=nombre_prospecto,
        trato_formal=trato_formal,
    )
    horario = (horario_cita or "4:00 PM").strip()
    es_digital = es_sesion_ejecutiva_digital(sede_experiencia)
    sede = normalizar_sede_presencial(sede_experiencia)

    if trato_formal:
        if paso == 1:
            bruto = (
                f"Buen día, {vocativo}. ¿Cómo ha estado? Quise escribirle brevemente para saludarle "
                f"y saber cómo marcha todo. Le envío un cordial saludo."
            )
        elif es_digital:
            bruto = (
                f"Qué gusto saber de usted, {vocativo}. Aprovechando el contacto, le comparto que estoy desarrollando "
                f"una iniciativa enfocada en bienestar y energía diaria, y me daría mucho gusto invitarle a una breve "
                f"Sesión Ejecutiva Digital para mostrarle nuestro Estudio de Edad Metabólica. "
                f"Esta semana cuento con espacio a las {horario}; ¿qué día le resultaría conveniente?"
            )
        else:
            bruto = (
                f"Qué gusto saber de usted, {vocativo}. Aprovechando el contacto, le comparto que estoy desarrollando "
                f"una iniciativa enfocada en bienestar y energía diaria, y me daría mucho gusto invitarle a realizar su "
                f"Estudio de Edad Metabólica en el {sede}. Esta semana cuento con espacio a las {horario}; "
                f"¿qué día le resultaría conveniente?"
            )
        return validate_guion_whatsapp_contacto(bruto, formal_usted=True)["texto_seguro"]

    if paso == 1:
        bruto = (
            f"¡Hola {vocativo}! ¿Cómo has estado? Me acordé de ti hoy y quise escribirte "
            f"para saludarte y saber cómo va todo. ¡Te mando un abrazo!"
        )
    elif es_digital:
        bruto = (
            f"¡Qué gusto leerte, {vocativo}! Oye, aprovechando que estamos en contacto, te cuento rápido que estoy "
            f"impulsando un proyecto enfocado en bienestar y energía diaria, y pensé en ti para invitarte a una breve "
            f"Sesión Ejecutiva Digital y platicarte sobre nuestro Estudio de Edad Metabólica. "
            f"Esta semana tengo espacio disponible a las {horario}; ¿qué día te acomodaría para conectarnos?"
        )
    else:
        bruto = (
            f"¡Qué gusto leerte, {vocativo}! Oye, aprovechando que estamos en contacto, te cuento rápido que estoy "
            f"impulsando un proyecto enfocado en bienestar y energía diaria, y pensé en ti para invitarte a vivir tu "
            f"Estudio de Edad Metabólica en el {sede}. Esta semana tengo espacio disponible a las {horario}; "
            f"¿qué día te acomodaría para agendarte?"
        )
    return validate_guion_whatsapp_contacto(bruto, formal_usted=False)["texto_seguro"]


def construir_guion_2_pasos_usted(
    nombre_prospecto: str,
    nombre_sherpa: str,
    paso: int,
    sede_experiencia: str,
    horario_cita: str = "4:00 PM",
    nombre_cercano: str | None = None,
) -> str:
    """Alias retrocompatible hacia `construir_guion_2_pasos` con `trato_formal=True`."""
    return construir_guion_2_pasos(
        nombre_prospecto=nombre_prospecto,
        nombre_sherpa=nombre_sherpa,
        paso=paso,
        sede_experiencia=sede_experiencia,
        horario_cita=horario_cita,
        trato_formal=True,
        nombre_cercano=nombre_cercano,
    )


def _es_lead_en_serie_activa(lead: Lead) -> bool:
    if bool(getattr(lead, "is_cancelled", False)):
        return False
    if bool(getattr(lead, "es_ascendens_consolidado", False)):
        return True
    if int(getattr(lead, "rondas_consecutivas_completadas", 0) or 0) >= 1:
        return True
    return bool(getattr(lead, "es_ascendens_congruente", False))


def es_ascendens_en_ciclo_escudo(lead: Lead) -> bool:
    """Determina si un registro pertenece a `Escudo 50 Ascendens` (al menos Ronda 1 iniciada o activa).
    Excluye estrictamente a prospectos que solo han sido saludados o invitados por WhatsApp sin compra ni Estudio."""
    if bool(getattr(lead, "is_cancelled", False)):
        return False
    if _es_lead_en_serie_activa(lead):
        return True
    if bool(getattr(lead, "compra_dual_ciclo_actual", False)):
        return True
    if bool(getattr(lead, "estudio_metabolico_ciclo_actual", False)):
        return True
    if bool(getattr(lead, "alerta_recompra_asimetrica", False)):
        return True
    return int(getattr(lead, "dia_actual_sprint", 0) or 0) >= 1


def _es_lead_consolidado_3_de_3(lead: Lead) -> bool:
    return (
        not bool(getattr(lead, "is_cancelled", False))
        and bool(getattr(lead, "es_ascendens_consolidado", False))
        and int(getattr(lead, "rondas_consecutivas_completadas", 0) or 0) >= 3
    )


def _asignar_posicion_escudo(db: Session, sherpa: Sherpa, lead_actual_id: str) -> int:
    """Asigna posición 1..50 (o 51+ en Reserva de Solidez) entre los Ascendens con serie activa del Sherpa."""
    activos_serie = [
        l
        for l in query_leads_sherpa(db, sherpa).filter(Lead.is_cancelled == False, Lead.id != lead_actual_id).all()  # noqa: E712
        if _es_lead_en_serie_activa(l)
    ]
    ocupados = {int(l.posicion_escudo) for l in activos_serie if l.posicion_escudo and l.posicion_escudo > 0}
    pos = 1
    while pos in ocupados:
        pos += 1
    return pos


def _reordenar_y_promover_escudo_sherpa(db: Session, sherpa: Sherpa | None, sherpa_key_fallback: str = "") -> list[str]:
    """Compacta vacantes en 1..50 promoviendo automáticamente desde Reserva de Solidez (51+) cuando alguien rompe ciclo."""
    if sherpa is not None:
        candidatos = [
            l for l in query_leads_sherpa(db, sherpa).filter(Lead.is_cancelled == False).all()  # noqa: E712
            if _es_lead_en_serie_activa(l)
        ]
    elif sherpa_key_fallback:
        candidatos = [
            l for l in db.query(Lead).filter(Lead.sherpa_id == sherpa_key_fallback, Lead.is_cancelled == False).all()  # noqa: E712
            if _es_lead_en_serie_activa(l)
        ]
    else:
        return []

    # Ordenar preservando primero consolidados 3/3 y mayor avance consecutivo, luego su posición original
    candidatos.sort(
        key=lambda x: (
            0 if _es_lead_consolidado_3_de_3(x) else 1,
            -int(getattr(x, "rondas_consecutivas_completadas", 0) or 0),
            int(x.posicion_escudo) if x.posicion_escudo and x.posicion_escudo > 0 else 9999,
            x.creado_en or datetime.min.replace(tzinfo=timezone.utc),
        )
    )

    promovidos_a_50: list[str] = []
    for idx_nuevo, l in enumerate(candidatos, start=1):
        pos_anterior = int(l.posicion_escudo or 9999)
        if pos_anterior > 50 and idx_nuevo <= 50:
            promovidos_a_50.append(l.id)
        l.posicion_escudo = idx_nuevo

    return promovidos_a_50


def calcular_termometro_bono_50k_sherpa(
    db: Session,
    sherpa: Sherpa,
    dom_inicio_ruta: date | None = None,
) -> dict:
    """SSoTT de la Regla de Cero Omisión (3 Rondas Consecutivas de 28 Días):
    - `slots_bono_ocupados` y `califica_bono_organizacion` cuentan ÚNICAMENTE Ascendens Consolidados (`3/3 rondas`).
    - Los Ascendens con `1/3` o `2/3` rondas aparecen con transparencia en `en_seguimiento_activo`.
    - Contempla ventana natural de maduración de `+8 semanas` (`+56 días`) tras la Semana 52 para que los inscritos
      entre Semanas `45–52` completen sus Rondas 2 y 3 sin penalización artificial.
    """
    todos = query_leads_sherpa(db, sherpa).filter(Lead.is_cancelled == False).all()  # noqa: E712
    sab_fin_sem52 = (dom_inicio_ruta + timedelta(days=363)) if dom_inicio_ruta else None
    fecha_corte_maduracion_r3 = (sab_fin_sem52 + timedelta(days=84)) if sab_fin_sem52 else None

    consolidados_elegibles: list[Lead] = []
    en_ronda_1 = 0
    en_ronda_2 = 0
    activos_en_escudo = 0

    for l in todos:
        rondas_ok = int(getattr(l, "rondas_consecutivas_completadas", 0) or 0)
        if _es_lead_en_serie_activa(l):
            activos_en_escudo += 1

        if _es_lead_consolidado_3_de_3(l):
            # Verificar pertenencia a la cohorte + ventana de maduración de 8 semanas si aplica
            if sab_fin_sem52 and l.semana_conversion_domingo and fecha_corte_maduracion_r3:
                f_cons = getattr(l, "fecha_consolidacion_3_rondas", None)
                if l.semana_conversion_domingo <= sab_fin_sem52 and (f_cons is None or f_cons <= fecha_corte_maduracion_r3):
                    consolidados_elegibles.append(l)
                elif l.semana_conversion_domingo > sab_fin_sem52:
                    consolidados_elegibles.append(l)
            else:
                consolidados_elegibles.append(l)
        elif rondas_ok == 2:
            en_ronda_2 += 1
        elif rondas_ok == 1 or (
            rondas_ok == 0
            and (bool(getattr(l, "compra_dual_ciclo_actual", False)) or bool(getattr(l, "estudio_metabolico_ciclo_actual", False)))
        ):
            en_ronda_1 += 1
        elif bool(getattr(l, "es_ascendens_congruente", False)):
            en_ronda_1 += 1

    n_consolidados = len(consolidados_elegibles)
    slots_consolidados_50 = min(50, n_consolidados)
    en_seguimiento = en_ronda_1 + en_ronda_2
    reserva_51_plus = max(0, activos_en_escudo - 50)

    return {
        "ascendens_consolidados_3_de_3": n_consolidados,
        "slots_bono_ocupados": slots_consolidados_50,
        "meta_bono": 50,
        "faltantes_bono": max(0, 50 - slots_consolidados_50),
        "pct_bono": round(min(100.0, (slots_consolidados_50 / 50.0) * 100.0), 1),
        "en_seguimiento_activo": en_seguimiento,
        "en_ronda_1_de_3": en_ronda_1,
        "en_ronda_2_de_3": en_ronda_2,
        "ascendens_congruentes_activos": activos_en_escudo,
        "bono_organizacion_mxn": 50000.0,
        "califica_bono_organizacion": n_consolidados >= 50,
        "reserva_solidez_51_plus": reserva_51_plus,
        "ventana_maduracion_semanas_extra": 8,
        "fecha_fin_siembra_sem52": sab_fin_sem52.isoformat() if sab_fin_sem52 else None,
        "fecha_limite_maduracion_bono": fecha_corte_maduracion_r3.isoformat() if fecha_corte_maduracion_r3 else None,
    }


def _reiniciar_serie_por_omision(
    db: Session,
    sherpa: Sherpa | None,
    lead: Lead,
    ronda_rota: RondaAscendensCiclo | None = None,
) -> list[str]:
    """Ejecuta el candado de continuidad consecutiva: si se rompe un ciclo de 28 días, la cuenta se reinicia
    a Ronda 1/3 en una nueva serie y promueve al relevo desde Reserva de Solidez (51+)."""
    if ronda_rota is not None:
        ronda_rota.estado_ronda = "ROTA_POR_OMISION"
        ronda_rota.ronda_completada = False

    lead.intento_consolidacion_serie = int(lead.intento_consolidacion_serie or 1) + 1
    lead.rondas_consecutivas_completadas = 0
    lead.ronda_actual_en_curso = 1
    lead.compra_dual_ciclo_actual = False
    lead.estudio_metabolico_ciclo_actual = False
    lead.es_ascendens_consolidado = False
    lead.fecha_consolidacion_3_rondas = None
    lead.fecha_inicio_ciclo_actual = None
    lead.es_ascendens_congruente = False
    lead.posicion_escudo = None
    lead.etapa_pipeline = "Reinicio Ronda 1/3"
    db.flush()

    return _reordenar_y_promover_escudo_sherpa(db, sherpa, sherpa_key_fallback=str(lead.sherpa_id or ""))


def limpiar_dependencias_baja_lead(db: Session, sherpa: Sherpa, lead: Lead) -> dict:
    """Ejecuta baja lógica con higiene relacional completa:
    - Elimina actividad de siembra del contacto para no dejar conteos fantasma en anillos Lun–Vie ni metas semanales.
    - Cierra cualquier ronda activa en `rondas_ascendens_ciclo` como `CANCELADA_BAJA`.
    - Libera `posicion_escudo`, recalcula `AgendaSemana52` y promueve automáticamente desde Reserva de Solidez (51+).
    """
    sk = clave_sherpa(sherpa)
    actividades_lead = db.query(ActividadSiembraDiaria).filter(ActividadSiembraDiaria.lead_id == lead.id).all()
    domingos_afectados: set[date] = {a.fecha_domingo for a in actividades_lead if a.fecha_domingo}
    if lead.semana_conversion_domingo:
        domingos_afectados.add(lead.semana_conversion_domingo)

    actividades_eliminadas = (
        db.query(ActividadSiembraDiaria)
        .filter(ActividadSiembraDiaria.lead_id == lead.id)
        .delete(synchronize_session=False)
    )

    rondas_abiertas = (
        db.query(RondaAscendensCiclo)
        .filter(RondaAscendensCiclo.lead_id == lead.id, RondaAscendensCiclo.estado_ronda == "EN_CURSO")
        .all()
    )
    for r_ab in rondas_abiertas:
        r_ab.estado_ronda = "CANCELADA_BAJA"
        r_ab.ronda_completada = False

    lead.is_cancelled = True
    lead.posicion_escudo = None
    lead.es_ascendens_congruente = False
    lead.es_ascendens_consolidado = False
    lead.compra_dual_ciclo_actual = False
    lead.estudio_metabolico_ciclo_actual = False
    lead.actualizado_en = datetime.now(timezone.utc)
    db.flush()

    for dom in domingos_afectados:
        sem_row = db.query(AgendaSemana52).filter_by(sherpa_id=sk, fecha_domingo=dom).first()
        if sem_row:
            restantes_unicos = {
                str(r.lead_id or r.id)
                for r in db.query(ActividadSiembraDiaria)
                .filter(ActividadSiembraDiaria.sherpa_id == sk, ActividadSiembraDiaria.fecha_domingo == dom)
                .all()
            }
            ascendens_sem = [
                l
                for l in query_leads_sherpa(db, sherpa)
                .filter(Lead.is_cancelled == False, Lead.semana_conversion_domingo == dom)  # noqa: E712
                .all()
                if _es_lead_en_serie_activa(l)
            ]
            sem_row.contactos_logrados = len(restantes_unicos)
            sem_row.ascendens_congruentes_semana = len(ascendens_sem)
            sem_row.semana_iluminada = len(ascendens_sem) >= 1
            if not ascendens_sem:
                sem_row.celebrada_en = None

    promovidos = _reordenar_y_promover_escudo_sherpa(db, sherpa, sherpa_key_fallback=sk)
    return {
        "actividades_limpiadas": int(actividades_eliminadas or 0),
        "rondas_canceladas": len(rondas_abiertas),
        "promovidos_escudo": promovidos,
    }


def evaluar_continuidad_rondas_sherpa(
    db: Session,
    sherpa: Sherpa | None = None,
    fecha_evaluacion: date | None = None,
    lead_unico: Lead | None = None,
) -> dict:
    """Verifica vencimientos > Día 28 en rondas EN_CURSO (para cron nocturno y pruebas E2E de continuidad)."""
    f_eval = fecha_evaluacion or hoy_mexico()
    if lead_unico is not None:
        leads = [lead_unico]
    elif sherpa is not None:
        leads = query_leads_sherpa(db, sherpa).filter(Lead.is_cancelled == False).all()  # noqa: E712
    else:
        leads = db.query(Lead).filter(Lead.is_cancelled == False).all()  # noqa: E712

    reiniciados: list[str] = []
    promovidos: list[str] = []

    for l in leads:
        if _es_lead_consolidado_3_de_3(l):
            continue
        serie = int(l.intento_consolidacion_serie or 1)
        ronda_activa = (
            db.query(RondaAscendensCiclo)
            .filter_by(lead_id=l.id, intento_serie=serie, estado_ronda="EN_CURSO")
            .order_by(RondaAscendensCiclo.ronda_num.asc())
            .first()
        )
        if ronda_activa and f_eval > ronda_activa.fecha_limite_ciclo and not ronda_activa.ronda_completada:
            sh_obj = sherpa
            if sh_obj is None and l.sherpa_id:
                sh_obj = db.query(Sherpa).filter(
                    (Sherpa.numero_distribuidor == l.sherpa_id) | (Sherpa.id == l.sherpa_id)
                ).first()
            prom = _reiniciar_serie_por_omision(db, sh_obj, l, ronda_rota=ronda_activa)
            reiniciados.append(l.id)
            promovidos.extend(prom)

    if reiniciados:
        db.commit()

    return {
        "ok": True,
        "fecha_evaluacion": f_eval.isoformat(),
        "reiniciados_por_omision": reiniciados,
        "promovidos_desde_reserva_51": list(dict.fromkeys(promovidos)),
    }


def obtener_overview_agenda52(
    db: Session,
    sherpa: Sherpa,
    anio: int | None = None,
    fecha_ref: date | None = None,
) -> dict:
    hoy = fecha_ref or hoy_mexico()
    sk = clave_sherpa(sherpa)
    dom_ancla = resolver_inicio_horizonte_52(db, sherpa, fecha_ref=hoy)
    sem_hoy_personal = calcular_semana_horizonte_personal(dom_ancla, hoy)

    # Si se pide explícitamente un año calendario civil (?anio=2028), soporta vista calendárica retrocompatible;
    # por defecto opera sobre el Horizonte Personal Móvil de 52 Semanas del Sherpa (Semana 01..52 · Ciclo 01..13).
    if anio is not None:
        calendario_base = generar_calendario_anual_dom_sab(anio)
        sem_ref = calcular_semana_institucional_dom_sab(hoy)
        dom_inicio_bloque = calendario_base[0]["domingo_date"]
        sab_fin_bloque = calendario_base[-1]["sabado_date"]
        modo_horizonte = "CALENDARIO_CIVIL"
    else:
        dom_inicio_bloque = sem_hoy_personal["dom_inicio_ruta"]
        calendario_base = generar_horizonte_personal_52_semanas(dom_inicio_bloque)
        sab_fin_bloque = calendario_base[-1]["sabado_date"]
        sem_ref = sem_hoy_personal
        modo_horizonte = "HORIZONTE_PERSONAL_52_SEMANAS"

    rows_sem = (
        db.query(AgendaSemana52)
        .filter(
            AgendaSemana52.sherpa_id == sk,
            AgendaSemana52.fecha_domingo >= dom_inicio_bloque,
            AgendaSemana52.fecha_domingo <= sab_fin_bloque,
        )
        .all()
    )
    mapa_sem = {r.fecha_domingo: r for r in rows_sem}

    actividades = (
        db.query(ActividadSiembraDiaria)
        .filter(
            ActividadSiembraDiaria.sherpa_id == sk,
            ActividadSiembraDiaria.fecha_local >= min(dom_inicio_bloque, sem_ref["domingo_date"]),
            ActividadSiembraDiaria.fecha_local <= max(sab_fin_bloque, sem_ref["sabado_date"]),
        )
        .all()
    )

    leads_unicos_por_domingo: dict[date, set[str]] = {}
    leads_unicos_por_fecha: dict[date, set[str]] = {}
    for act in actividades:
        lid_key = str(act.lead_id or act.id)
        leads_unicos_por_domingo.setdefault(act.fecha_domingo, set()).add(lid_key)
        leads_unicos_por_fecha.setdefault(act.fecha_local, set()).add(lid_key)

    todos_leads = query_leads_sherpa(db, sherpa).filter(Lead.is_cancelled == False).all()  # noqa: E712

    # La iluminación semanal premia cada incorporación de Ronda 1/3 lograda en esa semana Domingo–Sábado
    celebrados_por_domingo: dict[date, list[dict]] = {}
    for l in todos_leads:
        if l.semana_conversion_domingo and (
            l.es_ascendens_congruente
            or l.es_ascendens_consolidado
            or int(getattr(l, "rondas_consecutivas_completadas", 0) or 0) >= 1
        ):
            celebrados_por_domingo.setdefault(l.semana_conversion_domingo, []).append(
                {
                    "id": l.id,
                    "nombre": l.nombre,
                    "nombre_cercano": l.nombre_cercano or derivar_nombre_cercano(l.nombre),
                    "posicion_escudo": l.posicion_escudo,
                    "rondas_completadas": int(getattr(l, "rondas_consecutivas_completadas", 0) or 0),
                    "consolidado_3_de_3": _es_lead_consolidado_3_de_3(l),
                }
            )

    meta_sem = int(sherpa.meta_contactos_semana or 10)
    semanas_out = []
    semanas_iluminadas_total = 0

    for item in calendario_base:
        dom_d = item["domingo_date"]
        row = mapa_sem.get(dom_d)
        celebrados_lista = celebrados_por_domingo.get(dom_d, [])
        cnt_celebrados = max(len(celebrados_lista), row.ascendens_congruentes_semana if row else 0)
        cnt_contactos_unicos = len(leads_unicos_por_domingo.get(dom_d, set()))
        cnt_contactos = cnt_contactos_unicos if cnt_contactos_unicos > 0 else (row.contactos_logrados if row else 0)
        iluminada = bool(cnt_celebrados > 0 or (row and row.semana_iluminada))
        if iluminada:
            semanas_iluminadas_total += 1

        es_actual = dom_d == sem_ref["domingo_date"]
        es_futura = dom_d > sem_ref["domingo_date"]
        semanas_out.append(
            {
                "semana_num": item["semana_num"],
                "ciclo_28_num": item["ciclo_28_num"],
                "trimestre": item["trimestre"],
                "anio_civil": item["anio"],
                "fecha_domingo": item["fecha_domingo"],
                "fecha_sabado": item["fecha_sabado"],
                "contactos_logrados": cnt_contactos,
                "meta_contactos": row.meta_contactos if row else meta_sem,
                "ascendens_congruentes_semana": cnt_celebrados,
                "badge_multi": f"+{cnt_celebrados}" if cnt_celebrados >= 2 else ("+1" if cnt_celebrados == 1 else ""),
                "celebrados": celebrados_lista,
                "semana_iluminada": iluminada,
                "es_semana_actual": es_actual,
                "es_semana_futura": es_futura,
            }
        )

    # 5 Anillos Laborales (Lun · Mar · Mié · Jue · Vie · 5 × 2 = 10) + Actividad Extra de Fin de Semana
    dom_hoy = sem_ref["domingo_date"]
    anillos_diarios = []
    contactos_lun_vie = 0
    for idx_d, etiqueta_corta, nombre_dia in DIAS_LABORALES_LUN_VIE:
        f_dia = dom_hoy + timedelta(days=idx_d)
        c_dia = len(leads_unicos_por_fecha.get(f_dia, set()))
        contactos_lun_vie += c_dia
        anillos_diarios.append(
            {
                "dia_idx": idx_d,
                "letra": etiqueta_corta,
                "nombre": nombre_dia,
                "fecha": f_dia.isoformat(),
                "contactos": c_dia,
                "meta_diaria": 2,
                "progreso_ratio": round(min(1.0, c_dia / 2.0), 2),
                "cerrado": c_dia >= 2,
                "es_hoy": f_dia == hoy,
            }
        )

    c_dom = len(leads_unicos_por_fecha.get(dom_hoy, set()))
    c_sab = len(leads_unicos_por_fecha.get(dom_hoy + timedelta(days=6), set()))
    extra_finde = c_dom + c_sab
    contactos_semana_activa = len(leads_unicos_por_domingo.get(dom_hoy, set()))
    if contactos_semana_activa == 0:
        row_actual = mapa_sem.get(dom_hoy)
        if row_actual and row_actual.contactos_logrados:
            contactos_semana_activa = row_actual.contactos_logrados

    estado_dia = construir_estado_dia_operativo(sem_ref["dia_semana_dom0"])
    termometro = calcular_termometro_bono_50k_sherpa(db, sherpa, dom_inicio_ruta=dom_ancla)

    return {
        "ok": True,
        "sherpa_id": sk,
        "sherpa_nombre": OFFICIAL_SHERPA_101_NAME if sk == "101" else sherpa.nombre,
        "modo_horizonte": modo_horizonte,
        "anio": anio or sem_hoy_personal["anio"],
        "anio_ruta": sem_hoy_personal["anio_ruta"],
        "fecha_inicio_agenda": dom_inicio_bloque.isoformat(),
        "fecha_fin_horizonte": sab_fin_bloque.isoformat(),
        "regla_calendario": "CORTE_DOM_SAB_HABITO_LUN_VIE_5X2",
        "total_semanas_horizonte": len(semanas_out),
        "total_semanas_anio": len(semanas_out),
        "semanas_iluminadas": semanas_iluminadas_total,
        "estado_dia_operativo": estado_dia,
        "semana_actual": {
            "anio": sem_ref["anio"],
            "anio_ruta": sem_hoy_personal["anio_ruta"],
            "semana_num": sem_ref["semana_num"],
            "total_semanas": 52 if modo_horizonte == "HORIZONTE_PERSONAL_52_SEMANAS" else len(semanas_out),
            "ciclo_28_num": sem_ref["ciclo_28_num"],
            "dia_semana_dom0": sem_ref["dia_semana_dom0"],
            "fecha_domingo": sem_ref["fecha_domingo"],
            "fecha_sabado": sem_ref["fecha_sabado"],
            "contactos_semana": contactos_semana_activa,
            "contactos_lun_vie": contactos_lun_vie,
            "meta_contactos_semana": meta_sem,
            "pct_contactos_semana": round(min(100.0, (contactos_semana_activa / float(meta_sem)) * 100.0), 1),
        },
        "anillos_diarios_semana": anillos_diarios,
        "actividad_extra_fin_semana": {
            "contactos_domingo": c_dom,
            "contactos_sabado": c_sab,
            "total_extra": extra_finde,
            "es_fin_de_semana_hoy": sem_ref["dia_semana_dom0"] in (0, 6),
        },
        "termometro_bono_50k": termometro,
        "semanas": semanas_out,
    }


def ejecutar_siembra_rapida(db: Session, sherpa: Sherpa, payload: SiembraRapidaIn) -> dict:
    sk = clave_sherpa(sherpa)
    sherpa_display = OFFICIAL_SHERPA_101_NAME if sk == "101" else (sherpa.nombre or f"Sherpa {sk}")

    nombre_completo, nombre_cercano = resolver_identidad_dual(
        nombre=payload.nombre,
        nombre_cercano=payload.nombre_cercano,
        nombre_completo=payload.nombre_completo,
    )
    try:
        tel_e164, tel_norm = validar_y_normalizar_telefono_opcional(
            payload.telefono, preservar_prefijo_mas=True
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    now_utc = datetime.now(timezone.utc)
    f_op = payload.fecha_operativa or hoy_mexico()
    sem_inst = calcular_semana_institucional_dom_sab(f_op)
    dom_ancla = _asegurar_ancla_inicio_agenda_en_escritura(db, sherpa, sem_inst["domingo_date"])
    sem_info = calcular_semana_horizonte_personal(dom_ancla, f_op)

    # Resolución estricta de prospecto existente por sherpa_id:
    # 1) lead_id explícito -> 2) teléfono de 10 dígitos (si no es None) -> 3) nombre_completo normalizado
    lead = None
    if payload.lead_id:
        lead = db.get(Lead, payload.lead_id)
        if lead and lead.sherpa_id not in (sk, sherpa.id):
            raise HTTPException(403, "Acceso no autorizado a este prospecto.")
        if lead and bool(getattr(lead, "is_cancelled", False)):
            lead = None

    if not lead and tel_e164 is not None and len(tel_norm) == 10:
        lead = (
            query_leads_sherpa(db, sherpa)
            .filter(
                Lead.is_cancelled == False,  # noqa: E712
                (Lead.telefono_normalizado == tel_norm) | (Lead.telefono == tel_e164),
            )
            .first()
        )

    if not lead and nombre_completo:
        clave_busqueda = normalizar_clave_nombre_completo(nombre_completo)
        if clave_busqueda:
            for cand in query_leads_sherpa(db, sherpa).filter(Lead.is_cancelled == False).all():  # noqa: E712
                if normalizar_clave_nombre_completo(cand.nombre) == clave_busqueda:
                    lead = cand
                    break

    if not lead:
        if tel_e164 is not None:
            colision_global = db.query(Lead).filter(Lead.telefono == tel_e164).first()
            if colision_global and colision_global.sherpa_id not in (sk, sherpa.id):
                raise HTTPException(409, "Este número telefónico ya se encuentra registrado en otra cartera activa.")
            if colision_global and colision_global.sherpa_id in (sk, sherpa.id) and bool(colision_global.is_cancelled):
                colision_global.is_cancelled = False
                lead = colision_global

    if not lead:
        lead = Lead(
            sherpa_id=sk,
            nombre=nombre_completo,
            nombre_cercano=nombre_cercano,
            telefono=tel_e164,
            telefono_normalizado=tel_norm,
            canal_captacion="agenda_viva_52",
            optin_whatsapp=True,
            optin_fecha=now_utc,
            optin_origen="protocolo_2_pasos",
            sede_experiencia=payload.sede_experiencia,
            mensaje_enviado=True,
            paso_whatsapp_actual=payload.paso,
            etapa_pipeline="Estudio Agendado" if payload.paso == 2 else "Paso 1 Enviado",
            creado_en=now_utc,
            actualizado_en=now_utc,
        )
        db.add(lead)
        db.flush()
    else:
        if nombre_completo and normalizar_clave_nombre_completo(lead.nombre) != normalizar_clave_nombre_completo(nombre_completo):
            lead.nombre = nombre_completo
        elif not lead.nombre:
            lead.nombre = nombre_completo
        lead.nombre_cercano = nombre_cercano or lead.nombre_cercano or derivar_nombre_cercano(lead.nombre)
        if tel_e164 is not None and lead.telefono != tel_e164:
            colision_global = db.query(Lead).filter(Lead.id != lead.id, Lead.telefono == tel_e164).first()
            if colision_global:
                raise HTTPException(409, "Este número telefónico ya se encuentra asignado a otro registro.")
            lead.telefono = tel_e164
            lead.telefono_normalizado = tel_norm
        lead.sede_experiencia = payload.sede_experiencia or lead.sede_experiencia
        lead.mensaje_enviado = True
        lead.paso_whatsapp_actual = max(lead.paso_whatsapp_actual or 0, payload.paso)
        if payload.paso == 2 and lead.etapa_pipeline in ("Lead", "Paso 1 Enviado", "Estudio T0"):
            lead.etapa_pipeline = "Estudio Agendado"
        lead.actualizado_en = now_utc

    texto_seguro = construir_guion_2_pasos(
        nombre_prospecto=lead.nombre,
        nombre_sherpa=sherpa_display,
        paso=payload.paso,
        sede_experiencia=payload.sede_experiencia,
        horario_cita=payload.horario_cita,
        trato_formal=bool(payload.trato_formal),
        nombre_cercano=lead.nombre_cercano,
    )
    wa_url = construir_enlace_whatsapp(lead.telefono, texto_seguro)

    tipo_paso = "PASO_1_PRESENCIA" if payload.paso == 1 else "PASO_2_INVITACION_ESTUDIO"
    act = ActividadSiembraDiaria(
        sherpa_id=sk,
        lead_id=lead.id,
        fecha_local=f_op,
        anio=sem_info["anio"],
        semana_num=sem_info["semana_num"],
        fecha_domingo=sem_info["domingo_date"],
        dia_semana_dom0=sem_info["dia_semana_dom0"],
        tipo_paso=tipo_paso,
        sede_experiencia=payload.sede_experiencia,
        wa_url=wa_url,
        safety_ok=True,
        creado_en=now_utc,
    )
    db.add(act)
    db.flush()

    # Contabilizar prospectos únicos por semana (evitando inflar el contador si se registra Paso 1 y Paso 2 al mismo lead)
    unicos_sem = {
        str(r[0])
        for r in db.query(ActividadSiembraDiaria.lead_id)
        .filter(
            ActividadSiembraDiaria.sherpa_id == sk,
            ActividadSiembraDiaria.fecha_domingo == sem_info["domingo_date"],
        )
        .all()
        if r[0]
    }
    total_unicos_semana = len(unicos_sem)

    sem_row = (
        db.query(AgendaSemana52)
        .filter_by(sherpa_id=sk, fecha_domingo=sem_info["domingo_date"])
        .first()
    )
    if not sem_row:
        sem_row = AgendaSemana52(
            sherpa_id=sk,
            anio=sem_info["anio"],
            semana_num=sem_info["semana_num"],
            ciclo_28_num=sem_info["ciclo_28_num"],
            fecha_domingo=sem_info["domingo_date"],
            fecha_sabado=sem_info["sabado_date"],
            meta_contactos=sherpa.meta_contactos_semana or 10,
            contactos_logrados=total_unicos_semana,
        )
        db.add(sem_row)
    else:
        sem_row.semana_num = sem_info["semana_num"]
        sem_row.ciclo_28_num = sem_info["ciclo_28_num"]
        sem_row.contactos_logrados = total_unicos_semana

    db.commit()
    db.refresh(lead)

    overview = obtener_overview_agenda52(db, sherpa, fecha_ref=f_op)
    return {
        "ok": True,
        "lead_id": lead.id,
        "nombre": lead.nombre,
        "nombre_completo": lead.nombre,
        "nombre_cercano": lead.nombre_cercano or derivar_nombre_cercano(lead.nombre),
        "telefono": lead.telefono,
        "tiene_telefono": bool(lead.telefono),
        "paso": payload.paso,
        "trato_formal": bool(payload.trato_formal),
        "tipo_paso": tipo_paso,
        "etapa_pipeline": lead.etapa_pipeline,
        "texto_whatsapp": texto_seguro,
        "wa_url": wa_url,
        "semana_actual": overview["semana_actual"],
        "anillos_diarios_semana": overview["anillos_diarios_semana"],
        "actividad_extra_fin_semana": overview["actividad_extra_fin_semana"],
        "estado_dia_operativo": overview["estado_dia_operativo"],
    }


def acreditar_ronda_cero_omision(
    db: Session,
    sherpa: Sherpa | None,
    lead: Lead,
    payload: CelebrarAscendensIn,
    desde_webhook: bool = False,
    referencia_pago_id: str | None = None,
) -> dict:
    """Máquina de Estados de las 3 Rondas Consecutivas de 28 Días (Cero Omisión):
    - Cada ronda (1/3, 2/3, 3/3) exige 2 cajas (1 MultiSinergix® + 1 AminoSinergix®) + Estudio de Edad Metabólica del ciclo.
    - Si falta cualquiera de los 2 requisitos o solo compra 1 caja, NO consolida la ronda.
    - Si se excede el ciclo de 28 días sin completar la ronda en curso, se reinicia la cuenta en Ronda 1/3 y entra relevo 51+.
    - Solo al cerrar Ronda 3/3 adquiere `es_ascendens_consolidado = True` (`1 / 50` hacia los $50,000.00 MXN).
    """
    now_utc = datetime.now(timezone.utc)
    f_op = payload.fecha_operacion or payload.fecha_conversion or hoy_mexico()
    sk = clave_sherpa(sherpa) if sherpa is not None else str(lead.sherpa_id or "")

    if payload.sede_experiencia:
        lead.sede_experiencia = payload.sede_experiencia
    if payload.autoenvio_saas_active is not None:
        lead.autoenvio_saas_active = bool(payload.autoenvio_saas_active)

    # 1. Verificar antes si existe una ronda previa vencida (> 28 días) que rompa la continuidad consecutiva
    serie_actual = int(lead.intento_consolidacion_serie or 1)
    ronda_abierta = (
        db.query(RondaAscendensCiclo)
        .filter_by(lead_id=lead.id, intento_serie=serie_actual, estado_ronda="EN_CURSO")
        .order_by(RondaAscendensCiclo.ronda_num.asc())
        .first()
    )
    reinicio_aplicado = False
    promovidos_relevo: list[str] = []

    if ronda_abierta and f_op > ronda_abierta.fecha_limite_ciclo and not ronda_abierta.ronda_completada:
        promovidos_relevo = _reiniciar_serie_por_omision(db, sherpa, lead, ronda_rota=ronda_abierta)
        serie_actual = int(lead.intento_consolidacion_serie or 1)
        ronda_abierta = None
        reinicio_aplicado = True
    elif not ronda_abierta and int(lead.rondas_consecutivas_completadas or 0) in (1, 2):
        ultima_ok = (
            db.query(RondaAscendensCiclo)
            .filter_by(lead_id=lead.id, intento_serie=serie_actual, estado_ronda="COMPLETADA")
            .order_by(RondaAscendensCiclo.ronda_num.desc())
            .first()
        )
        if ultima_ok and f_op > (ultima_ok.fecha_limite_ciclo + timedelta(days=28)):
            promovidos_relevo = _reiniciar_serie_por_omision(db, sherpa, lead, ronda_rota=None)
            serie_actual = int(lead.intento_consolidacion_serie or 1)
            reinicio_aplicado = True

    completadas = int(lead.rondas_consecutivas_completadas or 0)

    # 2. Determinar ronda objetivo respetando secuencia 1 -> 2 -> 3 sin saltos
    if payload.ronda_num is not None and not reinicio_aplicado:
        target_ronda = int(payload.ronda_num)
        if target_ronda > completadas + 1:
            raise HTTPException(
                status_code=409,
                detail={
                    "ok": False,
                    "codigo": "SECUENCIA_RONDAS_INVALIDA",
                    "mensaje": (
                        f"Regla de Cero Omisión: no es posible acreditar la Ronda {target_ronda}/3 "
                        f"sin haber completado antes la Ronda {completadas + 1}/3."
                    ),
                    "ronda_requerida": completadas + 1,
                },
            )
    else:
        target_ronda = 1 if reinicio_aplicado else min(3, completadas + 1)

    # 3. Obtener o abrir registro de `RondaAscendensCiclo`
    ronda_row = (
        db.query(RondaAscendensCiclo)
        .filter_by(lead_id=lead.id, intento_serie=serie_actual, ronda_num=target_ronda)
        .first()
    )
    if not ronda_row:
        if target_ronda == 1:
            f_ini = f_op
            f_lim = f_ini + timedelta(days=27)
        else:
            prev_row = (
                db.query(RondaAscendensCiclo)
                .filter_by(lead_id=lead.id, intento_serie=serie_actual, ronda_num=target_ronda - 1)
                .first()
            )
            f_ini = (prev_row.fecha_limite_ciclo + timedelta(days=1)) if prev_row else f_op
            f_lim = f_ini + timedelta(days=27)
            if f_op > f_lim:
                promovidos_relevo = _reiniciar_serie_por_omision(db, sherpa, lead, ronda_rota=None)
                serie_actual = int(lead.intento_consolidacion_serie or 1)
                target_ronda = 1
                f_ini = f_op
                f_lim = f_ini + timedelta(days=27)
                reinicio_aplicado = True

        ronda_row = RondaAscendensCiclo(
            lead_id=lead.id,
            sherpa_id=sk,
            intento_serie=serie_actual,
            ronda_num=target_ronda,
            fecha_inicio_ciclo=f_ini,
            fecha_limite_ciclo=f_lim,
            estado_ronda="EN_CURSO",
        )
        db.add(ronda_row)
        db.flush()

    # 4. Evaluar par indivisible de 2 cajas (1 MultiSinergix® + 1 AminoSinergix®)
    compra_explicita: bool | None = None
    c_multi = ronda_row.cajas_multisinergix
    c_amino = ronda_row.cajas_aminosinergix

    if payload.cajas_multisinergix is not None or payload.cajas_aminosinergix is not None:
        c_multi = int(payload.cajas_multisinergix if payload.cajas_multisinergix is not None else 0)
        c_amino = int(payload.cajas_aminosinergix if payload.cajas_aminosinergix is not None else 0)
        compra_explicita = (c_multi >= 1 and c_amino >= 1)
        if (c_multi + c_amino) > 0 and not compra_explicita:
            lead.alerta_recompra_asimetrica = True
    elif payload.compra_dual_2_cajas is not None:
        compra_explicita = bool(payload.compra_dual_2_cajas)
        c_multi = 1 if compra_explicita else 0
        c_amino = 1 if compra_explicita else 0
    elif payload.protocolo_dual_sinergix_activo is not None:
        compra_explicita = bool(payload.protocolo_dual_sinergix_activo)
        c_multi = 1 if compra_explicita else 0
        c_amino = 1 if compra_explicita else 0

    if compra_explicita is not None:
        ronda_row.cajas_multisinergix = c_multi
        ronda_row.cajas_aminosinergix = c_amino
        ronda_row.compra_dual_verificada = compra_explicita
        if compra_explicita:
            ronda_row.fecha_compra_dual = f_op
            if referencia_pago_id:
                ronda_row.referencia_pago_id = referencia_pago_id
            lead.protocolo_dual_sinergix_activo = True
            lead.alerta_recompra_asimetrica = False
        else:
            lead.protocolo_dual_sinergix_activo = False

    # 5. Evaluar Estudio de Edad Metabólica del ciclo (NOM-004: solo sello operativo de realización)
    estudio_explicito: bool | None = None
    if payload.estudio_edad_metabolica_ciclo is not None:
        estudio_explicito = bool(payload.estudio_edad_metabolica_ciclo)
    elif payload.estudio_edad_metabolica_t0 is not None:
        estudio_explicito = bool(payload.estudio_edad_metabolica_t0)

    if estudio_explicito is not None:
        ronda_row.estudio_ciclo_verificado = estudio_explicito
        if estudio_explicito:
            ronda_row.fecha_estudio = f_op
            ronda_row.sede_estudio = payload.sede_experiencia or lead.sede_experiencia
            if target_ronda == 1:
                lead.estudio_edad_metabolica_t0 = True
                if not lead.estudio_t0_fecha:
                    lead.estudio_t0_fecha = now_utc
        elif target_ronda == 1:
            lead.estudio_edad_metabolica_t0 = False

    lead.ronda_actual_en_curso = target_ronda
    lead.compra_dual_ciclo_actual = bool(ronda_row.compra_dual_verificada)
    lead.estudio_metabolico_ciclo_actual = bool(ronda_row.estudio_ciclo_verificado)
    lead.fecha_inicio_ciclo_actual = ronda_row.fecha_inicio_ciclo
    lead.actualizado_en = now_utc

    # 6. Candado estricto de Cero Omisión
    faltantes: list[str] = []
    if not ronda_row.estudio_ciclo_verificado:
        faltantes.append(
            f"estudio_edad_metabolica_t0 ({target_ronda}.º Estudio de Edad Metabólica en Centro de Experiencia Sinergix)"
        )
    if not ronda_row.compra_dual_verificada:
        faltantes.append(
            f"protocolo_dual_sinergix_activo (Compra verificada de 2 cajas: 1 MultiSinergix® + 1 AminoSinergix® en Ronda {target_ronda}/3)"
        )
    if target_ronda == 1 and not lead.autoenvio_saas_active:
        faltantes.append("autoenvio_saas_active (Suscripción activa cada 28 días)")

    if faltantes:
        db.commit()
        if payload.permitir_registro_parcial or desde_webhook:
            term = calcular_termometro_bono_50k_sherpa(db, sherpa) if sherpa else None
            return {
                "ok": True,
                "lead_id": lead.id,
                "nombre": lead.nombre,
                "ronda_num": target_ronda,
                "ronda_completada": False,
                "rondas_consecutivas_completadas": int(lead.rondas_consecutivas_completadas or 0),
                "es_ascendens_consolidado": bool(lead.es_ascendens_consolidado),
                "reinicio_por_omision_previa": reinicio_aplicado,
                "llaves_faltantes": faltantes,
                "termometro_bono_50k": term,
            }
        raise HTTPException(
            status_code=409,
            detail={
                "ok": False,
                "codigo": "CANDADO_CERO_OMISION_INCOMPLETO",
                "ronda_num": target_ronda,
                "mensaje": (
                    f"Candado de Cero Omisión incompleto en Ronda {target_ronda}/3: se requiere verificar tanto "
                    "la compra de sus 2 cajas (1 MultiSinergix® + 1 AminoSinergix®) como la realización "
                    "de su Estudio de Edad Metabólica del ciclo."
                ),
                "llaves_faltantes": faltantes,
            },
        )

    # 7. Ronda acreditada al 100 % (Compra Dual + Estudio del Ciclo cumplidos)
    ronda_row.ronda_completada = True
    ronda_row.estado_ronda = "COMPLETADA"
    ronda_row.completada_en = now_utc
    lead.rondas_consecutivas_completadas = max(int(lead.rondas_consecutivas_completadas or 0), target_ronda)
    lead.optin_whatsapp = True
    if not lead.optin_fecha:
        lead.optin_fecha = now_utc

    sem_inst = calcular_semana_institucional_dom_sab(f_op)
    dom_ancla = _asegurar_ancla_inicio_agenda_en_escritura(db, sherpa, sem_inst["domingo_date"])
    sem_info = calcular_semana_horizonte_personal(dom_ancla, f_op)

    wa_url_dia1 = ""
    mensaje_dia1 = ""
    total_semana = 0

    if target_ronda == 1:
        if not lead.posicion_escudo:
            lead.posicion_escudo = _asignar_posicion_escudo(db, sherpa, lead.id) if sherpa else 1
        lead.es_ascendens_congruente = True
        lead.semana_conversion_domingo = sem_info["domingo_date"]
        lead.semana_conversion_anio = sem_info["anio"]
        lead.semana_conversion_num = sem_info["semana_num"]
        lead.etapa_pipeline = "Sprint Activo"
        lead.dia_actual_sprint = 1
        lead.fase_actual = "Reset"
        lead.sprint_inicio = now_utc
        if not lead.adherencia_acumulada or float(lead.adherencia_acumulada) == 0.0:
            lead.adherencia_acumulada = 100.0
        db.flush()

        # Pre-abrir Ronda 2/3 para seguimiento consecutivo en los siguientes 28 días
        existe_r2 = (
            db.query(RondaAscendensCiclo)
            .filter_by(lead_id=lead.id, intento_serie=serie_actual, ronda_num=2)
            .first()
        )
        f_ini_r2 = ronda_row.fecha_limite_ciclo + timedelta(days=1)
        if not existe_r2:
            db.add(
                RondaAscendensCiclo(
                    lead_id=lead.id,
                    sherpa_id=sk,
                    intento_serie=serie_actual,
                    ronda_num=2,
                    fecha_inicio_ciclo=f_ini_r2,
                    fecha_limite_ciclo=f_ini_r2 + timedelta(days=27),
                    estado_ronda="EN_CURSO",
                )
            )
        lead.ronda_actual_en_curso = 2
        lead.compra_dual_ciclo_actual = False
        lead.estudio_metabolico_ciclo_actual = False
        lead.fecha_inicio_ciclo_actual = f_ini_r2

        if sherpa is not None:
            total_semana = (
                query_leads_sherpa(db, sherpa)
                .filter(
                    Lead.is_cancelled == False,  # noqa: E712
                    Lead.semana_conversion_domingo == sem_info["domingo_date"],
                    Lead.es_ascendens_congruente == True,  # noqa: E712
                )
                .count()
            )
            sem_row = (
                db.query(AgendaSemana52)
                .filter_by(sherpa_id=sk, fecha_domingo=sem_info["domingo_date"])
                .first()
            )
            if not sem_row:
                sem_row = AgendaSemana52(
                    sherpa_id=sk,
                    anio=sem_info["anio"],
                    semana_num=sem_info["semana_num"],
                    ciclo_28_num=sem_info["ciclo_28_num"],
                    fecha_domingo=sem_info["domingo_date"],
                    fecha_sabado=sem_info["sabado_date"],
                    meta_contactos=sherpa.meta_contactos_semana or 10,
                    ascendens_congruentes_semana=total_semana,
                    semana_iluminada=True,
                    celebrada_en=now_utc,
                )
                db.add(sem_row)
            else:
                sem_row.semana_num = sem_info["semana_num"]
                sem_row.ciclo_28_num = sem_info["ciclo_28_num"]
                sem_row.ascendens_congruentes_semana = total_semana
                sem_row.semana_iluminada = True
                sem_row.celebrada_en = now_utc

        if not desde_webhook:
            ya_enviado_spr01 = (
                db.query(EventoSprint)
                .filter_by(lead_id=lead.id, plantilla="SPR_01")
                .first()
            )
            if not ya_enviado_spr01:
                envio_dia1 = enviar_plantilla(db, lead, "SPR_01", dia=1)
                mensaje_dia1 = envio_dia1["texto"]
                wa_url_dia1 = construir_enlace_whatsapp(lead.telefono, mensaje_dia1)

    elif target_ronda == 2:
        lead.es_ascendens_congruente = True
        lead.ciclos_renovados = max(int(lead.ciclos_renovados or 0), 1)
        lead.dia_actual_sprint = 1
        lead.fase_actual = "Reset"
        lead.etapa_pipeline = "Sprint Activo"

        existe_r3 = (
            db.query(RondaAscendensCiclo)
            .filter_by(lead_id=lead.id, intento_serie=serie_actual, ronda_num=3)
            .first()
        )
        f_ini_r3 = ronda_row.fecha_limite_ciclo + timedelta(days=1)
        if not existe_r3:
            db.add(
                RondaAscendensCiclo(
                    lead_id=lead.id,
                    sherpa_id=sk,
                    intento_serie=serie_actual,
                    ronda_num=3,
                    fecha_inicio_ciclo=f_ini_r3,
                    fecha_limite_ciclo=f_ini_r3 + timedelta(days=27),
                    estado_ronda="EN_CURSO",
                )
            )
        lead.ronda_actual_en_curso = 3
        lead.compra_dual_ciclo_actual = False
        lead.estudio_metabolico_ciclo_actual = False
        lead.fecha_inicio_ciclo_actual = f_ini_r3

    elif target_ronda == 3:
        lead.es_ascendens_congruente = True
        lead.es_ascendens_consolidado = True
        lead.fecha_consolidacion_3_rondas = f_op
        lead.ciclos_renovados = max(int(lead.ciclos_renovados or 0), 2)
        lead.ronda_actual_en_curso = 3
        lead.compra_dual_ciclo_actual = True
        lead.estudio_metabolico_ciclo_actual = True
        lead.dia_actual_sprint = 1
        lead.fase_actual = "Consolidado"
        lead.etapa_pipeline = "Consolidado 3/3"

    if sherpa is not None:
        _reordenar_y_promover_escudo_sherpa(db, sherpa)

    db.commit()
    db.refresh(lead)

    termometro = (
        calcular_termometro_bono_50k_sherpa(db, sherpa, dom_inicio_ruta=dom_ancla)
        if sherpa is not None
        else None
    )
    pos = int(lead.posicion_escudo or 1)
    if target_ronda == 3:
        msg_cel = (
            f"¡Consolidación 3/3 acreditada para {lead.nombre}! Computa oficialmente como Ascendens Consolidado "
            f"({termometro['slots_bono_ocupados'] if termometro else 1} / 50) hacia el Bono de Organización de $50,000.00 MXN."
        )
    else:
        msg_cel = (
            f"Ronda {target_ronda}/3 acreditada para {lead.nombre} (2 cajas + {target_ronda}.º Estudio de Edad Metabólica). "
            f"Avanza en seguimiento hacia su consolidación 3/3."
        )

    return {
        "ok": True,
        "lead_id": lead.id,
        "nombre": lead.nombre,
        "ronda_acreditada": target_ronda,
        "ronda_completada": True,
        "rondas_consecutivas_completadas": int(lead.rondas_consecutivas_completadas or 0),
        "es_ascendens_consolidado": bool(lead.es_ascendens_consolidado),
        "reinicio_por_omision_previa": reinicio_aplicado,
        "promovidos_relevo_51": promovidos_relevo,
        "posicion_escudo": pos,
        "categoria_posicion": "BONO_ORGANIZACION_50" if pos <= 50 else "RESERVA_SOLIDEZ_51_PLUS",
        "semana_iluminada": True,
        "semana_num": sem_info["semana_num"],
        "ciclo_28_num": sem_info["ciclo_28_num"],
        "fecha_domingo": sem_info["fecha_domingo"],
        "fecha_sabado": sem_info["fecha_sabado"],
        "ascendens_congruentes_semana": max(1, total_semana),
        "badge_multi": f"+{total_semana}" if total_semana >= 2 else "+1",
        "dia_actual_sprint": lead.dia_actual_sprint,
        "wa_url_dia1": wa_url_dia1,
        "mensaje_dia1": mensaje_dia1,
        "mensaje_celebracion": msg_cel,
        "termometro_bono_50k": termometro,
    }


def celebrar_nuevo_ascendens_congruente(
    db: Session,
    sherpa: Sherpa,
    lead_id: str,
    payload: CelebrarAscendensIn,
) -> dict:
    """Endpoint unificado de acreditación de Ronda 1/3 · 2/3 · 3/3 bajo la Regla de Cero Omisión."""
    sk = clave_sherpa(sherpa)
    lead = db.get(Lead, lead_id)
    if not lead:
        raise HTTPException(404, "Prospecto no encontrado.")
    if lead.sherpa_id not in (sk, sherpa.id):
        raise HTTPException(403, "Acceso no autorizado a este registro.")

    return acreditar_ronda_cero_omision(
        db=db,
        sherpa=sherpa,
        lead=lead,
        payload=payload,
        desde_webhook=False,
    )


def _construir_mensaje_escudo_cercano(lead: Lead, codigo_alerta: str, dia: int, ronda_en_curso: int = 1) -> str:
    nom = formatear_vocativo_contacto(lead.nombre_cercano, lead.nombre, trato_formal=False)
    sede = (lead.sede_experiencia or "Centro de Experiencia Sinergix Puebla").strip()
    mensajes = {
        "OMISION_ESTUDIO_CICLO": (
            f"¡Hola {nom}! Ya quedó lista la entrega de tus 2 cajas de este ciclo (Ronda {ronda_en_curso}/3). "
            f"Para completar tu seguimiento sin omisión antes del día 28, ¿qué día de esta semana te queda bien "
            f"pasar a tu Estudio de Edad Metabólica en nuestro {sede}?"
        ),
        "OMISION_COMPRA_DUAL": (
            f"¡Hola {nom}! Estamos cerrando tu Ronda {ronda_en_curso}/3 (Día {dia}/28) y quiero asegurarme de que "
            f"no se interrumpa tu sinergia completa de 2 cajas (MultiSinergix® + AminoSinergix®). "
            f"¿Te apoyo para dejar lista tu renovación hoy?"
        ),
        "DIA_25": (
            f"¡Hola {nom}! Hoy llegas al Día 25 de tu ciclo de 28 días. Para mantener sin pausa tus 2 cajas "
            f"de MultiSinergix® y AminoSinergix® y agendar tu siguiente Estudio de Edad Metabólica en el {sede}, "
            f"¿confirmamos tu renovación y tu horario?"
        ),
        "DIA_28": (
            f"¡Felicidades {nom}, hoy cumples el Día 28 de tu ciclo! Te espero en nuestro {sede} para realizar "
            f"tu Estudio de Edad Metabólica de seguimiento y cerrar juntos tu Ronda {ronda_en_curso}/3."
        ),
        "SIN_SINCRO_ECO": (
            f"¡Hola {nom}! Vi que llevas {lead.dias_consecutivos_sin_sincro} días sin sincronizar tu banda "
            f"EcoSinergix. ¿Todo bien? Avísame si necesitas apoyo para mantener al día tu Ritmo Vital."
        ),
        "RECOMPRA_ASIMETRICA": (
            f"¡Hola {nom}! Te escribo porque para acreditar tu Ronda {ronda_en_curso}/3 y cuidar tus resultados "
            f"es indispensable el par completo de 2 cajas (MultiSinergix® de día + AminoSinergix® de noche). "
            f"¿Te ayudo a completar tu paquete dual?"
        ),
        "DIA_7_CRITICO": (
            f"¡Hola {nom}! Cerramos tu primera semana del ciclo y quería saludarte para saber cómo te has sentido "
            f"con MultiSinergix®, AminoSinergix® y tu banda EcoSinergix. ¿Tienes 5 minutitos hoy?"
        ),
        "HITO_SPRINT": (
            f"¡Hola {nom}! Hoy cumples el Día {dia} de tu ciclo con MultiSinergix®, AminoSinergix® y tu banda "
            f"EcoSinergix. ¡Muchas felicidades por tu constancia! ¿Cómo te has sentido hoy?"
        ),
    }
    raw = mensajes.get(codigo_alerta, mensajes["HITO_SPRINT"])
    return validate_guion_whatsapp_contacto(raw, formal_usted=False)["texto_seguro"]


def obtener_escudo_conservacion_50(
    db: Session,
    sherpa: Sherpa,
    fecha_ref: date | None = None,
) -> dict:
    """Tablero del Escudo 50 Ascendens sincronizado al 100 % con la Regla de 3 Rondas (Cero Omisión)."""
    sk = clave_sherpa(sherpa)
    hoy = fecha_ref or hoy_mexico()
    dom_ancla = resolver_inicio_horizonte_52(db, sherpa, fecha_ref=hoy)
    termometro = calcular_termometro_bono_50k_sherpa(db, sherpa, dom_inicio_ruta=dom_ancla)

    leads = query_leads_sherpa(db, sherpa).filter(Lead.is_cancelled == False).all()  # noqa: E712

    # Posiciones 1..50 y Reserva 51+ ocupadas exclusivamente por Ascendens con serie vigente sin ruptura
    activos_escudo = [l for l in leads if _es_lead_en_serie_activa(l)]
    activos_escudo.sort(
        key=lambda x: (
            int(x.posicion_escudo) if x.posicion_escudo and x.posicion_escudo > 0 else 9999,
            x.nombre or "",
        )
    )

    usados = {int(l.posicion_escudo) for l in activos_escudo if l.posicion_escudo and l.posicion_escudo > 0}
    next_free = 1
    mapa_pos: dict[int, Lead] = {}
    for l in activos_escudo:
        if l.posicion_escudo and int(l.posicion_escudo) > 0 and int(l.posicion_escudo) not in mapa_pos:
            mapa_pos[int(l.posicion_escudo)] = l
        else:
            while next_free in usados or next_free in mapa_pos:
                next_free += 1
            mapa_pos[next_free] = l
            usados.add(next_free)

    def _resumen_ronda_lead(ocupante: Lead) -> dict:
        rondas_ok = int(getattr(ocupante, "rondas_consecutivas_completadas", 0) or 0)
        consolidado = _es_lead_consolidado_3_de_3(ocupante)
        ronda_curso = 3 if consolidado else max(1, min(3, int(getattr(ocupante, "ronda_actual_en_curso", 0) or (rondas_ok + 1))))
        compra_ok = True if consolidado else bool(getattr(ocupante, "compra_dual_ciclo_actual", False))
        estudio_ok = True if consolidado else bool(getattr(ocupante, "estudio_metabolico_ciclo_actual", False))
        f_ini_ciclo = getattr(ocupante, "fecha_inicio_ciclo_actual", None)
        dia_base = max(1, int(ocupante.dia_actual_sprint or 1))

        if consolidado:
            dia = min(28, dia_base)
            etiqueta_ronda = "Consolidado 3/3"
            compra_mostrada = True
            estudio_mostrado = True
            ronda_proxima_validar = 3
            falta_requisito_ventana_critica = False
        elif rondas_ok in (1, 2) and f_ini_ciclo and hoy < f_ini_ciclo:
            # Cursando los días 1..28 de la ronda recién acreditada (f_ini_ciclo apunta al arranque de la siguiente ronda)
            f_ini_vigente = f_ini_ciclo - timedelta(days=28)
            delta_vig = (hoy - f_ini_vigente).days + 1
            dia = max(1, min(28, max(dia_base, delta_vig if delta_vig >= 1 else 1)))
            etiqueta_ronda = f"Ronda {rondas_ok}/3"
            compra_mostrada = True
            estudio_mostrado = True
            ronda_proxima_validar = min(3, rondas_ok + 1)
            falta_requisito_ventana_critica = False
        elif rondas_ok in (1, 2):
            dia = dia_base
            if f_ini_ciclo and hoy >= f_ini_ciclo:
                delta_d = (hoy - f_ini_ciclo).days + 1
                if 1 <= delta_d <= 35:
                    dia = max(dia, delta_d)
                etiqueta_ronda = f"Ronda {ronda_curso}/3"
                compra_mostrada = compra_ok
                estudio_mostrado = estudio_ok
            else:
                etiqueta_ronda = f"Ronda {rondas_ok}/3"
                compra_mostrada = True if (dia < 21 and not compra_ok and not estudio_ok) else compra_ok
                estudio_mostrado = True if (dia < 21 and not compra_ok and not estudio_ok) else estudio_ok
            ronda_proxima_validar = min(3, rondas_ok + 1)
            falta_requisito_ventana_critica = (21 <= dia <= 28) and (not compra_ok or not estudio_ok)
        else:
            # Ronda 1 iniciada parcialmente (ej. compra verificada en espera de Estudio o viceversa)
            dia = dia_base
            if f_ini_ciclo:
                delta_d = (hoy - f_ini_ciclo).days + 1
                if 1 <= delta_d <= 35:
                    dia = max(dia, delta_d)
            etiqueta_ronda = "Ronda 1/3"
            compra_mostrada = compra_ok
            estudio_mostrado = estudio_ok
            ronda_proxima_validar = 1
            falta_requisito_ventana_critica = (21 <= dia <= 28) and (not compra_ok or not estudio_ok)

        return {
            "rondas_completadas": 3 if consolidado else rondas_ok,
            "ronda_en_curso": ronda_curso,
            "ronda_proxima_validar": ronda_proxima_validar,
            "es_consolidado_3_de_3": consolidado,
            "compra_dual_ciclo": compra_ok,
            "estudio_ciclo": estudio_ok,
            "compra_dual_mostrada": compra_mostrada,
            "estudio_mostrado": estudio_mostrado,
            "dia_efectivo": dia,
            "alerta_cero_omision": falta_requisito_ventana_critica or bool(ocupante.alerta_recompra_asimetrica),
            "etiqueta_ronda": etiqueta_ronda,
        }

    slots_50 = []

    for slot_num in range(1, 51):
        ocupante = mapa_pos.get(slot_num)
        if ocupante:
            adh = float(ocupante.adherencia_acumulada or 0.0)
            sin_sincro = int(ocupante.dias_consecutivos_sin_sincro or 0)
            asim = bool(ocupante.alerta_recompra_asimetrica)
            info_r = _resumen_ronda_lead(ocupante)

            semaforo = (
                "ROJO"
                if (adh < 60 or asim or info_r["dia_efectivo"] >= 28)
                else (
                    "AMARILLO"
                    if (adh < 80 or sin_sincro >= 3 or info_r["alerta_cero_omision"])
                    else ("CONSOLIDADO" if info_r["es_consolidado_3_de_3"] else "SEGUIMIENTO")
                )
            )
            slots_50.append(
                {
                    "slot": slot_num,
                    "ocupado": True,
                    "lead_id": ocupante.id,
                    "nombre": ocupante.nombre,
                    "nombre_cercano": ocupante.nombre_cercano or derivar_nombre_cercano(ocupante.nombre),
                    "telefono": ocupante.telefono,
                    "dia_sprint": info_r["dia_efectivo"],
                    "adherencia_pct": round(adh, 1),
                    "autoenvio_activo": bool(ocupante.autoenvio_saas_active),
                    "es_congruente": bool(ocupante.es_ascendens_congruente),
                    "es_consolidado": info_r["es_consolidado_3_de_3"],
                    "rondas_completadas": info_r["rondas_completadas"],
                    "ronda_en_curso": info_r["ronda_en_curso"],
                    "ronda_proxima_validar": info_r["ronda_proxima_validar"],
                    "compra_dual_ciclo": info_r["compra_dual_mostrada"],
                    "estudio_ciclo": info_r["estudio_mostrado"],
                    "etiqueta_ronda": info_r["etiqueta_ronda"],
                    "alerta_cero_omision": info_r["alerta_cero_omision"],
                    "semaforo": semaforo,
                }
            )
        else:
            slots_50.append(
                {
                    "slot": slot_num,
                    "ocupado": False,
                    "lead_id": None,
                    "nombre": "Posición Disponible",
                    "nombre_cercano": None,
                    "telefono": None,
                    "dia_sprint": 0,
                    "adherencia_pct": 0.0,
                    "autoenvio_activo": False,
                    "es_congruente": False,
                    "es_consolidado": False,
                    "rondas_completadas": 0,
                    "ronda_en_curso": 0,
                    "compra_dual_ciclo": False,
                    "estudio_ciclo": False,
                    "etiqueta_ronda": "Disponible",
                    "alerta_cero_omision": False,
                    "semaforo": "VACANTE",
                }
            )

    reserva_51_plus = []
    for pos_num in sorted(k for k in mapa_pos.keys() if k > 50):
        ocupante = mapa_pos[pos_num]
        adh = float(ocupante.adherencia_acumulada or 0.0)
        info_r = _resumen_ronda_lead(ocupante)
        reserva_51_plus.append(
            {
                "slot": pos_num,
                "ocupado": True,
                "lead_id": ocupante.id,
                "nombre": ocupante.nombre,
                "nombre_cercano": ocupante.nombre_cercano or derivar_nombre_cercano(ocupante.nombre),
                "telefono": ocupante.telefono,
                "dia_sprint": info_r["dia_efectivo"],
                "adherencia_pct": round(adh, 1),
                "autoenvio_activo": bool(ocupante.autoenvio_saas_active),
                "es_congruente": bool(ocupante.es_ascendens_congruente),
                "es_consolidado": info_r["es_consolidado_3_de_3"],
                "rondas_completadas": info_r["rondas_completadas"],
                "ronda_en_curso": info_r["ronda_en_curso"],
                "etiqueta_ronda": info_r["etiqueta_ronda"],
                "categoria": "Reserva de Solidez",
            }
        )

    # Incluir en seguimientos y bitácora ÚNICAMENTE a verdaderos Ascendens (al menos Ronda 1 iniciada o activa)
    candidatos_cola: list[tuple[int, Lead]] = [(p, l) for p, l in sorted(mapa_pos.items())]
    ids_en_mapa = {l.id for l in mapa_pos.values()}
    pos_virtual = max([50] + list(mapa_pos.keys()))
    for l in leads:
        if l.id not in ids_en_mapa and es_ascendens_en_ciclo_escudo(l):
            pos_virtual += 1
            candidatos_cola.append((pos_virtual, l))

    lead_ids_seg = [l.id for _, l in candidatos_cola]
    atendidos_set = set()
    if lead_ids_seg:
        evs = (
            db.query(EventoSprint)
            .filter(EventoSprint.lead_id.in_(lead_ids_seg), EventoSprint.atendido_por_sherpa == True)  # noqa: E712
            .all()
        )
        for ev in evs:
            atendidos_set.add((ev.lead_id, ev.dia, (ev.payload or {}).get("codigo_alerta", "")))

    cola_accionable = []
    bitacora_rondas = []
    alertas_omision_count = 0

    for pos_num, l in candidatos_cola:
        adh = float(l.adherencia_acumulada or 0.0)
        sin_sincro = int(l.dias_consecutivos_sin_sincro or 0)
        asim = bool(l.alerta_recompra_asimetrica)
        info_r = _resumen_ronda_lead(l)
        dia = info_r["dia_efectivo"]
        ronda_c = info_r["ronda_en_curso"]
        if info_r["alerta_cero_omision"]:
            alertas_omision_count += 1

        disparos_lead = []
        if asim:
            disparos_lead.append(
                (
                    1,
                    "CRITICA",
                    "RECOMPRA_ASIMETRICA",
                    f"Cero Omisión · Falta 2.ª Caja (R{ronda_c}/3)",
                    "Compra incompleta de 1 sola caja: se requiere el par MultiSinergix® + AminoSinergix® para acreditar la ronda.",
                )
            )
        elif not info_r["es_consolidado_3_de_3"] and (
            (21 <= dia <= 28 and (not info_r["compra_dual_ciclo"] or not info_r["estudio_ciclo"]))
            or (info_r["compra_dual_ciclo"] and not info_r["estudio_ciclo"])
        ):
            if info_r["compra_dual_ciclo"] and not info_r["estudio_ciclo"]:
                disparos_lead.append(
                    (
                        1,
                        "CRITICA" if dia >= 25 else "ATENCION",
                        "OMISION_ESTUDIO_CICLO",
                        f"Alerta Cero Omisión · Falta {ronda_c}.º Estudio",
                        f"Ya cubrió sus 2 cajas de Ronda {ronda_c}/3 pero falta registrar su Estudio de Edad Metabólica antes del Día 28.",
                    )
                )
            elif not info_r["compra_dual_ciclo"] and info_r["estudio_ciclo"]:
                disparos_lead.append(
                    (
                        1,
                        "CRITICA" if dia >= 25 else "ATENCION",
                        "OMISION_COMPRA_DUAL",
                        f"Alerta Cero Omisión · Falta Compra Dual (R{ronda_c}/3)",
                        f"Realizó su {ronda_c}.º Estudio de Edad Metabólica pero falta verificar la compra de sus 2 cajas antes del Día 28.",
                    )
                )
            else:
                disparos_lead.append(
                    (
                        1,
                        "CRITICA" if dia >= 25 else "ATENCION",
                        "DIA_25" if dia < 28 else "DIA_28",
                        f"Cierre Ronda {ronda_c}/3 · Día {dia}/28",
                        f"Faltan las 2 cajas reglamentarias y el {ronda_c}.º Estudio de Edad Metabólica para no perder continuidad.",
                    )
                )
        elif dia == 25:
            disparos_lead.append(
                (1, "CRITICA", "DIA_25", "Día 25 · Pre-Renovación", "Confirmar continuidad de 2 cajas y cita de Estudio de Edad Metabólica")
            )
        elif dia >= 28:
            disparos_lead.append(
                (1, "CRITICA", "DIA_28", "Día 28 · Cierre de Ciclo", "Verificar Estudio de Edad Metabólica de seguimiento y siguiente ronda")
            )
        elif dia == 7 and adh < 60:
            disparos_lead.append(
                (1, "CRITICA", "DIA_7_CRITICO", "Día 7 · Seguimiento de primera semana", "Acompañamiento cercano en cierre de primera semana")
            )

        if sin_sincro >= 3:
            disparos_lead.append(
                (2, "ATENCION", "SIN_SINCRO_ECO", f"EcoSinergix · {sin_sincro}d sin sincro", "Recordar sincronización de banda EcoSinergix")
            )

        if not disparos_lead and dia in (1, 7, 14, 21):
            disparos_lead.append(
                (3, "HITO", "HITO_SPRINT", f"Seguimiento · Día {dia} ({info_r['etiqueta_ronda']})", f"Saludo de acompañamiento en el Día {dia} de su ciclo")
            )

        cod_principal = disparos_lead[0][2] if disparos_lead else "HITO_SPRINT"
        msg_bitacora = _construir_mensaje_escudo_cercano(l, cod_principal, max(1, dia), ronda_en_curso=ronda_c)
        wa_bitacora = construir_enlace_whatsapp(l.telefono, msg_bitacora)

        bitacora_rondas.append(
            {
                "lead_id": l.id,
                "posicion_escudo": pos_num if l.id in ids_en_mapa else None,
                "en_mapa_50": bool(l.id in ids_en_mapa and pos_num <= 50),
                "es_reserva_solidez": bool(l.id in ids_en_mapa and pos_num > 50),
                "nombre": l.nombre,
                "nombre_cercano": l.nombre_cercano or derivar_nombre_cercano(l.nombre),
                "telefono": l.telefono,
                "tiene_telefono": bool(l.telefono),
                "etiqueta_ronda": info_r["etiqueta_ronda"],
                "es_consolidado": info_r["es_consolidado_3_de_3"],
                "rondas_completadas": info_r["rondas_completadas"],
                "ronda_en_curso": ronda_c,
                "ronda_proxima_validar": info_r["ronda_proxima_validar"],
                "dia_ciclo": max(1, min(28, dia)),
                "compra_dual_ciclo": info_r["compra_dual_mostrada"],
                "estudio_ciclo": info_r["estudio_mostrado"],
                "alerta_cero_omision": info_r["alerta_cero_omision"],
                "codigo_seguimiento": cod_principal,
                "mensaje_whatsapp": msg_bitacora,
                "wa_url": wa_bitacora,
            }
        )

        for orden, nivel, cod, badge, motivo in disparos_lead:
            if (l.id, dia, cod) in atendidos_set:
                continue
            msg_wa = _construir_mensaje_escudo_cercano(l, cod, max(1, dia), ronda_en_curso=ronda_c)
            wa_url = construir_enlace_whatsapp(l.telefono, msg_wa)
            cola_accionable.append(
                {
                    "prioridad_orden": orden,
                    "nivel": nivel,
                    "codigo_alerta": cod,
                    "badge": badge,
                    "posicion_escudo": pos_num,
                    "es_reserva_solidez": pos_num > 50,
                    "lead_id": l.id,
                    "nombre": l.nombre,
                    "nombre_cercano": l.nombre_cercano or derivar_nombre_cercano(l.nombre),
                    "telefono": l.telefono,
                    "tiene_telefono": bool(l.telefono),
                    "dia_sprint": max(1, min(28, dia)),
                    "rondas_completadas": info_r["rondas_completadas"],
                    "ronda_en_curso": ronda_c,
                    "ronda_proxima_validar": info_r["ronda_proxima_validar"],
                    "etiqueta_ronda": info_r["etiqueta_ronda"],
                    "compra_dual_ciclo": info_r["compra_dual_mostrada"],
                    "estudio_ciclo": info_r["estudio_mostrado"],
                    "adherencia_pct": round(adh, 1),
                    "motivo": motivo,
                    "mensaje_whatsapp": msg_wa,
                    "wa_url": wa_url,
                }
            )

    cola_accionable.sort(key=lambda x: (x["prioridad_orden"], x["posicion_escudo"]))

    ocupados_50 = sum(1 for s in slots_50 if s["ocupado"])
    consolidados_en_50 = sum(1 for s in slots_50 if s["ocupado"] and s["es_consolidado"])
    optimos = sum(1 for l in activos_escudo if float(l.adherencia_acumulada or 0) >= 80 and not l.alerta_recompra_asimetrica)
    medios = sum(1 for l in activos_escudo if 60 <= float(l.adherencia_acumulada or 0) < 80)
    criticos = sum(1 for l in activos_escudo if float(l.adherencia_acumulada or 0) < 60 or l.alerta_recompra_asimetrica)

    return {
        "ok": True,
        "sherpa_id": sk,
        "total_en_seguimiento": len(activos_escudo),
        "consolidados_3_de_3": termometro["ascendens_consolidados_3_de_3"],
        "consolidados_en_50": consolidados_en_50,
        "en_seguimiento_r1_r2": termometro["en_seguimiento_activo"],
        "en_ronda_1_de_3": termometro["en_ronda_1_de_3"],
        "en_ronda_2_de_3": termometro["en_ronda_2_de_3"],
        "alertas_cero_omision": alertas_omision_count,
        "slots_ocupados_50": ocupados_50,
        "slots_vacantes_50": 50 - ocupados_50,
        "reserva_solidez_count": len(reserva_51_plus),
        "termometro_bono_50k": termometro,
        "resumen_adherencia": {
            "optimos": optimos,
            "medio": medios,
            "criticos": criticos,
        },
        "cola_accionable": cola_accionable,
        "bitacora_rondas": bitacora_rondas,
        "slots_50": slots_50,
        "reserva_solidez_51_plus": reserva_51_plus,
    }


def atender_accion_escudo(
    db: Session, sherpa: Sherpa, lead_id: str, payload: AtenderEscudoIn
) -> dict:
    sk = clave_sherpa(sherpa)
    lead = db.get(Lead, lead_id)
    if not lead:
        raise HTTPException(404, "Registro no encontrado.")
    if lead.sherpa_id not in (sk, sherpa.id):
        raise HTTPException(403, "Acceso no autorizado a este registro.")

    dia = payload.dia_sprint or int(lead.dia_actual_sprint or 1)
    ronda_c = max(1, int(getattr(lead, "ronda_actual_en_curso", 1) or 1))
    msg_wa = _construir_mensaje_escudo_cercano(lead, payload.tipo_accion, dia, ronda_en_curso=ronda_c)
    wa_url = construir_enlace_whatsapp(lead.telefono, msg_wa)

    ev = EventoSprint(
        lead_id=lead.id,
        dia=dia,
        tipo_evento="nota",
        plantilla=payload.tipo_accion,
        payload={"codigo_alerta": payload.tipo_accion, "nota": payload.nota or "Seguimiento registrado por Sherpa"},
        atendido_por_sherpa=True,
    )
    db.add(ev)
    db.commit()

    return {
        "ok": True,
        "lead_id": lead.id,
        "atendido": True,
        "codigo_alerta": payload.tipo_accion,
        "wa_url": wa_url,
        "mensaje_whatsapp": msg_wa,
    }
