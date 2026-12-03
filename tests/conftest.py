# Configuración compartida de las pruebas.
# Cada prueba usa una base SQLite EN MEMORIA nueva (datos limpios) y una
# consulta de direcciones simulada que se puede ajustar por prueba.
# Como en la guía el router crea su `service` una sola vez, aquí se
# reemplaza ese `service` por uno conectado a la base de prueba.

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.api.routers import ubicacion_router
from app.core.database import crear_engine, crear_tablas
from app.domain.interfaces.consulta_direcciones import IConsultaDirecciones
from app.repositories.ubicacion_repository import UbicacionRepository
from app.services.ubicacion_service import UbicacionService
from app.api.routers import tipo_documento_router
from app.domain.interfaces.consulta_uso_tipo_documento import IConsultaUsoTipoDocumento
from app.repositories.tipo_documento_repository import TipoDocumentoRepository
from app.services.tipo_documento_service import TipoDocumentoService
from main import app

URL = "/api/v1/parametrizacion/ubicaciones"
ADMIN = {"Authorization": "Bearer token-administrador"}
COMPRADOR = {"Authorization": "Bearer token-comprador"}


class DireccionesSimuladas(IConsultaDirecciones):
    """Reemplaza la consulta real de direcciones (HU-15 aún no existe)."""

    def __init__(self):
        self.ubicaciones_con_direcciones: set[int] = set()

    def tiene_direcciones_activas(self, ubicacion_id: int) -> bool:
        return ubicacion_id in self.ubicaciones_con_direcciones


class UsoTipoDocumentoSimulado(IConsultaUsoTipoDocumento):
    """Reemplaza la consulta real hasta que existan compradores y vendedores."""

    def __init__(self):
        self.tipos_en_uso: set[int] = set()

    def tiene_compradores_o_vendedores_activos(
        self, tipo_documento_id: int
    ) -> bool:
        return tipo_documento_id in self.tipos_en_uso


@pytest.fixture
def repo():
    """Repositorio sobre una base SQLite en memoria nueva para cada prueba."""
    motor = crear_engine("sqlite:///:memory:")
    crear_tablas(motor)
    yield UbicacionRepository(sessionmaker(bind=motor, expire_on_commit=False))
    motor.dispose()


@pytest.fixture
def direcciones():
    return DireccionesSimuladas()


@pytest.fixture
def client(repo, direcciones, monkeypatch):
    monkeypatch.setattr(ubicacion_router, "service", UbicacionService(repo, direcciones))
    return TestClient(app)


@pytest.fixture
def repo_tipo_documento():
    motor = crear_engine("sqlite:///:memory:")
    crear_tablas(motor)
    yield TipoDocumentoRepository(
        sessionmaker(bind=motor, expire_on_commit=False)
    )
    motor.dispose()


@pytest.fixture
def uso_tipo_documento():
    return UsoTipoDocumentoSimulado()


@pytest.fixture
def servicio_tipo_documento(repo_tipo_documento, uso_tipo_documento):
    return TipoDocumentoService(repo_tipo_documento, uso_tipo_documento)


@pytest.fixture
def client_tipo_documento(
    repo_tipo_documento,
    uso_tipo_documento,
    monkeypatch,
):
    servicio = TipoDocumentoService(repo_tipo_documento, uso_tipo_documento)
    monkeypatch.setattr(tipo_documento_router, "service", servicio)
    return TestClient(app)


def crear(client, tipo, nombre, codigo, padre_id=None):
    """Registra una ubicación como administrador y devuelve la respuesta."""
    cuerpo = {"tipo": tipo, "nombre": nombre, "codigo": codigo}
    if padre_id is not None:
        cuerpo["padre_id"] = padre_id
    return client.post(URL, json=cuerpo, headers=ADMIN)


@pytest.fixture
def colombia_santander(client):
    """Crea el país Colombia y el departamento Santander. Devuelve sus ids."""
    pais = crear(client, "PAIS", "Colombia", "CO").json()["data"]["id"]
    depto = crear(client, "DEPARTAMENTO", "Santander", "68", pais).json()["data"]["id"]
    return pais, depto


# ── HU-03 Catálogos transaccionales ───────────────────────────
from app.api.routers import valor_router  # noqa: E402
from app.domain.interfaces.consulta_uso_valores import IConsultaUsoValores  # noqa: E402
from app.repositories.valor_repository import ValorRepository  # noqa: E402
from app.services.valor_service import ValorService  # noqa: E402

URL_VALORES = "/api/v1/parametrizacion/valores"


class UsoValoresSimulado(IConsultaUsoValores):
    """Reemplaza la consulta real de uso (los módulos consumidores aún no existen)."""

    def __init__(self):
        self.valores_en_uso: set[int] = set()

    def esta_en_uso(self, valor_id: int) -> bool:
        return valor_id in self.valores_en_uso


