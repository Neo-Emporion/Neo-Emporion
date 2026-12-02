# ─────────────────────────────────────────────────────────────
# CAPA API — HU-11 Gestionar categorías del catálogo
# MOD-03 Catálogo de Productos / SUB-08 Categorías y Atributos
# Solo recibe peticiones y llama al servicio. Aquí NO hay lógica de negocio.
# ─────────────────────────────────────────────────────────────

from fastapi import APIRouter, Depends, HTTPException, Path, status

from app.api.dependencies.seguridad import MENSAJE_401, MENSAJE_403, requiere_administrador
from app.api.schemas.respuesta import Respuesta, RespuestaError, error, ejemplo_error, exito
from app.domain.exceptions.base import ErrorDominio
from app.domain.exceptions.categoria import (
    CategoriaConProductos,
    CategoriaConSubcategorias,
    CategoriaDuplicada,
    CategoriaNoEncontrada,
    CicloCategoria,
    ErrorAccesoDatosCategoria,
    PadreCategoriaNoExiste,
)
from app.domain.models.categoria import (
    CategoriaCreate,
    CategoriaEliminada,
    CategoriaNodo,
    CategoriaResponse,
    CategoriaUpdate,
)
from app.repositories.categoria_repository import categoria_repository
from app.services.categoria_service import CategoriaService
from app.services.consulta_productos_categoria import consulta_productos_categoria

router = APIRouter(
    prefix="/catalogo/categorias",
    tags=["MOD-03 Catálogo de Productos · Categorías (HU-11)"],
)

service = CategoriaService(repo=categoria_repository, productos=consulta_productos_categoria)

ID_MAXIMO = 2**63 - 1

# Error de dominio -> código HTTP
CODIGOS_HTTP: dict[type[ErrorDominio], int] = {
    PadreCategoriaNoExiste: status.HTTP_400_BAD_REQUEST,
    CicloCategoria: status.HTTP_400_BAD_REQUEST,
    CategoriaNoEncontrada: status.HTTP_404_NOT_FOUND,
    CategoriaDuplicada: status.HTTP_409_CONFLICT,
    CategoriaConProductos: status.HTTP_409_CONFLICT,
    CategoriaConSubcategorias: status.HTTP_409_CONFLICT,
    ErrorAccesoDatosCategoria: status.HTTP_503_SERVICE_UNAVAILABLE,
}


def _a_http(e: ErrorDominio) -> HTTPException:
    # Un error de dominio sin código registrado es un descuido: responde 500.
    for clase in type(e).__mro__:
        if clase in CODIGOS_HTTP:
            return HTTPException(status_code=CODIGOS_HTTP[clase], detail=e.mensaje)
    raise RuntimeError(f"Error de dominio sin código HTTP registrado: {type(e).__name__}") from e


def _ejemplos_error(descripcion: str, **ejemplos: str) -> dict:
    """Documenta en Swagger varios mensajes posibles para un mismo código."""
    return {
        "model": RespuestaError,
        "description": descripcion,
        "content": {"application/json": {"examples": {
            clave: {"value": error(mensaje)} for clave, mensaje in ejemplos.items()
        }}},
    }


# ── Ejemplos para Swagger ─────────────────────────────────────
E401 = ejemplo_error("Sin autenticar", MENSAJE_401)
E403 = ejemplo_error("Sin permisos de administrador", MENSAJE_403)
E404 = ejemplo_error("Categoría inexistente", "La categoría no existe")
E409_DUPLICADA = ejemplo_error("Nombre repetido bajo el mismo padre",
                               "Ya existe una categoría con ese nombre en el mismo nivel")
E503 = ejemplo_error("Falla de base de datos",
                     "No fue posible procesar la solicitud de categorías")
EJEMPLO_CATEGORIA = {"id": 12, "nombre": "Camisetas", "padre_id": 5, "estado": "ACTIVA"}


# ── POST /api/v1/catalogo/categorias (API-G20) ────────────────
@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=Respuesta[CategoriaResponse],
    summary="API-G20 · Registrar categoría",
    description=(
        "FUN-36. Crea una categoría con estado `ACTIVA`. Solo Administrador.\n\n"
        "- `padre_id` es opcional: si no se envía, es una categoría raíz; si se envía, "
        "la categoría padre debe existir.\n"
        "- No puede existir otra categoría con el mismo nombre bajo el mismo padre "
        "(se compara el texto exacto, sin los espacios del inicio y del final)."
    ),
    responses={
        201: {"content": {"application/json": {"example": exito(
            "Categoría registrada exitosamente", EJEMPLO_CATEGORIA)}}},
        400: _ejemplos_error(
            "Padre inexistente o datos inválidos",
            padre="La categoría padre no existe",
            nombre_obligatorio="El campo nombre es obligatorio",
            nombre_invalido="El campo nombre no es válido",
            padre_invalido="El campo padre_id no es válido"),
        401: E401, 403: E403, 409: E409_DUPLICADA, 503: E503,
    },
)
def registrar_categoria(datos: CategoriaCreate,
                        _rol: str = Depends(requiere_administrador)):
    try:
        return exito("Categoría registrada exitosamente", service.registrar(datos))
    except ErrorDominio as e:
        raise _a_http(e) from e


