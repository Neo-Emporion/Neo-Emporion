# ─────────────────────────────────────────────────────────────
# DOMINIO — contrato para consultar al módulo Vendedores desde el Catálogo (HU-13)
# Representa la API interna API-I07 (GET /api/v1/vendedores/{id}/estado) y la forma
# de saber qué vendedor corresponde al usuario autenticado.
# Si el módulo Vendedores no responde, la implementación lanza ErrorConsultaVendedor.
# ─────────────────────────────────────────────────────────────

from abc import ABC, abstractmethod
from typing import Optional


class IConsultaEstadoVendedor(ABC):

    @abstractmethod
    def vendedor_del_usuario(self, usuario_sub: str) -> Optional[int]:
        """Id del vendedor cuya solicitud registró el usuario (`sub` del JWT),
        o None si el usuario no tiene ninguna solicitud de vendedor."""

    @abstractmethod
    def estado_vendedor(self, vendedor_id: int) -> Optional[str]:
        """Estado del vendedor según API-I07 (por ejemplo "ACTIVO"), o None si no existe."""
