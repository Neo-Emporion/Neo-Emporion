# ─────────────────────────────────────────────────────────────
# CAPA API — HU-13 Gestionar productos del catálogo
# MOD-03 Catálogo de Productos / SUB-07 Gestión de Productos
# Solo recibe peticiones y llama al servicio. Aquí NO hay lógica de negocio.
# ─────────────────────────────────────────────────────────────

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status

from app.api.dependencies.seguridad import (
    MENSAJE_401,
    MENSAJE_403,
    IdentidadAutenticada,
    obtener_identidad_usuario,
)
from app.api.schemas.respuesta import Respuesta, RespuestaError, error, ejemplo_error, exito
from app.domain.exceptions.base import ErrorDominio
from app.domain.exceptions.producto import (
    CategoriaProductoNoValida,
    ErrorAccesoDatosProducto,
    ErrorConsultaVendedor,
    PrecioNoValido,
    ProductoAjeno,
    ProductoNoEncontrado,
    UsuarioSinVendedor,
    VendedorNoActivo,
    VendedorSuspendido,
)
from app.domain.models.producto import (
    ENTERO_MAXIMO,
    ENTERO_MINIMO,
    FiltroEstadoProducto,
    ProductoCreate,
    ProductoListado,
    ProductoResponse,
    ProductoUpdate,
)
from app.repositories.categoria_repository import categoria_repository
from app.repositories.producto_repository import producto_repository
from app.services.consulta_estado_vendedor import consulta_estado_vendedor
from app.services.producto_service import ProductoService

router = APIRouter(
    prefix="/catalogo/productos",
    tags=["MOD-03 Catálogo de Productos · Productos (HU-13)"],
)

service = ProductoService(repo=producto_repository, categorias=categoria_repository,
                          vendedores=consulta_estado_vendedor)

# Decisión del proyecto (igual que HU-01): tamano máximo 100
TAMANO_MAXIMO = 100
# Con esta página como tope, el desplazamiento (pagina - 1) * tamano cabe en un
# entero de SQLite. Una página mayor responde 400 (y no 500).
PAGINA_MAXIMA = ENTERO_MAXIMO // TAMANO_MAXIMO + 1

