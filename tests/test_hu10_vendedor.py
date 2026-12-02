# HU-10 — pruebas funcionales de decisión de verificación y API-I07.

from datetime import date, datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.routers import vendedor_router
from app.core.autenticacion import ROL_ADMINISTRADOR, ROL_COMPRADOR, crear_token
from app.domain.models.validacion_rues import ResultadoValidacion, ValidacionRues
from app.domain.models.vendedor import EstadoOnboarding, Vendedor
from app.repositories.vendedor_repository import VendedorRepository
from app.services.verificacion_service import VerificacionService
from main import app

URL = "/api/v1/vendedores"
MSG_APROBADO = "Vendedor aprobado exitosamente"
MSG_RECHAZADO = "Vendedor rechazado"
MSG_NO_VIGENTE = (
    "No es posible aprobar al vendedor porque su registro mercantil no está vigente"
)
MSG_NO_VALIDADA = "La documentación del vendedor aún no ha sido validada"
MSG_NIT_DUPLICADO = "Ya existe un vendedor activo con el NIT indicado"
MSG_MOTIVO = "El motivo es obligatorio al rechazar"
MSG_ESTADO = "La solicitud no se encuentra en verificación"
MSG_NO_EXISTE = "El vendedor no existe"
MSG_FALLA = "No fue posible registrar la decisión de verificación"
FECHA_DECISION = datetime(2026, 12, 1, 15, 10, tzinfo=timezone.utc)


def headers(rol=ROL_ADMINISTRADOR, sujeto="admin@plataforma.com"):
    token, _ = crear_token(sujeto, rol)
    return {"Authorization": f"Bearer {token}"}


def crear_vendedor(
    repo,
    numero="900123456-7",
    estado=EstadoOnboarding.EN_VERIFICACION,
    activo=False,
):
    return repo.crear(
        Vendedor(
            id=None,
            propietario_sub="propietario-1",
            tipo_documento_id=1,
            numero_documento=numero,
            razon_social="Distribuidora Andina S.A.S.",
            correo="contacto@andina.com",
            telefono="6071234567",
            ciudad_id=1203,
            direccion="Calle 45 # 12-34",
            estado_onboarding=estado,
            activo=activo,
        )
    )


def registrar_validacion(repo_documentos, vendedor_id, resultado, vigencia=date(2027, 3, 31)):
    return repo_documentos.registrar_validacion(
        ValidacionRues(
            id=None,
            vendedor_id=vendedor_id,
            resultado=resultado,
            estado_registro_rues=None,
            razon_social_rues=None,
            fecha_vigencia=vigencia,
            fecha_validacion=FECHA_DECISION,
        )
    )


def assert_error(response, codigo, mensaje):
    assert response.status_code == codigo
    assert response.json() == {
        "mensaje": mensaje,
        "data": None,
        "success": False,
    }


def test_caso1_aprobar_vendedor_vigente_y_consultar_api_i07(
    client_verificacion, repo_vendedores, repo_documentos
):
    vendedor = crear_vendedor(repo_vendedores)
    registrar_validacion(
        repo_documentos, vendedor.id, ResultadoValidacion.VIGENTE
    )

    response = client_verificacion.patch(
        f"{URL}/{vendedor.id}/verificacion",
        json={"decision": "APROBAR"},
        headers=headers(),
    )

    assert response.status_code == 200
    assert response.json() == {
        "mensaje": MSG_APROBADO,
        "data": {
            "id": vendedor.id,
            "estado_vendedor": "ACTIVO",
            "decidido_por": "admin@plataforma.com",
            "fecha_decision": "2026-12-01T15:10:00Z",
        },
        "success": True,
    }
    guardado = repo_vendedores.obtener_por_id(vendedor.id)
    assert guardado.estado_onboarding == EstadoOnboarding.APROBADO
    assert guardado.activo is True
    assert guardado.decidido_por == "admin@plataforma.com"
    assert guardado.fecha_decision.replace(tzinfo=timezone.utc) == FECHA_DECISION
    estado = client_verificacion.get(f"{URL}/{vendedor.id}/estado")
    assert estado.json() == {
        "mensaje": "Consulta de estado exitosa",
        "data": {"id": vendedor.id, "estado_vendedor": "ACTIVO"},
        "success": True,
    }


def test_caso2_rechazar_vendedor_con_motivo(
    client_verificacion, repo_vendedores
):
    vendedor = crear_vendedor(repo_vendedores)

    response = client_verificacion.patch(
        f"{URL}/{vendedor.id}/verificacion",
        json={
            "decision": "RECHAZAR",
            "motivo": "Registro mercantil no vigente",
        },
        headers=headers(),
    )

    assert response.status_code == 200
    assert response.json() == {
        "mensaje": MSG_RECHAZADO,
        "data": {
            "id": vendedor.id,
            "estado_vendedor": "RECHAZADO",
            "motivo": "Registro mercantil no vigente",
        },
        "success": True,
    }
    guardado = repo_vendedores.obtener_por_id(vendedor.id)
    assert guardado.estado_onboarding == EstadoOnboarding.RECHAZADO
    assert guardado.activo is False
    assert guardado.decidido_por == "admin@plataforma.com"
    assert guardado.motivo_decision == "Registro mercantil no vigente"
    assert guardado.fecha_decision.replace(tzinfo=timezone.utc) == FECHA_DECISION


