# ─────────────────────────────────────────────────────────────
# CAPA API — HU-08 Registrar y gestionar onboarding del vendedor
# ─────────────────────────────────────────────────────────────

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Path, status
from fastapi.security import HTTPAuthorizationCredentials

from app.api.dependencies.seguridad import (
    MENSAJE_401,
    MENSAJE_403,
    TOKENS_SIMULADOS,
    IdentidadAutenticada,
    esquema_bearer,
    obtener_identidad_usuario,
    requiere_administrador,
)
from app.api.schemas.respuesta import Respuesta, ejemplo_error, exito
from app.domain.exceptions.base import ErrorDominio
from app.domain.exceptions.formato import ErrorAccesoDatosFormato
from app.domain.exceptions.tipo_documento import ErrorAccesoDatosTipoDocumento
from app.domain.exceptions.ubicacion import ErrorAccesoDatos
from app.domain.exceptions.vendedor import (
    CancelacionVendedorAprobado,
    CiudadVendedorNoValida,
    DocumentacionVendedorNoValidada,
    DocumentoVendedorNoCumpleFormato,
    EdicionVendedorNoPermitida,
    ErrorAccesoDatosVendedor,
    ErrorAccesoDatosVerificacion,
    ErrorConsultaEstadoVendedor,
    MotivoRechazoObligatorio,
    NitActivoDuplicado,
    RegistroMercantilNoVigente,
    SolicitudVendedorNoEnVerificacion,
    TipoDocumentoVendedorNoValido,
    VendedorNoExiste,
    VendedorNoEncontrado,
    VendedorNoPropietario,
)
from app.domain.models.vendedor import (
    DecisionVerificacion,
    DecisionVerificacionCreate,
    EstadoVendedorResponse,
    EstadoVendedorI07,
    VendedorActualizado,
    VendedorAprobadoResponse,
    VendedorCancelado,
    VendedorCreate,
    VendedorRechazadoResponse,
    VendedorRegistrado,
    VendedorUpdate,
)
from app.core.autenticacion import decodificar_token
from app.repositories.vendedor_repository import vendedor_repository
from app.services.consulta_tipos_documento import consulta_tipos_documento
from app.services.consulta_ubicaciones import consulta_ubicaciones
from app.services.vendedor_service import VendedorService
from app.repositories.documento_repository import documento_repository
from app.services.verificacion_service import VerificacionService

router = APIRouter(
    prefix="/vendedores",
    tags=["MOD-04 Vendedores y Verificación · Onboarding (HU-08)"],
)

service = VendedorService(
    repo=vendedor_repository,
    tipos=consulta_tipos_documento,
    ubicaciones=consulta_ubicaciones,
)
verificacion_service = VerificacionService(
    repo=vendedor_repository,
    documentos=documento_repository,
)

ID_MAXIMO = 2**63 - 1
CODIGOS_HTTP: dict[type[ErrorDominio], int] = {
    DocumentoVendedorNoCumpleFormato: status.HTTP_400_BAD_REQUEST,
    TipoDocumentoVendedorNoValido: status.HTTP_400_BAD_REQUEST,
    CiudadVendedorNoValida: status.HTTP_400_BAD_REQUEST,
    VendedorNoPropietario: status.HTTP_403_FORBIDDEN,
    VendedorNoEncontrado: status.HTTP_404_NOT_FOUND,
    NitActivoDuplicado: status.HTTP_409_CONFLICT,
    EdicionVendedorNoPermitida: status.HTTP_409_CONFLICT,
    CancelacionVendedorAprobado: status.HTTP_409_CONFLICT,
    ErrorAccesoDatosTipoDocumento: status.HTTP_503_SERVICE_UNAVAILABLE,
    ErrorAccesoDatosFormato: status.HTTP_503_SERVICE_UNAVAILABLE,
    ErrorAccesoDatos: status.HTTP_503_SERVICE_UNAVAILABLE,
    ErrorAccesoDatosVendedor: status.HTTP_503_SERVICE_UNAVAILABLE,
    ErrorAccesoDatosVerificacion: status.HTTP_503_SERVICE_UNAVAILABLE,
    ErrorConsultaEstadoVendedor: status.HTTP_503_SERVICE_UNAVAILABLE,
    VendedorNoExiste: status.HTTP_404_NOT_FOUND,
    SolicitudVendedorNoEnVerificacion: status.HTTP_409_CONFLICT,
    DocumentacionVendedorNoValidada: status.HTTP_409_CONFLICT,
    RegistroMercantilNoVigente: status.HTTP_409_CONFLICT,
    MotivoRechazoObligatorio: status.HTTP_400_BAD_REQUEST,
}


