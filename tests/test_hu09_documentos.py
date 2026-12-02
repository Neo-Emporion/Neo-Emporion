# HU-09 Cargar y validar documentación legal contra el RUES
# Al menos un test por caso de prueba de la HU (Casos 1 a 10); los nombres test_casoN_*
# son el caso de la HU o una variante de él. Al final van pruebas adicionales.

from app.api.dependencies.seguridad import MENSAJE_401, MENSAJE_403
from app.core.autenticacion import ROL_COMPRADOR, crear_token
from app.domain.exceptions.documento import (
    CargaDocumentosNoPermitida,
    ErrorAccesoDatosDocumento,
)
from datetime import date, datetime, timezone

import pytest

from app.domain.models.documento_legal import (
    TAMANO_MAXIMO_BYTES,
    ArchivoRecibido,
    DocumentoLegal,
    TipoDocumentoLegal,
)
from app.domain.models.validacion_rues import ResultadoValidacion, ValidacionRues
from app.domain.models.vendedor import EstadoOnboarding

URL = "/api/v1/vendedores"
PDF = b"%PDF-1.4\n% documento de prueba\n%%EOF"

MSG_CARGA = "Documentación cargada exitosamente"
MSG_VIGENTE = "Validación contra el RUES exitosa"
MSG_NO_VIGENTE = "El registro mercantil no se encuentra vigente"
MSG_INCONSISTENTE = "La razón social no coincide con la registrada en el RUES"
MSG_RUES_CAIDO = "No fue posible consultar el RUES. La validación queda pendiente"
MSG_FORMATO = "Los documentos deben cargarse en formato PDF"
MSG_TAMANO = "El archivo supera el tamaño máximo permitido de 5 MB"
MSG_FALTANTE = "Debe cargar el certificado de Cámara de Comercio y el documento del NIT"
MSG_ESTADO_CARGA = "La solicitud no admite carga de documentos en su estado actual"
MSG_ESTADO_VALIDAR = "La solicitud no admite validación en su estado actual"
MSG_NO_EXISTE = "La solicitud de vendedor no existe"
MSG_FALLA_BD = "No fue posible procesar la documentación legal"

# NIT del RUES simulado (app/services/consulta_rues.py)
NIT_VIGENTE = "900123456-7"
NIT_NO_VIGENTE = "800987654-3"
NIT_RUES_CAIDO = "999999999-9"
NIT_SIN_REGISTRO = "901000000-1"


def headers_usuario(sujeto="usuario-1"):
    token, _ = crear_token(sujeto, ROL_COMPRADOR)
    return {"Authorization": f"Bearer {token}"}


def registrar(client, datos, numero=NIT_VIGENTE,
              razon_social="Distribuidora Andina S.A.S.", sujeto="usuario-1"):
    response = client.post(URL, json={
        "tipo_documento_id": datos["tipo_documento_id"],
        "numero_documento": numero,
        "razon_social": razon_social,
        "correo": "contacto@andina.com",
        "telefono": "6071234567",
        "ciudad_id": datos["ciudad_id"],
        "direccion": "Calle 45 # 12-34",
    }, headers=headers_usuario(sujeto))
    assert response.status_code == 201
    return response.json()["data"]["id"]


def archivos(certificado=("certificado.pdf", PDF), nit=("nit.pdf", PDF)):
    partes = {}
    if certificado is not None:
        partes["certificado_camara_comercio"] = (*certificado, "application/pdf")
    if nit is not None:
        partes["documento_nit"] = (*nit, "application/pdf")
    return partes


def cargar(client, vendedor_id, sujeto="usuario-1", **kwargs):
    return client.post(f"{URL}/{vendedor_id}/documentos",
                       files=archivos(**kwargs), headers=headers_usuario(sujeto))


def cargar_ok(client, vendedor_id):
    """Carga válida usada como precondición; falla aquí si la carga se rompe."""
    response = cargar(client, vendedor_id)
    assert response.status_code == 201
    return response


def validar(client, vendedor_id, sujeto="usuario-1"):
    return client.post(f"{URL}/{vendedor_id}/documentos/validar",
                       headers=headers_usuario(sujeto))


