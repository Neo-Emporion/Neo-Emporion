# HU-11 Gestionar categorías del catálogo
# Al menos un test por caso de prueba de la HU (Casos 1 a 11); los nombres test_casoN_*
# son el caso de la HU o una variante de él. Al final van pruebas adicionales.

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.dependencies.seguridad import MENSAJE_401, MENSAJE_403
from app.api.routers import categoria_router
from app.repositories.categoria_repository import CategoriaRepository
from app.services.categoria_service import CategoriaService
from main import app
from tests.conftest import ADMIN, COMPRADOR, URL_CATEGORIAS as URL, crear_categoria

VENDEDOR = {"Authorization": "Bearer token-vendedor"}

MSG_REGISTRO = "Categoría registrada exitosamente"
MSG_EDICION = "Categoría actualizada exitosamente"
MSG_CONSULTA = "Consulta de categorías exitosa"
MSG_ELIMINACION = "Categoría eliminada exitosamente"
MSG_DUPLICADA = "Ya existe una categoría con ese nombre en el mismo nivel"
MSG_PADRE = "La categoría padre no existe"
MSG_CICLO = "Una categoría no puede ser hija de sus propias subcategorías"
MSG_RN04 = "No es posible eliminar la categoría porque tiene productos asociados"
MSG_SUBCATEGORIAS = "No es posible eliminar la categoría porque tiene subcategorías asociadas"
MSG_NO_EXISTE = "La categoría no existe"
MSG_FALLA_BD = "No fue posible procesar la solicitud de categorías"


def assert_error(r, codigo, mensaje):
    assert r.status_code == codigo
    assert r.json() == {"mensaje": mensaje, "data": None, "success": False}


def id_de(r) -> int:
    assert r.status_code == 201
    return r.json()["data"]["id"]


@pytest.fixture
def ropa(client_categorias) -> int:
    return id_de(crear_categoria(client_categorias, "Ropa"))


@pytest.fixture
def camisetas(client_categorias, ropa) -> int:
    return id_de(crear_categoria(client_categorias, "Camisetas", ropa))


def arbol(client):
    r = client.get(URL)
    assert r.status_code == 200
    return r.json()["data"]


# ✅ Caso 1: Registrar una subcategoría
def test_caso1_registrar_subcategoria(client_categorias, ropa):
    r = crear_categoria(client_categorias, "Camisetas", ropa)

    assert r.status_code == 201
    assert r.json() == {
        "mensaje": MSG_REGISTRO,
        "data": {"id": r.json()["data"]["id"], "nombre": "Camisetas",
                 "padre_id": ropa, "estado": "ACTIVA"},
        "success": True,
    }


def test_caso1_registrar_categoria_raiz_sin_padre(client_categorias):
    r = crear_categoria(client_categorias, "Ropa")

    assert r.status_code == 201
    assert r.json()["data"]["padre_id"] is None
    assert r.json()["data"]["estado"] == "ACTIVA"


# ✅ Caso 2: Editar el nombre de una categoría
def test_caso2_editar_nombre(client_categorias, ropa, camisetas):
    r = client_categorias.put(f"{URL}/{camisetas}",
                              json={"nombre": "Camisetas y polos", "padre_id": ropa},
                              headers=ADMIN)

    assert r.status_code == 200
    assert r.json() == {
        "mensaje": MSG_EDICION,
        "data": {"id": camisetas, "nombre": "Camisetas y polos",
                 "padre_id": ropa, "estado": "ACTIVA"},
        "success": True,
    }
    assert arbol(client_categorias)[0]["hijas"][0]["nombre"] == "Camisetas y polos"


def test_caso2_mover_categoria_a_otro_padre(client_categorias, ropa, camisetas):
    hogar = id_de(crear_categoria(client_categorias, "Hogar"))

    r = client_categorias.put(f"{URL}/{camisetas}",
                              json={"nombre": "Camisetas", "padre_id": hogar},
                              headers=ADMIN)

    assert r.status_code == 200
    assert r.json()["data"]["padre_id"] == hogar


# ✅ Caso 3: Consultar el árbol de categorías
def test_caso3_consultar_arbol(client_categorias, ropa, camisetas):
    hogar = id_de(crear_categoria(client_categorias, "Hogar"))
    polos = id_de(crear_categoria(client_categorias, "Polos", camisetas))

    r = client_categorias.get(URL)

    assert r.status_code == 200
    assert r.json() == {
        "mensaje": MSG_CONSULTA,
        "data": [
            {"id": ropa, "nombre": "Ropa", "hijas": [
                {"id": camisetas, "nombre": "Camisetas", "hijas": [
                    {"id": polos, "nombre": "Polos", "hijas": []}]}]},
            {"id": hogar, "nombre": "Hogar", "hijas": []},
        ],
        "success": True,
    }


