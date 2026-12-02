# Implementación de la API-I09 para los consumidores del catálogo geográfico.

from app.domain.interfaces.consulta_ubicaciones import IConsultaUbicaciones
from app.domain.models.dato_geografico import EstadoUbicacion, TipoUbicacion
from app.repositories.ubicacion_repository import UbicacionRepository, ubicacion_repository


class ConsultaUbicaciones(IConsultaUbicaciones):
    def __init__(self, repo: UbicacionRepository):
        self.repo = repo

    def ciudad_activa_publicada(self, ciudad_id: int) -> bool:
        ciudad = self.repo.obtener_por_id(ciudad_id)
        return (
            ciudad is not None
            and ciudad.tipo == TipoUbicacion.CIUDAD
            and ciudad.estado == EstadoUbicacion.ACTIVO
            and ciudad.publicada
        )


consulta_ubicaciones = ConsultaUbicaciones(ubicacion_repository)
