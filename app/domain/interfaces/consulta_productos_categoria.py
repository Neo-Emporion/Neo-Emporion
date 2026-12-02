# ─────────────────────────────────────────────────────────────
# DOMINIO — contrato para saber si una categoría tiene productos asociados (RN-04)
# Los productos pertenecen a SUB-07 Gestión de Productos (HU-13).
# ─────────────────────────────────────────────────────────────

from abc import ABC, abstractmethod


class IConsultaProductosCategoria(ABC):

    @abstractmethod
    def tiene_productos(self, categoria_id: int) -> bool:
        """True si hay al menos un producto asociado a `categoria_id` (RN-04)."""
