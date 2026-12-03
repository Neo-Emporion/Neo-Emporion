# ─────────────────────────────────────────────────────────────
# CAPA SERVICIO — API interna del módulo Vendedores para el Catálogo (HU-13)
# Implementa IConsultaEstadoVendedor para que el Catálogo de Productos sepa qué
# vendedor es el usuario autenticado y cuál es su estado, sin usar las tablas de
# Vendedores. El estado sale de API-I07 (VerificacionService.consultar_estado, HU-10).
# Cualquier falla del módulo Vendedores se informa como ErrorConsultaVendedor (Caso 11).
# ─────────────────────────────────────────────────────────────

from typing import Optional

from app.domain.exceptions.producto import ErrorConsultaVendedor
from app.domain.exceptions.vendedor import (
    ErrorAccesoDatosVendedor,
    ErrorConsultaEstadoVendedor,
    VendedorNoExiste,
)
from app.domain.interfaces.consulta_estado_vendedor import IConsultaEstadoVendedor
from app.domain.models.vendedor import EstadoOnboarding, Vendedor
from app.repositories.documento_repository import documento_repository
from app.repositories.vendedor_repository import VendedorRepository, vendedor_repository
from app.services.verificacion_service import VerificacionService


class ConsultaEstadoVendedor(IConsultaEstadoVendedor):

    def __init__(self, vendedores: VendedorRepository, verificacion: VerificacionService):
        self.vendedores = vendedores
        self.verificacion = verificacion

    def vendedor_del_usuario(self, usuario_sub: str) -> Optional[int]:
        try:
            solicitudes = self.vendedores.listar_por_propietario(usuario_sub)
        except ErrorAccesoDatosVendedor as e:
            raise ErrorConsultaVendedor() from e
        elegido = self._elegir(solicitudes)
        return elegido.id if elegido else None

    def estado_vendedor(self, vendedor_id: int) -> Optional[str]:
        try:
            return self.verificacion.consultar_estado(vendedor_id).estado_vendedor
        except VendedorNoExiste:
            return None
        except ErrorConsultaEstadoVendedor as e:
            raise ErrorConsultaVendedor() from e

    @staticmethod
    def _elegir(solicitudes: list[Vendedor]) -> Optional[Vendedor]:
        """Un usuario puede tener varias solicitudes (por ejemplo, una cancelada y otra
        nueva). Se elige la activa más reciente; si no hay, la más reciente que no
        esté cancelada; si todas lo están, la más reciente.
        TODO(pendiente): ninguna HU define qué hacer si un usuario tiene varios
        vendedores; decisión provisional del proyecto."""
        if not solicitudes:
            return None
        activas = [v for v in solicitudes if v.activo]
        if activas:
            return activas[-1]
        vigentes = [v for v in solicitudes
                    if v.estado_onboarding != EstadoOnboarding.CANCELADO]
        return (vigentes or solicitudes)[-1]


# Instancia única compartida (Singleton simple)
consulta_estado_vendedor = ConsultaEstadoVendedor(
    vendedor_repository,
    VerificacionService(vendedor_repository, documento_repository),
)
