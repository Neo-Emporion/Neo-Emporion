# ─────────────────────────────────────────────────────────────
# CAPA DOMINIO — HU-11 Gestionar categorías del catálogo
# MOD-03 Catálogo de Productos / SUB-08 Categorías y Atributos
# Define la entidad Categoria, sus schemas y sus reglas de negocio.
# No importa nada de FastAPI ni de base de datos aquí.
# ─────────────────────────────────────────────────────────────

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.domain.exceptions.categoria import (
    CategoriaConProductos,
    CategoriaConSubcategorias,
    CicloCategoria,
    PadreCategoriaNoExiste,
)


class EstadoCategoria(str, Enum):
    # La HU-11 solo define ACTIVA; eliminar borra la categoría (decisión del dueño).
    ACTIVA = "ACTIVA"


# "Nombre de la categoría (máx. 80 caracteres)" — tabla de Entradas de la HU
LARGO_MAXIMO_NOMBRE = 80
# Mayor entero que guarda SQLite. Un padre_id más grande responde 400 (y no 500).
# Sin mínimo: 0 o un negativo no existen y responden el mensaje del Caso 6.
ENTERO_MAXIMO = 2**63 - 1


# ── Schema de ENTRADA: registrar (API-G20) ────────────────────
class CategoriaCreate(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=LARGO_MAXIMO_NOMBRE,
                        description="Nombre de la categoría (máx. 80 caracteres)")
    padre_id: Optional[int] = Field(
        None, le=ENTERO_MAXIMO,
        description="Categoría padre; si no se envía, es una categoría raíz")

    model_config = ConfigDict(
        str_strip_whitespace=True,  # " Camisetas " se guarda como "Camisetas"
        json_schema_extra={"examples": [{"nombre": "Camisetas", "padre_id": 5}]},
    )


# ── Schema de ENTRADA: editar (API-G21) ───────────────────────
# La HU marca `nombre` y `padre_id` como obligatorios al editar: los dos deben venir
# en el body. Para una categoría raíz, padre_id se envía como null (igual que HU-01).
class CategoriaUpdate(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=LARGO_MAXIMO_NOMBRE,
                        description="Nuevo nombre (máx. 80 caracteres)")
    padre_id: Optional[int] = Field(
        ..., le=ENTERO_MAXIMO,
        description="Nuevo padre (obligatorio en el body); null para una raíz")

    model_config = ConfigDict(
        str_strip_whitespace=True,
        json_schema_extra={"examples": [{"nombre": "Camisetas y polos", "padre_id": 5}]},
    )


# ── Schemas de SALIDA ─────────────────────────────────────────
class CategoriaResponse(BaseModel):
    """Categoría completa (registro y edición)."""
    id: int
    nombre: str
    padre_id: Optional[int]
    estado: EstadoCategoria

    model_config = ConfigDict(from_attributes=True)


class CategoriaNodo(BaseModel):
    """Nodo del árbol de la consulta: solo id, nombre e hijas (ejemplo de la HU)."""
    id: int
    nombre: str
    hijas: list[CategoriaNodo]


class CategoriaEliminada(BaseModel):
    id: int


# ── Modelo interno del dominio (la "entidad real") ────────────
class Categoria:
    def __init__(self, id: Optional[int], nombre: str, padre_id: Optional[int],
                 estado: EstadoCategoria = EstadoCategoria.ACTIVA):
        self.id = id
        self.nombre = nombre
        self.padre_id = padre_id
        self.estado = estado

    # REGLA: si se indica padre, debe existir (Caso 6).
    # `padre` es la categoría encontrada con `padre_id` (None si no existe).
    @staticmethod
    def validar_padre(padre_id: Optional[int], padre: Optional[Categoria]) -> None:
        if padre_id is not None and padre is None:
            raise PadreCategoriaNoExiste()

    # REGLA: sin ciclos en el árbol (Caso 7). El nuevo padre no puede ser la misma
    # categoría ni ninguna de sus subcategorías. `ancestros_del_padre` son los ids
    # desde el nuevo padre hasta la raíz (incluido el propio padre).
    def validar_sin_ciclo(self, ancestros_del_padre: list[int]) -> None:
        if self.id in ancestros_del_padre:
            raise CicloCategoria()

    # Editar: la duplicidad la valida el servicio, porque necesita el repositorio.
    def editar(self, nombre: str, padre_id: Optional[int],
               padre: Optional[Categoria], ancestros_del_padre: list[int]) -> None:
        self.validar_padre(padre_id, padre)
        self.validar_sin_ciclo(ancestros_del_padre)
        self.nombre = nombre
        self.padre_id = padre_id

    # REGLA RN-04: no eliminar con productos asociados; tampoco con subcategorías.
    def validar_eliminacion(self, tiene_productos: bool, tiene_subcategorias: bool) -> None:
        if tiene_productos:
            raise CategoriaConProductos()
        if tiene_subcategorias:
            raise CategoriaConSubcategorias()

    @staticmethod
    def construir_arbol(categorias: list[Categoria]) -> list[dict]:
        """Organiza las categorías en un árbol: raíces y, dentro, sus `hijas`.

        Mantiene el orden de la lista recibida (el repositorio la entrega ordenada
        por id); esta función no ordena. Una categoría cuyo padre
        no está en la lista se trata como raíz, para no perderla.
        """
        nodos = {c.id: {"id": c.id, "nombre": c.nombre, "hijas": []} for c in categorias}
        raices = []
        for c in categorias:
            if c.padre_id is not None and c.padre_id in nodos:
                nodos[c.padre_id]["hijas"].append(nodos[c.id])
            else:
                raices.append(nodos[c.id])
        return raices

    def to_response(self) -> dict:
        return {
            "id": self.id,
            "nombre": self.nombre,
            "padre_id": self.padre_id,
            "estado": self.estado,
        }