# Error de dominio -> código HTTP
CODIGOS_HTTP: dict[type[ErrorDominio], int] = {
    PrecioNoValido: status.HTTP_400_BAD_REQUEST,
    CategoriaProductoNoValida: status.HTTP_400_BAD_REQUEST,
    VendedorNoActivo: status.HTTP_403_FORBIDDEN,
    VendedorSuspendido: status.HTTP_403_FORBIDDEN,
    ProductoAjeno: status.HTTP_403_FORBIDDEN,
    UsuarioSinVendedor: status.HTTP_403_FORBIDDEN,
    ProductoNoEncontrado: status.HTTP_404_NOT_FOUND,
    ErrorConsultaVendedor: status.HTTP_503_SERVICE_UNAVAILABLE,
    ErrorAccesoDatosProducto: status.HTTP_503_SERVICE_UNAVAILABLE,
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
MSG_NO_ACTIVO = "El vendedor no está activo y no puede publicar productos"
MSG_SUSPENDIDO = "El vendedor está suspendido y no puede publicar ni editar productos"
MSG_AJENO = "No tiene permisos sobre este producto"
MSG_PRECIO = "El precio debe ser mayor que cero"
MSG_CATEGORIA = "La categoría indicada no existe o está inactiva"

E401 = ejemplo_error("Sin token o token no válido (se requiere el JWT del vendedor)",
                     MENSAJE_401)
E404 = ejemplo_error("Producto inexistente", "El producto no existe")
E503 = _ejemplos_error(
    "Falla de base de datos o del módulo Vendedores (API-I07)",
    base_de_datos="No fue posible procesar la solicitud de productos",
    vendedores="No fue posible validar el estado del vendedor")
E400_DATOS = _ejemplos_error(
    "RN-02 precio, RN-05 categoría o datos inválidos",
    precio=MSG_PRECIO,
    categoria=MSG_CATEGORIA,
    obligatorio="El campo nombre es obligatorio",
    invalido="El campo precio_base no es válido")
EJEMPLO_PRODUCTO = {"id": 8801, "nombre": "Camiseta de algodón",
                    "descripcion": "Camiseta básica 100% algodón", "categoria_id": 12,
                    "vendedor_id": 310, "precio_base": 45000, "estado": "ACTIVO"}

AUTENTICACION = (
    "**Autenticación:** el JWT de `POST /api/v1/usuarios/sesiones` del usuario que "
    "registró la solicitud de vendedor (HU-08). El vendedor es el de ese usuario; si no "
    "tiene solicitud de vendedor responde `403`. Los tokens de prueba (`token-vendedor`, "
    "etc.) no identifican al vendedor y responden `401`."
)


# ── POST /api/v1/catalogo/productos (API-G25) ─────────────────
@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=Respuesta[ProductoResponse],
    summary="API-G25 · Registrar producto",
    description=(
        "FUN-31. Crea un producto con estado `ACTIVO`, asociado al vendedor autenticado.\n\n"
        "- RN-02: `precio_base` mayor que cero (hasta 2 decimales).\n"
        "- Consulta el estado del vendedor con API-I07: RN-09 (suspendido) y RN-01 "
        "(debe estar `ACTIVO`).\n"
        "- RN-05: `categoria_id` debe ser una categoría existente y activa (HU-11).\n\n"
        + AUTENTICACION
    ),
    responses={
        201: {"content": {"application/json": {"example": exito(
            "Producto registrado exitosamente", EJEMPLO_PRODUCTO)}}},
        400: E400_DATOS,
        401: E401,
        403: _ejemplos_error(
            "RN-01 vendedor no activo, RN-09 vendedor suspendido o usuario sin vendedor",
            no_activo=MSG_NO_ACTIVO, suspendido=MSG_SUSPENDIDO, sin_vendedor=MENSAJE_403),
        503: E503,
    },
)
def registrar_producto(datos: ProductoCreate,
                       identidad: IdentidadAutenticada = Depends(obtener_identidad_usuario)):
    try:
        return exito("Producto registrado exitosamente",
                     service.registrar(identidad.sujeto, datos))
    except ErrorDominio as e:
        raise _a_http(e) from e


# ── PUT /api/v1/catalogo/productos/{id} (API-G26) ─────────────
@router.put(
    "/{id}",
    response_model=Respuesta[ProductoResponse],
    summary="API-G26 · Editar producto",
    description=(
        "FUN-32. Cambia `nombre`, `descripcion`, `categoria_id` y `precio_base` "
        "(los cuatro son obligatorios). Solo el vendedor dueño del producto.\n\n"
        "Repite las validaciones del registro: RN-09 (suspendido), RN-01 (`ACTIVO`), "
        "RN-02 (precio) y RN-05 (categoría activa).\n\n" + AUTENTICACION
    ),
    responses={
        200: {"content": {"application/json": {"example": exito(
            "Producto actualizado exitosamente",
            {**EJEMPLO_PRODUCTO, "precio_base": 49900})}}},
        400: E400_DATOS,
        401: E401,
        403: _ejemplos_error(
            "Producto de otro vendedor, RN-09 suspendido o RN-01 no activo",
            ajeno=MSG_AJENO, suspendido=MSG_SUSPENDIDO, no_activo=MSG_NO_ACTIVO,
            sin_vendedor=MENSAJE_403),
        404: E404,
        503: E503,
    },
)
def editar_producto(datos: ProductoUpdate,
                    id: int = Path(..., gt=0, le=ENTERO_MAXIMO,
                                   description="Identificador del producto"),
                    identidad: IdentidadAutenticada = Depends(obtener_identidad_usuario)):
    try:
        # TODO(pendiente): la HU-13 no define el mensaje de edición exitosa.
        return exito("Producto actualizado exitosamente",
                     service.editar(id, identidad.sujeto, datos))
    except ErrorDominio as e:
        raise _a_http(e) from e