@pytest.fixture
def repo_valores():
    """Repositorio de valores sobre una base SQLite en memoria nueva para cada prueba."""
    motor = crear_engine("sqlite:///:memory:")
    crear_tablas(motor)
    yield ValorRepository(sessionmaker(bind=motor, expire_on_commit=False))
    motor.dispose()


@pytest.fixture
def uso_valores():
    return UsoValoresSimulado()


@pytest.fixture
def client_valores(repo_valores, uso_valores, monkeypatch):
    monkeypatch.setattr(valor_router, "service", ValorService(repo_valores, uso_valores))
    return TestClient(app)


def crear_valor(client, categoria, codigo, nombre):
    """Registra un valor paramétrico como administrador y devuelve la respuesta."""
    return client.post(URL_VALORES, json={"categoria": categoria, "codigo": codigo,
                                          "nombre": nombre}, headers=ADMIN)


# ── HU-05 Formato de validación de tipo de documento ──────────
from app.api.routers import formato_router  # noqa: E402
from app.domain.interfaces.consulta_registros_tipo_documento import (  # noqa: E402
    IConsultaRegistrosTipoDocumento,
)
from app.repositories.formato_repository import FormatoRepository  # noqa: E402
from app.services.formato_service import FormatoService  # noqa: E402


class RegistrosTipoDocumentoSimulados(IConsultaRegistrosTipoDocumento):
    """Reemplaza la consulta real (compradores HU-07 y vendedores HU-08 aún no existen)."""

    def __init__(self):
        self.tipos_con_registros: set[int] = set()

    def tiene_registros_asociados(self, tipo_documento_id: int) -> bool:
        return tipo_documento_id in self.tipos_con_registros


@pytest.fixture
def sesiones_formato():
    """Una base SQLite en memoria nueva, compartida por tipos de documento y formatos."""
    motor = crear_engine("sqlite:///:memory:")
    crear_tablas(motor)
    yield sessionmaker(bind=motor, expire_on_commit=False)
    motor.dispose()


@pytest.fixture
def tipos_formato(sesiones_formato):
    """Repositorio de tipos de documento (HU-02) sobre la base de la prueba."""
    return TipoDocumentoRepository(sesiones_formato)


@pytest.fixture
def repo_formatos(sesiones_formato):
    return FormatoRepository(sesiones_formato)


@pytest.fixture
def registros_tipo_documento():
    return RegistrosTipoDocumentoSimulados()


@pytest.fixture
def client_formato(repo_formatos, tipos_formato, registros_tipo_documento, monkeypatch):
    monkeypatch.setattr(formato_router, "service",
                        FormatoService(repo_formatos, tipos_formato, registros_tipo_documento))
    return TestClient(app)


# ── HU-07 Registrar e iniciar sesión como comprador ───────────
from app.api.routers import comprador_router  # noqa: E402
from app.core import autenticacion  # noqa: E402
from app.repositories.comprador_repository import CompradorRepository  # noqa: E402
from app.services.comprador_service import CompradorService  # noqa: E402
from app.services.consulta_tipos_documento import ConsultaTiposDocumento  # noqa: E402
from app.domain.models.formato_validacion import FormatoValidacion  # noqa: E402
from app.domain.models.dato_geografico import (  # noqa: E402
    EstadoUbicacion,
    TipoUbicacion,
)
from app.repositories.vendedor_repository import VendedorRepository  # noqa: E402
from app.services.consulta_ubicaciones import ConsultaUbicaciones  # noqa: E402
from app.services.vendedor_service import VendedorService  # noqa: E402
from app.api.routers import vendedor_router  # noqa: E402


@pytest.fixture(autouse=True)
def cifrado_rapido(monkeypatch):
    """Cifrar con 600 000 vueltas tarda casi medio segundo. En las pruebas se usan
    menos vueltas para que la suite sea rápida (el algoritmo es el mismo)."""
    monkeypatch.setattr(autenticacion, "ITERACIONES", 1_000)


@pytest.fixture
def sesiones_comprador():
    """Una base SQLite en memoria nueva, compartida por tipos, formatos y compradores."""
    motor = crear_engine("sqlite:///:memory:")
    crear_tablas(motor)
    yield sessionmaker(bind=motor, expire_on_commit=False)
    motor.dispose()


@pytest.fixture
def tipos_comprador(sesiones_comprador):
    """Repositorio de tipos de documento (HU-02) sobre la base de la prueba."""
    return TipoDocumentoRepository(sesiones_comprador)


@pytest.fixture
def formatos_comprador(sesiones_comprador):
    """Repositorio de formatos (HU-05) sobre la base de la prueba."""
    return FormatoRepository(sesiones_comprador)


@pytest.fixture
def repo_compradores(sesiones_comprador):
    return CompradorRepository(sesiones_comprador)