def estado(client, vendedor_id):
    return client.get(f"{URL}/{vendedor_id}/onboarding",
                      headers=headers_usuario()).json()["data"]["estado_onboarding"]


def assert_error(response, codigo, mensaje):
    assert response.status_code == codigo
    assert response.json() == {"mensaje": mensaje, "data": None, "success": False}


# ✅ Caso 1
def test_caso1_cargar_documentacion_valida(client_documentos, datos_vendedor_validos,
                                           repo_documentos):
    vendedor_id = registrar(client_documentos, datos_vendedor_validos)

    response = cargar(client_documentos, vendedor_id)

    assert response.status_code == 201
    assert response.json() == {
        "mensaje": MSG_CARGA,
        "data": {
            "id": vendedor_id,
            "estado_onboarding": "EN_VERIFICACION",
            "documentos": ["certificado_camara_comercio", "documento_nit"],
        },
        "success": True,
    }
    assert estado(client_documentos, vendedor_id) == "EN_VERIFICACION"
    guardados = repo_documentos.listar_documentos(vendedor_id)
    assert [d.contenido for d in guardados] == [PDF, PDF]


def test_caso1_se_permite_cargar_en_documentacion_pendiente(
    client_documentos, datos_vendedor_validos, repo_vendedores
):
    vendedor_id = registrar(client_documentos, datos_vendedor_validos)
    vendedor = repo_vendedores.obtener_por_id(vendedor_id)
    vendedor.estado_onboarding = EstadoOnboarding.DOCUMENTACION_PENDIENTE
    repo_vendedores.guardar(vendedor)

    response = cargar(client_documentos, vendedor_id)

    assert response.status_code == 201
    assert response.json()["data"]["estado_onboarding"] == "EN_VERIFICACION"


# ✅ Caso 2
def test_caso2_validacion_con_registro_vigente(client_documentos, datos_vendedor_validos,
                                               repo_documentos):
    vendedor_id = registrar(client_documentos, datos_vendedor_validos)
    cargar_ok(client_documentos, vendedor_id)

    response = validar(client_documentos, vendedor_id)

    assert response.status_code == 200
    assert response.json() == {
        "mensaje": MSG_VIGENTE,
        "data": {
            "id": vendedor_id,
            "resultado_validacion": "VIGENTE",
            "razon_social_rues": "Distribuidora Andina S.A.S.",
            "fecha_vigencia": "2027-03-31",
        },
        "success": True,
    }
    # El resultado queda registrado con su fecha y los datos del RUES
    [registro] = repo_documentos.listar_validaciones(vendedor_id)
    assert registro.resultado == ResultadoValidacion.VIGENTE
    assert registro.fecha_validacion is not None
    assert registro.estado_registro_rues == "VIGENTE"
    assert registro.razon_social_rues == "Distribuidora Andina S.A.S."
    assert registro.fecha_vigencia == date(2027, 3, 31)


# ❌ Caso 3
def test_caso3_archivo_exe_no_permitido(client_documentos, datos_vendedor_validos):
    vendedor_id = registrar(client_documentos, datos_vendedor_validos)

    response = cargar(client_documentos, vendedor_id,
                      nit=("nit.exe", b"MZ\x90\x00 ejecutable"))

    assert_error(response, 400, MSG_FORMATO)
    assert estado(client_documentos, vendedor_id) == "REGISTRADO"


def test_caso3_imagen_no_permitida(client_documentos, datos_vendedor_validos):
    vendedor_id = registrar(client_documentos, datos_vendedor_validos)

    response = cargar(client_documentos, vendedor_id,
                      certificado=("certificado.png", b"\x89PNG\r\n\x1a\n imagen"))

    assert_error(response, 400, MSG_FORMATO)


def test_caso3_exe_renombrado_a_pdf_no_permitido(client_documentos, datos_vendedor_validos):
    vendedor_id = registrar(client_documentos, datos_vendedor_validos)

    response = cargar(client_documentos, vendedor_id,
                      nit=("nit.pdf", b"MZ\x90\x00 ejecutable"))

    assert_error(response, 400, MSG_FORMATO)