def _a_http(error: ErrorDominio) -> HTTPException:
    for clase in type(error).__mro__:
        if clase in CODIGOS_HTTP:
            return HTTPException(
                status_code=CODIGOS_HTTP[clase],
                detail=error.mensaje,
            )
    raise RuntimeError(
        f"Error de dominio sin código HTTP registrado: {type(error).__name__}"
    ) from error


E401 = ejemplo_error("Sin autenticar", MENSAJE_401)
E403 = ejemplo_error("No pertenece al usuario autenticado", MENSAJE_403)
E404 = ejemplo_error("Solicitud inexistente", "La solicitud de vendedor no existe")
E503 = ejemplo_error(
    "Falla de base de datos o del módulo Parametrización",
    "No fue posible procesar la solicitud de registro",
)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=Respuesta[VendedorRegistrado],
    summary="API-G33 · Registrar solicitud de vendedor",
    description=(
        "FUN-46. Registra una empresa en estado `REGISTRADO`. El tipo y formato de "
        "documento se consultan mediante API-I08; la ciudad debe existir, estar activa "
        "y publicada mediante API-I09. El `sub` de un JWT identifica al propietario. "
        "El solicitante debe tener un token JWT de comprador o vendedor."
    ),
    responses={
        201: {"content": {"application/json": {"example": exito(
            "Solicitud de vendedor registrada exitosamente",
            {"id": 310, "razon_social": "Distribuidora Andina S.A.S.",
             "numero_documento": "900123456-7", "estado_onboarding": "REGISTRADO"})}}},
        400: ejemplo_error(
            "Tipo, formato de documento o ciudad no válidos",
            "El número de documento no cumple el formato del tipo seleccionado"),
        401: E401,
        403: E403,
        409: ejemplo_error(
            "RN-08: el NIT ya pertenece a un vendedor activo",
            "Ya existe un vendedor activo con el NIT indicado"),
        503: E503,
    },
)
def registrar_vendedor(
    datos: VendedorCreate,
    identidad: IdentidadAutenticada = Depends(obtener_identidad_usuario),
):
    try:
        resultado = service.registrar(identidad.sujeto, datos)
        return exito("Solicitud de vendedor registrada exitosamente", resultado)
    except ErrorDominio as error:
        raise _a_http(error) from error


