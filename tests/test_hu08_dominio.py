# HU-08 — pruebas unitarias de formato y estados del onboarding.

import pytest

from app.domain.exceptions.vendedor import (
    CancelacionVendedorAprobado,
    CiudadVendedorNoValida,
    DocumentoVendedorNoCumpleFormato,
    EdicionVendedorNoPermitida,
    TipoDocumentoVendedorNoValido,
    VendedorNoAprobado,
)
from app.domain.models.vendedor import (
    EstadoOnboarding,
    Vendedor,
)


def nuevo_vendedor(estado=EstadoOnboarding.REGISTRADO):
    return Vendedor(
        id=1,
        propietario_sub="usuario-1",
        tipo_documento_id=1,
        numero_documento="900123456-7",
        razon_social="Distribuidora Andina S.A.S.",
        correo="contacto@andina.com",
        telefono="6071234567",
        ciudad_id=1203,
        direccion="Calle 45 # 12-34",
        estado_onboarding=estado,
    )


def test_registro_inicia_en_estado_registrado_y_no_activo():
    vendedor = nuevo_vendedor()
    assert vendedor.estado_onboarding == EstadoOnboarding.REGISTRADO
    assert vendedor.activo is False


def test_no_activar_vendedor_antes_de_aprobacion_legal():
    vendedor = nuevo_vendedor()
    with pytest.raises(VendedorNoAprobado):
        vendedor.activar()
    assert vendedor.activo is False


def test_vendedor_aprobado_puede_activarse():
    vendedor = nuevo_vendedor(EstadoOnboarding.APROBADO)
    vendedor.activar()
    assert vendedor.activo is True


def test_documento_valido_requiere_tipo_activo_y_formato():
    Vendedor.validar_documento(tipo_activo=True, cumple_formato=True)


def test_documento_de_tipo_inactivo_es_rechazado():
    with pytest.raises(TipoDocumentoVendedorNoValido):
        Vendedor.validar_documento(tipo_activo=False, cumple_formato=False)


def test_documento_que_no_cumple_formato_es_rechazado():
    with pytest.raises(DocumentoVendedorNoCumpleFormato):
        Vendedor.validar_documento(tipo_activo=True, cumple_formato=False)


def test_ciudad_debe_ser_activa_y_publicada():
    with pytest.raises(CiudadVendedorNoValida):
        Vendedor.validar_ciudad(ciudad_valida=False)


@pytest.mark.parametrize(
    "estado",
    [EstadoOnboarding.REGISTRADO, EstadoOnboarding.DOCUMENTACION_PENDIENTE],
)
def test_editar_solo_se_permite_antes_de_verificacion(estado):
    vendedor = nuevo_vendedor(estado)
    vendedor.editar("Nueva razón social", "nuevo@andina.com", "123", 1204, "Nueva")
    assert vendedor.telefono == "123"


@pytest.mark.parametrize(
    "estado",
    [
        EstadoOnboarding.EN_VERIFICACION,
        EstadoOnboarding.APROBADO,
        EstadoOnboarding.RECHAZADO,
        EstadoOnboarding.CANCELADO,
    ],
)
def test_no_editar_en_estados_no_permitidos(estado):
    with pytest.raises(EdicionVendedorNoPermitida):
        nuevo_vendedor(estado).editar("Nueva", "nuevo@andina.com", "123", 1204, "Nueva")


def test_cancelar_solicitud_no_aprobada():
    vendedor = nuevo_vendedor(EstadoOnboarding.DOCUMENTACION_PENDIENTE)
    vendedor.cancelar()
    assert vendedor.estado_onboarding == EstadoOnboarding.CANCELADO


def test_no_cancelar_solicitud_aprobada():
    with pytest.raises(CancelacionVendedorAprobado):
        nuevo_vendedor(EstadoOnboarding.APROBADO).cancelar()