# ❌ Caso 4
def test_caso4_archivo_supera_5mb(client_documentos, datos_vendedor_validos):
    vendedor_id = registrar(client_documentos, datos_vendedor_validos)
    grande = PDF + b"0" * TAMANO_MAXIMO_BYTES

    response = cargar(client_documentos, vendedor_id, certificado=("certificado.pdf", grande))

    assert_error(response, 400, MSG_TAMANO)
    assert estado(client_documentos, vendedor_id) == "REGISTRADO"


def test_caso4_archivo_de_exactamente_5mb_se_acepta(client_documentos, datos_vendedor_validos):
    vendedor_id = registrar(client_documentos, datos_vendedor_validos)
    justo = PDF + b"0" * (TAMANO_MAXIMO_BYTES - len(PDF))

    response = cargar(client_documentos, vendedor_id, certificado=("certificado.pdf", justo))

    assert response.status_code == 201


# ❌ Caso 5
def test_caso5_falta_documento_nit(client_documentos, datos_vendedor_validos):
    vendedor_id = registrar(client_documentos, datos_vendedor_validos)

    response = cargar(client_documentos, vendedor_id, nit=None)

    assert_error(response, 400, MSG_FALTANTE)
    assert estado(client_documentos, vendedor_id) == "REGISTRADO"


def test_caso5_sin_ningun_documento(client_documentos, datos_vendedor_validos):
    vendedor_id = registrar(client_documentos, datos_vendedor_validos)

    response = cargar(client_documentos, vendedor_id, certificado=None, nit=None)

    assert_error(response, 400, MSG_FALTANTE)


def test_caso5_campo_vacio_cuenta_como_faltante(client_documentos, datos_vendedor_validos):
    # Swagger envía el campo vacío cuando no se elige un archivo
    vendedor_id = registrar(client_documentos, datos_vendedor_validos)

    response = client_documentos.post(
        f"{URL}/{vendedor_id}/documentos",
        files={"certificado_camara_comercio": ("certificado.pdf", PDF, "application/pdf")},
        data={"documento_nit": ""},
        headers=headers_usuario(),
    )

    assert_error(response, 400, MSG_FALTANTE)


# ❌ Caso 6
def test_caso6_registro_mercantil_no_vigente(client_documentos, datos_vendedor_validos,
                                             repo_documentos):
    vendedor_id = registrar(client_documentos, datos_vendedor_validos, numero=NIT_NO_VIGENTE,
                            razon_social="Comercializadora del Oriente S.A.S.")
    cargar_ok(client_documentos, vendedor_id)

    response = validar(client_documentos, vendedor_id)

    assert response.status_code == 200
    assert response.json() == {
        "mensaje": MSG_NO_VIGENTE,
        "data": {"id": vendedor_id, "resultado_validacion": "NO_VIGENTE",
                 "fecha_vigencia": "2026-03-31"},
        "success": False,
    }
    # RN-07: queda registrado NO_VIGENTE para que HU-10 impida la aprobación
    assert repo_documentos.ultima_validacion(vendedor_id).resultado == (
        ResultadoValidacion.NO_VIGENTE)
    assert estado(client_documentos, vendedor_id) == "EN_VERIFICACION"


def test_caso6_nit_sin_registro_en_el_rues(client_documentos, datos_vendedor_validos):
    vendedor_id = registrar(client_documentos, datos_vendedor_validos, numero=NIT_SIN_REGISTRO)
    cargar_ok(client_documentos, vendedor_id)

    response = validar(client_documentos, vendedor_id)

    assert response.status_code == 200
    assert response.json() == {
        "mensaje": MSG_NO_VIGENTE,
        "data": {"id": vendedor_id, "resultado_validacion": "NO_VIGENTE",
                 "fecha_vigencia": None},
        "success": False,
    }