@router.put(
    "/{id}",
    response_model=Respuesta[VendedorActualizado],
    summary="API-G34 · Editar datos de registro del vendedor",
    description=(
        "FUN-47. Permite corregir razón social, correo, teléfono, ciudad y dirección "
        "mientras el estado sea `REGISTRADO` o `DOCUMENTACION_PENDIENTE`. La ciudad "
        "debe continuar activa y publicada. Solo el propietario puede editar."
    ),
    responses={
        200: {"content": {"application/json": {"example": exito(
            "Solicitud de vendedor actualizada exitosamente",
            {"id": 310, "razon_social": "Distribuidora Andina S.A.S.",
             "numero_documento": "900123456-7", "estado_onboarding": "REGISTRADO",
             "correo": "contacto@andina.com", "telefono": "6071234567",
             "ciudad_id": 1203, "direccion": "Calle 45 # 12-34"})}}},
        400: ejemplo_error("Ciudad no válida", "La ciudad indicada no es válida"),
        401: E401,
        403: E403,
        404: E404,
        409: ejemplo_error(
            "La solicitud no admite edición en su estado actual",
            "La solicitud no puede editarse en su estado actual"),
        503: E503,
    },
)
def editar_vendedor(
    datos: VendedorUpdate,
    id: int = Path(..., gt=0, le=ID_MAXIMO, description="Identificador de la solicitud"),
    identidad: IdentidadAutenticada = Depends(obtener_identidad_usuario),
):
    try:
        resultado = service.editar(id, identidad.sujeto, datos)
        # TODO(pendiente): HU-08 no define el mensaje de edición exitosa.
        return exito("Solicitud de vendedor actualizada exitosamente", resultado)
    except ErrorDominio as error:
        raise _a_http(error) from error


@router.get(
    "/{id}/onboarding",
    response_model=Respuesta[EstadoVendedorResponse],
    summary="API-G35 · Consultar estado de onboarding",
    description=(
        "FUN-48. Consulta la etapa actual y siguiente de la solicitud. Solo el propietario "
        "puede consultar. El estado puede ser REGISTRADO, DOCUMENTACION_PENDIENTE, "
        "EN_VERIFICACION, APROBADO, RECHAZADO o CANCELADO."
    ),
    responses={
        200: {"content": {"application/json": {"example": exito(
            "Consulta de onboarding exitosa",
            {"id": 310, "estado_onboarding": "DOCUMENTACION_PENDIENTE",
             "etapa_siguiente": "Cargar la documentación legal"})}}},
        401: E401,
        403: E403,
        404: E404,
        503: E503,
    },
)
def consultar_onboarding(
    id: int = Path(..., gt=0, le=ID_MAXIMO, description="Identificador de la solicitud"),
    identidad: IdentidadAutenticada = Depends(obtener_identidad_usuario),
):
    try:
        return exito(
            "Consulta de onboarding exitosa",
            service.consultar_onboarding(id, identidad.sujeto),
        )
    except ErrorDominio as error:
        raise _a_http(error) from error


@router.patch(
    "/{id}/cancelar-registro",
    response_model=Respuesta[VendedorCancelado],
    summary="API-G36 · Cancelar registro del vendedor",
    description=(
        "FUN-49. Cambia el estado de onboarding a `CANCELADO`. La solicitud no puede "
        "cancelarse después de ser aprobada. Solo el propietario puede cancelarla."
    ),
    responses={
        200: {"content": {"application/json": {"example": exito(
            "Registro cancelado exitosamente",
            {"id": 310, "estado_onboarding": "CANCELADO"})}}},
        401: E401,
        403: E403,
        404: E404,
        409: ejemplo_error(
            "La solicitud ya fue aprobada",
            "No es posible cancelar una solicitud ya aprobada"),
        503: E503,
    },
)
def cancelar_registro(
    id: int = Path(..., gt=0, le=ID_MAXIMO, description="Identificador de la solicitud"),
    identidad: IdentidadAutenticada = Depends(obtener_identidad_usuario),
):
    try:
        return exito(
            "Registro cancelado exitosamente",
            service.cancelar(id, identidad.sujeto),
        )
    except ErrorDominio as error:
        raise _a_http(error) from error


def _identificar_administrador(
    credenciales: Optional[HTTPAuthorizationCredentials] = Depends(esquema_bearer),
    rol: str = Depends(requiere_administrador),
) -> str:
    if credenciales is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=MENSAJE_401)
    token = credenciales.credentials
    if token in TOKENS_SIMULADOS:
        # TODO(pendiente): el token de prueba es compartido y no identifica a una
        # persona; usar el identificador de la cuenta cuando se definan admins reales.
        return token
    datos = decodificar_token(token)
    if datos is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=MENSAJE_401)
    return str(datos["sub"])


