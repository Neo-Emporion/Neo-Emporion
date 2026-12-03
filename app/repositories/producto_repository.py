# ─────────────────────────────────────────────────────────────
# CAPA REPOSITORIO — HU-13 Gestionar productos del catálogo
# Única responsabilidad: guardar y recuperar productos. Sin lógica de negocio.
# - Errores de SQLAlchemy y datos inválidos al leer -> ErrorAccesoDatosProducto (503),
#   con log (Caso 12).
# - El precio se guarda en CENTAVOS (entero): SQLite no tiene un tipo decimal exacto
#   y guardaría 45000.10 como número de punto flotante. La entidad lo usa como Decimal.
# ─────────────────────────────────────────────────────────────

import logging
from decimal import Decimal
from functools import wraps
from typing import Optional

from sqlalchemy import Enum, ForeignKey, Integer, String, Text, func, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Mapped, mapped_column, sessionmaker

from app.core.database import Base, SessionLocal
from app.domain.exceptions.producto import ErrorAccesoDatosProducto, ProductoNoEncontrado
from app.domain.models.producto import LARGO_MAXIMO_NOMBRE, EstadoProducto, Producto

logger = logging.getLogger(__name__)

CENTAVOS_POR_PESO = 100


# ── Tabla "productos" (modelo ORM de SQLAlchemy) ──────────────
class ProductoTabla(Base):
    __tablename__ = "productos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nombre: Mapped[str] = mapped_column(String(LARGO_MAXIMO_NOMBRE), nullable=False)
    descripcion: Mapped[str] = mapped_column(Text, nullable=False)
    # Las categorías son del mismo módulo (MOD-03), por eso sí hay llave foránea.
    categoria_id: Mapped[int] = mapped_column(
        ForeignKey("categorias.id"), nullable=False, index=True)
    # El vendedor es de otro módulo (MOD-04): entero sin llave foránea (regla 1).
    vendedor_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    precio_base_centavos: Mapped[int] = mapped_column(Integer, nullable=False)
    estado: Mapped[EstadoProducto] = mapped_column(
        Enum(EstadoProducto, native_enum=False, length=10, create_constraint=True),
        nullable=False)


def _a_centavos(precio: Decimal) -> int:
    # El schema ya limita el precio a 2 decimales, así que el resultado es exacto.
    return int(precio * CENTAVOS_POR_PESO)


def _a_pesos(centavos: int) -> Decimal:
    return Decimal(centavos) / CENTAVOS_POR_PESO


def _a_entidad(fila: ProductoTabla) -> Producto:
    return Producto(id=fila.id, nombre=fila.nombre, descripcion=fila.descripcion,
                    categoria_id=fila.categoria_id, vendedor_id=fila.vendedor_id,
                    precio_base=_a_pesos(fila.precio_base_centavos), estado=fila.estado)


def _manejar_errores_bd(metodo):
    """Traduce los errores de SQLAlchemy a errores de dominio."""
    @wraps(metodo)
    def envoltura(*args, **kwargs):
        try:
            return metodo(*args, **kwargs)
        except SQLAlchemyError as e:
            logger.exception("Error de base de datos en %s", metodo.__qualname__)
            raise ErrorAccesoDatosProducto() from e
        except (LookupError, ValueError) as e:
            logger.exception("Dato inválido en la base en %s", metodo.__qualname__)
            raise ErrorAccesoDatosProducto() from e
    return envoltura


class ProductoRepository:

    def __init__(self, sesiones: sessionmaker = SessionLocal):
        # Fábrica de sesiones de SQLAlchemy: cada operación abre y cierra su sesión
        self._sesiones = sesiones

    # ── Consultas ─────────────────────────────────────────────

    @_manejar_errores_bd
    def obtener_por_id(self, id: int) -> Optional[Producto]:
        with self._sesiones() as s:
            fila = s.get(ProductoTabla, id)
            return _a_entidad(fila) if fila else None

    @_manejar_errores_bd
    def listar(self, categoria_id: Optional[int], vendedor_id: Optional[int],
               texto: Optional[str], estado: Optional[EstadoProducto],
               pagina: int, tamano: int) -> tuple[list[Producto], int]:
        """Filtra y pagina. `estado=None` significa todos los estados.
        `texto` busca en el nombre y la descripción, sin distinguir mayúsculas en letras
        sin tilde: el lower() de SQLite no cambia letras como Ó o Ñ.
        Devuelve (productos de la página, total)."""
        filtros = []
        if categoria_id is not None:
            filtros.append(ProductoTabla.categoria_id == categoria_id)
        if vendedor_id is not None:
            filtros.append(ProductoTabla.vendedor_id == vendedor_id)
        if texto:
            # autoescape: un "%" o "_" escrito por el usuario se busca tal cual
            filtros.append(or_(ProductoTabla.nombre.icontains(texto, autoescape=True),
                               ProductoTabla.descripcion.icontains(texto, autoescape=True)))
        if estado is not None:
            filtros.append(ProductoTabla.estado == estado)

        with self._sesiones() as s:
            total = s.scalar(select(func.count()).select_from(ProductoTabla).where(*filtros))
            filas = s.scalars(
                select(ProductoTabla).where(*filtros)
                .order_by(ProductoTabla.id)
                .offset((pagina - 1) * tamano)
                .limit(tamano)).all()
            return [_a_entidad(f) for f in filas], total

    @_manejar_errores_bd
    def existe_con_categoria(self, categoria_id: int) -> bool:
        """True si algún producto (ACTIVO o INACTIVO) usa la categoría (RN-04 de HU-11)."""
        with self._sesiones() as s:
            fila = s.scalars(select(ProductoTabla.id).where(
                ProductoTabla.categoria_id == categoria_id).limit(1)).first()
            return fila is not None

    # ── Escritura ─────────────────────────────────────────────

    @_manejar_errores_bd
    def crear(self, producto: Producto) -> Producto:
        with self._sesiones() as s:
            fila = ProductoTabla(
                nombre=producto.nombre,
                descripcion=producto.descripcion,
                categoria_id=producto.categoria_id,
                vendedor_id=producto.vendedor_id,
                precio_base_centavos=_a_centavos(producto.precio_base),
                estado=producto.estado,
            )
            s.add(fila)
            s.commit()
            s.refresh(fila)
            return _a_entidad(fila)

    @_manejar_errores_bd
    def guardar(self, producto: Producto) -> Producto:
        with self._sesiones() as s:
            fila = s.get(ProductoTabla, producto.id)
            if fila is None:
                raise ProductoNoEncontrado()
            fila.nombre = producto.nombre
            fila.descripcion = producto.descripcion
            fila.categoria_id = producto.categoria_id
            fila.precio_base_centavos = _a_centavos(producto.precio_base)
            fila.estado = producto.estado
            s.commit()
            s.refresh(fila)
            return _a_entidad(fila)


# Instancia única compartida (Singleton simple)
producto_repository = ProductoRepository()