# ❌ Caso 7
def test_caso7_razon_social_no_coincide(client_documentos, datos_vendedor_validos):
    vendedor_id = registrar(client_documentos, datos_vendedor_validos,
                            razon_social="Andina Distribuciones Ltda.")
    cargar_ok(client_documentos, vendedor_id)

    response = validar(client_documentos, vendedor_id)

    assert response.status_code == 200
    assert response.json() == {
        "mensaje": MSG_INCONSISTENTE,
        "data": {
            "id": vendedor_id,
            "resultado_validacion": "INCONSISTENTE",
            "razon_social_rues": "Distribuidora Andina S.A.S.",
            "fecha_vigencia": "2027-03-31",
        },
        "success": False,
    }


# ❌ Caso 8
def test_caso8_rues_no_disponible(client_documentos, datos_vendedor_validos, repo_documentos):
    vendedor_id = registrar(client_documentos, datos_vendedor_validos, numero=NIT_RUES_CAIDO)
    cargar_ok(client_documentos, vendedor_id)

    response = validar(client_documentos, vendedor_id)

    assert response.status_code == 503
    assert response.json() == {
        "mensaje": MSG_RUES_CAIDO,
        "data": {"id": vendedor_id, "resultado_validacion": "PENDIENTE"},
        "success": False,
    }
    # No se rechaza: sigue EN_VERIFICACION y el intento queda registrado
    assert estado(client_documentos, vendedor_id) == "EN_VERIFICACION"
    assert repo_documentos.ultima_validacion(vendedor_id).resultado == (
        ResultadoValidacion.PENDIENTE)
    # Se puede volver a validar, y cada intento se conserva
    assert validar(client_documentos, vendedor_id).status_code == 503
    assert len(repo_documentos.listar_validaciones(vendedor_id)) == 2


# ❌ Caso 9
def test_caso9_cargar_en_solicitud_cancelada(client_documentos, datos_vendedor_validos):
    vendedor_id = registrar(client_documentos, datos_vendedor_validos)
    cancelado = client_documentos.patch(f"{URL}/{vendedor_id}/cancelar-registro",
                                        headers=headers_usuario())
    assert cancelado.status_code == 200

    response = cargar(client_documentos, vendedor_id)

    assert_error(response, 409, MSG_ESTADO_CARGA)


def test_caso9_cargar_en_solicitud_aprobada(client_documentos, datos_vendedor_validos,
                                            repo_vendedores):
    # Hasta HU-10 ningún endpoint aprueba; se fija el estado en la base de prueba.
    vendedor_id = registrar(client_documentos, datos_vendedor_validos)
    vendedor = repo_vendedores.obtener_por_id(vendedor_id)
    vendedor.estado_onboarding = EstadoOnboarding.APROBADO
    repo_vendedores.guardar(vendedor)

    response = cargar(client_documentos, vendedor_id)

    assert_error(response, 409, MSG_ESTADO_CARGA)


def test_caso9_no_se_carga_dos_veces(client_documentos, datos_vendedor_validos):
    vendedor_id = registrar(client_documentos, datos_vendedor_validos)
    cargar_ok(client_documentos, vendedor_id)

    response = cargar(client_documentos, vendedor_id)

    assert_error(response, 409, MSG_ESTADO_CARGA)


# ❌ Caso 10
def test_caso10_cargar_solicitud_ajena(client_documentos, datos_vendedor_validos):
    vendedor_id = registrar(client_documentos, datos_vendedor_validos)

    response = cargar(client_documentos, vendedor_id, sujeto="usuario-2")

    assert_error(response, 403, MENSAJE_403)
    assert estado(client_documentos, vendedor_id) == "REGISTRADO"


def test_caso10_validar_solicitud_ajena(client_documentos, datos_vendedor_validos):
    vendedor_id = registrar(client_documentos, datos_vendedor_validos)
    cargar_ok(client_documentos, vendedor_id)

    response = validar(client_documentos, vendedor_id, sujeto="usuario-2")

    assert_error(response, 403, MENSAJE_403)


def test_caso10_cargar_solicitud_inexistente(client_documentos):
    assert_error(cargar(client_documentos, 9999), 404, MSG_NO_EXISTE)


def test_caso10_validar_solicitud_inexistente(client_documentos):
    assert_error(validar(client_documentos, 9999), 404, MSG_NO_EXISTE)


