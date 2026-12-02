# ─────────────────────────────────────────────────────────────
# CAPA DOMINIO — HU-08 Registrar y gestionar el onboarding del vendedor
# ─────────────────────────────────────────────────────────────

from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.domain.exceptions.documento import (
    CargaDocumentosNoPermitida,
    ValidacionNoPermitida,
)
from app.domain.exceptions.vendedor import (
    CancelacionVendedorAprobado,
    CiudadVendedorNoValida,
    DocumentoVendedorNoCumpleFormato,
    DocumentacionVendedorNoValidada,
    EdicionVendedorNoPermitida,
    MotivoRechazoObligatorio,
    RegistroMercantilNoVigente,
    SolicitudVendedorNoEnVerificacion,
    TipoDocumentoVendedorNoValido,
    VendedorNoAprobado,
)


class EstadoOnboarding(str, Enum):
    REGISTRADO = "REGISTRADO"
    DOCUMENTACION_PENDIENTE = "DOCUMENTACION_PENDIENTE"
    EN_VERIFICACION = "EN_VERIFICACION"
    APROBADO = "APROBADO"
    RECHAZADO = "RECHAZADO"
    CANCELADO = "CANCELADO"


class VendedorCreate(BaseModel):
    tipo_documento_id: int = Field(..., gt=0, description="Tipo de documento (NIT)")
    numero_documento: str = Field(..., min_length=1, max_length=50)
    razon_social: str = Field(..., min_length=1)
    correo: str = Field(..., min_length=1)
    telefono: str = Field(..., min_length=1)
    ciudad_id: int = Field(..., gt=0)
    direccion: str = Field(..., min_length=1)

    model_config = ConfigDict(
        str_strip_whitespace=True,
        json_schema_extra={"examples": [{
            "tipo_documento_id": 1,
            "numero_documento": "900123456-7",
            "razon_social": "Distribuidora Andina S.A.S.",
            "correo": "contacto@andina.com",
            "telefono": "6071234567",
            "ciudad_id": 1203,
            "direccion": "Calle 45 # 12-34",
        }]},
    )


class VendedorUpdate(BaseModel):
    razon_social: str = Field(..., min_length=1)
    correo: str = Field(..., min_length=1)
    telefono: str = Field(..., min_length=1)
    ciudad_id: int = Field(..., gt=0)
    direccion: str = Field(..., min_length=1)

    model_config = ConfigDict(str_strip_whitespace=True)


class VendedorRegistrado(BaseModel):
    id: int
    razon_social: str
    numero_documento: str
    estado_onboarding: EstadoOnboarding


class VendedorActualizado(VendedorRegistrado):
    correo: str
    telefono: str
    ciudad_id: int
    direccion: str


class EstadoVendedorResponse(BaseModel):
    id: int
    estado_onboarding: EstadoOnboarding
    etapa_siguiente: str


class VendedorCancelado(BaseModel):
    id: int
    estado_onboarding: EstadoOnboarding


class DecisionVerificacion(str, Enum):
    APROBAR = "APROBAR"
    RECHAZAR = "RECHAZAR"


class DecisionVerificacionCreate(BaseModel):
    decision: DecisionVerificacion = Field(
        ..., description="Decisión del administrador: APROBAR o RECHAZAR"
    )
    motivo: Optional[str] = Field(
        default=None,
        max_length=300,
        description="Obligatorio al rechazar; máximo 300 caracteres",
    )

    model_config = ConfigDict(
        str_strip_whitespace=True,
        json_schema_extra={
            "examples": [
                {"decision": "APROBAR"},
                {"decision": "RECHAZAR", "motivo": "Registro mercantil no vigente"},
            ]
        },
    )


class VendedorAprobadoResponse(BaseModel):
    id: int
    estado_vendedor: str
    decidido_por: str
    fecha_decision: str


class VendedorRechazadoResponse(BaseModel):
    id: int
    estado_vendedor: str
    motivo: str


class EstadoVendedorI07(BaseModel):
    id: int
    estado_vendedor: str


