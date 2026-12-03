# ─────────────────────────────────────────────────────────────
# CAPA SERVICIO — HU-13 Gestionar productos del catálogo
# Orquesta dominio + repositorios: identifica al vendedor, consulta su estado
# (API-I07), valida la categoría y aplica RN-01, RN-02, RN-05 y RN-09.
# No importa nada de FastAPI aquí.
# ─────────────────────────────────────────────────────────────

from typing import Optional

from app.domain.exceptions.categoria import ErrorAccesoDatosCategoria
from app.domain.exceptions.producto import (
    ErrorAccesoDatosProducto,
    ProductoNoEncontrado,
    UsuarioSinVendedor,
)
from app.domain.interfaces.consulta_estado_vendedor import IConsultaEstadoVendedor
from app.domain.models.categoria import EstadoCategoria
from app.domain.models.producto import (
    EstadoProducto,
    FiltroEstadoProducto,
    Producto,
    ProductoCreate,
    ProductoListado,
    ProductoListadoItem,
    ProductoResponse,
    ProductoUpdate,
)
from app.repositories.categoria_repository import CategoriaRepository
from app.repositories.producto_repository import ProductoRepository


class ProductoService:

    def __init__(self, repo: ProductoRepository, categorias: CategoriaRepository,
                 vendedores: IConsultaEstadoVendedor):
        # Inyección de dependencias:
        # - repo: productos (SUB-07)
        # - categorias: categorías de HU-11 (mismo módulo MOD-03, se usa su repositorio)
        # - vendedores: módulo Vendedores (MOD-04), solo por su interfaz (API-I07)
        self.repo = repo
        self.categorias = categorias
        self.vendedores = vendedores

    # ── FUN-31 Registrar producto (API-G25) ───────────────────
    def registrar(self, usuario_sub: str, datos: ProductoCreate) -> ProductoResponse:
        Producto.validar_precio(datos.precio_base)                      # RN-02
        vendedor_id = self._vendedor_autenticado(usuario_sub)
        self._validar_vendedor(vendedor_id)                             # RN-09, RN-01
        self._validar_categoria(datos.categoria_id)                     # RN-05
        producto = Producto(id=None, nombre=datos.nombre, descripcion=datos.descripcion,
                            categoria_id=datos.categoria_id, vendedor_id=vendedor_id,
                            precio_base=datos.precio_base)
        return ProductoResponse(**self.repo.crear(producto).to_response())

    # ── FUN-32 Editar producto (API-G26) ──────────────────────
    def editar(self, id: int, usuario_sub: str, datos: ProductoUpdate) -> ProductoResponse:
        vendedor_id = self._vendedor_autenticado(usuario_sub)
        producto = self._obtener(id)
        producto.validar_propietario(vendedor_id)                       # Caso 9
        # "El backend repite las validaciones y verifica que el vendedor no esté
        # suspendido" (flujo de la HU)
        self._validar_vendedor(vendedor_id)                             # RN-09, RN-01
        Producto.validar_precio(datos.precio_base)                      # RN-02
        self._validar_categoria(datos.categoria_id)                     # RN-05
        producto.editar(datos.nombre, datos.descripcion, datos.categoria_id,
                        datos.precio_base)
        return ProductoResponse(**self.repo.guardar(producto).to_response())

    # ── FUN-33 Consultar / listar productos (API-G27) ─────────
    def listar(self, categoria_id: Optional[int], vendedor_id: Optional[int],
               texto: Optional[str], estado: FiltroEstadoProducto,
               pagina: int, tamano: int) -> ProductoListado:
        filtro_estado = (None if estado == FiltroEstadoProducto.TODOS
                         else EstadoProducto(estado.value))
        productos, total = self.repo.listar(categoria_id, vendedor_id, texto,
                                            filtro_estado, pagina, tamano)
        return ProductoListado(
            pagina=pagina, tamano=tamano, total=total,
            productos=[ProductoListadoItem(**p.to_listado_item()) for p in productos])

    # ── FUN-34 Desactivar producto (API-G28) ──────────────────
    def desactivar(self, id: int, usuario_sub: str) -> ProductoResponse:
        vendedor_id = self._vendedor_autenticado(usuario_sub)
        producto = self._obtener(id)
        producto.validar_propietario(vendedor_id)                       # Caso 4
        # TODO(pendiente): la HU-13 no dice si un vendedor no activo puede retirar sus
        # productos. RN-01 y RN-09 hablan de publicar y editar, así que no se valida.
        producto.desactivar()
        return ProductoResponse(**self.repo.guardar(producto).to_response())

    # ── Apoyo interno ─────────────────────────────────────────
    def _vendedor_autenticado(self, usuario_sub: str) -> int:
        """Id del vendedor del usuario autenticado. Si no tiene solicitud de vendedor,
        no tiene el rol Vendedor: 403."""
        vendedor_id = self.vendedores.vendedor_del_usuario(usuario_sub)
        if vendedor_id is None:
            raise UsuarioSinVendedor()
        return vendedor_id

    def _validar_vendedor(self, vendedor_id: int) -> None:
        # API-I07. Un vendedor que ya no existe se trata como no activo (RN-01).
        estado = self.vendedores.estado_vendedor(vendedor_id)
        Producto.validar_vendedor(estado or "")

    def _validar_categoria(self, categoria_id: int) -> None:
        try:
            categoria = self.categorias.obtener_por_id(categoria_id)
        except ErrorAccesoDatosCategoria as e:
            raise ErrorAccesoDatosProducto() from e
        Producto.validar_categoria(
            categoria is not None and categoria.estado == EstadoCategoria.ACTIVA)

    def _obtener(self, id: int) -> Producto:
        producto = self.repo.obtener_por_id(id)
        if producto is None:
            raise ProductoNoEncontrado()
        return producto
