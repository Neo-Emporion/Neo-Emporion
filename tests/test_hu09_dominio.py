# HU-09 — pruebas unitarias de las validaciones de documentos y de la interpretación
# de la respuesta del RUES (con el simulador del servicio externo).

from datetime import date, datetime, timezone

import pytest

from app.domain.exceptions.documento import (
    CargaDocumentosNoPermitida,
    DocumentoExcedeTamano,
    DocumentosIncompletos,
    FormatoDocumentoNoPermitido,
    RuesNoDisponible,
    ValidacionNoPermitida,
)
from app.domain.interfaces.consulta_rues import EstadoRegistroRues, RespuestaRues
from app.domain.models.documento_legal import (
    TAMANO_MAXIMO_BYTES,
    ArchivoRecibido,
    DocumentoLegal,
    TipoDocumentoLegal,
)
from app.domain.models.validacion_rues import (
    MENSAJES_RESULTADO,
    ResultadoValidacion,
    ValidacionRues,
)
from app.domain.models.vendedor import EstadoOnboarding, Vendedor
from app.services.consulta_rues import ConsultaRuesSimulada

PDF = b"%PDF-1.4 contenido"
HOY = date(2026, 12, 1)
AHORA = datetime(2026, 12, 1, 15, 0, tzinfo=timezone.utc)
RAZON = "Distribuidora Andina S.A.S."
CERT = TipoDocumentoLegal.CERTIFICADO_CAMARA_COMERCIO
NIT = TipoDocumentoLegal.DOCUMENTO_NIT


def pdf(nombre="doc.pdf", contenido=PDF):
    return ArchivoRecibido(nombre=nombre, contenido=contenido)


def vendedor(estado):
    return Vendedor(id=1, propietario_sub="usuario-1", tipo_documento_id=1,
                    numero_documento="900123456-7", razon_social=RAZON,
                    correo="c@andina.com", telefono="607", ciudad_id=1,
                    direccion="Calle 1", estado_onboarding=estado)


def respuesta(estado=EstadoRegistroRues.VIGENTE, razon=RAZON, vigencia=date(2027, 3, 31)):
    return RespuestaRues(estado_registro=estado, razon_social=razon, fecha_vigencia=vigencia)


# ── Validación de archivos ────────────────────────────────────
def test_archivos_validos_crean_los_dos_documentos():
    documentos = DocumentoLegal.desde_archivos(1, {CERT: pdf(), NIT: pdf()}, AHORA)
    assert [d.tipo for d in documentos] == [CERT, NIT]
    assert all(d.fecha_carga == AHORA for d in documentos)


def test_prioridad_faltante_sobre_formato():
    with pytest.raises(DocumentosIncompletos):
        DocumentoLegal.validar_archivos({CERT: pdf("doc.exe", b"MZ"), NIT: None})


def test_prioridad_formato_sobre_tamano():
    grande_exe = pdf("doc.exe", b"MZ" + b"0" * TAMANO_MAXIMO_BYTES)
    with pytest.raises(FormatoDocumentoNoPermitido):
        DocumentoLegal.validar_archivos({CERT: grande_exe, NIT: pdf()})


@pytest.mark.parametrize("faltante", [CERT, NIT])
def test_falta_un_documento(faltante):
    archivos = {CERT: pdf(), NIT: pdf(), faltante: None}
    with pytest.raises(DocumentosIncompletos):
        DocumentoLegal.validar_archivos(archivos)


@pytest.mark.parametrize("archivo", [
    pdf("doc.exe", b"MZ ejecutable"),
    pdf("doc.png", b"\x89PNG imagen"),
    pdf("doc.pdf", b"MZ ejecutable"),   # extensión cambiada
    pdf("doc.exe", PDF),                # contenido PDF con otra extensión
    pdf("doc.pdf", b""),                # archivo vacío
])
def test_formato_no_pdf(archivo):
    with pytest.raises(FormatoDocumentoNoPermitido):
        DocumentoLegal.validar_archivos({CERT: pdf(), NIT: archivo})


def test_extension_pdf_en_mayusculas_es_valida():
    DocumentoLegal.validar_archivos({CERT: pdf("DOC.PDF"), NIT: pdf()})


def test_tamano_maximo():
    justo = PDF + b"0" * (TAMANO_MAXIMO_BYTES - len(PDF))
    DocumentoLegal.validar_archivos({CERT: pdf(contenido=justo), NIT: pdf()})
    with pytest.raises(DocumentoExcedeTamano):
        DocumentoLegal.validar_archivos({CERT: pdf(contenido=justo + b"0"), NIT: pdf()})


# ── Estados del vendedor ──────────────────────────────────────
@pytest.mark.parametrize("estado", [
    EstadoOnboarding.REGISTRADO, EstadoOnboarding.DOCUMENTACION_PENDIENTE])
def test_carga_permitida_pasa_a_en_verificacion(estado):
    v = vendedor(estado)
    v.cargar_documentacion()
    assert v.estado_onboarding == EstadoOnboarding.EN_VERIFICACION


@pytest.mark.parametrize("estado", [
    EstadoOnboarding.EN_VERIFICACION, EstadoOnboarding.APROBADO,
    EstadoOnboarding.RECHAZADO, EstadoOnboarding.CANCELADO])
def test_carga_no_permitida(estado):
    with pytest.raises(CargaDocumentosNoPermitida):
        vendedor(estado).cargar_documentacion()


