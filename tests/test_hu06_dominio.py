# HU-06 — pruebas unitarias de publicación e idempotencia

import pytest

from app.domain.exceptions.valor import ValorInactivo
from app.domain.models.valor_parametrico import (
    CategoriaValor,
    EstadoValor,
    ValorParametrico,
)


def nuevo_valor():
    return ValorParametrico(31, CategoriaValor.METODO_PAGO, "PSE", "Pago por PSE")


def test_nuevo_valor_no_publicado():
    assert nuevo_valor().publicado is False


def test_publicar_valor_activo():
    valor = nuevo_valor()
    valor.publicar()
    assert valor.publicado is True
    assert valor.estado == EstadoValor.ACTIVO


def test_publicacion_idempotente():
    valor = nuevo_valor()
    valor.publicar()
    valor.publicar()
    assert valor.publicado is True


def test_no_se_puede_publicar_valor_inactivo():
    valor = nuevo_valor()
    valor.desactivar(esta_en_uso=False)
    with pytest.raises(ValorInactivo):
        valor.publicar()
    assert valor.publicado is False
