# ─────────────────────────────────────────────────────────────
# CAPA SERVICIO — HU-10 Aprobar o rechazar la verificación del vendedor
# ─────────────────────────────────────────────────────────────

from datetime import date, datetime, timezone
from typing import Callable

from app.domain.exceptions.documento import ErrorAccesoDatosDocumento
from app.domain.exceptions.vendedor import (
    DocumentacionVendedorNoValidada,
    ErrorAccesoDatosVendedor,
    ErrorAccesoDatosVerificacion,
    ErrorConsultaEstadoVendedor,
    NitActivoDuplicado,
    VendedorNoExiste,
)
from app.domain.models.validacion_rues import ResultadoValidacion
from app.domain.models.vendedor import (
    DecisionVerificacion,
    EstadoVendedorI07,
    VendedorAprobadoResponse,
    VendedorRechazadoResponse,
)
from app.repositories.documento_repository import DocumentoRepository
from app.repositories.vendedor_repository import VendedorRepository


class VerificacionService:
    def __init__(
        self,
        repo: VendedorRepository,
        documentos: DocumentoRepository,
        hoy: Callable[[], date] = date.today,
        ahora: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ):
        self.repo = repo
        self.documentos = documentos
        self._hoy = hoy
        self._ahora = ahora

    def decidir(
        self,
        vendedor_id: int,
        decision: DecisionVerificacion,
        motivo: str | None,
        decidido_por: str,
    ) -> VendedorAprobadoResponse | VendedorRechazadoResponse:
        try:
            vendedor = self.repo.obtener_por_id(vendedor_id)
            if vendedor is None:
                raise VendedorNoExiste()
            vendedor.validar_puede_decidir_verificacion()

            if decision == DecisionVerificacion.APROBAR:
                validacion = self.documentos.ultima_validacion(vendedor_id)
                if (
                    validacion is None
                    or validacion.resultado == ResultadoValidacion.PENDIENTE
                ):
                    raise DocumentacionVendedorNoValidada()
                vigente = validacion.vigente_al(self._hoy())
                vendedor.aprobar_verificacion(
                    registro_vigente=vigente,
                    decidido_por=decidido_por,
                    fecha_decision=self._ahora(),
                )
                if self.repo.buscar_activo_por_nit(
                    vendedor.tipo_documento_id, vendedor.numero_documento
                ):
                    raise NitActivoDuplicado()
            else:
                vendedor.rechazar_verificacion(
                    motivo=motivo,
                    decidido_por=decidido_por,
                    fecha_decision=self._ahora(),
                )

            guardado = self.repo.guardar_decision(vendedor)
            if decision == DecisionVerificacion.APROBAR:
                return VendedorAprobadoResponse(**guardado.to_aprobado_response())
            return VendedorRechazadoResponse(**guardado.to_rechazado_response())
        except (ErrorAccesoDatosDocumento, ErrorAccesoDatosVendedor) as error:
            raise ErrorAccesoDatosVerificacion() from error

    def consultar_estado(self, vendedor_id: int) -> EstadoVendedorI07:
        try:
            vendedor = self.repo.obtener_por_id(vendedor_id)
            if vendedor is None:
                raise VendedorNoExiste()
            return EstadoVendedorI07(**vendedor.to_estado_vendedor_response())
        except ErrorAccesoDatosVendedor as error:
            raise ErrorConsultaEstadoVendedor() from error
