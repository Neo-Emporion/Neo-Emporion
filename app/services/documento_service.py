# ─────────────────────────────────────────────────────────────
# CAPA SERVICIO — HU-09 Cargar y validar documentación legal contra el RUES
# Usa el repositorio de vendedores porque es del mismo módulo (MOD-04).
# ─────────────────────────────────────────────────────────────

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Optional

from app.domain.exceptions.documento import RuesNoDisponible
from app.domain.exceptions.vendedor import VendedorNoEncontrado, VendedorNoPropietario
from app.domain.interfaces.consulta_rues import IConsultaRues
from app.domain.models.documento_legal import (
    ArchivoRecibido,
    DocumentacionCargadaResponse,
    DocumentoLegal,
    TipoDocumentoLegal,
)
from app.domain.models.validacion_rues import ValidacionRues
from app.domain.models.vendedor import Vendedor
from app.repositories.documento_repository import DocumentoRepository
from app.repositories.vendedor_repository import VendedorRepository

logger = logging.getLogger(__name__)

# Colombia está en UTC-5 todo el año (sin horario de verano).
ZONA_COLOMBIA = timezone(timedelta(hours=-5), "COT")


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _hoy_colombia() -> date:
    # La vigencia del RUES es una fecha colombiana: se compara con el día en Colombia,
    # no con el del servidor ni con el de UTC.
    return datetime.now(ZONA_COLOMBIA).date()


class DocumentoService:
    def __init__(
        self,
        repo: DocumentoRepository,
        vendedores: VendedorRepository,
        rues: IConsultaRues,
        hoy: Callable[[], date] = _hoy_colombia,
        ahora: Callable[[], datetime] = _ahora,
    ):
        self.repo = repo
        self.vendedores = vendedores
        self.rues = rues
        # Reloj inyectable: las pruebas fijan la fecha para que la vigencia no dependa
        # del día en que se ejecutan. `hoy` es la fecha en Colombia; `ahora`, en UTC.
        self.hoy = hoy
        self.ahora = ahora

    def cargar(
        self,
        vendedor_id: int,
        propietario_sub: str,
        archivos: dict[TipoDocumentoLegal, Optional[ArchivoRecibido]],
    ) -> DocumentacionCargadaResponse:
        # 1. Los archivos (completos, PDF y máximo 5 MB): Casos 3, 4 y 5.
        documentos = DocumentoLegal.desde_archivos(vendedor_id, archivos, self.ahora())
        # 2. La solicitud existe y es del usuario: Caso 10.
        vendedor = self._obtener_propietario(vendedor_id, propietario_sub)
        # 3. El estado admite la carga y pasa a EN_VERIFICACION: Casos 1 y 9.
        estado_anterior = vendedor.estado_onboarding
        vendedor.cargar_documentacion()

        # Documentos y estado se guardan juntos (una transacción): o todo o nada.
        guardados = self.repo.guardar_carga(vendedor, estado_anterior, documentos)
        return DocumentacionCargadaResponse(
            id=vendedor.id,
            estado_onboarding=vendedor.estado_onboarding,
            documentos=[documento.tipo for documento in guardados],
        )

    def validar(self, vendedor_id: int, propietario_sub: str) -> ValidacionRues:
        vendedor = self._obtener_propietario(vendedor_id, propietario_sub)
        vendedor.validar_puede_validarse()

        try:
            respuesta = self.rues.consultar(vendedor.numero_documento)
        except RuesNoDisponible as error:
            # Caso 8: no se rechaza; la solicitud sigue EN_VERIFICACION y el resultado
            # queda PENDIENTE (la validación nunca cambia el estado de la solicitud).
            logger.warning(
                "El RUES no respondió al validar el vendedor %s", vendedor.id,
                exc_info=error,
            )
            validacion = ValidacionRues.pendiente(vendedor.id, self.ahora())
        else:
            validacion = ValidacionRues.desde_rues(
                vendedor_id=vendedor.id,
                respuesta=respuesta,
                razon_social_registrada=vendedor.razon_social,
                hoy=self.hoy(),
                ahora=self.ahora(),
            )

        # Se conserva cada validación (fecha, resultado y datos del RUES).
        return self.repo.registrar_validacion(validacion)

    def _obtener_propietario(self, vendedor_id: int, propietario_sub: str) -> Vendedor:
        vendedor = self.vendedores.obtener_por_id(vendedor_id)
        if vendedor is None:
            raise VendedorNoEncontrado()
        if vendedor.propietario_sub != propietario_sub:
            raise VendedorNoPropietario()
        return vendedor