def test_caso3_consulta_abierta_sin_token(client_categorias, ropa):
    # La consulta está abierta a visitantes y a usuarios autenticados.
    assert client_categorias.get(URL).status_code == 200
    assert client_categorias.get(URL, headers=COMPRADOR).status_code == 200


def test_caso3_arbol_vacio(client_categorias):
    assert arbol(client_categorias) == []


# ✅ Caso 4: Eliminar una categoría sin productos
def test_caso4_eliminar_sin_productos(client_categorias, ropa, camisetas):
    r = client_categorias.delete(f"{URL}/{camisetas}", headers=ADMIN)

    assert r.status_code == 200
    assert r.json() == {"mensaje": MSG_ELIMINACION, "data": {"id": camisetas},
                        "success": True}
    # Ya no aparece en el árbol
    assert arbol(client_categorias) == [{"id": ropa, "nombre": "Ropa", "hijas": []}]


def test_caso4_nombre_eliminado_puede_volver_a_usarse(client_categorias, ropa, camisetas):
    client_categorias.delete(f"{URL}/{camisetas}", headers=ADMIN)

    assert crear_categoria(client_categorias, "Camisetas", ropa).status_code == 201


# ❌ Caso 5: Categoría duplicada bajo el mismo padre
def test_caso5_duplicada_bajo_el_mismo_padre(client_categorias, ropa, camisetas):
    r = crear_categoria(client_categorias, "Camisetas", ropa)

    assert_error(r, 409, MSG_DUPLICADA)


def test_caso5_duplicada_en_la_raiz(client_categorias, ropa):
    assert_error(crear_categoria(client_categorias, "Ropa"), 409, MSG_DUPLICADA)


def test_caso5_duplicada_al_editar(client_categorias, ropa, camisetas):
    pantalones = id_de(crear_categoria(client_categorias, "Pantalones", ropa))

    r = client_categorias.put(f"{URL}/{pantalones}",
                              json={"nombre": "Camisetas", "padre_id": ropa}, headers=ADMIN)

    assert_error(r, 409, MSG_DUPLICADA)


def test_caso5_mismo_nombre_con_otro_padre_si_se_permite(client_categorias, ropa, camisetas):
    hombre = id_de(crear_categoria(client_categorias, "Hombre"))

    assert crear_categoria(client_categorias, "Camisetas", hombre).status_code == 201


def test_caso5_duplicado_sin_espacios_al_inicio_ni_final(client_categorias, ropa, camisetas):
    assert_error(crear_categoria(client_categorias, "  Camisetas ", ropa), 409, MSG_DUPLICADA)


def test_caso5_duplicada_al_mover_a_la_raiz(client_categorias, ropa, camisetas):
    # En la raíz el UNIQUE de la tabla no aplica (padre_id NULL): lo valida el servicio.
    id_de(crear_categoria(client_categorias, "Camisetas"))

    r = client_categorias.put(f"{URL}/{camisetas}",
                              json={"nombre": "Camisetas", "padre_id": None}, headers=ADMIN)

    assert_error(r, 409, MSG_DUPLICADA)


def test_caso5_mayusculas_distintas_no_son_duplicado(client_categorias, ropa, camisetas):
    # Decisión del dueño: se compara el texto exacto, como en HU-01.
    assert crear_categoria(client_categorias, "camisetas", ropa).status_code == 201


# ❌ Caso 6: Padre inexistente
def test_caso6_padre_inexistente(client_categorias):
    assert_error(crear_categoria(client_categorias, "Camisetas", 99999), 400, MSG_PADRE)


def test_caso6_padre_inexistente_al_editar(client_categorias, camisetas):
    r = client_categorias.put(f"{URL}/{camisetas}",
                              json={"nombre": "Camisetas", "padre_id": 99999}, headers=ADMIN)

    assert_error(r, 400, MSG_PADRE)


