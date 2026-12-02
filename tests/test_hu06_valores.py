# HU-06 Publicar valor paramétrico para otros módulos

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.dependencies.seguridad import MENSAJE_403
from app.api.routers import valor_router
from app.repositories.valor_repository import ValorRepository
from app.services.valor_service import ValorService
from main import app
from tests.conftest import ADMIN, COMPRADOR, URL_VALORES as URL, crear_valor

MSG_PUBLICACION = "Valor paramétrico publicado exitosamente"
MSG_INACTIVO = "No es posible publicar un valor paramétrico inactivo"
MSG_NO_EXISTE = "El valor paramétrico no existe"
MSG_FALLA_BD = "No fue posible publicar el valor paramétrico"


def assert_error(r, codigo, mensaje):
    assert r.status_code == codigo
    assert r.json() == {"mensaje": mensaje, "data": None, "success": False}


def test_caso1_publicar_valor_activo(client_valores):
    valor = crear_valor(client_valores, "METODO_PAGO", "PSE", "Pago por PSE").json()["data"]
    r = client_valores.patch(f"{URL}/{valor['id']}/publicar", headers=ADMIN)

    assert r.status_code == 200
    assert r.json() == {
        "mensaje": MSG_PUBLICACION,
        "data": {
            "id": valor["id"],
            "categoria": "METODO_PAGO",
            "codigo": "PSE",
            "estado": "ACTIVO",
            "publicado": True,
        },
        "success": True,
    }


def test_caso2_publicacion_idempotente(client_valores):
    valor = crear_valor(client_valores, "METODO_PAGO", "PSE", "Pago por PSE").json()["data"]
    ruta = f"{URL}/{valor['id']}/publicar"
    primera = client_valores.patch(ruta, headers=ADMIN)

    r = client_valores.patch(ruta, headers=ADMIN)

    assert r.status_code == 200
    assert r.json()["data"] == primera.json()["data"]


def test_caso3_consumo_solo_valores_activos_publicados(
    client_valores, repo_valores
):
    pse = crear_valor(client_valores, "METODO_PAGO", "PSE", "Pago por PSE").json()["data"]
    tc = crear_valor(client_valores, "METODO_PAGO", "TC", "Tarjeta").json()["data"]
    nequi = crear_valor(client_valores, "METODO_PAGO", "NEQUI", "Nequi").json()["data"]

    client_valores.patch(f"{URL}/{pse['id']}/publicar", headers=ADMIN)
    client_valores.patch(f"{URL}/{nequi['id']}/desactivar", headers=ADMIN)

    publicados = ValorService(repo_valores, None).listar_publicados("METODO_PAGO")

    # TC está activo pero no publicado; NEQUI está inactivo. Ninguno debe exponerse.
    assert [valor.codigo for valor in publicados] == ["PSE"]


def test_caso3_consumo_por_api_solo_activos_publicados(client_valores):
    pse = crear_valor(
        client_valores, "METODO_PAGO", "PSE", "Pago por PSE"
    ).json()["data"]
    crear_valor(client_valores, "METODO_PAGO", "TC", "Tarjeta")
    nequi = crear_valor(
        client_valores, "METODO_PAGO", "NEQUI", "Nequi"
    ).json()["data"]
    client_valores.patch(f"{URL}/{pse['id']}/publicar", headers=ADMIN)
    client_valores.patch(f"{URL}/{nequi['id']}/publicar", headers=ADMIN)
    client_valores.patch(f"{URL}/{nequi['id']}/desactivar", headers=ADMIN)

    r = client_valores.get(
        URL,
        params={"categoria": "METODO_PAGO", "solo_publicados": "true"},
    )

    assert r.status_code == 200
    assert r.json() == {
        "mensaje": "Consulta de valores paramétricos exitosa",
        "data": [
            {
                "id": pse["id"],
                "categoria": "METODO_PAGO",
                "codigo": "PSE",
                "nombre": "Pago por PSE",
                "estado": "ACTIVO",
            }
        ],
        "success": True,
    }


def test_consumo_ignora_el_filtro_de_estado(client_valores):
    pse = crear_valor(
        client_valores, "METODO_PAGO", "PSE", "Pago por PSE"
    ).json()["data"]
    client_valores.patch(f"{URL}/{pse['id']}/publicar", headers=ADMIN)

    r = client_valores.get(
        URL,
        params={
            "categoria": "METODO_PAGO",
            "estado": "INACTIVO",
            "solo_publicados": "true",
        },
    )

    assert r.status_code == 200
    assert [valor["codigo"] for valor in r.json()["data"]] == ["PSE"]


def test_listado_sin_parametro_sigue_mostrando_todos_los_activos(client_valores):
    pse = crear_valor(
        client_valores, "METODO_PAGO", "PSE", "Pago por PSE"
    ).json()["data"]
    tc = crear_valor(
        client_valores, "METODO_PAGO", "TC", "Tarjeta"
    ).json()["data"]
    client_valores.patch(f"{URL}/{pse['id']}/publicar", headers=ADMIN)

    r = client_valores.get(URL, params={"categoria": "METODO_PAGO"})

    assert r.status_code == 200
    assert [
        (valor["codigo"], valor["estado"]) for valor in r.json()["data"]
    ] == [("PSE", "ACTIVO"), ("TC", "ACTIVO")]


def test_consumo_con_categoria_invalida(client_valores):
    r = client_valores.get(
        URL,
        params={"categoria": "OTRA", "solo_publicados": "true"},
    )

    assert_error(r, 400, "La categoría indicada no es válida")


def test_caso4_valor_inactivo(client_valores):
    valor = crear_valor(client_valores, "METODO_PAGO", "PSE", "Pago por PSE").json()["data"]
    client_valores.patch(f"{URL}/{valor['id']}/desactivar", headers=ADMIN)

    r = client_valores.patch(f"{URL}/{valor['id']}/publicar", headers=ADMIN)

    assert_error(r, 409, MSG_INACTIVO)


def test_caso5_valor_inexistente(client_valores):
    r = client_valores.patch(f"{URL}/99999/publicar", headers=ADMIN)
    assert_error(r, 404, MSG_NO_EXISTE)


def test_caso6_usuario_sin_permisos(client_valores):
    valor = crear_valor(client_valores, "METODO_PAGO", "PSE", "Pago por PSE").json()["data"]
    r = client_valores.patch(f"{URL}/{valor['id']}/publicar", headers=COMPRADOR)
    assert_error(r, 403, MENSAJE_403)


def test_caso7_falla_base_de_datos(tmp_path, uso_valores, monkeypatch):
    motor = create_engine(f"sqlite:///{tmp_path}/no_existe/bd.db")
    repo = ValorRepository(sessionmaker(bind=motor))
    monkeypatch.setattr(valor_router, "service", ValorService(repo, uso_valores))

    r = TestClient(app).patch(f"{URL}/1/publicar", headers=ADMIN)

    assert_error(r, 503, MSG_FALLA_BD)
