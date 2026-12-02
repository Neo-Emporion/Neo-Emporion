# ─────────────────────────────────────────────────────────────
# CAPA SERVICIO — consulta de registros asociados a un tipo de documento (RN-50, HU-05)
# Es la API interna del módulo Usuarios (HU-07): responde si hay compradores
# registrados con el tipo, sin que Parametrización use la tabla de compradores.
# Incluye también los vendedores registrados (HU-08), para proteger RN-50.
# ─────────────────────────────────────────────────────────────

from app.domain.exceptions.comprador import ErrorAccesoDatosComprador
from app.domain.exceptions.formato import ErrorAccesoDatosFormato
from app.domain.exceptions.vendedor import ErrorAccesoDatosVendedor
from app.domain.interfaces.consulta_registros_tipo_documento import (
    IConsultaRegistrosTipoDocumento,
)
from app.repositories.comprador_repository import CompradorRepository, comprador_repository
from app.repositories.vendedor_repository import VendedorRepository, vendedor_repository


class ConsultaRegistrosTipoDocumento(IConsultaRegistrosTipoDocumento):

    def __init__(
        self,
        compradores: CompradorRepository,
        vendedores: VendedorRepository | None = None,
    ):
        self.compradores = compradores
        self.vendedores = vendedores

    def tiene_registros_asociados(self, tipo_documento_id: int) -> bool:
        # RN-50 habla de registros: cuenta cualquier comprador, activo o no
        try:
            if self.compradores.existe_con_tipo_documento(tipo_documento_id):
                return True
            return (
                self.vendedores is not None
                and self.vendedores.existe_con_tipo_documento(tipo_documento_id)
            )
        except (ErrorAccesoDatosComprador, ErrorAccesoDatosVendedor) as e:
            # Quien consulta es HU-05: responde su propio 503
            raise ErrorAccesoDatosFormato() from e


# Instancia única compartida (Singleton simple)
consulta_registros_tipo_documento = ConsultaRegistrosTipoDocumento(
    comprador_repository, vendedor_repository
)
