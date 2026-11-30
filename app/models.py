"""Modelos ORM — Sinergix Negocio CRM (Era Sinergix · Agenda Viva 52 · Gobernanza G-nius)."""
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (
    String, Integer, Boolean, Text, DateTime, Date, Numeric, ForeignKey, JSON, UniqueConstraint
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def _uuid() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )


class Sherpa(Base, TimestampMixin):
    __tablename__ = "sherpas"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    google_sub: Mapped[str] = mapped_column(String(64), unique=True)
    email: Mapped[str] = mapped_column(String(160), default="")
    titulo_honorifico: Mapped[str] = mapped_column(String(24), default="")
    nombre: Mapped[str] = mapped_column(String(120), default="")
    telefono_whatsapp: Mapped[str] = mapped_column(String(24), default="")
    api_token: Mapped[str] = mapped_column(String(64), unique=True)
    google_refresh_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    google_access_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    numero_distribuidor: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    meta_contactos_semana: Mapped[int] = mapped_column(Integer, default=10)
    meta_ascendens_activos: Mapped[int] = mapped_column(Integer, default=50)
    fecha_inicio_agenda: Mapped[date | None] = mapped_column(Date, nullable=True)


class Lead(Base, TimestampMixin):
    __tablename__ = "leads"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    sherpa_id: Mapped[str] = mapped_column(String(64), index=True)

    nombre: Mapped[str] = mapped_column(String(160))
    nombre_cercano: Mapped[str | None] = mapped_column(String(120), nullable=True)
    apellido1: Mapped[str] = mapped_column(String(80), default="")
    apellido2: Mapped[str] = mapped_column(String(80), default="")
    telefono: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True, index=True)
    telefono_normalizado: Mapped[str | None] = mapped_column(String(20), nullable=True, default="", index=True)
    email: Mapped[str] = mapped_column(String(160), default="")

    # Consentimiento WhatsApp (política Meta)
    optin_whatsapp: Mapped[bool] = mapped_column(Boolean, default=False)
    optin_fecha: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    optin_origen: Mapped[str | None] = mapped_column(String(40), nullable=True)

    # Seguimiento comercial M.D.O. (2 Pasos WhatsApp)
    mensaje_enviado: Mapped[bool] = mapped_column(Boolean, default=False)
    paso_whatsapp_actual: Mapped[int] = mapped_column(Integer, default=0)
    respondio: Mapped[bool] = mapped_column(Boolean, default=False)
    is_cancelled: Mapped[bool] = mapped_column(Boolean, default=False)
    sede_experiencia: Mapped[str] = mapped_column(
        String(120), default="Centro de Experiencia Sinergix Puebla"
    )

    # Dirección de envío
    calle: Mapped[str] = mapped_column(String(160), default="")
    numero_exterior: Mapped[str] = mapped_column(String(20), default="")
    numero_interior: Mapped[str | None] = mapped_column(String(20), nullable=True)
    colonia: Mapped[str] = mapped_column(String(120), default="")
    codigo_postal: Mapped[str] = mapped_column(String(5), default="")
    ciudad_municipio: Mapped[str] = mapped_column(String(120), default="")
    estado: Mapped[str] = mapped_column(String(80), default="")
    pais: Mapped[str] = mapped_column(String(80), default="México")

    # Red binaria
    distribuidor_patrocinador_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    posicion_red: Mapped[str | None] = mapped_column(String(10), nullable=True)

    # Origen
    canal_captacion: Mapped[str | None] = mapped_column(String(40), nullable=True)
    utm_source: Mapped[str | None] = mapped_column(String(80), nullable=True)
    utm_medium: Mapped[str | None] = mapped_column(String(80), nullable=True)
    utm_campaign: Mapped[str | None] = mapped_column(String(120), nullable=True)
    landing_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Pipeline Comercial (Cero datos clínicos crudos NOM-004)
    etapa_pipeline: Mapped[str] = mapped_column(String(40), default="Lead", index=True)
    link_pago_activo_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("links_pago.id"), nullable=True
    )

    # Sprint 28 (Conductual sanitizado)
    sprint_inicio: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sprint_reconstrucciones: Mapped[int] = mapped_column(Integer, default=0)
    adherencia_acumulada: Mapped[float] = mapped_column(Numeric(5, 2), default=0)
    fase_actual: Mapped[str | None] = mapped_column(String(30), nullable=True)
    dia_actual_sprint: Mapped[int] = mapped_column(Integer, default=0)
    ultima_sincronizacion_biometrica: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Sinergix Creator & Puente Sanitizado NOM-004
    lead_magnet_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    dias_consecutivos_sin_sincro: Mapped[int] = mapped_column(Integer, default=0)
    alerta_recompra_asimetrica: Mapped[bool] = mapped_column(Boolean, default=False)
    autoenvio_saas_active: Mapped[bool] = mapped_column(Boolean, default=True)
    opaque_account_uuid: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    velocidad_crecimiento_7_14d: Mapped[float] = mapped_column(Numeric(5, 2), default=0.0)

    # Agenda Viva 52 · Candado de Congruencia (100% Era Sinergix: Estudio T0 + Dual MultiSinergix®/AminoSinergix® + Autoenvío)
    estudio_edad_metabolica_t0: Mapped[bool] = mapped_column(Boolean, default=False)
    estudio_t0_fecha: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    protocolo_dual_sinergix_activo: Mapped[bool] = mapped_column(Boolean, default=False)
    es_ascendens_congruente: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    semana_conversion_domingo: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    semana_conversion_anio: Mapped[int | None] = mapped_column(Integer, nullable=True)
    semana_conversion_num: Mapped[int | None] = mapped_column(Integer, nullable=True)
    posicion_escudo: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Consolidación en 3 Rondas Consecutivas de 28 Días (Regla Cero Omisión · Bono $50,000.00 MXN · NOM-004)
    intento_consolidacion_serie: Mapped[int] = mapped_column(Integer, default=1)
    rondas_consecutivas_completadas: Mapped[int] = mapped_column(Integer, default=0)
    ronda_actual_en_curso: Mapped[int] = mapped_column(Integer, default=0)
    compra_dual_ciclo_actual: Mapped[bool] = mapped_column(Boolean, default=False)
    estudio_metabolico_ciclo_actual: Mapped[bool] = mapped_column(Boolean, default=False)
    es_ascendens_consolidado: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    fecha_consolidacion_3_rondas: Mapped[date | None] = mapped_column(Date, nullable=True)
    fecha_inicio_ciclo_actual: Mapped[date | None] = mapped_column(Date, nullable=True)

    # Gamificación
    puntos_adquiridos: Mapped[int] = mapped_column(Integer, default=0)
    estado_bono_activo: Mapped[str | None] = mapped_column(String(80), nullable=True)
    ciclos_renovados: Mapped[int] = mapped_column(Integer, default=0)


