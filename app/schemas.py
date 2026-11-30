"""Esquemas Pydantic de entrada/salida — Sinergix Negocio (Era Sinergix · Agenda Viva 52)."""
from datetime import date, datetime
from pydantic import ConfigDict, BaseModel, Field, field_validator, model_validator

from .identidad import (
    derivar_nombre_cercano,
    limpiar_espacios_nombre,
    resolver_identidad_dual,
    validar_y_normalizar_telefono_opcional,
)

LISTAS_VALIDAS = {"confianza", "capacidad", "influencia", "cliente_potencial"}


class SherpaLoginIn(BaseModel):
    user: str = ""
    password: str = ""
    User: str = ""
    Password: str = ""
    username: str = ""
    Username: str = ""


class SessionSyncIn(BaseModel):
    custid: str = Field(min_length=1)
    nombre: str = ""
    telefono: str = ""
    email: str = ""


class LeadCapture(BaseModel):
    """Formulario de captura y alta de prospecto (soporta Identidad Dual + teléfono opcional)."""
    sherpa_id: str = Field(default="")
    nombre: str | None = Field(default=None, max_length=160)
    nombre_completo: str | None = Field(default=None, max_length=160)
    nombre_cercano: str | None = Field(default=None, max_length=120)
    telefono: str | None = Field(default=None, max_length=30, description="Opcional: 10 dígitos o E.164 +52...")
    email: str = ""
    canal_captacion: str = "landing"
    utm_source: str | None = None
    utm_medium: str | None = None
    utm_campaign: str | None = None
    landing_id: str | None = None
    sede_experiencia: str | None = None
    optin_whatsapp: bool = Field(default=True, description="Consentimiento explícito — obligatorio")
    consentimiento_whatsapp: bool | None = None

    @field_validator("optin_whatsapp", mode="before")
    @classmethod
    def optin_obligatorio(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Se requiere el consentimiento explícito (opt-in) de WhatsApp")
        return bool(v)

    @model_validator(mode="after")
    def _normalizar_identidad_y_tel(self) -> "LeadCapture":
        ncomp, nc = resolver_identidad_dual(self.nombre, self.nombre_cercano, self.nombre_completo)
        if not ncomp:
            raise ValueError("El nombre del prospecto es obligatorio.")
        tel_p, _ = validar_y_normalizar_telefono_opcional(self.telefono, preservar_prefijo_mas=True)
        self.nombre = ncomp
        self.nombre_completo = ncomp
        self.nombre_cercano = nc
        self.telefono = tel_p
        return self


class DatosComerciales(BaseModel):
    """Datos comerciales para CotizacionAPI (Protocolo Dual MultiSinergix® + AminoSinergix®)."""
    calle: str = Field(min_length=1)
    numero_exterior: str
    numero_interior: str | None = None
    colonia: str
    codigo_postal: str = Field(pattern=r"^\d{5}$")
    ciudad_municipio: str
    estado: str
    pais: str = "México"
    distribuidor_patrocinador_id: str = Field(min_length=1)
    posicion_red: str = Field(pattern=r"^(izquierdo|derecho)$")


class ContactoIn(BaseModel):
    nombre: str = ""
    nombre_completo: str | None = None
    nombre_cercano: str | None = None
    telefono: str | None = ""
    email: str = ""


class ImportContacts(BaseModel):
    contactos: list[ContactoIn] = Field(max_length=500)


class ClasificacionIn(BaseModel):
    lista: str
    nota: str | None = None

    @field_validator("lista")
    @classmethod
    def lista_valida(cls, v: str) -> str:
        if v not in LISTAS_VALIDAS:
            raise ValueError(f"lista debe ser una de: {sorted(LISTAS_VALIDAS)}")
        return v


class LeadUpdateIn(BaseModel):
    nombre: str | None = None
    nombre_completo: str | None = None
    nombre_cercano: str | None = None
    apellido1: str | None = None
    apellido2: str | None = None
    telefono: str | None = None
    email: str | None = None
    sede_experiencia: str | None = None
    etapa_pipeline: str | None = None
    fase_actual: str | None = None
    adherencia_acumulada: float | None = None
    puntos_adquiridos: int | None = None
    optin_whatsapp: bool | None = None
    mensaje_enviado: bool | None = None
    respondio: bool | None = None
    is_cancelled: bool | None = None
    estudio_edad_metabolica_t0: bool | None = None
    protocolo_dual_sinergix_activo: bool | None = None
    autoenvio_saas_active: bool | None = None
    client_updated_at: datetime | None = None

    @field_validator("telefono", mode="before")
    @classmethod
    def _validar_tel_update(cls, v):
        tel_p, _ = validar_y_normalizar_telefono_opcional(v, preservar_prefijo_mas=True)
        return tel_p


class LeadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    sherpa_id: str | None = None
    nombre: str
    nombre_completo: str | None = None
    nombre_cercano: str | None = None
    telefono: str | None = None
    telefono_normalizado: str | None = None
    sede_experiencia: str | None = None
    etapa_pipeline: str
    optin_whatsapp: bool
    mensaje_enviado: bool = False
    paso_whatsapp_actual: int = 0
    respondio: bool = False
    is_cancelled: bool = False
    dia_actual_sprint: int
    fase_actual: str | None
    adherencia_acumulada: float
    puntos_adquiridos: int
    ciclos_renovados: int
    link_pago_activo_id: str | None
    lead_magnet_id: str | None = None
    alerta_recompra_asimetrica: bool = False
    dias_consecutivos_sin_sincro: int = 0
    autoenvio_saas_active: bool = True
    estudio_edad_metabolica_t0: bool = False
    protocolo_dual_sinergix_activo: bool = False
    es_ascendens_congruente: bool = False
    semana_conversion_domingo: date | None = None
    semana_conversion_anio: int | None = None
    semana_conversion_num: int | None = None
    posicion_escudo: int | None = None
    intento_consolidacion_serie: int = 1
    rondas_consecutivas_completadas: int = 0
    ronda_actual_en_curso: int = 0
    compra_dual_ciclo_actual: bool = False
    estudio_metabolico_ciclo_actual: bool = False
    es_ascendens_consolidado: bool = False
    fecha_consolidacion_3_rondas: date | None = None
    fecha_inicio_ciclo_actual: date | None = None
    actualizado_en: datetime | None = None
    updated_at: datetime | None = None

    @model_validator(mode="after")
    def _hidratar_identidad_dual(self) -> "LeadOut":
        self.nombre_completo = limpiar_espacios_nombre(self.nombre_completo) or limpiar_espacios_nombre(self.nombre)
        self.nombre_cercano = (
            limpiar_espacios_nombre(self.nombre_cercano)
            or derivar_nombre_cercano(self.nombre_completo)
            or self.nombre_completo
        )
        if self.telefono is not None and str(self.telefono).strip() == "":
            self.telefono = None
        return self


class LinkOut(BaseModel):
    id: str
    lead_id: str
    tipo: str
    checkout_url: str
    estado: str


class SaludSyncIn(BaseModel):
    """Puente Sanitizado Sinergix Salud -> Sinergix Negocio (NOM-004 / LFPDPPP).
    Estricto extra='forbid': rechaza con HTTP 422 cualquier campo clínico crudo.
    """
    model_config = ConfigDict(extra="forbid")

    opaque_account_uuid: str
    sherpa_id: str
    sprint_dia_efectivo: int = Field(..., ge=1, le=28)
    fase_sprint: str | None = None
    semaforo_adherencia_conductual: str = Field(..., pattern="^(VERDE|AMARILLO|ROJO)$")
    adherencia_global_pct: float = Field(..., ge=0.0, le=100.0)
    dias_consecutivos_sin_sincro: int = Field(default=0, ge=0)
    autoenvio_saas_active: bool = True
    alerta_recompra_asimetrica: bool = False
    tendencia_ritmo_vital_semanal: str | None = None
    timestamp_utc: datetime | None = None


class CreatorLeadIn(BaseModel):
    """Lead Magnet ACF desde Sinergix Creator."""
    nombre: str
    telefono: str
    email: str | None = ""
    sherpa_id: str | None = "101"
    lead_magnet_id: str = Field(
        ...,
        pattern="^(CHECKLIST_7_PUNTOS|GUIA_PRIMEROS_7_DIAS|CALCULADORA_EDAD_ORIENTATIVA|MASTERCLASS_RITMO_VITAL)$"
    )
    utm_source: str | None = "sinergix_creator"
    utm_medium: str | None = "social"
    utm_campaign: str | None = None


class SiembraRapidaIn(BaseModel):
    """Siembra Ejecutiva de 2 Pasos en WhatsApp con Identidad Dual («Nombre cercano» + «Nombre completo»)
    y teléfono opcional (None por defecto), manteniendo retrocompatibilidad con `nombre` + `telefono`."""
    nombre_cercano: str | None = Field(default=None, max_length=120)
    nombre_completo: str | None = Field(default=None, max_length=160)
    nombre: str | None = Field(default=None, max_length=160)
    telefono: str | None = Field(default=None, max_length=30)
    paso: int = Field(default=1, ge=1, le=2)
    sede_experiencia: str = "Centro de Experiencia Sinergix Puebla"
    horario_cita: str = "4:00 PM"
    lead_id: str | None = None
    fecha_operativa: date | None = None
    trato_formal: bool = False

    @model_validator(mode="after")
    def _validar_identidad_dual_siembra(self) -> "SiembraRapidaIn":
        usa_modelo_dual = (self.nombre_cercano is not None) or (self.nombre_completo is not None)
        if usa_modelo_dual:
            nc = limpiar_espacios_nombre(self.nombre_cercano)
            ncomp = limpiar_espacios_nombre(self.nombre_completo) or limpiar_espacios_nombre(self.nombre)
            if not nc and ncomp and self.nombre_cercano is None and self.nombre is not None:
                nc = derivar_nombre_cercano(ncomp)
            if len(nc) < 2:
                raise ValueError("Ingrese cómo le dice a su contacto (mínimo 2 caracteres).")
            if len(ncomp) < 3:
                raise ValueError("Ingrese el nombre completo de su contacto (mínimo 3 caracteres).")
        else:
            ncomp, nc = resolver_identidad_dual(nombre=self.nombre)
            if len(ncomp) < 2:
                raise ValueError("Ingrese el nombre de su contacto.")

        tel_p, _ = validar_y_normalizar_telefono_opcional(self.telefono, preservar_prefijo_mas=True)
        self.nombre_cercano = nc
        self.nombre_completo = ncomp
        self.nombre = ncomp
        self.telefono = tel_p
        return self


class CelebrarAscendensIn(BaseModel):
    """Regla Oficial de Cero Omisión (3 Rondas Consecutivas de 28 días: 2 cajas + Estudio del ciclo)."""
    ronda_num: int | None = Field(default=None, ge=1, le=3)
    compra_dual_2_cajas: bool | None = None
    cajas_multisinergix: int | None = Field(default=None, ge=0)
    cajas_aminosinergix: int | None = Field(default=None, ge=0)
    estudio_edad_metabolica_ciclo: bool | None = None
    estudio_edad_metabolica_t0: bool | None = None
    protocolo_dual_sinergix_activo: bool | None = None
    autoenvio_saas_active: bool | None = None
    fecha_conversion: date | None = None
    fecha_operacion: date | None = None
    sede_experiencia: str | None = None
    permitir_registro_parcial: bool = False


class AtenderEscudoIn(BaseModel):
    """Motor 3: Confirmación a 1 toque de acción del Escudo 50 Ascendens."""
    tipo_accion: str = "seguimiento_sprint"
    dia_sprint: int = 1
    nota: str | None = None


class AssistantChatTurnIn(BaseModel):
    role: str = Field(default="user", pattern="^(user|assistant)$")
    content: str = Field(default="", max_length=2400)


class AssistantChatRequest(BaseModel):
    mensaje: str = Field(min_length=1, max_length=1200)
    historial: list[AssistantChatTurnIn] = Field(default_factory=list, max_length=10)
    pestana_activa: str | None = "resumen"


class CitaVerificadaOut(BaseModel):
    pasaje_id: int
    texto_literal: str
    autor: str
    titulo_canonico: str
    seccion_capitulo: str
    pagina_aprox: int
    categoria_primaria: str = "ejecucion"
    dia_horizonte: int = 1
    total_horizonte_dias: int = 1461
    es_extra: bool = False


class ActionChipOut(BaseModel):
    label: str
    action_type: str
    target: str = ""
    payload: dict | None = None


class AssistantChatResponse(BaseModel):
    ok: bool = True
    modo_motor: str
    modelo_activo: str | None = None
    gemini_key_activa: bool = False
    respuesta_markdown: str
    guion_whatsapp: str | None = None
    cita_verificada: CitaVerificadaOut | None = None
    action_chips: list[ActionChipOut] = Field(default_factory=list)
    safety_ok: bool = True
    safety_hallazgos: list[dict] = Field(default_factory=list)
