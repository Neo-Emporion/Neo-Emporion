# Contrato para consultar ciudades del módulo Parametrización (API-I09).

from abc import ABC, abstractmethod


class IConsultaUbicaciones(ABC):
    @abstractmethod
    def ciudad_activa_publicada(self, ciudad_id: int) -> bool:
        """Indica si existe una ciudad ACTIVA y publicada."""
