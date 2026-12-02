# ─────────────────────────────────────────────────────────────
# CAPA API — HU-09 Cargar y validar documentación legal contra el RUES
# ─────────────────────────────────────────────────────────────

from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Path, UploadFile, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from app.api.dependencies.seguridad import (
    MENSAJE_401,
    MENSAJE_403,
    IdentidadAutenticada,
    obtener_identidad_usuario,
)
from app.api.schemas.respuesta import Respuesta, ejemplo_error, exito
from app.domain.exceptions.base import ErrorDominio
from app.domain.exceptions.documento import (
    CargaDocumentosNoPermitida,
    DocumentoExcedeTamano,
    DocumentosIncompletos,
    ErrorAccesoDatosDocumento,
    FormatoDocumentoNoPermitido,
    ValidacionNoPermitida,
)
from app.domain.exceptions.vendedor import (
    ErrorAccesoDatosVendedor,
    VendedorNoEncontrado,
    VendedorNoPropietario,
)
from app.domain.models.documento_legal import (
    TAMANO_MAXIMO_BYTES,
    ArchivoRecibido,
    DocumentacionCargadaResponse,
    TipoDocumentoLegal,
)
from app.domain.models.validacion_rues import (
    ResultadoValidacion,
    ValidacionResponse,
)
from app.repositories.documento_repository import documento_repository
from app.repositories.vendedor_repository import vendedor_repository
from app.services.consulta_rues import consulta_rues
from app.services.documento_service import DocumentoService

router = APIRouter(
    prefix="/vendedores",
    tags=["MOD-04 Vendedores y Verificación · Verificación legal (HU-09)"],
)

service = DocumentoService(
    repo=documento_repository,
    vendedores=vendedor_repository,
    rues=consulta_rues,
)

ID_MAXIMO = 2**63 - 1
CODIGOS_HTTP: dict[type[ErrorDominio], int] = {
    DocumentosIncompletos: status.HTTP_400_BAD_REQUEST,
    FormatoDocumentoNoPermitido: status.HTTP_400_BAD_REQUEST,
    DocumentoExcedeTamano: status.HTTP_400_BAD_REQUEST,
    VendedorNoPropietario: status.HTTP_403_FORBIDDEN,
    VendedorNoEncontrado: status.HTTP_404_NOT_FOUND,
    CargaDocumentosNoPermitida: status.HTTP_409_CONFLICT,
    ValidacionNoPermitida: status.HTTP_409_CONFLICT,
    ErrorAccesoDatosDocumento: status.HTTP_503_SERVICE_UNAVAILABLE,
    ErrorAccesoDatosVendedor: status.HTTP_503_SERVICE_UNAVAILABLE,
}


def _a_http(error: ErrorDominio) -> HTTPException:
    for clase in type(error).__mro__:
        if clase in CODIGOS_HTTP:
            return HTTPException(status_code=CODIGOS_HTTP[clase], detail=error.mensaje)
    raise RuntimeError(
        f"Error de dominio sin código HTTP registrado: {type(error).__name__}"
    ) from error


def _leer(archivo: Optional[UploadFile]) -> Optional[ArchivoRecibido]:
    """Convierte el archivo de FastAPI en uno del dominio. Un campo vacío es 'no enviado'."""
    if archivo is None or not archivo.filename:
        return None
    # Starlette ya recibió el archivo completo; basta copiar un byte más del máximo
    # para saber si lo supera, sin pasar todo el archivo a memoria.
    contenido = archivo.file.read(TAMANO_MAXIMO_BYTES + 1)
    return ArchivoRecibido(nombre=archivo.filename, contenido=contenido)


E401 = ejemplo_error("Sin autenticar", MENSAJE_401)
E403 = ejemplo_error("La solicitud pertenece a otro usuario", MENSAJE_403)
E404 = ejemplo_error("Solicitud inexistente", "La solicitud de vendedor no existe")
E503_BD = ejemplo_error(
    "Falla de base de datos", "No fue posible procesar la documentación legal"
)


@router.post(
    "/{id}/documentos",
    status_code=status.HTTP_201_CREATED,
    response_model=Respuesta[DocumentacionCargadaResponse],
    summary="API-G37 · Cargar documentación legal",
    description=(
        "FUN-51. Recibe en `multipart/form-data` el `certificado_camara_comercio` y el "
        "`documento_nit`: ambos obligatorios, solo PDF (extensión `.pdf` y contenido PDF) "
        "y máximo 5 MB cada uno. Solo se permite si la solicitud está en `REGISTRADO` o "
        "`DOCUMENTACION_PENDIENTE`; guarda los archivos y la solicitud pasa a "
        "`EN_VERIFICACION`. Solo el propietario de la solicitud (JWT) puede cargarlos."
    ),
    responses={
        201: {"content": {"application/json": {"example": exito(
            "Documentación cargada exitosamente",
            {"id": 310, "estado_onboarding": "EN_VERIFICACION",
             "documentos": ["certificado_camara_comercio", "documento_nit"]})}}},
        400: {
            "model": Respuesta[None],
            "description": "Documento faltante, formato no PDF o archivo mayor a 5 MB",
            "content": {"application/json": {"examples": {
                "faltante": {"summary": "Documento faltante", "value": {
                    "mensaje": DocumentosIncompletos().mensaje,
                    "data": None, "success": False}},
                "formato": {"summary": "Formato no permitido", "value": {
                    "mensaje": FormatoDocumentoNoPermitido().mensaje,
                    "data": None, "success": False}},
                "tamano": {"summary": "Supera 5 MB", "value": {
                    "mensaje": DocumentoExcedeTamano().mensaje,
                    "data": None, "success": False}},
            }}},
        },
        401: E401,
        403: E403,
        404: E404,
        409: ejemplo_error(
            "La solicitud está CANCELADO, APROBADO, EN_VERIFICACION o RECHAZADO",
            CargaDocumentosNoPermitida().mensaje),
        503: E503_BD,
    },
)
def cargar_documentos(
    id: int = Path(..., gt=0, le=ID_MAXIMO, description="Identificador del vendedor"),
    # Opcionales en la firma para responder el mensaje del Caso 5 (y no el genérico)
    # cuando falta alguno; el dominio exige los dos.
    certificado_camara_comercio: Optional[UploadFile] = File(
        None, description="Certificado de Cámara de Comercio (PDF, máximo 5 MB)"),
    documento_nit: Optional[UploadFile] = File(
        None, description="Documento del NIT (PDF, máximo 5 MB)"),
    identidad: IdentidadAutenticada = Depends(obtener_identidad_usuario),
):
    archivos = {
        TipoDocumentoLegal.CERTIFICADO_CAMARA_COMERCIO: _leer(certificado_camara_comercio),
        TipoDocumentoLegal.DOCUMENTO_NIT: _leer(documento_nit),
    }
    try:
        resultado = service.cargar(id, identidad.sujeto, archivos)
        return exito("Documentación cargada exitosamente", resultado)
    except ErrorDominio as error:
        raise _a_http(error) from error