# ── PUT /api/v1/catalogo/categorias/{id} (API-G21) ────────────
@router.put(
    "/{id}",
    response_model=Respuesta[CategoriaResponse],
    summary="API-G21 · Editar categoría",
    description=(
        "FUN-37. Cambia el `nombre` y el `padre_id`. Solo Administrador.\n\n"
        "- Los dos campos son obligatorios en el body; para una categoría raíz, "
        "`padre_id` va en `null`.\n"
        "- La categoría padre debe existir.\n"
        "- Sin ciclos: una categoría no puede quedar bajo sí misma ni bajo una de sus "
        "subcategorías.\n"
        "- No puede repetir el nombre de otra categoría bajo el mismo padre."
    ),
    responses={
        200: {"content": {"application/json": {"example": exito(
            "Categoría actualizada exitosamente",
            {**EJEMPLO_CATEGORIA, "nombre": "Camisetas y polos"})}}},
        400: _ejemplos_error(
            "Padre inexistente, ciclo en el árbol o datos inválidos",
            ciclo="Una categoría no puede ser hija de sus propias subcategorías",
            padre="La categoría padre no existe",
            padre_obligatorio="El campo padre_id es obligatorio",
            nombre_invalido="El campo nombre no es válido"),
        401: E401, 403: E403, 404: E404, 409: E409_DUPLICADA, 503: E503,
    },
)
def editar_categoria(datos: CategoriaUpdate,
                     id: int = Path(..., gt=0, le=ID_MAXIMO,
                                    description="Identificador de la categoría"),
                     _rol: str = Depends(requiere_administrador)):
    try:
        # TODO(pendiente): la HU-11 no define el mensaje de edición exitosa.
        return exito("Categoría actualizada exitosamente", service.editar(id, datos))
    except ErrorDominio as e:
        raise _a_http(e) from e


# ── GET /api/v1/catalogo/categorias (API-G22) ─────────────────
@router.get(
    "",
    response_model=Respuesta[list[CategoriaNodo]],
    summary="API-G22 · Consultar árbol de categorías",
    description=(
        "FUN-38. Devuelve el árbol de categorías `ACTIVA`: las raíces y, dentro de cada "
        "una, sus subcategorías en `hijas`. No requiere token: está abierta a usuarios "
        "autenticados y visitantes."
    ),
    responses={
        200: {"content": {"application/json": {"example": exito(
            "Consulta de categorías exitosa",
            [{"id": 5, "nombre": "Ropa",
              "hijas": [{"id": 12, "nombre": "Camisetas", "hijas": []}]}])}}},
        503: E503,
    },
)
def consultar_categorias():
    try:
        return exito("Consulta de categorías exitosa", service.listar_arbol())
    except ErrorDominio as e:
        raise _a_http(e) from e


# ── DELETE /api/v1/catalogo/categorias/{id} (API-G23) ─────────
# TODO(pendiente): al conectar HU-13, quitar de la descripción la nota de RN-04 provisional.
@router.delete(
    "/{id}",
    response_model=Respuesta[CategoriaEliminada],
    summary="API-G23 · Eliminar categoría",
    description=(
        "FUN-39. Elimina la categoría (la borra de la base). Solo Administrador.\n\n"
        "No se permite si tiene productos asociados (RN-04) ni si tiene subcategorías.\n\n"
        "Nota: los productos llegan con HU-13; mientras tanto RN-04 usa una consulta "
        "provisional que responde \"sin productos\"."
    ),
    responses={
        200: {"content": {"application/json": {"example": exito(
            "Categoría eliminada exitosamente", {"id": 12})}}},
        401: E401, 403: E403, 404: E404,
        409: _ejemplos_error(
            "RN-04: tiene productos asociados, o tiene subcategorías",
            productos="No es posible eliminar la categoría porque tiene productos asociados",
            subcategorias=(
                "No es posible eliminar la categoría porque tiene subcategorías asociadas")),
        503: E503,
    },
)
def eliminar_categoria(id: int = Path(..., gt=0, le=ID_MAXIMO,
                                      description="Identificador de la categoría"),
                       _rol: str = Depends(requiere_administrador)):
    try:
        return exito("Categoría eliminada exitosamente", service.eliminar(id))
    except ErrorDominio as e:
        raise _a_http(e) from e
