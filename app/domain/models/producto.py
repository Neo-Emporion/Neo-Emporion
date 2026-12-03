# ─────────────────────────────────────────────────────────────
# CAPA DOMINIO — HU-13 Gestionar productos del catálogo
# MOD-03 Catálogo de Productos / SUB-07 Gestión de Productos
# Define la entidad Producto, sus schemas y sus reglas de negocio
# (RN-01, RN-02, RN-05, RN-09 y que solo el dueño edite o desactive).
# No importa nada de FastAPI ni de base de datos aquí.
# ─────────────────────────────────────────────────────────────

from decimal import Decimal
from enum import Enum
from typing import Annotated, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer

from app.domain.exceptions.producto import (
    CategoriaProductoNoValida,
    PrecioNoValido,
    ProductoAjeno,
    VendedorNoActivo,
    VendedorSuspendido,
)


class EstadoProducto(str, Enum):
    ACTIVO = "ACTIVO"
    INACTIVO = "INACTIVO"


class FiltroEstadoProducto(str, Enum):
    """Valores del filtro `estado` del listado. Por defecto ACTIVO (la vitrina)."""
    ACTIVO = "ACTIVO"
    INACTIVO = "INACTIVO"
    TODOS = "TODOS"


# Estados que entrega API-I07 y que interesan a las reglas de HU-13
ESTADO_VENDEDOR_ACTIVO = "ACTIVO"
ESTADO_VENDEDOR_SUSPENDIDO = "SUSPENDIDO"

# "Nombre del producto (máx. 120 caracteres)" — tabla de Entradas de la HU
LARGO_MAXIMO_NOMBRE = 120
# Rango de enteros que guarda SQLite. Un id fuera del rango responde 400 (y no 500).
ENTERO_MAXIMO = 2**63 - 1
ENTERO_MINIMO = -(2**63)
# Precio en pesos con hasta 2 decimales y 12 dígitos enteros (hasta 999 999 999 999,99)
DIGITOS_PRECIO = 14
DECIMALES_PRECIO = 2


def _precio_a_json(valor: Decimal) -> Union[int, float]:
    """45000 se muestra como 45000 (como el ejemplo de la HU) y 45000.5 como 45000.5.
    Sin esto, Pydantic mostraría el Decimal como texto: "45000"."""
    return int(valor) if valor == valor.to_integral_value() else float(valor)


# Decimal exacto por dentro; número en el JSON de salida
Precio = Annotated[
    Decimal, PlainSerializer(_precio_a_json, return_type=Union[int, float], when_used="json")
]


# ── Schemas de ENTRADA: registrar (API-G25) y editar (API-G26) ─
class ProductoCreate(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=LARGO_MAXIMO_NOMBRE,
                        description="Nombre del producto (máx. 120 caracteres)")
    descripcion: str = Field(..., min_length=1, description="Descripción del producto")
    # Sin mínimo propio: 0 o un negativo no existen y responden el mensaje del Caso 8
    # (RN-05). Solo se limita al rango de SQLite, para responder 400 y no 500.
    categoria_id: int = Field(..., ge=ENTERO_MINIMO, le=ENTERO_MAXIMO,
                              description="Categoría activa")
    # Sin mínimo: RN-02 la valida la entidad, para responder el mensaje del Caso 7
    precio_base: Decimal = Field(..., max_digits=DIGITOS_PRECIO,
                                 decimal_places=DECIMALES_PRECIO,
                                 description="Precio base en COP; mayor que cero")

    model_config = ConfigDict(
        str_strip_whitespace=True,  # " Camiseta " se guarda como "Camiseta"
        json_schema_extra={"examples": [{
            "nombre": "Camiseta de algodón",
            "descripcion": "Camiseta básica 100% algodón",
            "categoria_id": 12,
            "precio_base": 45000,
        }]},
    )