# ❌ Caso 7: Ciclo en el árbol
def test_caso7_padre_no_puede_quedar_bajo_su_hija(client_categorias, ropa, camisetas):
    # A = Ropa es padre de B = Camisetas; se intenta poner a Ropa bajo Camisetas.
    r = client_categorias.put(f"{URL}/{ropa}",
                              json={"nombre": "Ropa", "padre_id": camisetas}, headers=ADMIN)

    assert_error(r, 400, MSG_CICLO)
    # El árbol no cambió
    assert arbol(client_categorias)[0]["id"] == ropa


def test_caso7_ciclo_con_una_nieta(client_categorias, ropa, camisetas):
    polos = id_de(crear_categoria(client_categorias, "Polos", camisetas))

    r = client_categorias.put(f"{URL}/{ropa}",
                              json={"nombre": "Ropa", "padre_id": polos}, headers=ADMIN)

    assert_error(r, 400, MSG_CICLO)


def test_caso7_categoria_no_puede_ser_su_propio_padre(client_categorias, ropa):
    r = client_categorias.put(f"{URL}/{ropa}",
                              json={"nombre": "Ropa", "padre_id": ropa}, headers=ADMIN)

    assert_error(r, 400, MSG_CICLO)


# ❌ Caso 8: Eliminar una categoría con productos (RN-04)
def test_caso8_eliminar_con_productos(client_categorias, productos_categoria, ropa, camisetas):
    # El simulador marca la categoría con productos sin tener que crearlos; la conexión
    # real con los productos de HU-13 se prueba en test_hu13_productos.py.
    productos_categoria.categorias_con_productos.add(camisetas)

    r = client_categorias.delete(f"{URL}/{camisetas}", headers=ADMIN)

    assert_error(r, 409, MSG_RN04)
    # La categoría se conserva
    assert arbol(client_categorias)[0]["hijas"][0]["id"] == camisetas


def test_caso8_eliminar_con_subcategorias(client_categorias, ropa, camisetas):
    r = client_categorias.delete(f"{URL}/{ropa}", headers=ADMIN)

    assert_error(r, 409, MSG_SUBCATEGORIAS)
    assert arbol(client_categorias)[0]["id"] == ropa


# ❌ Caso 9: Categoría inexistente
def test_caso9_editar_inexistente(client_categorias):
    r = client_categorias.put(f"{URL}/99999", json={"nombre": "X", "padre_id": None},
                              headers=ADMIN)

    assert_error(r, 404, MSG_NO_EXISTE)


def test_caso9_eliminar_inexistente(client_categorias):
    assert_error(client_categorias.delete(f"{URL}/99999", headers=ADMIN), 404, MSG_NO_EXISTE)


# ❌ Caso 10: Usuario sin permisos
@pytest.mark.parametrize("headers", [COMPRADOR, VENDEDOR])
def test_caso10_registrar_sin_permisos(client_categorias, headers):
    r = client_categorias.post(URL, json={"nombre": "Ropa"}, headers=headers)

    assert_error(r, 403, MENSAJE_403)
    assert arbol(client_categorias) == []


def test_caso10_editar_y_eliminar_sin_permisos(client_categorias, ropa):
    r_put = client_categorias.put(f"{URL}/{ropa}", json={"nombre": "X", "padre_id": None},
                                  headers=COMPRADOR)
    r_delete = client_categorias.delete(f"{URL}/{ropa}", headers=COMPRADOR)

    assert_error(r_put, 403, MENSAJE_403)
    assert_error(r_delete, 403, MENSAJE_403)


# ❌ Caso 11: Falla de base de datos
@pytest.fixture
def client_bd_caida(tmp_path, productos_categoria, monkeypatch):
    # Base en una carpeta que no existe: cualquier operación falla.
    motor = create_engine(f"sqlite:///{tmp_path}/no_existe/bd.db")
    repo = CategoriaRepository(sessionmaker(bind=motor))
    monkeypatch.setattr(categoria_router, "service",
                        CategoriaService(repo, productos_categoria))
    return TestClient(app)


@pytest.mark.parametrize("metodo, ruta, cuerpo", [
    ("post", URL, {"nombre": "Ropa"}),
    ("put", f"{URL}/1", {"nombre": "Ropa", "padre_id": None}),
    ("get", URL, None),
    ("delete", f"{URL}/1", None),
])
def test_caso11_falla_base_de_datos(client_bd_caida, metodo, ruta, cuerpo):
    opciones = {"headers": ADMIN}
    if cuerpo is not None:
        opciones["json"] = cuerpo

    r = getattr(client_bd_caida, metodo)(ruta, **opciones)

    assert_error(r, 503, MSG_FALLA_BD)


