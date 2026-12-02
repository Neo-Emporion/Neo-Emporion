# ─────────────────────────────────────────────────────────────
# CAPA SERVICIO — consulta de productos por categoría (RN-04)
# Implementación provisional: los productos (HU-13) aún no existen.
# ─────────────────────────────────────────────────────────────

import logging

from app.domain.interfaces.consulta_productos_categoria import IConsultaProductosCategoria

logger = logging.getLogger(__name__)


class ConsultaProductosCategoriaProvisional(IConsultaProductosCategoria):

    def tiene_productos(self, categoria_id: int) -> bool:
        # TODO(pendiente): conectar con los productos cuando se construya HU-13.
        # Mientras tanto no hay productos registrados.
        logger.warning("RN-04 provisional: no se consultan productos de la categoría %s "
                       "(HU-13 pendiente)", categoria_id)
        return False


# Instancia única compartida (Singleton simple)
consulta_productos_categoria = ConsultaProductosCategoriaProvisional()
