# ─────────────────────────────────────────────────────────────
# CAPA DOMINIO — HU-09 Validar documentación contra el RUES (FUN-52)
# ─────────────────────────────────────────────────────────────

from datetime import date, datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel

from app.domain.interfaces.consulta_rues import EstadoRegistroRues, RespuestaRues


class ResultadoValidacion(str, Enum):
    VIGENTE = "VIGENTE"
    NO_VIGENTE = "NO_VIGENTE"
    # Caso 7: la razón social del RUES no coincide con la registrada.
    INCONSISTENTE = "INCONSISTENTE"
    # Caso 8: el RUES no respondió; la solicitud no se rechaza.
    PENDIENTE = "PENDIENTE"


MENSAJES_RESULTADO: dict[ResultadoValidacion, str] = {
    ResultadoValidacion.VIGENTE: "Validación contra el RUES exitosa",
    ResultadoValidacion.NO_VIGENTE: "El registro mercantil no se encuentra vigente",
    ResultadoValidacion.INCONSISTENTE: "La razón social no coincide con la registrada en el RUES",
    ResultadoValidacion.PENDIENTE: (
        "No fue posible consultar el RUES. La validación queda pendiente"
    ),
}


class ValidacionResponse(BaseModel):
    """Esquema de `data` para Swagger; la respuesta real la arma ValidacionRues.to_response().

    - `razon_social_rues`: solo en VIGENTE e INCONSISTENTE.
    - `fecha_vigencia`: en todos menos PENDIENTE (null si el NIT no tiene registro).
    """

    id: int
    resultado_validacion: ResultadoValidacion
    razon_social_rues: Optional[str] = None
    fecha_vigencia: Optional[date] = None


def _normalizar(texto: str) -> str:
    # Ignora mayúsculas, espacios al inicio y al final y espacios repetidos.
    # Las tildes y la puntuación sí cuentan ("S.A.S." es distinto de "SAS").
    return " ".join(texto.split()).casefold()


class ValidacionRues:
    def __init__(
        self,
        id: Optional[int],
        vendedor_id: int,
        resultado: ResultadoValidacion,
        estado_registro_rues: Optional[EstadoRegistroRues],
        razon_social_rues: Optional[str],
        fecha_vigencia: Optional[date],
        fecha_validacion: datetime,
    ):
        self.id = id
        self.vendedor_id = vendedor_id
        self.resultado = resultado
        self.estado_registro_rues = estado_registro_rues
        self.razon_social_rues = razon_social_rues
        self.fecha_vigencia = fecha_vigencia
        self.fecha_validacion = fecha_validacion

    @staticmethod
    def interpretar(
        respuesta: Optional[RespuestaRues],
        razon_social_registrada: str,
        hoy: date,
    ) -> ResultadoValidacion:
        """Traduce la respuesta del RUES al resultado de la validación.

        - Sin registro, registro no vigente o fecha de vigencia ya pasada -> NO_VIGENTE
          (RN-07: con el certificado vencido el vendedor no podrá aprobarse).
        - Vigente pero con otra razón social -> INCONSISTENTE.
        - Vigente y con la misma razón social -> VIGENTE.
        """
        if (
            respuesta is None
            or respuesta.estado_registro != EstadoRegistroRues.VIGENTE
            or respuesta.fecha_vigencia < hoy
        ):
            return ResultadoValidacion.NO_VIGENTE
        if _normalizar(respuesta.razon_social) != _normalizar(razon_social_registrada):
            return ResultadoValidacion.INCONSISTENTE
        return ResultadoValidacion.VIGENTE

    @classmethod
    def desde_rues(
        cls,
        vendedor_id: int,
        respuesta: Optional[RespuestaRues],
        razon_social_registrada: str,
        hoy: date,
        ahora: datetime,
    ) -> "ValidacionRues":
        return cls(
            id=None,
            vendedor_id=vendedor_id,
            resultado=cls.interpretar(respuesta, razon_social_registrada, hoy),
            estado_registro_rues=respuesta.estado_registro if respuesta else None,
            razon_social_rues=respuesta.razon_social if respuesta else None,
            fecha_vigencia=respuesta.fecha_vigencia if respuesta else None,
            fecha_validacion=ahora,
        )

    @classmethod
    def pendiente(cls, vendedor_id: int, ahora: datetime) -> "ValidacionRues":
        return cls(
            id=None,
            vendedor_id=vendedor_id,
            resultado=ResultadoValidacion.PENDIENTE,
            estado_registro_rues=None,
            razon_social_rues=None,
            fecha_vigencia=None,
            fecha_validacion=ahora,
        )

    @property
    def exitosa(self) -> bool:
        return self.resultado == ResultadoValidacion.VIGENTE

    @property
    def mensaje(self) -> str:
        return MENSAJES_RESULTADO[self.resultado]

    def vigente_al(self, fecha: date) -> bool:
        """RN-07 para HU-10: la validación fue VIGENTE y el certificado no ha vencido
        en `fecha` (puede vencer entre la validación y la aprobación)."""
        return (
            self.resultado == ResultadoValidacion.VIGENTE
            and self.fecha_vigencia is not None
            and self.fecha_vigencia >= fecha
        )

    def to_response(self) -> dict:
        # Sigue los ejemplos de la HU-09; INCONSISTENTE (decisión del dueño) lleva los
        # mismos campos que VIGENTE.
        # "id" es el de la solicitud del vendedor (como en la HU), no el de esta validación.
        data: dict = {"id": self.vendedor_id, "resultado_validacion": self.resultado}
        if self.resultado in (
            ResultadoValidacion.VIGENTE,
            ResultadoValidacion.INCONSISTENTE,
        ):
            data["razon_social_rues"] = self.razon_social_rues
        if self.resultado != ResultadoValidacion.PENDIENTE:
            data["fecha_vigencia"] = self.fecha_vigencia
        return data