def test_caso3_no_aprobar_registro_no_vigente(
    client_verificacion, repo_vendedores, repo_documentos
):
    vendedor = crear_vendedor(repo_vendedores)
    registrar_validacion(
        repo_documentos, vendedor.id, ResultadoValidacion.NO_VIGENTE
    )

    response = client_verificacion.patch(
        f"{URL}/{vendedor.id}/verificacion",
        json={"decision": "APROBAR"},
        headers=headers(),
    )

    assert_error(response, 409, MSG_NO_VIGENTE)
    assert repo_vendedores.obtener_por_id(vendedor.id).activo is False


def test_caso3_no_aprobar_certificado_vencido_despues_de_validarse(
    client_verificacion, repo_vendedores, repo_documentos
):
    vendedor = crear_vendedor(repo_vendedores)
    registrar_validacion(
        repo_documentos,
        vendedor.id,
        ResultadoValidacion.VIGENTE,
        vigencia=date(2026, 11, 30),
    )

    response = client_verificacion.patch(
        f"{URL}/{vendedor.id}/verificacion",
        json={"decision": "APROBAR"},
        headers=headers(),
    )

    assert_error(response, 409, MSG_NO_VIGENTE)


def test_caso4_no_aprobar_si_validacion_pendiente_o_ausente(
    client_verificacion, repo_vendedores, repo_documentos
):
    sin_validacion = crear_vendedor(repo_vendedores)
    pendiente = crear_vendedor(repo_vendedores, numero="900123456-8")
    registrar_validacion(
        repo_documentos, pendiente.id, ResultadoValidacion.PENDIENTE
    )

    for vendedor in (sin_validacion, pendiente):
        response = client_verificacion.patch(
            f"{URL}/{vendedor.id}/verificacion",
            json={"decision": "APROBAR"},
            headers=headers(),
        )
        assert_error(response, 409, MSG_NO_VALIDADA)


def test_caso5_no_aprobar_nit_que_ya_esta_activo(
    client_verificacion, repo_vendedores, repo_documentos
):
    crear_vendedor(
        repo_vendedores,
        estado=EstadoOnboarding.APROBADO,
        activo=True,
    )
    solicitado = crear_vendedor(repo_vendedores)
    registrar_validacion(
        repo_documentos, solicitado.id, ResultadoValidacion.VIGENTE
    )

    response = client_verificacion.patch(
        f"{URL}/{solicitado.id}/verificacion",
        json={"decision": "APROBAR"},
        headers=headers(),
    )

    assert_error(response, 409, MSG_NIT_DUPLICADO)
    assert repo_vendedores.obtener_por_id(solicitado.id).activo is False


def test_caso6_rechazar_sin_motivo(client_verificacion, repo_vendedores):
    vendedor = crear_vendedor(repo_vendedores)

    response = client_verificacion.patch(
        f"{URL}/{vendedor.id}/verificacion",
        json={"decision": "RECHAZAR"},
        headers=headers(),
    )

    assert_error(response, 400, MSG_MOTIVO)
    assert repo_vendedores.obtener_por_id(vendedor.id).estado_onboarding == (
        EstadoOnboarding.EN_VERIFICACION
    )


def test_caso7_decidir_solicitud_fuera_de_verificacion(
    client_verificacion, repo_vendedores
):
    vendedor = crear_vendedor(
        repo_vendedores, estado=EstadoOnboarding.REGISTRADO
    )

    response = client_verificacion.patch(
        f"{URL}/{vendedor.id}/verificacion",
        json={"decision": "APROBAR"},
        headers=headers(),
    )

    assert_error(response, 409, MSG_ESTADO)


def test_caso8_vendedor_inexistente(client_verificacion):
    response = client_verificacion.patch(
        f"{URL}/99999/verificacion",
        json={"decision": "APROBAR"},
        headers=headers(),
    )

    assert_error(response, 404, MSG_NO_EXISTE)


def test_caso9_usuario_sin_rol_administrador_no_cambia_estado(
    client_verificacion, repo_vendedores
):
    vendedor = crear_vendedor(repo_vendedores)

    response = client_verificacion.patch(
        f"{URL}/{vendedor.id}/verificacion",
        json={"decision": "RECHAZAR", "motivo": "No autorizado"},
        headers=headers(ROL_COMPRADOR, "comprador@plataforma.com"),
    )

    assert_error(response, 403, "No tiene permisos para realizar esta operación")
    assert repo_vendedores.obtener_por_id(vendedor.id).estado_onboarding == (
        EstadoOnboarding.EN_VERIFICACION
    )


def test_caso10_falla_de_base_de_datos(
    tmp_path, client_verificacion, repo_documentos, monkeypatch
):
    motor_caido = create_engine(f"sqlite:///{tmp_path}/no_existe/bd.db")
    repo_caido = VendedorRepository(sessionmaker(bind=motor_caido))
    monkeypatch.setattr(
        vendedor_router,
        "verificacion_service",
        VerificacionService(repo_caido, repo_documentos),
    )

    response = TestClient(app).patch(
        f"{URL}/1/verificacion",
        json={"decision": "APROBAR"},
        headers=headers(),
    )

    assert_error(response, 503, MSG_FALLA)
    motor_caido.dispose()


def test_motivo_de_rechazo_admite_maximo_300_caracteres(
    client_verificacion, repo_vendedores
):
    vendedor = crear_vendedor(repo_vendedores)

    response = client_verificacion.patch(
        f"{URL}/{vendedor.id}/verificacion",
        json={"decision": "RECHAZAR", "motivo": "x" * 301},
        headers=headers(),
    )

    assert_error(response, 400, "El campo motivo no es válido")
