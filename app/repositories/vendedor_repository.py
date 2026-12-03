# ─────────────────────────────────────────────────────────────
# CAPA REPOSITORIO — HU-08 Registrar y gestionar onboarding del vendedor
# ─────────────────────────────────────────────────────────────

import logging
from datetime import datetime
from functools import wraps
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Index,
    Integer,
    String,
    Text,
    select,
    text,
)
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Mapped, mapped_column, sessionmaker

from app.core.database import Base, SessionLocal
from app.domain.exceptions.vendedor import (
    ErrorAccesoDatosVendedor,
    NitActivoDuplicado,
    SolicitudVendedorNoEnVerificacion,
    VendedorNoExiste,
    VendedorNoEncontrado,
)
from app.domain.models.vendedor import EstadoOnboarding, Vendedor

logger = logging.getLogger(__name__)


class VendedorTabla(Base):
    __tablename__ = "vendedores"
    __table_args__ = (
        Index(
            "uq_vendedores_activos_tipo_documento_numero",
            "tipo_documento_id",
            "numero_documento",
            unique=True,
            sqlite_where=text("activo = 1"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    propietario_sub: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    tipo_documento_id: Mapped[int] = mapped_column(Integer, nullable=False)
    numero_documento: Mapped[str] = mapped_column(String(50), nullable=False)
    razon_social: Mapped[str] = mapped_column(Text, nullable=False)
    correo: Mapped[str] = mapped_column(String(254), nullable=False)
    telefono: Mapped[str] = mapped_column(String(50), nullable=False)
    ciudad_id: Mapped[int] = mapped_column(Integer, nullable=False)
    direccion: Mapped[str] = mapped_column(Text, nullable=False)
    decidido_por: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    fecha_decision: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    motivo_decision: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    estado_onboarding: Mapped[EstadoOnboarding] = mapped_column(
        Enum(EstadoOnboarding, native_enum=False, length=30, create_constraint=True),
        nullable=False,
    )
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


def _a_entidad(fila: VendedorTabla) -> Vendedor:
    return Vendedor(
        id=fila.id,
        propietario_sub=fila.propietario_sub,
        tipo_documento_id=fila.tipo_documento_id,
        numero_documento=fila.numero_documento,
        razon_social=fila.razon_social,
        correo=fila.correo,
        telefono=fila.telefono,
        ciudad_id=fila.ciudad_id,
        direccion=fila.direccion,
        estado_onboarding=fila.estado_onboarding,
        activo=fila.activo,
        decidido_por=fila.decidido_por,
        fecha_decision=fila.fecha_decision,
        motivo_decision=fila.motivo_decision,
    )


def _manejar_errores_bd(metodo):
    @wraps(metodo)
    def envoltura(*args, **kwargs):
        try:
            return metodo(*args, **kwargs)
        except IntegrityError as e:
            detalle = str(e.orig).lower()
            if (
                "uq_vendedores_activos_tipo_documento_numero" in detalle
                or (
                    "unique constraint failed" in detalle
                    and "tipo_documento_id" in detalle
                    and "numero_documento" in detalle
                )
            ):
                raise NitActivoDuplicado() from e
            logger.exception("Restricción de base de datos en %s", metodo.__qualname__)
            raise ErrorAccesoDatosVendedor() from e
        except SQLAlchemyError as e:
            logger.exception("Error de base de datos en %s", metodo.__qualname__)
            raise ErrorAccesoDatosVendedor() from e
        except (LookupError, ValueError) as e:
            logger.exception("Dato inválido en la base en %s", metodo.__qualname__)
            raise ErrorAccesoDatosVendedor() from e
    return envoltura


class VendedorRepository:
    def __init__(self, sesiones: sessionmaker = SessionLocal):
        self._sesiones = sesiones

    @_manejar_errores_bd
    def obtener_por_id(self, vendedor_id: int) -> Optional[Vendedor]:
        with self._sesiones() as session:
            fila = session.get(VendedorTabla, vendedor_id)
            return _a_entidad(fila) if fila else None

    @_manejar_errores_bd
    def buscar_activo_por_nit(
        self, tipo_documento_id: int, numero_documento: str
    ) -> Optional[Vendedor]:
        with self._sesiones() as session:
            fila = session.scalars(
                select(VendedorTabla).where(
                    VendedorTabla.tipo_documento_id == tipo_documento_id,
                    VendedorTabla.numero_documento == numero_documento,
                    VendedorTabla.activo.is_(True),
                )
            ).first()
            return _a_entidad(fila) if fila else None

    @_manejar_errores_bd
    def listar_por_propietario(self, propietario_sub: str) -> list[Vendedor]:
        """Solicitudes de vendedor registradas por un usuario, de la más antigua a
        la más reciente (HU-13: saber qué vendedor es el usuario autenticado)."""
        with self._sesiones() as session:
            filas = session.scalars(
                select(VendedorTabla)
                .where(VendedorTabla.propietario_sub == propietario_sub)
                .order_by(VendedorTabla.id)
            ).all()
            return [_a_entidad(fila) for fila in filas]

    @_manejar_errores_bd
    def existe_con_tipo_documento(self, tipo_documento_id: int) -> bool:
        with self._sesiones() as session:
            fila = session.scalars(
                select(VendedorTabla.id)
                .where(VendedorTabla.tipo_documento_id == tipo_documento_id)
                .limit(1)
            ).first()
            return fila is not None

    @_manejar_errores_bd
    def crear(self, vendedor: Vendedor) -> Vendedor:
        with self._sesiones() as session:
            fila = VendedorTabla(
                propietario_sub=vendedor.propietario_sub,
                tipo_documento_id=vendedor.tipo_documento_id,
                numero_documento=vendedor.numero_documento,
                razon_social=vendedor.razon_social,
                correo=vendedor.correo,
                telefono=vendedor.telefono,
                ciudad_id=vendedor.ciudad_id,
                direccion=vendedor.direccion,
                estado_onboarding=vendedor.estado_onboarding,
                activo=vendedor.activo,
            )
            session.add(fila)
            session.commit()
            session.refresh(fila)
            return _a_entidad(fila)

    @_manejar_errores_bd
    def guardar(self, vendedor: Vendedor) -> Vendedor:
        with self._sesiones() as session:
            fila = session.get(VendedorTabla, vendedor.id)
            if fila is None:
                raise VendedorNoEncontrado()
            fila.razon_social = vendedor.razon_social
            fila.correo = vendedor.correo
            fila.telefono = vendedor.telefono
            fila.ciudad_id = vendedor.ciudad_id
            fila.direccion = vendedor.direccion
            fila.estado_onboarding = vendedor.estado_onboarding
            fila.activo = vendedor.activo
            fila.decidido_por = vendedor.decidido_por
            fila.fecha_decision = vendedor.fecha_decision
            fila.motivo_decision = vendedor.motivo_decision
            session.commit()
            session.refresh(fila)
            return _a_entidad(fila)

    @_manejar_errores_bd
    def guardar_decision(self, vendedor: Vendedor) -> Vendedor:
        with self._sesiones() as session:
            fila = session.get(VendedorTabla, vendedor.id)
            if fila is None:
                raise VendedorNoExiste()
            if fila.estado_onboarding != EstadoOnboarding.EN_VERIFICACION:
                raise SolicitudVendedorNoEnVerificacion()
            fila.estado_onboarding = vendedor.estado_onboarding
            fila.activo = vendedor.activo
            fila.decidido_por = vendedor.decidido_por
            fila.fecha_decision = vendedor.fecha_decision
            fila.motivo_decision = vendedor.motivo_decision
            session.commit()
            session.refresh(fila)
            return _a_entidad(fila)


vendedor_repository = VendedorRepository()