def test_solo_se_valida_en_verificacion():
    vendedor(EstadoOnboarding.EN_VERIFICACION).validar_puede_validarse()
    with pytest.raises(ValidacionNoPermitida):
        vendedor(EstadoOnboarding.REGISTRADO).validar_puede_validarse()


# ── Interpretación de la respuesta del RUES ───────────────────
def test_vigente_y_misma_razon_social():
    assert ValidacionRues.interpretar(respuesta(), RAZON, HOY) == ResultadoValidacion.VIGENTE


def test_razon_social_ignora_mayusculas_y_espacios():
    resultado = ValidacionRues.interpretar(
        respuesta(), "  distribuidora   ANDINA s.a.s. ", HOY)
    assert resultado == ResultadoValidacion.VIGENTE


def test_razon_social_distinta_es_inconsistente():
    resultado = ValidacionRues.interpretar(respuesta(), "Otra Empresa S.A.S.", HOY)
    assert resultado == ResultadoValidacion.INCONSISTENTE


def test_registro_no_vigente():
    resultado = ValidacionRues.interpretar(
        respuesta(estado=EstadoRegistroRues.NO_VIGENTE), RAZON, HOY)
    assert resultado == ResultadoValidacion.NO_VIGENTE


def test_certificado_vencido_es_no_vigente_rn07():
    resultado = ValidacionRues.interpretar(
        respuesta(vigencia=date(2026, 11, 30)), RAZON, HOY)
    assert resultado == ResultadoValidacion.NO_VIGENTE


def test_vence_hoy_sigue_vigente():
    resultado = ValidacionRues.interpretar(respuesta(vigencia=HOY), RAZON, HOY)
    assert resultado == ResultadoValidacion.VIGENTE


def test_no_vigente_tiene_prioridad_sobre_razon_social():
    resultado = ValidacionRues.interpretar(
        respuesta(estado=EstadoRegistroRues.NO_VIGENTE), "Otra Empresa S.A.S.", HOY)
    assert resultado == ResultadoValidacion.NO_VIGENTE


def test_nit_sin_registro_es_no_vigente():
    assert ValidacionRues.interpretar(None, RAZON, HOY) == ResultadoValidacion.NO_VIGENTE


def test_pendiente_no_es_exitosa_y_solo_trae_id_y_resultado():
    validacion = ValidacionRues.pendiente(1, AHORA)
    assert validacion.exitosa is False
    assert validacion.to_response() == {"id": 1, "resultado_validacion": "PENDIENTE"}
    assert validacion.fecha_validacion == AHORA


def test_respuesta_no_vigente_sin_razon_social():
    validacion = ValidacionRues.desde_rues(
        1, respuesta(estado=EstadoRegistroRues.NO_VIGENTE, vigencia=date(2026, 3, 31)),
        RAZON, HOY, AHORA)
    assert validacion.to_response() == {
        "id": 1, "resultado_validacion": "NO_VIGENTE", "fecha_vigencia": date(2026, 3, 31)}


def test_todo_resultado_tiene_su_mensaje():
    assert set(MENSAJES_RESULTADO) == set(ResultadoValidacion)


def test_puntuacion_distinta_es_inconsistente():
    resultado = ValidacionRues.interpretar(respuesta(), "Distribuidora Andina SAS", HOY)
    assert resultado == ResultadoValidacion.INCONSISTENTE


# ── RN-07 al aprobar (para HU-10) ─────────────────────────────
def test_vigente_al_revisa_la_fecha_de_aprobacion():
    validacion = ValidacionRues.desde_rues(1, respuesta(), RAZON, HOY, AHORA)
    assert validacion.vigente_al(date(2027, 3, 31)) is True
    assert validacion.vigente_al(date(2027, 4, 1)) is False


@pytest.mark.parametrize("validacion", [
    ValidacionRues.pendiente(1, AHORA),
    ValidacionRues.desde_rues(1, None, RAZON, HOY, AHORA),
    ValidacionRues.desde_rues(1, respuesta(), "Otra Empresa S.A.S.", HOY, AHORA),
])
def test_solo_vigente_permite_aprobar(validacion):
    assert validacion.vigente_al(HOY) is False


# ── Simulador del RUES ────────────────────────────────────────
def test_simulador_responde_por_nit():
    rues = ConsultaRuesSimulada()
    assert rues.consultar("900123456-7").estado_registro == EstadoRegistroRues.VIGENTE
    assert rues.consultar("800987654-3").estado_registro == "NO_VIGENTE"
    assert rues.consultar("123") is None
    with pytest.raises(RuesNoDisponible):
        rues.consultar("999999999-9")


def test_simulador_no_comparte_sus_registros():
    rues = ConsultaRuesSimulada()
    del rues.registros["900123456-7"]
    assert ConsultaRuesSimulada().consultar("900123456-7") is not None


@pytest.mark.parametrize("estado", [
    EstadoOnboarding.REGISTRADO, EstadoOnboarding.DOCUMENTACION_PENDIENTE,
    EstadoOnboarding.APROBADO, EstadoOnboarding.RECHAZADO, EstadoOnboarding.CANCELADO])
def test_validacion_no_permitida_fuera_de_en_verificacion(estado):
    with pytest.raises(ValidacionNoPermitida):
        vendedor(estado).validar_puede_validarse()
