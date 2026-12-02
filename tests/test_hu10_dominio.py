# HU-10 — pruebas unitarias de las reglas de decisión de verificación.

from datetime import datetime, timezone

import pytest

from app.domain.exceptions.vendedor import (
    MotivoRechazoObligatorio,
    RegistroMercantilNoVigente,
    SolicitudVendedorNoEnVerificacion,
)
from app.domain.models.vendedor import EstadoOnboarding, Vendedor

AHORA = datetime(2026, 12, 1, 15, 10, tzinfo=timezone.utc)


def vendedor(estado=EstadoOnboarding.EN_VERIFICACION):
    return Vendedor(
        id=1,
        propietario_sub="propietario-1",
        tipo_documento_id=1,
        numero_documento="900123456-7",
        razon_social="Distribuidora Andina S.A.S.",
        correo="contacto@andina.com",
        telefono="6071234567",
        ciudad_id=1203,
        direccion="Calle 45 # 12-34",
        estado_onboarding=estado,
    )


def test_aprobar_solo_con_registro_vigente_y_registra_auditoria():
    entidad = vendedor()

    entidad.aprobar_verificacion(True, "admin@plataforma.com", AHORA)

    assert entidad.estado_onboarding == EstadoOnboarding.APROBADO
    assert entidad.activo is True
    assert entidad.decidido_por == "admin@plataforma.com"
    assert entidad.fecha_decision == AHORA


def test_no_aprobar_registro_mercantil_no_vigente():
    entidad = vendedor()

    with pytest.raises(RegistroMercantilNoVigente):
        entidad.aprobar_verificacion(False, "admin@plataforma.com", AHORA)

    assert entidad.estado_onboarding == EstadoOnboarding.EN_VERIFICACION
    assert entidad.activo is False


def test_rechazar_requiere_motivo_y_registra_auditoria():
    entidad = vendedor()

    with pytest.raises(MotivoRechazoObligatorio):
        entidad.rechazar_verificacion("   ", "admin@plataforma.com", AHORA)

    entidad.rechazar_verificacion(
        " Registro mercantil no vigente ", "admin@plataforma.com", AHORA
    )
    assert entidad.estado_onboarding == EstadoOnboarding.RECHAZADO
    assert entidad.activo is False
    assert entidad.motivo_decision == "Registro mercantil no vigente"
    assert entidad.decidido_por == "admin@plataforma.com"
    assert entidad.fecha_decision == AHORA


@pytest.mark.parametrize(
    "estado",
    [
        EstadoOnboarding.REGISTRADO,
        EstadoOnboarding.DOCUMENTACION_PENDIENTE,
        EstadoOnboarding.APROBADO,
        EstadoOnboarding.RECHAZADO,
        EstadoOnboarding.CANCELADO,
    ],
)
def test_no_se_puede_decidir_fuera_de_en_verificacion(estado):
    with pytest.raises(SolicitudVendedorNoEnVerificacion):
        vendedor(estado).validar_puede_decidir_verificacion()