# ── Adicionales (no son casos de la HU) ───────────────────────
def test_sin_token_responde_401(client_categorias):
    assert_error(client_categorias.post(URL, json={"nombre": "Ropa"}), 401, MENSAJE_401)


def test_nombre_obligatorio(client_categorias):
    assert_error(client_categorias.post(URL, json={}, headers=ADMIN),
                 400, "El campo nombre es obligatorio")


def test_nombre_de_mas_de_80_caracteres(client_categorias):
    r = crear_categoria(client_categorias, "A" * 81)

    assert_error(r, 400, "El campo nombre no es válido")


def test_nombre_de_80_caracteres_se_acepta(client_categorias):
    assert crear_categoria(client_categorias, "A" * 80).status_code == 201


def test_nombre_solo_espacios(client_categorias):
    assert_error(crear_categoria(client_categorias, "   "), 400, "El campo nombre no es válido")


def test_put_exige_padre_id_en_el_body(client_categorias, ropa):
    r = client_categorias.put(f"{URL}/{ropa}", json={"nombre": "Ropa"}, headers=ADMIN)

    assert_error(r, 400, "El campo padre_id es obligatorio")


def test_put_sin_cambios_no_choca_consigo_misma(client_categorias, ropa, camisetas):
    r = client_categorias.put(f"{URL}/{camisetas}",
                              json={"nombre": "Camisetas", "padre_id": ropa}, headers=ADMIN)

    assert r.status_code == 200
    assert r.json()["data"] == {"id": camisetas, "nombre": "Camisetas",
                                "padre_id": ropa, "estado": "ACTIVA"}


def test_put_orden_inexistente_antes_que_padre(client_categorias):
    # Orden del Registro de cambios: primero 404, luego el padre.
    r = client_categorias.put(f"{URL}/99999", json={"nombre": "X", "padre_id": 88888},
                              headers=ADMIN)

    assert_error(r, 404, MSG_NO_EXISTE)


def test_padre_id_enorme_responde_400(client_categorias, ropa):
    enorme = 2**63
    r_post = client_categorias.post(URL, json={"nombre": "X", "padre_id": enorme},
                                    headers=ADMIN)
    r_put = client_categorias.put(f"{URL}/{ropa}", json={"nombre": "Ropa", "padre_id": enorme},
                                  headers=ADMIN)

    assert_error(r_post, 400, "El campo padre_id no es válido")
    assert_error(r_put, 400, "El campo padre_id no es válido")


@pytest.mark.parametrize("padre_id", [0, -1])
def test_padre_id_cero_o_negativo_usa_mensaje_del_caso6(client_categorias, padre_id):
    assert_error(crear_categoria(client_categorias, "X", padre_id), 400, MSG_PADRE)


def test_se_elimina_el_padre_despues_de_borrar_su_ultima_hija(client_categorias, ropa,
                                                               camisetas):
    client_categorias.delete(f"{URL}/{camisetas}", headers=ADMIN)

    r = client_categorias.delete(f"{URL}/{ropa}", headers=ADMIN)

    assert r.status_code == 200
    assert arbol(client_categorias) == []


def test_put_volver_a_raiz_con_padre_null(client_categorias, ropa, camisetas):
    r = client_categorias.put(f"{URL}/{camisetas}",
                              json={"nombre": "Camisetas", "padre_id": None}, headers=ADMIN)

    assert r.status_code == 200
    assert r.json()["data"]["padre_id"] is None
    assert [n["nombre"] for n in arbol(client_categorias)] == ["Ropa", "Camisetas"]


@pytest.mark.parametrize("id_invalido", ["0", "-1", "abc", str(2**63)])
def test_id_invalido_en_la_ruta(client_categorias, id_invalido):
    r = client_categorias.delete(f"{URL}/{id_invalido}", headers=ADMIN)

    assert_error(r, 400, "El campo id no es válido")


def test_swagger_documenta_los_cuatro_endpoints(client_categorias):
    rutas = client_categorias.get("/openapi.json").json()["paths"]
    assert rutas[URL]["post"]["summary"].startswith("API-G20")
    assert rutas[f"{URL}/{{id}}"]["put"]["summary"].startswith("API-G21")
    assert rutas[URL]["get"]["summary"].startswith("API-G22")
    assert rutas[f"{URL}/{{id}}"]["delete"]["summary"].startswith("API-G23")