class RondaAscendensCiclo(Base, TimestampMixin):
    """Registro sanitario-operativo de las 3 Rondas Consecutivas de 28 días hacia Ascendens Consolidado (1/50).
    Frontera NOM-004 estricta: cero biomarcadores clínicos; solo sellos de verificación de compra dual y estudio.
    """
    __tablename__ = "rondas_ascendens_ciclo"
    __table_args__ = (
        UniqueConstraint("lead_id", "intento_serie", "ronda_num", name="uq_lead_serie_ronda"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    lead_id: Mapped[str] = mapped_column(String(32), ForeignKey("leads.id"), index=True)
    sherpa_id: Mapped[str] = mapped_column(String(64), index=True)
    intento_serie: Mapped[int] = mapped_column(Integer, default=1)
    ronda_num: Mapped[int] = mapped_column(Integer)  # 1, 2 o 3
    fecha_inicio_ciclo: Mapped[date] = mapped_column(Date, index=True)
    fecha_limite_ciclo: Mapped[date] = mapped_column(Date, index=True)
    compra_dual_verificada: Mapped[bool] = mapped_column(Boolean, default=False)
    cajas_multisinergix: Mapped[int] = mapped_column(Integer, default=0)
    cajas_aminosinergix: Mapped[int] = mapped_column(Integer, default=0)
    fecha_compra_dual: Mapped[date | None] = mapped_column(Date, nullable=True)
    referencia_pago_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    estudio_ciclo_verificado: Mapped[bool] = mapped_column(Boolean, default=False)
    fecha_estudio: Mapped[date | None] = mapped_column(Date, nullable=True)
    sede_estudio: Mapped[str | None] = mapped_column(String(120), nullable=True)
    ronda_completada: Mapped[bool] = mapped_column(Boolean, default=False)
    estado_ronda: Mapped[str] = mapped_column(String(24), default="EN_CURSO")  # EN_CURSO | COMPLETADA | ROTA_POR_OMISION
    completada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AgendaSemana52(Base, TimestampMixin):
    """Registro semanal institucional (Domingo -> Sábado) por Sherpa.
    Restricción UNIQUE real sobre (sherpa_id, fecha_domingo) para soportar 52 o 53 semanas (ej. 2028) sin colisión,
    y soporte multi-celebración vía ascendens_congruentes_semana (>= 0).
    """
    __tablename__ = "agenda_semanas_52"
    __table_args__ = (
        UniqueConstraint("sherpa_id", "fecha_domingo", name="uq_agenda52_sherpa_domingo"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    sherpa_id: Mapped[str] = mapped_column(String(64), index=True)
    anio: Mapped[int] = mapped_column(Integer, index=True)
    semana_num: Mapped[int] = mapped_column(Integer)
    ciclo_28_num: Mapped[int] = mapped_column(Integer)
    fecha_domingo: Mapped[date] = mapped_column(Date, index=True)
    fecha_sabado: Mapped[date] = mapped_column(Date)
    meta_contactos: Mapped[int] = mapped_column(Integer, default=10)
    contactos_logrados: Mapped[int] = mapped_column(Integer, default=0)
    ascendens_congruentes_semana: Mapped[int] = mapped_column(Integer, default=0)
    semana_iluminada: Mapped[bool] = mapped_column(Boolean, default=False)
    celebrada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ActividadSiembraDiaria(Base):
    """Bitácora diaria de contactos M.D.O. (Motor 1: Siembra < 10 s con Protocolo 2 Pasos)."""
    __tablename__ = "actividad_siembra_diaria"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    sherpa_id: Mapped[str] = mapped_column(String(64), index=True)
    lead_id: Mapped[str] = mapped_column(String(32), ForeignKey("leads.id"), index=True)
    fecha_local: Mapped[date] = mapped_column(Date, index=True)
    anio: Mapped[int] = mapped_column(Integer)
    semana_num: Mapped[int] = mapped_column(Integer)
    fecha_domingo: Mapped[date] = mapped_column(Date, index=True)
    dia_semana_dom0: Mapped[int] = mapped_column(Integer)  # 0=Dom .. 6=Sáb
    tipo_paso: Mapped[str] = mapped_column(String(32))
    sede_experiencia: Mapped[str] = mapped_column(
        String(120), default="Centro de Experiencia Sinergix Puebla"
    )
    wa_url: Mapped[str] = mapped_column(Text, default="")
    safety_ok: Mapped[bool] = mapped_column(Boolean, default=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class LinkPago(Base):
    __tablename__ = "links_pago"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    lead_id: Mapped[str] = mapped_column(String(32), ForeignKey("leads.id"), index=True)
    tipo: Mapped[str] = mapped_column(String(20), default="primera_compra")
    checkout_url: Mapped[str] = mapped_column(Text)
    estado: Mapped[str] = mapped_column(String(20), default="generado")
    idempotency_key: Mapped[str] = mapped_column(String(32), unique=True, default=_uuid)
    fecha_generado: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    fecha_pagado: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WebhookPagoLog(Base):
    __tablename__ = "webhooks_pago_log"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    idempotency_key: Mapped[str | None] = mapped_column(String(32), nullable=True)
    firma_valida: Mapped[bool] = mapped_column(Boolean)
    payload_hash: Mapped[str] = mapped_column(String(64), unique=True)
    procesado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class PlantillaHSM(Base, TimestampMixin):
    __tablename__ = "plantillas_hsm"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    nombre: Mapped[str] = mapped_column(String(64), unique=True)
    texto: Mapped[str] = mapped_column(Text)
    idioma: Mapped[str] = mapped_column(String(10), default="es")
    estado_meta: Mapped[str] = mapped_column(String(20), default="pendiente")
    motivo_rechazo: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)


class EventoSprint(Base):
    __tablename__ = "eventos_sprint"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    lead_id: Mapped[str] = mapped_column(String(32), ForeignKey("leads.id"), index=True)
    dia: Mapped[int] = mapped_column(Integer)
    tipo_evento: Mapped[str] = mapped_column(String(20))
    plantilla: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    atendido_por_sherpa: Mapped[bool] = mapped_column(Boolean, default=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ClasificacionCincos(Base):
    __tablename__ = "clasificacion_cincos"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    lead_id: Mapped[str] = mapped_column(String(32), ForeignKey("leads.id"), index=True)
    lista: Mapped[str] = mapped_column(String(30))
    fecha_clasificado: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    nota: Mapped[str | None] = mapped_column(Text, nullable=True)


class SherpaReflexionLog(Base):
    """Bitácora diaria de reflexiones literales por Sherpa para el ciclo de 1,461 días (4 años completos).
    Garantiza CERO repetición mediante UNIQUE(sherpa_id, ciclo_4_anios, pasaje_id) y estabilidad de 24h
    mediante el índice parcial uq_sherpa_cita_matutina_24h sobre (sherpa_id, fecha_local) WHERE es_cita_del_dia = 1.
    """
    __tablename__ = "sherpa_reflexiones_log"
    __table_args__ = (
        UniqueConstraint("sherpa_id", "ciclo_4_anios", "pasaje_id", name="uq_sherpa_ciclo_pasaje"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sherpa_id: Mapped[str] = mapped_column(String(64), index=True)
    fecha_local: Mapped[str] = mapped_column(String(10), index=True)  # YYYY-MM-DD
    es_cita_del_dia: Mapped[int] = mapped_column(Integer, default=1)
    ciclo_4_anios: Mapped[int] = mapped_column(Integer, default=1)
    pasaje_id: Mapped[int] = mapped_column(Integer)
    obra_id: Mapped[int] = mapped_column(Integer, default=1)
    etapa_contexto: Mapped[str] = mapped_column(String(40), default="ejecucion")
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