def _ejemplo_validacion(resumen: str, validacion: dict) -> dict:
    return {"summary": resumen, "value": validacion}


@router.post(
    "/{id}/documentos/validar",
    response_model=Respuesta[ValidacionResponse],
    summary="API-G38 · Validar documentación contra el RUES (consume API-E01)",
    description=(
        "FUN-52. Consulta el RUES (API-E01) con el NIT del vendedor y guarda el resultado "
        "(fecha, resultado y datos devueltos por el RUES). La solicitud debe estar "
        "`EN_VERIFICACION` (documentos cargados). Resultados:\n\n"
        "- `VIGENTE` (`success: true`): registro vigente y misma razón social.\n"
        "- `NO_VIGENTE` (`success: false`): registro no vigente, vencido o inexistente "
        "en el RUES. RN-07: el vendedor no podrá aprobarse.\n"
        "- `INCONSISTENTE` (`success: false`): la razón social del RUES no coincide.\n"
        "- `PENDIENTE` (`503`): **el RUES no respondió**. La solicitud no se rechaza: "
        "sigue en `EN_VERIFICACION` y se puede volver a validar.\n\n"
        "**RUES simulado (prototipo):** NIT `900123456-7` → vigente, "
        "'Distribuidora Andina S.A.S.' hasta 2027-03-31; `800987654-3` → no vigente; "
        "`999999999-9` → el RUES no responde; otro NIT → sin registro (`NO_VIGENTE`). "
        "La validación no cambia el estado de la solicitud. Solo el propietario (JWT)."
    ),
    responses={
        200: {"content": {"application/json": {"examples": {
            "vigente": _ejemplo_validacion("Registro vigente", {
                "mensaje": "Validación contra el RUES exitosa",
                "data": {"id": 310, "resultado_validacion": "VIGENTE",
                         "razon_social_rues": "Distribuidora Andina S.A.S.",
                         "fecha_vigencia": "2027-03-31"},
                "success": True}),
            "no_vigente": _ejemplo_validacion("Registro no vigente (RN-07)", {
                "mensaje": "El registro mercantil no se encuentra vigente",
                "data": {"id": 310, "resultado_validacion": "NO_VIGENTE",
                         "fecha_vigencia": "2026-03-31"},
                "success": False}),
            "inconsistente": _ejemplo_validacion("Razón social distinta", {
                "mensaje": "La razón social no coincide con la registrada en el RUES",
                "data": {"id": 310, "resultado_validacion": "INCONSISTENTE",
                         "razon_social_rues": "Distribuidora Andina S.A.S.",
                         "fecha_vigencia": "2027-03-31"},
                "success": False}),
        }}}},
        401: E401,
        403: E403,
        404: E404,
        409: ejemplo_error(
            "La solicitud no está EN_VERIFICACION", ValidacionNoPermitida().mensaje),
        503: {
            "model": Respuesta[ValidacionResponse],
            "description": "El RUES no respondió (validación PENDIENTE) o falla de base de datos",
            "content": {"application/json": {"examples": {
                "rues": _ejemplo_validacion("RUES no disponible", {
                    "mensaje": "No fue posible consultar el RUES. La validación queda pendiente",
                    "data": {"id": 310, "resultado_validacion": "PENDIENTE"},
                    "success": False}),
                "bd": _ejemplo_validacion("Falla de base de datos", {
                    "mensaje": "No fue posible procesar la documentación legal",
                    "data": None, "success": False}),
            }}},
        },
    },
)
def validar_documentos(
    id: int = Path(..., gt=0, le=ID_MAXIMO, description="Identificador del vendedor"),
    identidad: IdentidadAutenticada = Depends(obtener_identidad_usuario),
):
    try:
        validacion = service.validar(id, identidad.sujeto)
    except ErrorDominio as error:
        raise _a_http(error) from error

    # Un resultado negativo se responde 200 con success=false (decisión del dueño:
    # la tabla de Salidas de la HU lista NO_VIGENTE en 200). PENDIENTE responde 503 (Caso 8).
    codigo = (
        status.HTTP_503_SERVICE_UNAVAILABLE
        if validacion.resultado == ResultadoValidacion.PENDIENTE
        else status.HTTP_200_OK
    )
    return JSONResponse(
        status_code=codigo,
        content=jsonable_encoder({
            "mensaje": validacion.mensaje,
            "data": validacion.to_response(),
            "success": validacion.exitosa,
        }),
    )
