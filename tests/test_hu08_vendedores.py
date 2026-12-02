# HU-08 Registrar y gestionar el onboarding del vendedor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.dependencies.seguridad import MENSAJE_403
from app.api.routers import vendedor_router
from app.core.autenticacion import ROL_COMPRADOR, crear_token
from app.domain.exceptions.formato import ErrorAccesoDatosFormato
from app.domain.exceptions.tipo_documento import ErrorAccesoDatosTipoDocumento
from app.domain.exceptions.ubicacion import ErrorAccesoDatos
from app.domain.interfaces.consulta_tipos_documento import IConsultaTiposDocumento
from app.domain.interfaces.consulta_ubicaciones import IConsultaUbicaciones
from app.domain.models.dato_geografico import TipoUbicacion
from app.domain.models.vendedor import EstadoOnboarding, Vendedor
from app.domain.exceptions.vendedor import NitActivoDuplicado
from app.repositories.vendedor_repository import VendedorRepository
from app.services.consulta_tipos_documento import ConsultaTiposDocumento
from app.services.consulta_ubicaciones import ConsultaUbicaciones
from app.services.vendedor_service import VendedorService
from main import app

URL = "/api/v1/vendedores"
MSG_REGISTRO = "Solicitud de vendedor registrada exitosamente"
MSG_EDICION = "Solicitud de vendedor actualizada exitosamente"
MSG_CONSULTA = "Consulta de onboarding exitosa"
MSG_CANCELACION = "Registro cancelado exitosamente"
MSG_NIT_DUPLICADO = "Ya existe un vendedor activo con el NIT indicado"
MSG_FORMATO = "El número de documento no cumple el formato del tipo seleccionado"
MSG_CIUDAD = "La ciudad indicada no es válida"
MSG_EDICION_ESTADO = "La solicitud no puede editarse en su estado actual"
MSG_CANCELACION_APROBADO = "No es posible cancelar una solicitud ya aprobada"
MSG_NO_EXISTE = "La solicitud de vendedor no existe"
MSG_FALLA = "No fue posible procesar la solicitud de registro"


def headers_usuario(sujeto="usuario-1", rol=ROL_COMPRADOR):
    token, _ = crear_token(sujeto, rol)
    return {"Authorization": f"Bearer {token}"}


def cuerpo(datos_vendedor_validos, **cambios):
    return {
        "tipo_documento_id": datos_vendedor_validos["tipo_documento_id"],
        "numero_documento": "900123456-7",
        "razon_social": "Distribuidora Andina S.A.S.",
        "correo": "contacto@andina.com",
        "telefono": "6071234567",
        "ciudad_id": datos_vendedor_validos["ciudad_id"],
        "direccion": "Calle 45 # 12-34",
        **cambios,
    }


def registrar(client, datos_vendedor_validos, sujeto="usuario-1"):
    return client.post(
        URL,
        json=cuerpo(datos_vendedor_validos),
        headers=headers_usuario(sujeto),
    )


def assert_error(response, codigo, mensaje):
    assert response.status_code == codigo
    assert response.json() == {
        "mensaje": mensaje,
        "data": None,
        "success": False,
    }


def test_caso1_registrar_vendedor_valido(client_vendedores, datos_vendedor_validos):
    response = registrar(client_vendedores, datos_vendedor_validos)

    assert response.status_code == 201
    assert response.json() == {
        "mensaje": MSG_REGISTRO,
        "data": {
            "id": response.json()["data"]["id"],
            "razon_social": "Distribuidora Andina S.A.S.",
            "numero_documento": "900123456-7",
            "estado_onboarding": "REGISTRADO",
        },
        "success": True,
    }


