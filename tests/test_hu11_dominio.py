# HU-11 — pruebas unitarias de las reglas de dominio (padre, ciclos, RN-04 y árbol).

import pytest

from app.domain.exceptions.categoria import (
    CategoriaConProductos,
    CategoriaConSubcategorias,
    CicloCategoria,
    PadreCategoriaNoExiste,
)
from app.domain.models.categoria import Categoria, EstadoCategoria


def categoria(id, nombre="X", padre_id=None):
    return Categoria(id=id, nombre=nombre, padre_id=padre_id)


# ── Padre ─────────────────────────────────────────────────────
def test_sin_padre_es_raiz():
    Categoria.validar_padre(None, None)


def test_padre_existente():
    Categoria.validar_padre(5, categoria(5))


def test_padre_inexistente():
    with pytest.raises(PadreCategoriaNoExiste):
        Categoria.validar_padre(99999, None)


# ── Ciclos ────────────────────────────────────────────────────
def test_sin_ciclo_si_no_es_ancestro():
    categoria(1).validar_sin_ciclo([7, 5])


def test_ciclo_si_es_ancestro_del_nuevo_padre():
    with pytest.raises(CicloCategoria):
        categoria(5).validar_sin_ciclo([12, 5])


def test_ciclo_si_es_su_propio_padre():
    with pytest.raises(CicloCategoria):
        categoria(5).validar_sin_ciclo([5])


def test_editar_aplica_cambios():
    c = categoria(12, "Camisetas", 5)
    c.editar("Polos", 7, categoria(7), [7])
    assert (c.nombre, c.padre_id) == ("Polos", 7)


def test_editar_con_ciclo_no_cambia_nada():
    c = categoria(5, "Ropa")
    with pytest.raises(CicloCategoria):
        c.editar("Otra", 12, categoria(12, padre_id=5), [12, 5])
    assert (c.nombre, c.padre_id) == ("Ropa", None)


# ── RN-04 y subcategorías ─────────────────────────────────────
def test_eliminar_sin_productos_ni_subcategorias():
    categoria(12).validar_eliminacion(tiene_productos=False, tiene_subcategorias=False)


def test_rn04_no_eliminar_con_productos():
    with pytest.raises(CategoriaConProductos):
        categoria(12).validar_eliminacion(tiene_productos=True, tiene_subcategorias=False)


def test_no_eliminar_con_subcategorias():
    with pytest.raises(CategoriaConSubcategorias):
        categoria(5).validar_eliminacion(tiene_productos=False, tiene_subcategorias=True)


def test_rn04_tiene_prioridad_sobre_subcategorias():
    with pytest.raises(CategoriaConProductos):
        categoria(5).validar_eliminacion(tiene_productos=True, tiene_subcategorias=True)


# ── Árbol ─────────────────────────────────────────────────────
def test_construir_arbol_anida_hijas():
    arbol = Categoria.construir_arbol([
        categoria(5, "Ropa"), categoria(8, "Hogar"),
        categoria(12, "Camisetas", 5), categoria(20, "Polos", 12),
    ])
    assert arbol == [
        {"id": 5, "nombre": "Ropa", "hijas": [
            {"id": 12, "nombre": "Camisetas", "hijas": [
                {"id": 20, "nombre": "Polos", "hijas": []}]}]},
        {"id": 8, "nombre": "Hogar", "hijas": []},
    ]


def test_hija_cuyo_padre_no_esta_en_la_lista_queda_como_raiz():
    assert Categoria.construir_arbol([categoria(12, "Camisetas", 5)]) == [
        {"id": 12, "nombre": "Camisetas", "hijas": []}]


def test_nueva_categoria_es_activa():
    assert categoria(1).estado == EstadoCategoria.ACTIVA
