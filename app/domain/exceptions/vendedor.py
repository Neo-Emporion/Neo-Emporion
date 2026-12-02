# Errores de dominio de HU-08 (onboarding del vendedor).

from app.domain.exceptions.base import ErrorDominio


class VendedorNoEncontrado(ErrorDominio):
    def __init__(self):
        # TODO(pendiente): HU-08 no especifica el texto del error 404.
        super().__init__("La solicitud de vendedor no existe")


class VendedorNoPropietario(ErrorDominio):
    def __init__(self):
        super().__init__("No tiene permisos para realizar esta operación")


class NitActivoDuplicado(ErrorDominio):
    def __init__(self):
        super().__init__("Ya existe un vendedor activo con el NIT indicado")


class DocumentoVendedorNoCumpleFormato(ErrorDominio):
    def __init__(self):
        super().__init__(
            "El número de documento no cumple el formato del tipo seleccionado"
        )


class TipoDocumentoVendedorNoValido(ErrorDominio):
    def __init__(self):
        # TODO(pendiente): HU-08 exige tipo de documento válido, pero no define este texto.
        super().__init__("El tipo de documento indicado no es válido")


class CiudadVendedorNoValida(ErrorDominio):
    def __init__(self):
        super().__init__("La ciudad indicada no es válida")


class EdicionVendedorNoPermitida(ErrorDominio):
    def __init__(self):
        super().__init__("La solicitud no puede editarse en su estado actual")


class CancelacionVendedorAprobado(ErrorDominio):
    def __init__(self):
        super().__init__("No es posible cancelar una solicitud ya aprobada")


class VendedorNoAprobado(ErrorDominio):
    def __init__(self):
        # TODO(pendiente): HU-08 no define este mensaje de validación de RN-06.
        super().__init__(
            "No es posible activar un vendedor sin aprobación de verificación legal"
        )


class ErrorAccesoDatosVendedor(ErrorDominio):
    def __init__(self):
        super().__init__("No fue posible procesar la solicitud de registro")
