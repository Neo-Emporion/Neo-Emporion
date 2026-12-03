# ─────────────────────────────────────────────────────────────
# CAPA SERVICIO — consulta de productos por categoría (RN-04 de HU-11)
# Conectada con los productos de HU-13. Cuenta cualquier producto, ACTIVO o INACTIVO
# (decisión del dueño): la desactivación conserva el historial y borrar la categoría
# dejaría productos apuntando a una categoría que ya no existe.
# Una falla de la base de productos se informa como falla de categorías (503 de HU-11).
# ─────────────────────────────────────────────────────────────

from app.domain.exceptions.categoria import ErrorAccesoDatosCategoria
from app.domain.exceptions.producto import ErrorAccesoDatosProducto
from app.domain.interfaces.consulta_productos_categoria import IConsultaProductosCategoria
from app.repositories.producto_repository import ProductoRepository, producto_repository


class ConsultaProductosCategoria(IConsultaProductosCategoria):

    def __init__(self, productos: ProductoRepository):
        self.productos = productos

    def tiene_productos(self, categoria_id: int) -> bool:
        try:
            return self.productos.existe_con_categoria(categoria_id)
        except ErrorAccesoDatosProducto as e:
            raise ErrorAccesoDatosCategoria() from e


# Instancia única compartida (Singleton simple)
consulta_productos_categoria = ConsultaProductosCategoria(producto_repository)
