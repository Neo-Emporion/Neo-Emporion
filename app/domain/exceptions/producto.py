# ─────────────────────────────────────────────────────────────
# DOMINIO — errores de negocio de HU-13 (productos del catálogo)
# La entidad, el servicio y el repositorio los lanzan; el router los convierte
# en HTTPException.
# No importa nada de FastAPI ni de base de datos aquí.
# ─────────────────────────────────────────────────────────────

from app.domain.exceptions.base import ErrorDominio


class ProductoNoEncontrado(ErrorDominio):
    """El producto no existe (HTTP 404, Caso 10)."""

    def __init__(self):
        super().__init__("El producto no existe")


class PrecioNoValido(ErrorDominio):
    """RN-02: el precio es menor o igual a cero (HTTP 400, Caso 7)."""

    def __init__(self):
        super().__init__("El precio debe ser mayor que cero")


class CategoriaProductoNoValida(ErrorDominio):
    """RN-05: la categoría no existe o está inactiva (HTTP 400, Caso 8)."""

    def __init__(self):
        super().__init__("La categoría indicada no existe o está inactiva")


class VendedorNoActivo(ErrorDominio):
    """RN-01: el vendedor no está ACTIVO (HTTP 403, Caso 5)."""

    def __init__(self):
        super().__init__("El vendedor no está activo y no puede publicar productos")


class VendedorSuspendido(ErrorDominio):
    """RN-09: el vendedor está SUSPENDIDO (HTTP 403, Caso 6)."""

    def __init__(self):
        super().__init__(
            "El vendedor está suspendido y no puede publicar ni editar productos"
        )


class ProductoAjeno(ErrorDominio):
    """El producto pertenece a otro vendedor (HTTP 403, Caso 9)."""

    def __init__(self):
        super().__init__("No tiene permisos sobre este producto")


class UsuarioSinVendedor(ErrorDominio):
    """El usuario autenticado no tiene ninguna solicitud de vendedor (HTTP 403)."""

    def __init__(self):
        # TODO(pendiente): la HU-13 no define este caso. Se usa el texto general del 403.
        super().__init__("No tiene permisos para realizar esta operación")


class ErrorConsultaVendedor(ErrorDominio):
    """El módulo Vendedores (API-I07) no responde (HTTP 503, Caso 11)."""

    def __init__(self):
        super().__init__("No fue posible validar el estado del vendedor")


class ErrorAccesoDatosProducto(ErrorDominio):
    """Falla al acceder a los datos de productos o categorías (HTTP 503, Caso 12)."""

    def __init__(self):
        super().__init__("No fue posible procesar la solicitud de productos")
