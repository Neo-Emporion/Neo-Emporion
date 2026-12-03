# HU-13 — pruebas unitarias de las reglas de dominio de Producto
# (precio, categoría y estado del vendedor), sin base de datos ni API.

from decimal import Decimal

import pytest

from app.domain.exceptions.producto import (
    CategoriaProductoNoValida,
    PrecioNoValido,
    ProductoAjeno,
    VendedorNoActivo,
    VendedorSuspendido,
)
from app.domain.models.producto import (
    EstadoProducto,
    Producto,
    ProductoResponse,
    _precio_a_json,
)
from app.domain.models.vendedor import EstadoOnboarding, Vendedor
from app.services.consulta_estado_vendedor import ConsultaEstadoVendedor


def producto(vendedor_id=310):
    return Producto(id=8801, nombre="Camiseta de algodón",
                    descripcion="Camiseta básica 100% algodón", categoria_id=12,
                    vendedor_id=vendedor_id, precio_base=Decimal("45000"))


# ── RN-02: precio mayor que cero ──────────────────────────────
@pytest.mark.parametrize("precio", [Decimal("0"), Decimal("-1"), Decimal("-0.01")])
def test_rn02_precio_menor_o_igual_a_cero(precio):
    with pytest.raises(PrecioNoValido) as e:
        Producto.validar_precio(precio)
    assert e.value.mensaje == "El precio debe ser mayor que cero"


@pytest.mark.parametrize("precio", [Decimal("0.01"), Decimal("45000")])
def test_rn02_precio_valido(precio):
    Producto.validar_precio(precio)


def test_rn02_editar_con_precio_cero_no_cambia_nada():
    p = producto()
    with pytest.raises(PrecioNoValido):
        p.editar("Otro", "Otra", 13, Decimal("0"))
    assert (p.nombre, p.categoria_id, p.precio_base) == (
        "Camiseta de algodón", 12, Decimal("45000"))


# ── RN-01 y RN-09: estado del vendedor (API-I07) ──────────────
def test_vendedor_activo_puede_publicar():
    Producto.validar_vendedor("ACTIVO")


@pytest.mark.parametrize("estado", ["REGISTRADO", "DOCUMENTACION_PENDIENTE",
                                    "EN_VERIFICACION", "RECHAZADO", "CANCELADO", ""])
def test_rn01_vendedor_no_activo(estado):
    with pytest.raises(VendedorNoActivo) as e:
        Producto.validar_vendedor(estado)
    assert e.value.mensaje == "El vendedor no está activo y no puede publicar productos"


def test_rn09_vendedor_suspendido():
    with pytest.raises(VendedorSuspendido) as e:
        Producto.validar_vendedor("SUSPENDIDO")
    assert e.value.mensaje == (
        "El vendedor está suspendido y no puede publicar ni editar productos")


# ── RN-05: categoría existente y activa ───────────────────────
def test_rn05_categoria_no_valida():
    with pytest.raises(CategoriaProductoNoValida) as e:
        Producto.validar_categoria(False)
    assert e.value.mensaje == "La categoría indicada no existe o está inactiva"


def test_rn05_categoria_valida():
    Producto.validar_categoria(True)


# ── Dueño del producto y desactivación ────────────────────────
def test_solo_el_dueno_puede_modificar():
    producto(vendedor_id=310).validar_propietario(310)
    with pytest.raises(ProductoAjeno) as e:
        producto(vendedor_id=310).validar_propietario(311)
    assert e.value.mensaje == "No tiene permisos sobre este producto"


def test_desactivar_conserva_los_datos():
    p = producto()
    p.desactivar()
    assert p.estado == EstadoProducto.INACTIVO
    assert p.nombre == "Camiseta de algodón"


# ── Precio en el JSON de salida ───────────────────────────────
def test_precio_se_muestra_como_numero():
    assert _precio_a_json(Decimal("45000.00")) == 45000
    assert isinstance(_precio_a_json(Decimal("45000.00")), int)
    assert _precio_a_json(Decimal("45000.50")) == 45000.5
    datos = ProductoResponse(**producto().to_response()).model_dump(mode="json")
    assert datos["precio_base"] == 45000


# ── Qué vendedor es el usuario (ConsultaEstadoVendedor._elegir) ─
def vendedor(id, estado, activo=False):
    return Vendedor(id=id, propietario_sub="u", tipo_documento_id=1,
                    numero_documento="900123456-7", razon_social="X", correo="x@x.co",
                    telefono="1", ciudad_id=1, direccion="d", estado_onboarding=estado,
                    activo=activo)


def test_elegir_prefiere_el_vendedor_activo():
    solicitudes = [vendedor(1, EstadoOnboarding.APROBADO, activo=True),
                   vendedor(2, EstadoOnboarding.REGISTRADO)]
    assert ConsultaEstadoVendedor._elegir(solicitudes).id == 1


def test_elegir_sin_activo_toma_la_mas_reciente_no_cancelada():
    solicitudes = [vendedor(1, EstadoOnboarding.REGISTRADO),
                   vendedor(2, EstadoOnboarding.CANCELADO)]
    assert ConsultaEstadoVendedor._elegir(solicitudes).id == 1


def test_elegir_sin_solicitudes():
    assert ConsultaEstadoVendedor._elegir([]) is None
