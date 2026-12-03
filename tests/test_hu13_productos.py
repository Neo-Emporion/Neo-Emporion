# HU-13 — pruebas funcionales: un test por caso de prueba de la HU.
# Los id de la HU (8801, 12, 310, 99999) son ilustrativos: se usan los que devuelve
# cada respuesta. Los vendedores se guardan directamente en su estado (como en HU-10).

from typing import Optional

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.dependencies.seguridad import MENSAJE_401, MENSAJE_403
from app.api.routers import producto_router
from app.domain.exceptions.producto import ErrorConsultaVendedor
from app.domain.interfaces.consulta_estado_vendedor import IConsultaEstadoVendedor
from app.domain.interfaces.consulta_rues import EstadoRegistroRues
from app.domain.models.vendedor import EstadoOnboarding
from app.repositories.categoria_repository import CategoriaRepository
from app.repositories.producto_repository import ProductoRepository
from app.services.consulta_rues import ConsultaRuesSimulada
from app.services.producto_service import ProductoService
from main import app
from tests.conftest import (
    ADMIN,
    URL_CATEGORIAS,
    URL_PRODUCTOS as URL,
    crear_categoria,
    crear_vendedor_producto,
    token_usuario,
)

MSG_REGISTRADO = "Producto registrado exitosamente"
MSG_ACTUALIZADO = "Producto actualizado exitosamente"
MSG_LISTADO = "Consulta de productos exitosa"
MSG_DESACTIVADO = "Producto desactivado exitosamente"
MSG_NO_ACTIVO = "El vendedor no está activo y no puede publicar productos"
MSG_SUSPENDIDO = "El vendedor está suspendido y no puede publicar ni editar productos"
MSG_PRECIO = "El precio debe ser mayor que cero"
MSG_CATEGORIA = "La categoría indicada no existe o está inactiva"
MSG_AJENO = "No tiene permisos sobre este producto"
MSG_NO_EXISTE = "El producto no existe"
MSG_FALLA_VENDEDOR = "No fue posible validar el estado del vendedor"
MSG_FALLA_BD = "No fue posible procesar la solicitud de productos"

VENDEDOR = token_usuario("vendedor-andina")
OTRO_VENDEDOR = token_usuario("vendedor-textiles")


def assert_error(r, codigo, mensaje):
    assert r.status_code == codigo
    assert r.json() == {"mensaje": mensaje, "data": None, "success": False}


def cuerpo(categoria_id, nombre="Camiseta de algodón", precio=45000,
           descripcion="Camiseta básica 100% algodón"):
    return {"nombre": nombre, "descripcion": descripcion,
            "categoria_id": categoria_id, "precio_base": precio}


@pytest.fixture
def vendedor_activo(vendedores_producto):
    return crear_vendedor_producto(vendedores_producto, "vendedor-andina").id


@pytest.fixture
def otro_vendedor_activo(vendedores_producto):
    return crear_vendedor_producto(vendedores_producto, "vendedor-textiles",
                                   numero="901234567-8").id


@pytest.fixture
def camisetas(client_productos):
    """Categoría activa "Camisetas" (HU-11). Devuelve su id."""
    return crear_categoria(client_productos, "Camisetas").json()["data"]["id"]


def registrar(client, categoria_id, headers=VENDEDOR, **cambios):
    return client.post(URL, json=cuerpo(categoria_id, **cambios), headers=headers)


# ✅ Caso 1: Registrar un producto válido
def test_caso1_registrar_producto_valido(client_productos, vendedor_activo, camisetas):
    r = registrar(client_productos, camisetas)

    assert r.status_code == 201
    assert r.json() == {
        "mensaje": MSG_REGISTRADO,
        "data": {"id": r.json()["data"]["id"], "nombre": "Camiseta de algodón",
                 "descripcion": "Camiseta básica 100% algodón",
                 "categoria_id": camisetas, "vendedor_id": vendedor_activo,
                 "precio_base": 45000, "estado": "ACTIVO"},
        "success": True,
    }


# ✅ Caso 2: Editar un producto propio
def test_caso2_editar_producto_propio(client_productos, vendedor_activo, camisetas):
    id = registrar(client_productos, camisetas).json()["data"]["id"]

    r = client_productos.put(f"{URL}/{id}", json=cuerpo(camisetas, precio=49900),
                             headers=VENDEDOR)

    assert r.status_code == 200
    assert r.json()["mensaje"] == MSG_ACTUALIZADO
    assert r.json()["data"]["precio_base"] == 49900
    listado = client_productos.get(URL).json()["data"]["productos"]
    assert listado[0]["precio_base"] == 49900