# Adicionales (no son casos de la HU)
def test_validar_sin_documentos_cargados(client_documentos, datos_vendedor_validos):
    vendedor_id = registrar(client_documentos, datos_vendedor_validos)

    assert_error(validar(client_documentos, vendedor_id), 409, MSG_ESTADO_VALIDAR)


def test_cargar_sin_token(client_documentos):
    response = client_documentos.post(f"{URL}/1/documentos", files=archivos())

    assert_error(response, 401, MENSAJE_401)


def test_validar_sin_token(client_documentos):
    assert_error(client_documentos.post(f"{URL}/1/documentos/validar"), 401, MENSAJE_401)


def test_falla_de_base_de_datos_responde_503(client_documentos, datos_vendedor_validos,
                                             servicio_documento, monkeypatch):
    vendedor_id = registrar(client_documentos, datos_vendedor_validos)

    def fallar(*args, **kwargs):
        raise ErrorAccesoDatosDocumento()

    monkeypatch.setattr(servicio_documento.repo, "guardar_carga", fallar)

    assert_error(cargar(client_documentos, vendedor_id), 503, MSG_FALLA_BD)
    assert estado(client_documentos, vendedor_id) == "REGISTRADO"


def test_falla_de_base_de_datos_al_validar_responde_503(
    client_documentos, datos_vendedor_validos, servicio_documento, monkeypatch
):
    vendedor_id = registrar(client_documentos, datos_vendedor_validos)
    cargar_ok(client_documentos, vendedor_id)

    def fallar(*args, **kwargs):
        raise ErrorAccesoDatosDocumento()

    monkeypatch.setattr(servicio_documento.repo, "registrar_validacion", fallar)

    assert_error(validar(client_documentos, vendedor_id), 503, MSG_FALLA_BD)


def test_carga_no_guarda_nada_si_el_estado_cambio(
    client_documentos, datos_vendedor_validos, repo_documentos, repo_vendedores
):
    # Otra petición canceló la solicitud entre la lectura y el guardado.
    vendedor_id = registrar(client_documentos, datos_vendedor_validos)
    vendedor = repo_vendedores.obtener_por_id(vendedor_id)
    vendedor.cargar_documentacion()
    client_documentos.patch(f"{URL}/{vendedor_id}/cancelar-registro",
                            headers=headers_usuario())
    archivo = ArchivoRecibido("doc.pdf", PDF)
    documentos = DocumentoLegal.desde_archivos(
        vendedor_id, {tipo: archivo for tipo in TipoDocumentoLegal},
        datetime(2026, 12, 1, tzinfo=timezone.utc))

    with pytest.raises(CargaDocumentosNoPermitida):
        repo_documentos.guardar_carga(vendedor, EstadoOnboarding.REGISTRADO, documentos)

    assert repo_documentos.listar_documentos(vendedor_id) == []
    assert estado(client_documentos, vendedor_id) == "CANCELADO"


def test_ultima_validacion_es_la_mas_reciente(
    client_documentos, datos_vendedor_validos, repo_documentos
):
    vendedor_id = registrar(client_documentos, datos_vendedor_validos)
    momento = datetime(2026, 12, 1, tzinfo=timezone.utc)
    repo_documentos.registrar_validacion(ValidacionRues.pendiente(vendedor_id, momento))
    repo_documentos.registrar_validacion(ValidacionRues.desde_rues(
        vendedor_id, None, "Distribuidora Andina S.A.S.", date(2026, 12, 1), momento))

    assert len(repo_documentos.listar_validaciones(vendedor_id)) == 2
    assert repo_documentos.ultima_validacion(vendedor_id).resultado == (
        ResultadoValidacion.NO_VIGENTE)


def test_swagger_documenta_los_endpoints_de_hu09(client_documentos):
    rutas = client_documentos.get("/openapi.json").json()["paths"]
    assert rutas["/api/v1/vendedores/{id}/documentos"]["post"]["summary"].startswith("API-G37")
    assert rutas["/api/v1/vendedores/{id}/documentos/validar"]["post"]["summary"].startswith(
        "API-G38")