class Vendedor:
    def __init__(
        self,
        id: Optional[int],
        propietario_sub: str,
        tipo_documento_id: int,
        numero_documento: str,
        razon_social: str,
        correo: str,
        telefono: str,
        ciudad_id: int,
        direccion: str,
        estado_onboarding: EstadoOnboarding = EstadoOnboarding.REGISTRADO,
        activo: bool = False,
        decidido_por: Optional[str] = None,
        fecha_decision: Optional[datetime] = None,
        motivo_decision: Optional[str] = None,
    ):
        self.id = id
        self.propietario_sub = propietario_sub
        self.tipo_documento_id = tipo_documento_id
        self.numero_documento = numero_documento
        self.razon_social = razon_social
        self.correo = correo
        self.telefono = telefono
        self.ciudad_id = ciudad_id
        self.direccion = direccion
        self.estado_onboarding = estado_onboarding
        self._activo = False
        self.decidido_por = decidido_por
        self.fecha_decision = fecha_decision
        self.motivo_decision = motivo_decision
        if activo:
            self.activar()

    @property
    def activo(self) -> bool:
        return self._activo

    def activar(self) -> None:
        # RN-06: ningún vendedor queda activo antes de la aprobación legal.
        if self.estado_onboarding != EstadoOnboarding.APROBADO:
            raise VendedorNoAprobado()
        self._activo = True

    def aprobar_verificacion(
        self, registro_vigente: bool, decidido_por: str, fecha_decision: datetime
    ) -> None:
        self.validar_puede_decidir_verificacion()
        if not registro_vigente:
            raise RegistroMercantilNoVigente()
        self.estado_onboarding = EstadoOnboarding.APROBADO
        self.activar()
        self.decidido_por = decidido_por
        self.fecha_decision = fecha_decision
        self.motivo_decision = None

    def rechazar_verificacion(
        self, motivo: Optional[str], decidido_por: str, fecha_decision: datetime
    ) -> None:
        self.validar_puede_decidir_verificacion()
        if not motivo or not motivo.strip():
            raise MotivoRechazoObligatorio()
        self.estado_onboarding = EstadoOnboarding.RECHAZADO
        self._activo = False
        self.decidido_por = decidido_por
        self.fecha_decision = fecha_decision
        self.motivo_decision = motivo.strip()

    def validar_puede_decidir_verificacion(self) -> None:
        if self.estado_onboarding != EstadoOnboarding.EN_VERIFICACION:
            raise SolicitudVendedorNoEnVerificacion()

    @staticmethod
    def validar_documento(tipo_activo: bool, cumple_formato: bool) -> None:
        if not tipo_activo:
            raise TipoDocumentoVendedorNoValido()
        if not cumple_formato:
            raise DocumentoVendedorNoCumpleFormato()

    @staticmethod
    def validar_ciudad(ciudad_valida: bool) -> None:
        if not ciudad_valida:
            raise CiudadVendedorNoValida()

    def editar(
        self,
        razon_social: str,
        correo: str,
        telefono: str,
        ciudad_id: int,
        direccion: str,
    ) -> None:
        self.validar_edicion_permitida()
        self.razon_social = razon_social
        self.correo = correo
        self.telefono = telefono
        self.ciudad_id = ciudad_id
        self.direccion = direccion

    def validar_edicion_permitida(self) -> None:
        if self.estado_onboarding not in (
            EstadoOnboarding.REGISTRADO,
            EstadoOnboarding.DOCUMENTACION_PENDIENTE,
        ):
            raise EdicionVendedorNoPermitida()

    def cancelar(self) -> None:
        if self.estado_onboarding == EstadoOnboarding.APROBADO:
            raise CancelacionVendedorAprobado()
        # TODO(pendiente): HU-08 no define la cancelación repetida ni otros estados
        # terminales; se mantiene la cancelación idempotente mientras no esté aprobado.
        self.estado_onboarding = EstadoOnboarding.CANCELADO

    # ── HU-09 Verificación legal ──────────────────────────────
    def cargar_documentacion(self) -> None:
        """La carga solo se permite en REGISTRADO o DOCUMENTACION_PENDIENTE (HU-09)."""
        if self.estado_onboarding not in (
            EstadoOnboarding.REGISTRADO,
            EstadoOnboarding.DOCUMENTACION_PENDIENTE,
        ):
            raise CargaDocumentosNoPermitida()
        self.estado_onboarding = EstadoOnboarding.EN_VERIFICACION

    def validar_puede_validarse(self) -> None:
        """Solo se valida contra el RUES una solicitud con documentos (EN_VERIFICACION)."""
        if self.estado_onboarding != EstadoOnboarding.EN_VERIFICACION:
            raise ValidacionNoPermitida()

    def etapa_siguiente(self) -> str:
        # La HU solo fija el texto para DOCUMENTACION_PENDIENTE.
        # TODO(pendiente): confirmar los siguientes pasos de los demás estados.
        return {
            EstadoOnboarding.REGISTRADO: "Cargar la documentación legal",
            EstadoOnboarding.DOCUMENTACION_PENDIENTE: "Cargar la documentación legal",
            EstadoOnboarding.EN_VERIFICACION: "Esperar la verificación legal",
            EstadoOnboarding.APROBADO: "Proceso de onboarding completado",
            EstadoOnboarding.RECHAZADO: "Revisar el resultado de la verificación",
            EstadoOnboarding.CANCELADO: "Solicitud cancelada",
        }[self.estado_onboarding]

    def to_response(self) -> dict:
        return {
            "id": self.id,
            "razon_social": self.razon_social,
            "numero_documento": self.numero_documento,
            "estado_onboarding": self.estado_onboarding,
        }

    def to_update_response(self) -> dict:
        return {
            **self.to_response(),
            "correo": self.correo,
            "telefono": self.telefono,
            "ciudad_id": self.ciudad_id,
            "direccion": self.direccion,
        }

    def to_estado_response(self) -> dict:
        return {
            "id": self.id,
            "estado_onboarding": self.estado_onboarding,
            "etapa_siguiente": self.etapa_siguiente(),
        }

    def to_aprobado_response(self) -> dict:
        if self.fecha_decision is None or self.decidido_por is None:
            raise RuntimeError("La decisión de aprobación no tiene datos de auditoría")
        fecha = self.fecha_decision
        if fecha.tzinfo is None:
            fecha = fecha.replace(tzinfo=timezone.utc)
        return {
            "id": self.id,
            "estado_vendedor": "ACTIVO",
            "decidido_por": self.decidido_por,
            "fecha_decision": fecha.astimezone(timezone.utc).isoformat().replace(
                "+00:00", "Z"
            ),
        }

    def to_rechazado_response(self) -> dict:
        if self.motivo_decision is None:
            raise MotivoRechazoObligatorio()
        return {
            "id": self.id,
            "estado_vendedor": "RECHAZADO",
            "motivo": self.motivo_decision,
        }

    def to_estado_vendedor_response(self) -> dict:
        if self.activo:
            estado = "ACTIVO"
        elif self.estado_onboarding == EstadoOnboarding.RECHAZADO:
            estado = "RECHAZADO"
        else:
            estado = self.estado_onboarding.value
        return {"id": self.id, "estado_vendedor": estado}
