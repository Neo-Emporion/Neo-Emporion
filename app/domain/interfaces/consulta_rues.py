# Contrato para consultar el RUES (API-E01, servicio externo).
# El método y el endpoint del proveedor están "Pendiente de definir" en la HU-09,
# así que el prototipo usa una implementación simulada (app/services/consulta_rues.py).

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from enum import Enum
from typing import Optional


class EstadoRegistroRues(str, Enum):
    """Estado del registro mercantil según el RUES.

    El cliente real debe traducir el texto del proveedor a este enum; un valor que no
    reconozca se trata como RuesNoDisponible (no como NO_VIGENTE), para no rechazar
    vendedores en silencio si el proveedor cambia su formato.
    """

    VIGENTE = "VIGENTE"
    NO_VIGENTE = "NO_VIGENTE"


@dataclass(frozen=True)
class RespuestaRues:
    """Datos que devuelve el RUES sobre el registro mercantil de un NIT."""

    estado_registro: EstadoRegistroRues
    razon_social: str
    fecha_vigencia: date


class IConsultaRues(ABC):
    @abstractmethod
    def consultar(self, nit: str) -> Optional[RespuestaRues]:
        """Consulta el registro mercantil del NIT.

        Devuelve None si el NIT no tiene registro en el RUES.
        Lanza RuesNoDisponible (app.domain.exceptions.documento) si el servicio no
        responde. El cliente real debe convertir en RuesNoDisponible TODO error de red,
        timeout o respuesta con formato inesperado (`raise RuesNoDisponible() from e`);
        si no, la validación respondería 500 en vez de PENDIENTE (Caso 8).
        """