def test_caso2_editar_datos_antes_de_verificacion(
    client_vendedores, datos_vendedor_validos
):
    vendedor_id = registrar(
        client_vendedores, datos_vendedor_validos
    ).json()["data"]["id"]
    response = client_vendedores.put(
        f"{URL}/{vendedor_id}",
        json={
            "razon_social": "Distribuidora Andina S.A.S.",
            "correo": "contacto@andina.com",
            "telefono": "6079999999",
            "ciudad_id": datos_vendedor_validos["ciudad_id"],
            "direccion": "Calle 45 # 12-34",
        },
        headers=headers_usuario(),
    )

    assert response.status_code == 200
    assert response.json()["mensaje"] == MSG_EDICION
    assert response.json()["data"]["telefono"] == "6079999999"


def test_caso3_consultar_estado_de_onboarding(
    client_vendedores, datos_vendedor_validos
):
    vendedor_id = registrar(
        client_vendedores, datos_vendedor_validos
    ).json()["data"]["id"]
    response = client_vendedores.get(
        f"{URL}/{vendedor_id}/onboarding",
        headers=headers_usuario(),
    )

    assert response.status_code == 200
    assert response.json() == {
        "mensaje": MSG_CONSULTA,
        "data": {
            "id": vendedor_id,
            "estado_onboarding": "REGISTRADO",
            "etapa_siguiente": "Cargar la documentación legal",
        },
        "success": True,
    }


def test_caso4_cancelar_registro(
    client_vendedores, datos_vendedor_validos
):
    vendedor_id = registrar(
        client_vendedores, datos_vendedor_validos
    ).json()["data"]["id"]
    response = client_vendedores.patch(
        f"{URL}/{vendedor_id}/cancelar-registro",
        headers=headers_usuario(),
    )

    assert response.status_code == 200
    assert response.json() == {
        "mensaje": MSG_CANCELACION,
        "data": {"id": vendedor_id, "estado_onboarding": "CANCELADO"},
        "success": True,
    }


def test_caso5_nit_de_vendedor_activo_duplicado(
    client_vendedores, datos_vendedor_validos, repo_vendedores
):
    campos = cuerpo(datos_vendedor_validos)
    repo_vendedores.crear(Vendedor(
        id=None,
        propietario_sub="otro-propietario",
        tipo_documento_id=campos["tipo_documento_id"],
        numero_documento=campos["numero_documento"],
        razon_social=campos["razon_social"],
        correo=campos["correo"],
        telefono=campos["telefono"],
        ciudad_id=campos["ciudad_id"],
        direccion=campos["direccion"],
        estado_onboarding=EstadoOnboarding.APROBADO,
        activo=True,
    ))

    response = registrar(client_vendedores, datos_vendedor_validos)

    assert_error(response, 409, MSG_NIT_DUPLICADO)


def test_repositorio_protege_nit_activo_duplicado_en_persistencia(
    datos_vendedor_validos, repo_vendedores
):
    vendedor = Vendedor(
        id=None,
        propietario_sub="propietario-1",
        tipo_documento_id=datos_vendedor_validos["tipo_documento_id"],
        numero_documento="900123456-7",
        razon_social="Empresa Uno",
        correo="uno@empresa.com",
        telefono="123",
        ciudad_id=datos_vendedor_validos["ciudad_id"],
        direccion="Dirección 1",
        estado_onboarding=EstadoOnboarding.APROBADO,
        activo=True,
    )
    repo_vendedores.crear(vendedor)
    duplicado = Vendedor(
        id=None,
        propietario_sub="propietario-2",
        tipo_documento_id=datos_vendedor_validos["tipo_documento_id"],
        numero_documento="900123456-7",
        razon_social="Empresa Dos",
        correo="dos@empresa.com",
        telefono="456",
        ciudad_id=datos_vendedor_validos["ciudad_id"],
        direccion="Dirección 2",
        estado_onboarding=EstadoOnboarding.APROBADO,
        activo=True,
    )

    with pytest.raises(NitActivoDuplicado):
        repo_vendedores.crear(duplicado)


def test_caso6_nit_no_cumple_formato(client_vendedores, datos_vendedor_validos):
    response = client_vendedores.post(
        URL,
        json=cuerpo(datos_vendedor_validos, numero_documento="NIT-incorrecto"),
        headers=headers_usuario(),
    )
    assert_error(response, 400, MSG_FORMATO)


