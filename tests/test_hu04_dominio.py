# HU-04 — pruebas unitarias de publicación e idempotencia

import pytest

from app.domain.exceptions.ubicacion import PadreNoPublicado, UbicacionInactiva
from app.domain.models.dato_geografico import DatoGeografico, EstadoUbicacion, TipoUbicacion


def test_pais_se_publica_sin_padre():
    pais = DatoGeografico(1, TipoUbicacion.PAIS, "Colombia", "CO", None)
    pais.publicar()
    assert pais.publicada is True


def test_ciudad_requiere_padre_publicado():
    departamento = DatoGeografico(68, TipoUbicacion.DEPARTAMENTO, "Santander", "68", 1)
    ciudad = DatoGeografico(1203, TipoUbicacion.CIUDAD, "Bucaramanga", "68001", 68)
    with pytest.raises(PadreNoPublicado):
        ciudad.publicar(departamento)


def test_ciudad_se_publica_con_padre_publicado():
    departamento = DatoGeografico(68, TipoUbicacion.DEPARTAMENTO, "Santander", "68", 1,
                                  publicada=True)
    ciudad = DatoGeografico(1203, TipoUbicacion.CIUDAD, "Bucaramanga", "68001", 68)
    ciudad.publicar(departamento)
    assert ciudad.publicada is True


def test_publicacion_es_idempotente():
    pais = DatoGeografico(1, TipoUbicacion.PAIS, "Colombia", "CO", None, publicada=True)
    pais.publicar()
    assert pais.publicada is True


def test_ubicacion_inactiva_no_se_publica():
    pais = DatoGeografico(1, TipoUbicacion.PAIS, "Colombia", "CO", None,
                          estado=EstadoUbicacion.INACTIVO)
    with pytest.raises(UbicacionInactiva):
        pais.publicar()
    assert pais.publicada is False
