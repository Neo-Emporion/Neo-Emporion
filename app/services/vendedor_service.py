# ─────────────────────────────────────────────────────────────
# CAPA SERVICIO — HU-08 Registrar y gestionar onboarding del vendedor
# ─────────────────────────────────────────────────────────────

from app.domain.exceptions.formato import ErrorAccesoDatosFormato
from app.domain.exceptions.tipo_documento import ErrorAccesoDatosTipoDocumento
from app.domain.exceptions.ubicacion import ErrorAccesoDatos
from app.domain.exceptions.vendedor import (
    ErrorAccesoDatosVendedor,
    NitActivoDuplicado,
    VendedorNoEncontrado,
    VendedorNoPropietario,
)
from app.domain.interfaces.consulta_tipos_documento import IConsultaTiposDocumento
from app.domain.interfaces.consulta_ubicaciones import IConsultaUbicaciones
from app.domain.models.vendedor import (
    EstadoVendedorResponse,
    Vendedor,
    VendedorActualizado,
    VendedorCancelado,
    VendedorCreate,
    VendedorRegistrado,
    VendedorUpdate,
)
from app.repositories.vendedor_repository import VendedorRepository


class VendedorService:
    def __init__(
        self,
        repo: VendedorRepository,
        tipos: IConsultaTiposDocumento,
        ubicaciones: IConsultaUbicaciones,
    ):
        self.repo = repo
        self.tipos = tipos
        self.ubicaciones = ubicaciones

    def registrar(self, propietario_sub: str, datos: VendedorCreate) -> VendedorRegistrado:
        try:
            tipo_activo = self.tipos.tipo_esta_activo(datos.tipo_documento_id)
            cumple_formato = (
                tipo_activo
                and self.tipos.numero_cumple_formato(
                    datos.tipo_documento_id, datos.numero_documento
                )
            )
        except (ErrorAccesoDatosTipoDocumento, ErrorAccesoDatosFormato) as e:
            raise ErrorAccesoDatosVendedor() from e
        Vendedor.validar_documento(tipo_activo, cumple_formato)

        self._validar_ciudad(datos.ciudad_id)
        if self.repo.buscar_activo_por_nit(
            datos.tipo_documento_id, datos.numero_documento
        ):
            raise NitActivoDuplicado()

        vendedor = Vendedor(
            id=None,
            propietario_sub=propietario_sub,
            tipo_documento_id=datos.tipo_documento_id,
            numero_documento=datos.numero_documento,
            razon_social=datos.razon_social,
            correo=datos.correo,
            telefono=datos.telefono,
            ciudad_id=datos.ciudad_id,
            direccion=datos.direccion,
        )
        return VendedorRegistrado(**self.repo.crear(vendedor).to_response())

    def editar(
        self, vendedor_id: int, propietario_sub: str, datos: VendedorUpdate
    ) -> VendedorActualizado:
        vendedor = self._obtener_propietario(vendedor_id, propietario_sub)
        vendedor.validar_edicion_permitida()
        self._validar_ciudad(datos.ciudad_id)
        vendedor.editar(
            razon_social=datos.razon_social,
            correo=datos.correo,
            telefono=datos.telefono,
            ciudad_id=datos.ciudad_id,
            direccion=datos.direccion,
        )
        actualizado = self.repo.guardar(vendedor)
        return VendedorActualizado(**actualizado.to_update_response())

    def consultar_onboarding(
        self, vendedor_id: int, propietario_sub: str
    ) -> EstadoVendedorResponse:
        vendedor = self._obtener_propietario(vendedor_id, propietario_sub)
        return EstadoVendedorResponse(**vendedor.to_estado_response())

    def cancelar(self, vendedor_id: int, propietario_sub: str) -> VendedorCancelado:
        vendedor = self._obtener_propietario(vendedor_id, propietario_sub)
        vendedor.cancelar()
        vendedor = self.repo.guardar(vendedor)
        return VendedorCancelado(
            id=vendedor.id,
            estado_onboarding=vendedor.estado_onboarding,
        )

    def _validar_ciudad(self, ciudad_id: int) -> None:
        try:
            ciudad_valida = self.ubicaciones.ciudad_activa_publicada(ciudad_id)
        except ErrorAccesoDatos as e:
            raise ErrorAccesoDatosVendedor() from e
        Vendedor.validar_ciudad(ciudad_valida)

    def _obtener_propietario(self, vendedor_id: int, propietario_sub: str) -> Vendedor:
        vendedor = self.repo.obtener_por_id(vendedor_id)
        if vendedor is None:
            raise VendedorNoEncontrado()
        if vendedor.propietario_sub != propietario_sub:
            raise VendedorNoPropietario()
        return vendedor