# ✅ Caso 3: Listar productos con filtros
def test_caso3_listar_con_filtros(client_productos, vendedor_activo, camisetas):
    pantalones = crear_categoria(client_productos, "Pantalones").json()["data"]["id"]
    camiseta = registrar(client_productos, camisetas).json()["data"]
    registrar(client_productos, camisetas, nombre="Gorra deportiva",
              descripcion="Gorra ajustable")
    registrar(client_productos, pantalones, nombre="Pantalón camiseta",
              descripcion="Otra categoría")
    inactiva = registrar(client_productos, camisetas, nombre="Camiseta polo").json()["data"]
    client_productos.patch(f"{URL}/{inactiva['id']}/desactivar", headers=VENDEDOR)

    r = client_productos.get(URL, params={"categoria_id": camisetas, "texto": "camiseta"})

    assert r.status_code == 200
    assert r.json() == {
        "mensaje": MSG_LISTADO,
        "data": {"pagina": 1, "tamano": 20, "total": 1, "productos": [
            {"id": camiseta["id"], "nombre": "Camiseta de algodón",
             "categoria_id": camisetas, "precio_base": 45000, "estado": "ACTIVO"}]},
        "success": True,
    }


# ✅ Caso 4: Desactivar un producto
def test_caso4_desactivar_producto(client_productos, repo_productos, vendedor_activo,
                                   camisetas):
    id = registrar(client_productos, camisetas).json()["data"]["id"]

    r = client_productos.patch(f"{URL}/{id}/desactivar", headers=VENDEDOR)

    assert r.status_code == 200
    assert r.json()["mensaje"] == MSG_DESACTIVADO
    assert r.json()["data"]["estado"] == "INACTIVO"
    # El historial se conserva: el producto sigue guardado con todos sus datos
    guardado = repo_productos.obtener_por_id(id)
    assert guardado.nombre == "Camiseta de algodón"
    # ...y deja de aparecer en la vitrina (listado por defecto)
    assert client_productos.get(URL).json()["data"]["total"] == 0
    inactivos = client_productos.get(URL, params={"estado": "INACTIVO"}).json()["data"]
    assert [p["id"] for p in inactivos["productos"]] == [id]


# ❌ Caso 5: Vendedor no activo (RN-01)
@pytest.mark.parametrize("estado", [
    EstadoOnboarding.REGISTRADO,
    EstadoOnboarding.EN_VERIFICACION,
    EstadoOnboarding.RECHAZADO,
])
def test_caso5_vendedor_no_activo(client_productos, vendedores_producto, repo_productos,
                                  camisetas, estado):
    crear_vendedor_producto(vendedores_producto, "vendedor-andina", estado=estado)

    assert_error(registrar(client_productos, camisetas), 403, MSG_NO_ACTIVO)
    assert repo_productos.listar(None, None, None, None, 1, 20)[1] == 0


# ── Consulta de vendedor simulada (Casos 6 y 11) ──────────────
class EstadoVendedorSimulado(IConsultaEstadoVendedor):
    """Reemplaza API-I07: el estado SUSPENDIDO no existe en el prototipo (Caso 6) y la
    caída del módulo Vendedores no se puede provocar con la API real (Caso 11)."""

    def __init__(self, vendedor_id: int, estado: str = "ACTIVO", caido: bool = False):
        self.vendedor_id = vendedor_id
        self.estado = estado
        self.caido = caido

    def vendedor_del_usuario(self, usuario_sub: str) -> Optional[int]:
        if self.caido:
            raise ErrorConsultaVendedor()
        return self.vendedor_id

    def estado_vendedor(self, vendedor_id: int) -> Optional[str]:
        if self.caido:
            raise ErrorConsultaVendedor()
        return self.estado


@pytest.fixture
def usar_vendedor_simulado(repo_productos, categorias_producto, monkeypatch):
    def configurar(simulado: EstadoVendedorSimulado):
        monkeypatch.setattr(producto_router, "service", ProductoService(
            repo_productos, categorias_producto, simulado))
    return configurar


# ❌ Caso 6: Vendedor suspendido (RN-09)
def test_caso6_vendedor_suspendido(client_productos, usar_vendedor_simulado,
                                   vendedor_activo, camisetas):
    id = registrar(client_productos, camisetas).json()["data"]["id"]
    usar_vendedor_simulado(EstadoVendedorSimulado(vendedor_activo, "SUSPENDIDO"))

    r_post = registrar(client_productos, camisetas)
    r_put = client_productos.put(f"{URL}/{id}", json=cuerpo(camisetas, precio=49900),
                                 headers=VENDEDOR)

    assert_error(r_post, 403, MSG_SUSPENDIDO)
    assert_error(r_put, 403, MSG_SUSPENDIDO)