@router.patch(
    "/{id}/verificacion",
    response_model=Respuesta[VendedorAprobadoResponse | VendedorRechazadoResponse],
    summary="API-G39 · Aprobar o rechazar la verificación del vendedor",
    description=(
        "FUN-53. Solo el administrador puede decidir sobre una solicitud "
        "`EN_VERIFICACION`. Para aprobar, la última validación RUES debe estar "
        "`VIGENTE` y el certificado no vencido (RN-07); tampoco puede haber otro "
        "vendedor activo con el mismo NIT (RN-08). El motivo es obligatorio al "
        "rechazar y admite hasta 300 caracteres. Se registra la decisión y queda "
        "disponible mediante API-I07."
    ),
    responses={
        200: {
            "description": "Decisión registrada",
            "content": {
                "application/json": {
                    "examples": {
                        "aprobado": {
                            "summary": "Vendedor aprobado",
                            "value": exito(
                                "Vendedor aprobado exitosamente",
                                {
                                    "id": 310,
                                    "estado_vendedor": "ACTIVO",
                                    "decidido_por": "admin@plataforma.com",
                                    "fecha_decision": "2026-10-25T15:10:00Z",
                                },
                            ),
                        },
                        "rechazado": {
                            "summary": "Vendedor rechazado",
                            "value": exito(
                                "Vendedor rechazado",
                                {
                                    "id": 310,
                                    "estado_vendedor": "RECHAZADO",
                                    "motivo": "Registro mercantil no vigente",
                                },
                            ),
                        },
                    }
                }
            },
        },
        400: ejemplo_error(
            "Falta el motivo para rechazar", "El motivo es obligatorio al rechazar"
        ),
        401: E401,
        403: ejemplo_error("Rol no autorizado", MENSAJE_403),
        404: ejemplo_error("Vendedor inexistente", "El vendedor no existe"),
        409: ejemplo_error(
            "La solicitud no puede aprobarse o rechazarse",
            "La solicitud no se encuentra en verificación",
        ),
        503: ejemplo_error(
            "Falla al registrar la decisión",
            "No fue posible registrar la decisión de verificación",
        ),
    },
)
def decidir_verificacion(
    datos: DecisionVerificacionCreate,
    id: int = Path(..., gt=0, le=ID_MAXIMO, description="Identificador del vendedor"),
    decidido_por: str = Depends(_identificar_administrador),
):
    try:
        resultado = verificacion_service.decidir(
            id, datos.decision, datos.motivo, decidido_por
        )
        mensaje = (
            "Vendedor aprobado exitosamente"
            if datos.decision == DecisionVerificacion.APROBAR
            else "Vendedor rechazado"
        )
        return exito(mensaje, resultado)
    except ErrorDominio as error:
        raise _a_http(error) from error


@router.get(
    "/{id}/estado",
    response_model=Respuesta[EstadoVendedorI07],
    summary="API-I07 · Consultar estado del vendedor",
    description=(
        "Consulta el estado vigente del vendedor para consumo interno de otros "
        "módulos. Un vendedor aprobado y activo se informa como `ACTIVO`."
    ),
    responses={
        200: {
            "content": {
                "application/json": {
                    "example": exito(
                        "Consulta de estado exitosa",
                        {"id": 310, "estado_vendedor": "ACTIVO"},
                    )
                }
            }
        },
        404: ejemplo_error("Vendedor inexistente", "El vendedor no existe"),
        503: ejemplo_error(
            "Falla al consultar el estado",
            "No fue posible consultar el estado del vendedor",
        ),
    },
)
def consultar_estado_vendedor(
    id: int = Path(..., gt=0, le=ID_MAXIMO, description="Identificador del vendedor"),
):
    try:
        return exito("Consulta de estado exitosa", verificacion_service.consultar_estado(id))
    except ErrorDominio as error:
        raise _a_http(error) from error
