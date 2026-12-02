# ─────────────────────────────────────────────────────────────
# DOMINIO — errores de negocio de HU-11 (categorías del catálogo)
# La entidad, el servicio y el repositorio los lanzan; el router los convierte
# en HTTPException.
# No importa nada de FastAPI ni de base de datos aquí.
# ─────────────────────────────────────────────────────────────

from app.domain.exceptions.base import ErrorDominio


class CategoriaNoEncontrada(ErrorDominio):
    """La categoría solicitada no existe (HTTP 404)."""

    def __init__(self):
        super().__init__("La categoría no existe")


class CategoriaDuplicada(ErrorDominio):
    """Ya existe otra categoría con el mismo nombre bajo el mismo padre (HTTP 409)."""

    def __init__(self):
        super().__init__("Ya existe una categoría con ese nombre en el mismo nivel")


class PadreCategoriaNoExiste(ErrorDominio):
    """El `padre_id` enviado no corresponde a ninguna categoría (HTTP 400)."""

    def __init__(self):
        super().__init__("La categoría padre no existe")


class CicloCategoria(ErrorDominio):
    """El nuevo padre es la misma categoría o una de sus subcategorías (HTTP 400)."""

    def __init__(self):
        super().__init__("Una categoría no puede ser hija de sus propias subcategorías")


class CategoriaConProductos(ErrorDominio):
    """RN-04: la categoría tiene productos asociados (HTTP 409)."""

    def __init__(self):
        super().__init__(
            "No es posible eliminar la categoría porque tiene productos asociados"
        )


class CategoriaConSubcategorias(ErrorDominio):
    """La categoría tiene subcategorías (HTTP 409)."""

    def __init__(self):
        # TODO(pendiente): la HU-11 prohíbe eliminar con subcategorías pero no define
        # el texto. Decisión del dueño del proyecto: mensaje propio.
        super().__init__(
            "No es posible eliminar la categoría porque tiene subcategorías asociadas"
        )


class ErrorAccesoDatosCategoria(ErrorDominio):
    """Falla al acceder a los datos de categorías (HTTP 503)."""

    def __init__(self):
        super().__init__("No fue posible procesar la solicitud de categorías")
