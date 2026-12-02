# ─────────────────────────────────────────────────────────────
# CAPA SERVICIO — HU-11 Gestionar categorías del catálogo
# Orquesta dominio + repositorio: padre, ciclos, duplicados y RN-04.
# No importa nada de FastAPI aquí.
# ─────────────────────────────────────────────────────────────

from typing import Optional

from app.domain.exceptions.categoria import CategoriaDuplicada, CategoriaNoEncontrada
from app.domain.interfaces.consulta_productos_categoria import IConsultaProductosCategoria
from app.domain.models.categoria import (
    Categoria,
    CategoriaCreate,
    CategoriaEliminada,
    CategoriaNodo,
    CategoriaResponse,
    CategoriaUpdate,
)
from app.repositories.categoria_repository import CategoriaRepository


class CategoriaService:

    def __init__(self, repo: CategoriaRepository, productos: IConsultaProductosCategoria):
        # Inyección de dependencias: el repositorio y la consulta de productos (RN-04)
        self.repo = repo
        self.productos = productos

    # ── FUN-36 Registrar categoría (API-G20) ──────────────────
    def registrar(self, datos: CategoriaCreate) -> CategoriaResponse:
        Categoria.validar_padre(datos.padre_id, self._buscar(datos.padre_id))
        self._validar_duplicado(datos.nombre, datos.padre_id)
        c = self.repo.crear(nombre=datos.nombre, padre_id=datos.padre_id)
        return CategoriaResponse(**c.to_response())

    # ── FUN-37 Editar categoría (API-G21) ─────────────────────
    def editar(self, id: int, datos: CategoriaUpdate) -> CategoriaResponse:
        c = self._obtener(id)
        padre = self._buscar(datos.padre_id)
        # La entidad valida el padre y los ciclos y aplica los cambios en memoria;
        # si luego hay duplicado, no se guarda nada.
        c.editar(datos.nombre, datos.padre_id, padre, self._ancestros(padre))
        self._validar_duplicado(c.nombre, c.padre_id, excluir_id=c.id)
        c = self.repo.guardar(c)
        return CategoriaResponse(**c.to_response())

    # ── FUN-38 Consultar / listar categorías (API-G22) ────────
    def listar_arbol(self) -> list[CategoriaNodo]:
        arbol = Categoria.construir_arbol(self.repo.listar_activas())
        return [CategoriaNodo(**nodo) for nodo in arbol]

    # ── FUN-39 Eliminar categoría (API-G23) ───────────────────
    def eliminar(self, id: int) -> CategoriaEliminada:
        c = self._obtener(id)
        # RN-04: la regla vive en la entidad; el servicio le entrega los datos.
        c.validar_eliminacion(
            tiene_productos=self.productos.tiene_productos(c.id),
            tiene_subcategorias=self.repo.existen_subcategorias(c.id),
        )
        self.repo.eliminar(c.id)
        return CategoriaEliminada(id=c.id)

    # ── Apoyo interno ─────────────────────────────────────────
    def _obtener(self, id: int) -> Categoria:
        c = self.repo.obtener_por_id(id)
        if not c:
            raise CategoriaNoEncontrada()
        return c

    def _buscar(self, id: Optional[int]) -> Optional[Categoria]:
        return self.repo.obtener_por_id(id) if id is not None else None

    def _ancestros(self, padre: Optional[Categoria]) -> list[int]:
        """Ids desde `padre` hasta la raíz (incluido el propio padre)."""
        ids: list[int] = []
        actual = padre
        # `actual.id not in ids` protege de un ciclo previo en los datos.
        while actual is not None and actual.id not in ids:
            ids.append(actual.id)
            actual = self._buscar(actual.padre_id)
        return ids

    def _validar_duplicado(self, nombre: str, padre_id: Optional[int],
                           excluir_id: Optional[int] = None) -> None:
        existente = self.repo.buscar_por_nombre_padre(nombre, padre_id)
        if existente is not None and existente.id != excluir_id:
            raise CategoriaDuplicada()