@pytest.fixture
def client_comprador(repo_compradores, tipos_comprador, formatos_comprador, monkeypatch):
    consulta = ConsultaTiposDocumento(tipos_comprador, formatos_comprador)
    monkeypatch.setattr(comprador_router, "service", CompradorService(repo_compradores, consulta))
    return TestClient(app)


# ── HU-08 Onboarding del vendedor ────────────────────────────
@pytest.fixture
def sesiones_vendedor():
    """Una base en memoria compartida por Parametrización y Vendedores."""
    motor = crear_engine("sqlite:///:memory:")
    crear_tablas(motor)
    yield sessionmaker(bind=motor, expire_on_commit=False)
    motor.dispose()


@pytest.fixture
def tipos_vendedor(sesiones_vendedor):
    return TipoDocumentoRepository(sesiones_vendedor)


@pytest.fixture
def formatos_vendedor(sesiones_vendedor):
    return FormatoRepository(sesiones_vendedor)


@pytest.fixture
def ubicaciones_vendedor(sesiones_vendedor):
    return UbicacionRepository(sesiones_vendedor)


@pytest.fixture
def repo_vendedores(sesiones_vendedor):
    return VendedorRepository(sesiones_vendedor)


@pytest.fixture
def servicio_vendedor(
    repo_vendedores,
    tipos_vendedor,
    formatos_vendedor,
    ubicaciones_vendedor,
):
    tipos = ConsultaTiposDocumento(tipos_vendedor, formatos_vendedor)
    ubicaciones = ConsultaUbicaciones(ubicaciones_vendedor)
    return VendedorService(repo_vendedores, tipos, ubicaciones)


@pytest.fixture
def client_vendedores(servicio_vendedor, monkeypatch):
    monkeypatch.setattr(vendedor_router, "service", servicio_vendedor)
    return TestClient(app)


@pytest.fixture
def datos_vendedor_validos(tipos_vendedor, formatos_vendedor, ubicaciones_vendedor):
    tipo = tipos_vendedor.crear("NIT", "Número de Identificación Tributaria", None)
    formato = FormatoValidacion.crear(
        tipo_documento_id=tipo.id,
        patron=r"^[0-9]{9}-[0-9]$",
        longitud_min=11,
        longitud_max=11,
        ejemplo="900123456-7",
    )
    formatos_vendedor.guardar(formato)
    ciudad = ubicaciones_vendedor.crear(
        tipo=TipoUbicacion.CIUDAD,
        nombre="Bucaramanga",
        codigo="68001",
        padre_id=None,
    )
    ciudad.publicada = True
    ciudad.estado = EstadoUbicacion.ACTIVO
    ubicaciones_vendedor.guardar(ciudad)
    return {"tipo_documento_id": tipo.id, "ciudad_id": ciudad.id}


# ── HU-09 Documentación legal y validación contra el RUES ────
from datetime import date, datetime, timezone  # noqa: E402

from app.api.routers import documento_router  # noqa: E402
from app.repositories.documento_repository import DocumentoRepository  # noqa: E402
from app.services.consulta_rues import ConsultaRuesSimulada  # noqa: E402
from app.services.documento_service import DocumentoService  # noqa: E402
from app.services.verificacion_service import VerificacionService  # noqa: E402

# Fecha fija para que la vigencia del RUES simulado no dependa del día de la prueba.
HOY_PRUEBAS = date(2026, 12, 1)


@pytest.fixture
def repo_documentos(sesiones_vendedor):
    return DocumentoRepository(sesiones_vendedor)


@pytest.fixture
def servicio_documento(repo_documentos, repo_vendedores):
    return DocumentoService(
        repo_documentos, repo_vendedores, ConsultaRuesSimulada(), hoy=lambda: HOY_PRUEBAS
    )


@pytest.fixture
def client_documentos(client_vendedores, servicio_documento, monkeypatch):
    """Cliente con HU-08 (registrar/cancelar vendedor) y HU-09 sobre la misma base."""
    monkeypatch.setattr(documento_router, "service", servicio_documento)
    return client_vendedores


# ── HU-10 Decisión de verificación del vendedor ───────────────
@pytest.fixture
def servicio_verificacion(repo_vendedores, repo_documentos):
    return VerificacionService(
        repo_vendedores,
        repo_documentos,
        hoy=lambda: HOY_PRUEBAS,
        ahora=lambda: datetime(2026, 12, 1, 15, 10, tzinfo=timezone.utc),
    )


@pytest.fixture
def client_verificacion(servicio_verificacion, monkeypatch):
    monkeypatch.setattr(
        vendedor_router, "verificacion_service", servicio_verificacion
    )
    return TestClient(app)