# ── GET /api/v1/catalogo/productos (API-G27) ──────────────────
@router.get(
    "",
    response_model=Respuesta[ProductoListado],
    summary="API-G27 · Consultar productos",
    description=(
        "FUN-33. Lista productos paginados. Consulta pública: no requiere token.\n\n"
        "- Por defecto solo muestra productos `ACTIVO` (la vitrina).\n"
        "- `texto` busca en el nombre y la descripción, sin distinguir mayúsculas en "
        "letras sin tilde (con SQLite, `Ó`/`ó` y `Ñ`/`ñ` sí se distinguen, y "
        "\"algodon\" no encuentra \"algodón\").\n"
        "- Filtros opcionales: `categoria_id`, `vendedor_id`, `texto`, `estado`.\n"
        "- Paginación: `pagina` (desde 1) y `tamano` (1 a 100; por defecto 20)."
    ),
    responses={
        200: {"content": {"application/json": {"example": exito(
            "Consulta de productos exitosa",
            {"pagina": 1, "tamano": 20, "total": 1, "productos": [
                {"id": 8801, "nombre": "Camiseta de algodón", "categoria_id": 12,
                 "precio_base": 45000, "estado": "ACTIVO"}]})}}},
        400: ejemplo_error("Filtro o paginación inválidos", "El campo tamano no es válido"),
        503: ejemplo_error("Falla de base de datos",
                           "No fue posible procesar la solicitud de productos"),
    },
)
def consultar_productos(
    categoria_id: Optional[int] = Query(None, ge=ENTERO_MINIMO, le=ENTERO_MAXIMO,
                                        description="Filtra por categoría"),
    vendedor_id: Optional[int] = Query(None, ge=ENTERO_MINIMO, le=ENTERO_MAXIMO,
                                       description="Filtra por vendedor"),
    texto: Optional[str] = Query(None, description="Busca en el nombre y la descripción"),
    estado: FiltroEstadoProducto = Query(
        FiltroEstadoProducto.ACTIVO, description="ACTIVO (por defecto), INACTIVO o TODOS"),
    pagina: int = Query(1, ge=1, le=PAGINA_MAXIMA, description="Número de página"),
    tamano: int = Query(20, ge=1, le=TAMANO_MAXIMO,
                        description="Elementos por página (máximo 100)"),
):
    try:
        texto_limpio = texto.strip() if texto else None
        return exito("Consulta de productos exitosa",
                     service.listar(categoria_id, vendedor_id, texto_limpio or None,
                                    estado, pagina, tamano))
    except ErrorDominio as e:
        raise _a_http(e) from e


# ── PATCH /api/v1/catalogo/productos/{id}/desactivar (API-G28) ─
@router.patch(
    "/{id}/desactivar",
    response_model=Respuesta[ProductoResponse],
    summary="API-G28 · Desactivar producto",
    description=(
        "FUN-34. Cambia el estado del producto a `INACTIVO`. Solo el vendedor dueño.\n\n"
        "La desactivación es lógica: el producto y su historial se conservan, pero deja "
        "de aparecer en la vitrina (el listado por defecto).\n\n" + AUTENTICACION
    ),
    responses={
        200: {"content": {"application/json": {"example": exito(
            "Producto desactivado exitosamente",
            {**EJEMPLO_PRODUCTO, "estado": "INACTIVO"})}}},
        401: E401,
        403: _ejemplos_error("Producto de otro vendedor o usuario sin vendedor",
                             ajeno=MSG_AJENO, sin_vendedor=MENSAJE_403),
        404: E404,
        503: E503,
    },
)
def desactivar_producto(id: int = Path(..., gt=0, le=ENTERO_MAXIMO,
                                       description="Identificador del producto"),
                        identidad: IdentidadAutenticada = Depends(obtener_identidad_usuario)):
    try:
        # TODO(pendiente): la HU-13 no define el mensaje de desactivación exitosa.
        return exito("Producto desactivado exitosamente",
                     service.desactivar(id, identidad.sujeto))
    except ErrorDominio as e:
        raise _a_http(e) from e