class ProductoUpdate(ProductoCreate):
    """Editar exige los mismos cuatro campos que registrar (tabla de Entradas de la HU)."""

    model_config = ConfigDict(
        json_schema_extra={"examples": [{
            "nombre": "Camiseta de algodón",
            "descripcion": "Camiseta básica 100% algodón",
            "categoria_id": 12,
            "precio_base": 49900,
        }]},
    )


# ── Schemas de SALIDA ─────────────────────────────────────────
class ProductoResponse(BaseModel):
    """Producto completo (registrar, editar y desactivar)."""
    id: int
    nombre: str
    descripcion: str
    categoria_id: int
    vendedor_id: int
    precio_base: Precio
    estado: EstadoProducto


class ProductoListadoItem(BaseModel):
    """Elemento del listado: solo los campos del ejemplo de la HU."""
    id: int
    nombre: str
    categoria_id: int
    precio_base: Precio
    estado: EstadoProducto


class ProductoListado(BaseModel):
    pagina: int
    tamano: int
    total: int
    productos: list[ProductoListadoItem]


# ── Modelo interno del dominio (la "entidad real") ────────────
class Producto:
    def __init__(self, id: Optional[int], nombre: str, descripcion: str,
                 categoria_id: int, vendedor_id: int, precio_base: Decimal,
                 estado: EstadoProducto = EstadoProducto.ACTIVO):
        self.id = id
        self.nombre = nombre
        self.descripcion = descripcion
        self.categoria_id = categoria_id
        self.vendedor_id = vendedor_id
        self.precio_base = precio_base
        self.estado = estado

    # REGLA RN-02: el precio no puede ser menor o igual a cero (Caso 7).
    @staticmethod
    def validar_precio(precio_base: Decimal) -> None:
        if precio_base <= 0:
            raise PrecioNoValido()

    # REGLAS RN-09 y RN-01, con el estado que entrega API-I07.
    # Primero RN-09, porque un vendedor suspendido tiene su propio mensaje (Caso 6);
    # cualquier otro estado distinto de ACTIVO es RN-01 (Caso 5).
    @staticmethod
    def validar_vendedor(estado_vendedor: str) -> None:
        if estado_vendedor == ESTADO_VENDEDOR_SUSPENDIDO:
            raise VendedorSuspendido()
        if estado_vendedor != ESTADO_VENDEDOR_ACTIVO:
            raise VendedorNoActivo()

    # REGLA RN-05: la categoría debe existir y estar activa (Caso 8).
    @staticmethod
    def validar_categoria(categoria_activa: bool) -> None:
        if not categoria_activa:
            raise CategoriaProductoNoValida()

    # REGLA: solo el vendedor dueño edita o desactiva su producto (Caso 9).
    def validar_propietario(self, vendedor_id: int) -> None:
        if self.vendedor_id != vendedor_id:
            raise ProductoAjeno()

    # Editar: el servicio ya validó vendedor y categoría; aquí se valida el precio.
    def editar(self, nombre: str, descripcion: str, categoria_id: int,
               precio_base: Decimal) -> None:
        self.validar_precio(precio_base)
        self.nombre = nombre
        self.descripcion = descripcion
        self.categoria_id = categoria_id
        self.precio_base = precio_base

    # Desactivar es lógico: el producto sigue guardado (historial), pero sale de la vitrina.
    def desactivar(self) -> None:
        self.estado = EstadoProducto.INACTIVO

    def to_response(self) -> dict:
        return {
            "id": self.id,
            "nombre": self.nombre,
            "descripcion": self.descripcion,
            "categoria_id": self.categoria_id,
            "vendedor_id": self.vendedor_id,
            "precio_base": self.precio_base,
            "estado": self.estado,
        }

    def to_listado_item(self) -> dict:
        return {
            "id": self.id,
            "nombre": self.nombre,
            "categoria_id": self.categoria_id,
            "precio_base": self.precio_base,
            "estado": self.estado,
        }