# ❌ Caso 7: Precio inválido (RN-02)
def test_caso7_precio_invalido(client_productos, vendedor_activo, camisetas):
    assert_error(registrar(client_productos, camisetas, precio=0), 400, MSG_PRECIO)


# ❌ Caso 8: Categoría inexistente o inactiva (RN-05)
# En HU-11 las categorías solo tienen el estado ACTIVA, así que solo puede probarse
# una categoría inexistente.
def test_caso8_categoria_inexistente(client_productos, vendedor_activo):
    assert_error(registrar(client_productos, 99999), 400, MSG_CATEGORIA)


# ❌ Caso 9: Editar un producto ajeno
def test_caso9_editar_producto_ajeno(client_productos, vendedor_activo,
                                     otro_vendedor_activo, camisetas):
    id = registrar(client_productos, camisetas).json()["data"]["id"]

    r = client_productos.put(f"{URL}/{id}", json=cuerpo(camisetas, precio=1000),
                             headers=OTRO_VENDEDOR)

    assert_error(r, 403, MSG_AJENO)


# ❌ Caso 10: Producto inexistente
def test_caso10_producto_inexistente(client_productos, vendedor_activo, camisetas):
    r_put = client_productos.put(f"{URL}/99999", json=cuerpo(camisetas), headers=VENDEDOR)
    r_patch = client_productos.patch(f"{URL}/99999/desactivar", headers=VENDEDOR)

    assert_error(r_put, 404, MSG_NO_EXISTE)
    assert_error(r_patch, 404, MSG_NO_EXISTE)


# ❌ Caso 11: No es posible consultar el estado del vendedor
def test_caso11_api_i07_no_responde(client_productos, usar_vendedor_simulado,
                                    repo_productos, camisetas):
    usar_vendedor_simulado(EstadoVendedorSimulado(1, caido=True))

    assert_error(registrar(client_productos, camisetas), 503, MSG_FALLA_VENDEDOR)
    assert repo_productos.listar(None, None, None, None, 1, 20)[1] == 0


# ❌ Caso 12: Falla de base de datos
@pytest.fixture
def client_bd_caida(tmp_path, monkeypatch):
    # Base en una carpeta que no existe: cualquier operación falla.
    motor = create_engine(f"sqlite:///{tmp_path}/no_existe/bd.db")
    sesiones = sessionmaker(bind=motor)
    monkeypatch.setattr(producto_router, "service", ProductoService(
        ProductoRepository(sesiones), CategoriaRepository(sesiones),
        EstadoVendedorSimulado(1)))
    return TestClient(app)


@pytest.mark.parametrize("metodo, ruta, con_cuerpo", [
    ("post", URL, True),
    ("put", f"{URL}/1", True),
    ("get", URL, False),
    ("patch", f"{URL}/1/desactivar", False),
])
def test_caso12_falla_base_de_datos(client_bd_caida, metodo, ruta, con_cuerpo):
    opciones = {"headers": VENDEDOR}
    if con_cuerpo:
        opciones["json"] = cuerpo(1)

    r = getattr(client_bd_caida, metodo)(ruta, **opciones)

    assert_error(r, 503, MSG_FALLA_BD)


# ── Adicionales (no son casos de la HU) ───────────────────────
def test_sin_token_responde_401(client_productos, camisetas):
    assert_error(client_productos.post(URL, json=cuerpo(camisetas)), 401, MENSAJE_401)


def test_token_simulado_no_identifica_al_vendedor(client_productos, camisetas):
    r = client_productos.post(URL, json=cuerpo(camisetas),
                              headers={"Authorization": "Bearer token-vendedor"})
    assert_error(r, 401, MENSAJE_401)


def test_usuario_sin_solicitud_de_vendedor_responde_403(client_productos, camisetas):
    r = registrar(client_productos, camisetas, headers=token_usuario("comprador-x"))
    assert_error(r, 403, MENSAJE_403)


def test_desactivar_producto_ajeno(client_productos, vendedor_activo,
                                   otro_vendedor_activo, camisetas):
    id = registrar(client_productos, camisetas).json()["data"]["id"]
    r = client_productos.patch(f"{URL}/{id}/desactivar", headers=OTRO_VENDEDOR)
    assert_error(r, 403, MSG_AJENO)