def test_caso7_ciudad_inexistente(client_vendedores, datos_vendedor_validos):
    response = client_vendedores.post(
        URL,
        json=cuerpo(datos_vendedor_validos, ciudad_id=99999),
        headers=headers_usuario(),
    )
    assert_error(response, 400, MSG_CIUDAD)


def test_caso7_ciudad_existente_pero_no_publicada(
    client_vendedores, datos_vendedor_validos, ubicaciones_vendedor
):
    ciudad = ubicaciones_vendedor.crear(
        tipo=TipoUbicacion.CIUDAD,
        nombre="Girón",
        codigo="68307",
        padre_id=None,
    )
    response = client_vendedores.post(
        URL,
        json=cuerpo(datos_vendedor_validos, ciudad_id=ciudad.id),
        headers=headers_usuario(),
    )
    assert_error(response, 400, MSG_CIUDAD)


def test_caso8_no_editar_solicitud_en_verificacion(
    client_vendedores, datos_vendedor_validos, repo_vendedores
):
    vendedor_id = registrar(
        client_vendedores, datos_vendedor_validos
    ).json()["data"]["id"]
    vendedor = repo_vendedores.obtener_por_id(vendedor_id)
    vendedor.estado_onboarding = EstadoOnboarding.EN_VERIFICACION
    repo_vendedores.guardar(vendedor)

    response = client_vendedores.put(
        f"{URL}/{vendedor_id}",
        json={
            "razon_social": "Distribuidora Andina S.A.S.",
            "correo": "contacto@andina.com",
            "telefono": "6079999999",
            "ciudad_id": datos_vendedor_validos["ciudad_id"],
            "direccion": "Calle 45 # 12-34",
        },
        headers=headers_usuario(),
    )
    assert_error(response, 409, MSG_EDICION_ESTADO)


def test_caso9_no_cancelar_solicitud_aprobada(
    client_vendedores, datos_vendedor_validos, repo_vendedores
):
    vendedor_id = registrar(
        client_vendedores, datos_vendedor_validos
    ).json()["data"]["id"]
    vendedor = repo_vendedores.obtener_por_id(vendedor_id)
    vendedor.estado_onboarding = EstadoOnboarding.APROBADO
    vendedor.activar()
    repo_vendedores.guardar(vendedor)

    response = client_vendedores.patch(
        f"{URL}/{vendedor_id}/cancelar-registro",
        headers=headers_usuario(),
    )
    assert_error(response, 409, MSG_CANCELACION_APROBADO)


def test_caso10_solicitud_de_otro_usuario_o_inexistente(
    client_vendedores, datos_vendedor_validos
):
    vendedor_id = registrar(
        client_vendedores, datos_vendedor_validos, sujeto="propietario-1"
    ).json()["data"]["id"]
    headers_otro = headers_usuario("propietario-2")

    assert_error(
        client_vendedores.get(
            f"{URL}/{vendedor_id}/onboarding", headers=headers_otro
        ),
        403,
        MENSAJE_403,
    )
    assert_error(
        client_vendedores.put(
            f"{URL}/{vendedor_id}",
            json={
                "razon_social": "Otra",
                "correo": "otra@empresa.com",
                "telefono": "123",
                "ciudad_id": datos_vendedor_validos["ciudad_id"],
                "direccion": "Otra dirección",
            },
            headers=headers_otro,
        ),
        403,
        MENSAJE_403,
    )
    assert_error(
        client_vendedores.patch(
            f"{URL}/{vendedor_id}/cancelar-registro", headers=headers_otro
        ),
        403,
        MENSAJE_403,
    )
    assert_error(
        client_vendedores.get(
            f"{URL}/99999/onboarding", headers=headers_usuario()
        ),
        404,
        MSG_NO_EXISTE,
    )
    assert_error(
        client_vendedores.put(
            f"{URL}/99999",
            json={
                "razon_social": "Otra",
                "correo": "otra@empresa.com",
                "telefono": "123",
                "ciudad_id": datos_vendedor_validos["ciudad_id"],
                "direccion": "Otra dirección",
            },
            headers=headers_usuario(),
        ),
        404,
        MSG_NO_EXISTE,
    )
    assert_error(
        client_vendedores.patch(
            f"{URL}/99999/cancelar-registro", headers=headers_usuario()
        ),
        404,
        MSG_NO_EXISTE,
    )


