# ─────────────────────────────────────────────────────────────
# CAPA REPOSITORIO — HU-09 Documentación legal y validaciones contra el RUES
# Tablas del módulo MOD-04 (Vendedores y Verificación). `vendedor_id` apunta a la
# tabla `vendedores` del mismo módulo; la carga actualiza también su estado para que
# documentos y estado se guarden en UNA sola transacción.
# ─────────────────────────────────────────────────────────────

import logging
from datetime import date, datetime
from functools import wraps
from typing import Optional

from sqlalchemy import (
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    delete,
    select,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Mapped, mapped_column, sessionmaker

from app.core.database import Base, SessionLocal
from app.domain.exceptions.documento import (
    CargaDocumentosNoPermitida,
    ErrorAccesoDatosDocumento,
)
from app.domain.exceptions.vendedor import VendedorNoEncontrado
from app.domain.interfaces.consulta_rues import EstadoRegistroRues
from app.domain.models.documento_legal import DocumentoLegal, TipoDocumentoLegal
from app.domain.models.validacion_rues import ResultadoValidacion, ValidacionRues
from app.domain.models.vendedor import EstadoOnboarding, Vendedor
from app.repositories.vendedor_repository import VendedorTabla

logger = logging.getLogger(__name__)


class DocumentoLegalTabla(Base):
    __tablename__ = "documentos_legales"
    __table_args__ = (
        UniqueConstraint("vendedor_id", "tipo", name="uq_documentos_vendedor_tipo"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    vendedor_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("vendedores.id"), nullable=False, index=True
    )
    tipo: Mapped[TipoDocumentoLegal] = mapped_column(
        Enum(TipoDocumentoLegal, native_enum=False, length=40, create_constraint=True),
        nullable=False,
    )
    nombre_archivo: Mapped[str] = mapped_column(String(255), nullable=False)
    contenido: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    fecha_carga: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ValidacionRuesTabla(Base):
    __tablename__ = "validaciones_rues"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    vendedor_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("vendedores.id"), nullable=False, index=True
    )
    resultado: Mapped[ResultadoValidacion] = mapped_column(
        Enum(ResultadoValidacion, native_enum=False, length=20, create_constraint=True),
        nullable=False,
    )
    # Datos devueltos por el RUES (nulos si no respondió o el NIT no tiene registro)
    estado_registro_rues: Mapped[Optional[EstadoRegistroRues]] = mapped_column(
        Enum(EstadoRegistroRues, native_enum=False, length=20, create_constraint=True),
        nullable=True,
    )
    razon_social_rues: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    fecha_vigencia: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    fecha_validacion: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


def _a_documento(fila: DocumentoLegalTabla) -> DocumentoLegal:
    return DocumentoLegal(
        id=fila.id,
        vendedor_id=fila.vendedor_id,
        tipo=fila.tipo,
        nombre_archivo=fila.nombre_archivo,
        contenido=fila.contenido,
        fecha_carga=fila.fecha_carga,
    )


def _a_validacion(fila: ValidacionRuesTabla) -> ValidacionRues:
    return ValidacionRues(
        id=fila.id,
        vendedor_id=fila.vendedor_id,
        resultado=fila.resultado,
        estado_registro_rues=fila.estado_registro_rues,
        razon_social_rues=fila.razon_social_rues,
        fecha_vigencia=fila.fecha_vigencia,
        fecha_validacion=fila.fecha_validacion,
    )


def _manejar_errores_bd(metodo):
    @wraps(metodo)
    def envoltura(*args, **kwargs):
        try:
            return metodo(*args, **kwargs)
        except SQLAlchemyError as e:
            logger.exception("Error de base de datos en %s", metodo.__qualname__)
            raise ErrorAccesoDatosDocumento() from e
        except (LookupError, ValueError) as e:
            logger.exception("Dato inválido en la base en %s", metodo.__qualname__)
            raise ErrorAccesoDatosDocumento() from e
    return envoltura


class DocumentoRepository:
    def __init__(self, sesiones: sessionmaker = SessionLocal):
        self._sesiones = sesiones

    @_manejar_errores_bd
    def guardar_carga(
        self,
        vendedor: Vendedor,
        estado_anterior: EstadoOnboarding,
        documentos: list[DocumentoLegal],
    ) -> list[DocumentoLegal]:
        """Guarda la carga en UNA transacción: reemplaza los documentos del vendedor
        (si tenía, por ejemplo al volver de DOCUMENTACION_PENDIENTE) y su nuevo estado.

        Si el estado en la base ya no es `estado_anterior` (otra petición lo cambió,
        por ejemplo una cancelación), no se guarda nada y responde 409 (Caso 9).
        """
        with self._sesiones() as session:
            fila_vendedor = session.get(VendedorTabla, vendedor.id)
            if fila_vendedor is None:
                raise VendedorNoEncontrado()
            if fila_vendedor.estado_onboarding != estado_anterior:
                raise CargaDocumentosNoPermitida()
            session.execute(
                delete(DocumentoLegalTabla).where(
                    DocumentoLegalTabla.vendedor_id == vendedor.id
                )
            )
            filas = [
                DocumentoLegalTabla(
                    vendedor_id=vendedor.id,
                    tipo=documento.tipo,
                    nombre_archivo=documento.nombre_archivo,
                    contenido=documento.contenido,
                    fecha_carga=documento.fecha_carga,
                )
                for documento in documentos
            ]
            session.add_all(filas)
            fila_vendedor.estado_onboarding = vendedor.estado_onboarding
            session.commit()
            for fila in filas:
                session.refresh(fila)
            return [_a_documento(fila) for fila in filas]

    @_manejar_errores_bd
    def listar_documentos(self, vendedor_id: int) -> list[DocumentoLegal]:
        with self._sesiones() as session:
            filas = session.scalars(
                select(DocumentoLegalTabla)
                .where(DocumentoLegalTabla.vendedor_id == vendedor_id)
                .order_by(DocumentoLegalTabla.id)
            ).all()
            return [_a_documento(fila) for fila in filas]

    @_manejar_errores_bd
    def registrar_validacion(self, validacion: ValidacionRues) -> ValidacionRues:
        with self._sesiones() as session:
            fila = ValidacionRuesTabla(
                vendedor_id=validacion.vendedor_id,
                resultado=validacion.resultado,
                estado_registro_rues=validacion.estado_registro_rues,
                razon_social_rues=validacion.razon_social_rues,
                fecha_vigencia=validacion.fecha_vigencia,
                fecha_validacion=validacion.fecha_validacion,
            )
            session.add(fila)
            session.commit()
            session.refresh(fila)
            return _a_validacion(fila)

    @_manejar_errores_bd
    def listar_validaciones(self, vendedor_id: int) -> list[ValidacionRues]:
        """Historial de validaciones del vendedor, de la más antigua a la más reciente."""
        with self._sesiones() as session:
            filas = session.scalars(
                select(ValidacionRuesTabla)
                .where(ValidacionRuesTabla.vendedor_id == vendedor_id)
                .order_by(ValidacionRuesTabla.id)
            ).all()
            return [_a_validacion(fila) for fila in filas]

    @_manejar_errores_bd
    def ultima_validacion(self, vendedor_id: int) -> Optional[ValidacionRues]:
        """Resultado más reciente. HU-10 lo usará para RN-07 con
        `ultima_validacion(id).vigente_al(hoy)`: VIGENTE y certificado aún no vencido."""
        with self._sesiones() as session:
            fila = session.scalars(
                select(ValidacionRuesTabla)
                .where(ValidacionRuesTabla.vendedor_id == vendedor_id)
                .order_by(ValidacionRuesTabla.id.desc())
                .limit(1)
            ).first()
            return _a_validacion(fila) if fila else None


documento_repository = DocumentoRepository()
