# ─────────────────────────────────────────────────────────────
# CAPA REPOSITORIO — HU-11 Gestionar categorías del catálogo
# Única responsabilidad: guardar y recuperar categorías. Sin lógica de negocio.
# - Nombre repetido rechazado por la base (UNIQUE) -> CategoriaDuplicada (409)
# - Errores de SQLAlchemy y datos inválidos al leer -> ErrorAccesoDatosCategoria (503),
#   con log. Los ids fuera de rango no llegan aquí: los schemas los rechazan (400).
# ─────────────────────────────────────────────────────────────

import logging
from functools import wraps
from typing import Optional

from sqlalchemy import Enum, ForeignKey, Integer, String, UniqueConstraint, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Mapped, mapped_column, sessionmaker

from app.core.database import Base, SessionLocal
from app.domain.exceptions.categoria import (
    CategoriaDuplicada,
    CategoriaNoEncontrada,
    ErrorAccesoDatosCategoria,
)
from app.domain.models.categoria import (
    LARGO_MAXIMO_NOMBRE,
    Categoria,
    EstadoCategoria,
)

logger = logging.getLogger(__name__)


# ── Tabla "categorias" (modelo ORM de SQLAlchemy) ─────────────
class CategoriaTabla(Base):
    __tablename__ = "categorias"
    # Respaldo de la regla de duplicados (el servicio la valida antes).
    # Como en SQL NULL no es igual a NULL (en cualquier motor), dos raíces
    # (padre_id NULL) con el mismo nombre no chocan aquí: esa duplicidad solo la
    # valida el servicio.
    __table_args__ = (
        UniqueConstraint("padre_id", "nombre", name="uq_categorias_padre_nombre"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nombre: Mapped[str] = mapped_column(String(LARGO_MAXIMO_NOMBRE), nullable=False)
    # Jerarquía: el padre es otra fila de esta misma tabla. SQLite no aplica la FK
    # (no se activa PRAGMA foreign_keys); que no queden hijas huérfanas lo garantiza
    # el servicio, que no elimina una categoría con subcategorías.
    padre_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("categorias.id"), nullable=True, index=True)
    estado: Mapped[EstadoCategoria] = mapped_column(
        Enum(EstadoCategoria, native_enum=False, length=10, create_constraint=True),
        nullable=False)


def _a_entidad(fila: CategoriaTabla) -> Categoria:
    return Categoria(id=fila.id, nombre=fila.nombre, padre_id=fila.padre_id,
                     estado=fila.estado)


def _manejar_errores_bd(metodo):
    """Traduce los errores de SQLAlchemy a errores de dominio."""
    @wraps(metodo)
    def envoltura(*args, **kwargs):
        try:
            return metodo(*args, **kwargs)
        except IntegrityError as e:
            # Un error UNIQUE se trata como duplicado (la única restricción UNIQUE de
            # la tabla es (padre_id, nombre)); otra restricción es una falla de datos.
            if "unique" in str(e.orig).lower():
                raise CategoriaDuplicada() from e
            logger.exception("Restricción de base de datos en %s", metodo.__qualname__)
            raise ErrorAccesoDatosCategoria() from e
        except SQLAlchemyError as e:
            logger.exception("Error de base de datos en %s", metodo.__qualname__)
            raise ErrorAccesoDatosCategoria() from e
        except (LookupError, ValueError) as e:
            logger.exception("Dato inválido en la base en %s", metodo.__qualname__)
            raise ErrorAccesoDatosCategoria() from e
    return envoltura


class CategoriaRepository:

    def __init__(self, sesiones: sessionmaker = SessionLocal):
        # Fábrica de sesiones de SQLAlchemy: cada operación abre y cierra su sesión
        self._sesiones = sesiones

    # ── Consultas ─────────────────────────────────────────────

    @_manejar_errores_bd
    def obtener_por_id(self, id: int) -> Optional[Categoria]:
        with self._sesiones() as s:
            fila = s.get(CategoriaTabla, id)
            return _a_entidad(fila) if fila else None

    @_manejar_errores_bd
    def buscar_por_nombre_padre(self, nombre: str,
                                padre_id: Optional[int]) -> Optional[Categoria]:
        # Texto exacto (decisión del dueño, igual que HU-01); los espacios al inicio y
        # al final ya los quitó el schema.
        with self._sesiones() as s:
            fila = s.scalars(select(CategoriaTabla).where(
                CategoriaTabla.nombre == nombre,
                CategoriaTabla.padre_id.is_(None) if padre_id is None
                else CategoriaTabla.padre_id == padre_id,
            )).first()
            return _a_entidad(fila) if fila else None

    @_manejar_errores_bd
    def existen_subcategorias(self, padre_id: int) -> bool:
        with self._sesiones() as s:
            fila = s.scalars(select(CategoriaTabla.id).where(
                CategoriaTabla.padre_id == padre_id).limit(1)).first()
            return fila is not None

    @_manejar_errores_bd
    def listar_activas(self) -> list[Categoria]:
        with self._sesiones() as s:
            filas = s.scalars(select(CategoriaTabla).where(
                CategoriaTabla.estado == EstadoCategoria.ACTIVA,
            ).order_by(CategoriaTabla.id)).all()
            return [_a_entidad(f) for f in filas]

    # ── Escritura ─────────────────────────────────────────────

    @_manejar_errores_bd
    def crear(self, nombre: str, padre_id: Optional[int]) -> Categoria:
        with self._sesiones() as s:
            fila = CategoriaTabla(nombre=nombre, padre_id=padre_id,
                                  estado=EstadoCategoria.ACTIVA)
            s.add(fila)
            s.commit()
            return _a_entidad(fila)

    @_manejar_errores_bd
    def guardar(self, categoria: Categoria) -> Categoria:
        with self._sesiones() as s:
            fila = s.get(CategoriaTabla, categoria.id)
            if fila is None:
                raise CategoriaNoEncontrada()
            fila.nombre = categoria.nombre
            fila.padre_id = categoria.padre_id
            fila.estado = categoria.estado
            s.commit()
            return _a_entidad(fila)

    @_manejar_errores_bd
    def eliminar(self, id: int) -> None:
        """Borrado físico (decisión del dueño): la fila se elimina de la tabla."""
        with self._sesiones() as s:
            fila = s.get(CategoriaTabla, id)
            if fila is None:
                raise CategoriaNoEncontrada()
            s.delete(fila)
            s.commit()


# Instancia única compartida (Singleton simple)
categoria_repository = CategoriaRepository()
