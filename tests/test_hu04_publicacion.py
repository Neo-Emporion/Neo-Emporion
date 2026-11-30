# HU-04 Publicar dato geográfico — casos API-G04 e API-I09

from fastapi.testclient import TestClient

from app.api.dependencies.seguridad import MENSAJE_403
from app.api.routers import ubicacion_router
from app.repositories.ubicacion_repository import UbicacionRepository
from app.services.ubicacion_service import UbicacionService
from main import app
from tests.conftest import ADMIN, COMPRADOR, URL, crear


def assert_error(r, codigo, mensaje):
    assert r.status_code == codigo
    assert r.json() == {"mensaje": mensaje, "data": None, "success": False}


def test_caso1_publicar_ciudad_valida(client, colombia_santander):
    pais, departamento = colombia_santander
    assert client.patch(f"{URL}/{pais}/publicar", headers=ADMIN).json()["data"]["publicada"] is True
    assert client.patch(f"{URL}/{departamento}/publicar", headers=ADMIN).json()["data"]["publicada"] is True
    ciudad = crear(client, "CIUDAD", "Bucaramanga", "68001", departamento).json()["data"]["id"]

    r = client.patch(f"{URL}/{ciudad}/publicar", headers=ADMIN)
    assert r.status_code == 200
    assert r.json()["mensaje"] == "Ubicación publicada exitosamente"
    assert r.json()["data"]["publicada"] is True


def test_caso2_publicacion_idempotente(client, colombia_santander):
    pais, departamento = colombia_santander
    client.patch(f"{URL}/{pais}/publicar", headers=ADMIN)
    client.patch(f"{URL}/{departamento}/publicar", headers=ADMIN)
    ciudad = crear(client, "CIUDAD", "Bucaramanga", "68001", departamento).json()["data"]["id"]

    primera = client.patch(f"{URL}/{ciudad}/publicar", headers=ADMIN)
    segunda = client.patch(f"{URL}/{ciudad}/publicar", headers=ADMIN)
    assert primera.status_code == segunda.status_code == 200
    assert segunda.json()["data"] == primera.json()["data"]


def test_caso3_api_i09_solo_publicadas(client, colombia_santander):
    pais, departamento = colombia_santander
    ciudad_publicada = crear(client, "CIUDAD", "Bucaramanga", "68001", departamento).json()["data"]["id"]
    ciudad_no_publicada = crear(client, "CIUDAD", "Floridablanca", "68176", departamento).json()["data"]["id"]

    client.patch(f"{URL}/{pais}/publicar", headers=ADMIN)
    client.patch(f"{URL}/{departamento}/publicar", headers=ADMIN)
    client.patch(f"{URL}/{ciudad_publicada}/publicar", headers=ADMIN)

    ids = [u["id"] for u in client.get(URL).json()["data"]["ubicaciones"]]
    assert pais in ids
    assert departamento in ids
    assert ciudad_publicada in ids
    assert ciudad_no_publicada not in ids


def test_caso4_padre_no_publicado(client, colombia_santander):
    _, departamento = colombia_santander
    ciudad = crear(client, "CIUDAD", "Bucaramanga", "68001", departamento).json()["data"]["id"]

    r = client.patch(f"{URL}/{ciudad}/publicar", headers=ADMIN)
    assert_error(r, 409, "No es posible publicar la ubicación porque su ubicación padre no está publicada")


def test_caso5_ubicacion_inactiva(client):
    pais = crear(client, "PAIS", "Perú", "PE").json()["data"]["id"]
    desactivar = client.patch(f"{URL}/{pais}/desactivar", headers=ADMIN)
    assert desactivar.status_code == 200

    r = client.patch(f"{URL}/{pais}/publicar", headers=ADMIN)
    assert_error(r, 409, "No es posible publicar una ubicación inactiva")


def test_caso6_ubicacion_inexistente(client):
    r = client.patch(f"{URL}/99999/publicar", headers=ADMIN)
    assert_error(r, 404, "La ubicación no existe")


def test_caso7_usuario_sin_permisos(client, colombia_santander):
    pais, _ = colombia_santander
    r = client.patch(f"{URL}/{pais}/publicar", headers=COMPRADOR)
    assert_error(r, 403, MENSAJE_403)


def test_caso8_falla_base_de_datos(tmp_path, direcciones, monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    motor = create_engine(f"sqlite:///{tmp_path}/no_existe/bd.db")
    repo = UbicacionRepository(sessionmaker(bind=motor))
    monkeypatch.setattr(ubicacion_router, "service", UbicacionService(repo, direcciones))

    r = TestClient(app).patch(f"{URL}/1/publicar", headers=ADMIN)
    assert_error(r, 503, "No fue posible publicar la ubicación")