def test_precio_negativo_y_con_decimales(client_productos, vendedor_activo, camisetas):
    assert_error(registrar(client_productos, camisetas, precio=-10), 400, MSG_PRECIO)
    r = registrar(client_productos, camisetas, precio=45000.5)
    assert r.status_code == 201
    assert r.json()["data"]["precio_base"] == 45000.5


def test_campo_obligatorio(client_productos, vendedor_activo, camisetas):
    datos = cuerpo(camisetas)
    del datos["descripcion"]
    r = client_productos.post(URL, json=datos, headers=VENDEDOR)
    assert_error(r, 400, "El campo descripcion es obligatorio")


def test_nombre_mayor_a_120_caracteres(client_productos, vendedor_activo, camisetas):
    r = registrar(client_productos, camisetas, nombre="x" * 121)
    assert_error(r, 400, "El campo nombre no es válido")


def test_editar_con_categoria_inexistente(client_productos, vendedor_activo, camisetas):
    id = registrar(client_productos, camisetas).json()["data"]["id"]
    r = client_productos.put(f"{URL}/{id}", json=cuerpo(99999), headers=VENDEDOR)
    assert_error(r, 400, MSG_CATEGORIA)


def test_listado_paginado_y_filtro_por_vendedor(client_productos, vendedor_activo,
                                                otro_vendedor_activo, camisetas):
    for i in range(3):
        registrar(client_productos, camisetas, nombre=f"Producto {i}")
    registrar(client_productos, camisetas, headers=OTRO_VENDEDOR, nombre="Ajeno")

    pagina2 = client_productos.get(URL, params={"pagina": 2, "tamano": 2}).json()["data"]
    del_vendedor = client_productos.get(
        URL, params={"vendedor_id": otro_vendedor_activo}).json()["data"]

    assert pagina2["total"] == 4
    assert [p["nombre"] for p in pagina2["productos"]] == ["Producto 2", "Ajeno"]
    assert [p["nombre"] for p in del_vendedor["productos"]] == ["Ajeno"]


def test_tamano_mayor_a_100(client_productos):
    assert_error(client_productos.get(URL, params={"tamano": 101}), 400,
                 "El campo tamano no es válido")


@pytest.mark.parametrize("campo", ["categoria_id", "vendedor_id"])
@pytest.mark.parametrize("valor", [-(2**63) - 1, 2**63])
def test_filtro_fuera_de_rango_responde_400(client_productos, campo, valor):
    assert_error(client_productos.get(URL, params={campo: valor}), 400,
                 f"El campo {campo} no es válido")


def test_pagina_enorme_responde_400(client_productos):
    r = client_productos.get(URL, params={"pagina": 2**63 - 1, "tamano": 100})
    assert_error(r, 400, "El campo pagina no es válido")


def test_ultima_pagina_permitida_responde_200(client_productos):
    pagina = (2**63 - 1) // 100 + 1
    r = client_productos.get(URL, params={"pagina": pagina, "tamano": 100})
    assert r.status_code == 200
    assert r.json()["data"]["productos"] == []


def test_categoria_id_fuera_de_rango_en_el_body(client_productos, vendedor_activo):
    assert_error(registrar(client_productos, -(2**63) - 1), 400,
                 "El campo categoria_id no es válido")


def test_categoria_id_negativo_responde_caso8(client_productos, vendedor_activo):
    assert_error(registrar(client_productos, -5), 400, MSG_CATEGORIA)


def test_rn04_hu11_categoria_con_productos_no_se_elimina(client_productos,
                                                         vendedor_activo, camisetas):
    # Conexión real de RN-04 (HU-11) con HU-13, también con el producto INACTIVO
    id = registrar(client_productos, camisetas).json()["data"]["id"]
    client_productos.patch(f"{URL}/{id}/desactivar", headers=VENDEDOR)

    r = client_productos.delete(f"{URL_CATEGORIAS}/{camisetas}", headers=ADMIN)

    assert_error(r, 409,
                 "No es posible eliminar la categoría porque tiene productos asociados")


def test_rues_simulado_tiene_segundo_nit_vigente():
    # Agregado en HU-13 para poder tener dos vendedores activos en Swagger (Caso 9)
    respuesta = ConsultaRuesSimulada().consultar("901234567-8")
    assert respuesta.estado_registro == EstadoRegistroRues.VIGENTE
    assert respuesta.razon_social == "Textiles del Oriente S.A.S."
