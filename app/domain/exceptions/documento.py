# Errores de dominio de HU-09 (documentación legal y validación contra el RUES).

from app.domain.exceptions.base import ErrorDominio


class DocumentosIncompletos(ErrorDominio):
    def __init__(self):
        super().__init__(
            "Debe cargar el certificado de Cámara de Comercio y el documento del NIT"
        )


class FormatoDocumentoNoPermitido(ErrorDominio):
    def __init__(self):
        super().__init__("Los documentos deben cargarse en formato PDF")


class DocumentoExcedeTamano(ErrorDominio):
    def __init__(self):
        super().__init__("El archivo supera el tamaño máximo permitido de 5 MB")


class CargaDocumentosNoPermitida(ErrorDominio):
    def __init__(self):
        super().__init__(
            "La solicitud no admite carga de documentos en su estado actual"
        )


class ValidacionNoPermitida(ErrorDominio):
    def __init__(self):
        # TODO(pendiente): HU-09 no define el texto cuando se valida una solicitud
        # que no está EN_VERIFICACION (sin documentos cargados, aprobada, etc.).
        super().__init__("La solicitud no admite validación en su estado actual")


class RuesNoDisponible(ErrorDominio):
    """Lo lanza la consulta al RUES (API-E01) cuando el servicio no responde.

    El servicio la captura y responde con MENSAJES_RESULTADO[PENDIENTE]
    (validacion_rues.py); este texto no llega al cliente, solo sirve para el log.
    """

    def __init__(self):
        super().__init__("No fue posible consultar el RUES. La validación queda pendiente")


class ErrorAccesoDatosDocumento(ErrorDominio):
    def __init__(self):
        # TODO(pendiente): HU-09 no define el texto del 503 por falla de base de datos.
        super().__init__("No fue posible procesar la documentación legal")