def test_caso11_falla_de_base_de_datos(
    tmp_path,
    tipos_vendedor,
    formatos_vendedor,
    ubicaciones_vendedor,
    datos_vendedor_validos,
    monkeypatch,
):
    motor_caido = create_engine(f"sqlite:///{tmp_path}/no_existe/bd.db")
    repo_caido = VendedorRepository(sessionmaker(bind=motor_caido))
    consulta_tipos = ConsultaTiposDocumento(tipos_vendedor, formatos_vendedor)
    consulta_ubicaciones = ConsultaUbicaciones(ubicaciones_vendedor)
    monkeypatch.setattr(
        vendedor_router,
        "service",
        VendedorService(repo_caido, consulta_tipos, consulta_ubicaciones),
    )

    response = TestClient(app).post(
        URL,
        json=cuerpo(datos_vendedor_validos),
        headers=headers_usuario(),
    )

    assert_error(response, 503, MSG_FALLA)


class TiposConFalla(IConsultaTiposDocumento):
    def tipo_esta_activo(self, tipo_documento_id: int) -> bool:
        raise ErrorAccesoDatosTipoDocumento()

    def numero_cumple_formato(self, tipo_documento_id: int, numero: str) -> bool:
        raise AssertionError("No debe consultarse el formato si falla la API-I08")


class FormatoConFalla(IConsultaTiposDocumento):
    def tipo_esta_activo(self, tipo_documento_id: int) -> bool:
        return True

    def numero_cumple_formato(self, tipo_documento_id: int, numero: str) -> bool:
        raise ErrorAccesoDatosFormato()


class UbicacionesConFalla(IConsultaUbicaciones):
    def ciudad_activa_publicada(self, ciudad_id: int) -> bool:
        raise ErrorAccesoDatos()


def test_caso11_falla_de_consulta_api_i08(
    client_vendedores,
    datos_vendedor_validos,
    repo_vendedores,
    monkeypatch,
):
    monkeypatch.setattr(
        vendedor_router,
        "service",
        VendedorService(repo_vendedores, TiposConFalla(), UbicacionesConFalla()),
    )
    response = TestClient(app).post(
        URL,
        json=cuerpo(datos_vendedor_validos),
        headers=headers_usuario(),
    )
    assert_error(response, 503, MSG_FALLA)


def test_caso11_falla_de_formato_api_i08(
    client_vendedores,
    datos_vendedor_validos,
    repo_vendedores,
    monkeypatch,
):
    monkeypatch.setattr(
        vendedor_router,
        "service",
        VendedorService(repo_vendedores, FormatoConFalla(), UbicacionesConFalla()),
    )
    response = TestClient(app).post(
        URL,
        json=cuerpo(datos_vendedor_validos),
        headers=headers_usuario(),
    )
    assert_error(response, 503, MSG_FALLA)


def test_caso11_falla_de_consulta_api_i09(
    client_vendedores,
    datos_vendedor_validos,
    repo_vendedores,
    tipos_vendedor,
    formatos_vendedor,
    monkeypatch,
):
    monkeypatch.setattr(
        vendedor_router,
        "service",
        VendedorService(
            repo_vendedores,
            ConsultaTiposDocumento(tipos_vendedor, formatos_vendedor),
            UbicacionesConFalla(),
        ),
    )
    response = TestClient(app).post(
        URL,
        json=cuerpo(datos_vendedor_validos),
        headers=headers_usuario(),
    )
    assert_error(response, 503, MSG_FALLA)