# ── HU-11 Categorías del catálogo ─────────────────────────────
from app.api.routers import categoria_router  # noqa: E402
from app.domain.interfaces.consulta_productos_categoria import (  # noqa: E402
    IConsultaProductosCategoria,
)
from app.repositories.categoria_repository import CategoriaRepository  # noqa: E402
from app.services.categoria_service import CategoriaService  # noqa: E402

URL_CATEGORIAS = "/api/v1/catalogo/categorias"


class ProductosCategoriaSimulados(IConsultaProductosCategoria):
    """Reemplaza la consulta de productos para simular el Caso 8 sin crear productos
    (la conexión real con HU-13 se prueba en test_hu13_productos.py)."""

    def __init__(self):
        self.categorias_con_productos: set[int] = set()

    def tiene_productos(self, categoria_id: int) -> bool:
        return categoria_id in self.categorias_con_productos


@pytest.fixture
def repo_categorias():
    """Repositorio de categorías sobre una base SQLite en memoria nueva."""
    motor = crear_engine("sqlite:///:memory:")
    crear_tablas(motor)
    yield CategoriaRepository(sessionmaker(bind=motor, expire_on_commit=False))
    motor.dispose()


@pytest.fixture
def productos_categoria():
    return ProductosCategoriaSimulados()


@pytest.fixture
def client_categorias(repo_categorias, productos_categoria, monkeypatch):
    monkeypatch.setattr(categoria_router, "service",
                        CategoriaService(repo_categorias, productos_categoria))
    return TestClient(app)


def crear_categoria(client, nombre, padre_id=None):
    """Registra una categoría como administrador y devuelve la respuesta."""
    cuerpo = {"nombre": nombre}
    if padre_id is not None:
        cuerpo["padre_id"] = padre_id
    return client.post(URL_CATEGORIAS, json=cuerpo, headers=ADMIN)


# ── HU-13 Productos del catálogo ──────────────────────────────
from app.api.routers import producto_router  # noqa: E402
from app.core.autenticacion import ROL_COMPRADOR, crear_token  # noqa: E402
from app.domain.models.vendedor import EstadoOnboarding, Vendedor  # noqa: E402
from app.repositories.producto_repository import ProductoRepository  # noqa: E402
from app.services.consulta_estado_vendedor import ConsultaEstadoVendedor  # noqa: E402
from app.services.consulta_productos_categoria import (  # noqa: E402
    ConsultaProductosCategoria,
)
from app.services.producto_service import ProductoService  # noqa: E402

URL_PRODUCTOS = "/api/v1/catalogo/productos"


@pytest.fixture
def sesiones_producto():
    """Una base en memoria compartida por categorías, vendedores y productos."""
    motor = crear_engine("sqlite:///:memory:")
    crear_tablas(motor)
    yield sessionmaker(bind=motor, expire_on_commit=False)
    motor.dispose()


@pytest.fixture
def repo_productos(sesiones_producto):
    return ProductoRepository(sesiones_producto)


@pytest.fixture
def categorias_producto(sesiones_producto):
    return CategoriaRepository(sesiones_producto)


@pytest.fixture
def vendedores_producto(sesiones_producto):
    return VendedorRepository(sesiones_producto)


@pytest.fixture
def estado_vendedor_real(vendedores_producto, sesiones_producto):
    """API-I07 real (HU-10) sobre la base de la prueba."""
    verificacion = VerificacionService(vendedores_producto,
                                       DocumentoRepository(sesiones_producto))
    return ConsultaEstadoVendedor(vendedores_producto, verificacion)


@pytest.fixture
def client_productos(repo_productos, categorias_producto, estado_vendedor_real,
                     monkeypatch):
    """Cliente con HU-13 y HU-11 (categorías con RN-04 real) sobre la misma base."""
    monkeypatch.setattr(producto_router, "service", ProductoService(
        repo_productos, categorias_producto, estado_vendedor_real))
    monkeypatch.setattr(categoria_router, "service", CategoriaService(
        categorias_producto, ConsultaProductosCategoria(repo_productos)))
    return TestClient(app)


def crear_vendedor_producto(repo, propietario_sub, numero="900123456-7",
                            estado=EstadoOnboarding.APROBADO):
    """Guarda un vendedor en el estado indicado (APROBADO queda ACTIVO, como en HU-10)."""
    return repo.crear(Vendedor(
        id=None, propietario_sub=propietario_sub, tipo_documento_id=1,
        numero_documento=numero, razon_social="Distribuidora Andina S.A.S.",
        correo="contacto@andina.com", telefono="6071234567", ciudad_id=1203,
        direccion="Calle 45 # 12-34", estado_onboarding=estado,
        activo=estado == EstadoOnboarding.APROBADO))


def token_usuario(sujeto):
    """Encabezado con el JWT (HU-07) del usuario `sujeto`."""
    token, _ = crear_token(sujeto, ROL_COMPRADOR)
    return {"Authorization": f"Bearer {token}"}
