# Implementación SIMULADA de la consulta al RUES (API-E01).
# TODO(pendiente): cliente real del RUES cuando se definan método, endpoint y credenciales.
#
# Responde según el NIT, para poder probar cada caso de la HU-09 en Swagger:
#   900123456-7 -> VIGENTE,    "Distribuidora Andina S.A.S.",       vigente hasta 2027-03-31
#   901234567-8 -> VIGENTE,    "Textiles del Oriente S.A.S.",        vigente hasta 2027-06-30
#                  (agregado en HU-13: un segundo vendedor activo para el Caso 9)
#   800987654-3 -> NO_VIGENTE, "Comercializadora del Oriente S.A.S.", venció el 2026-03-31
#   999999999-9 -> el RUES no responde (RuesNoDisponible)
#   cualquier otro NIT -> no tiene registro mercantil (None)
# La razón social que no coincide (Caso 7) se prueba registrando al vendedor con el
# NIT 900123456-7 y otra razón social.
# Ojo: desde el 2027-04-01 el NIT 900123456-7 dará NO_VIGENTE en Swagger (la vigencia
# se compara con la fecha real); las pruebas fijan la fecha y no se ven afectadas.

from datetime import date
from typing import Optional

from app.domain.exceptions.documento import RuesNoDisponible
from app.domain.interfaces.consulta_rues import (
    EstadoRegistroRues,
    IConsultaRues,
    RespuestaRues,
)

NIT_RUES_NO_DISPONIBLE = "999999999-9"

REGISTROS_SIMULADOS: dict[str, RespuestaRues] = {
    "900123456-7": RespuestaRues(
        estado_registro=EstadoRegistroRues.VIGENTE,
        razon_social="Distribuidora Andina S.A.S.",
        fecha_vigencia=date(2027, 3, 31),
    ),
    "901234567-8": RespuestaRues(
        estado_registro=EstadoRegistroRues.VIGENTE,
        razon_social="Textiles del Oriente S.A.S.",
        fecha_vigencia=date(2027, 6, 30),
    ),
    "800987654-3": RespuestaRues(
        estado_registro=EstadoRegistroRues.NO_VIGENTE,
        razon_social="Comercializadora del Oriente S.A.S.",
        fecha_vigencia=date(2026, 3, 31),
    ),
}


class ConsultaRuesSimulada(IConsultaRues):
    def __init__(
        self,
        registros: Optional[dict[str, RespuestaRues]] = None,
        nits_no_disponibles: frozenset[str] = frozenset({NIT_RUES_NO_DISPONIBLE}),
    ):
        # Copia propia: cambiar los registros de una instancia no afecta a las demás.
        self.registros = dict(REGISTROS_SIMULADOS if registros is None else registros)
        self.nits_no_disponibles = nits_no_disponibles

    def consultar(self, nit: str) -> Optional[RespuestaRues]:
        if nit in self.nits_no_disponibles:
            raise RuesNoDisponible()
        return self.registros.get(nit)


consulta_rues = ConsultaRuesSimulada()
