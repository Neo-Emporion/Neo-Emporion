# ─────────────────────────────────────────────────────────────
# CAPA DOMINIO — HU-09 Cargar documentación legal (FUN-51)
# ─────────────────────────────────────────────────────────────

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel

from app.domain.exceptions.documento import (
    DocumentoExcedeTamano,
    DocumentosIncompletos,
    FormatoDocumentoNoPermitido,
)
from app.domain.models.vendedor import EstadoOnboarding

# "máximo 5 MB cada uno": un archivo de exactamente 5 MB se acepta.
TAMANO_MAXIMO_BYTES = 5 * 1024 * 1024
# Un PDF normal empieza con estos bytes (su "firma"); se exige al inicio del archivo.
FIRMA_PDF = b"%PDF-"


class TipoDocumentoLegal(str, Enum):
    CERTIFICADO_CAMARA_COMERCIO = "certificado_camara_comercio"
    DOCUMENTO_NIT = "documento_nit"


@dataclass(frozen=True)
class ArchivoRecibido:
    """Archivo tal como llega en la petición (nombre y bytes), sin nada de FastAPI.

    `contenido` puede venir cortado a TAMANO_MAXIMO_BYTES + 1 bytes: alcanza para saber
    si el archivo supera el máximo, no para medir su tamaño real.
    """

    nombre: str
    contenido: bytes


class DocumentacionCargadaResponse(BaseModel):
    id: int
    estado_onboarding: EstadoOnboarding
    documentos: list[TipoDocumentoLegal]


class DocumentoLegal:
    def __init__(
        self,
        id: Optional[int],
        vendedor_id: int,
        tipo: TipoDocumentoLegal,
        nombre_archivo: str,
        contenido: bytes,
        fecha_carga: Optional[datetime] = None,
    ):
        self.id = id
        self.vendedor_id = vendedor_id
        self.tipo = tipo
        self.nombre_archivo = nombre_archivo
        self.contenido = contenido
        self.fecha_carga = fecha_carga

    @staticmethod
    def es_pdf(archivo: ArchivoRecibido) -> bool:
        # Se revisan la extensión y la firma del contenido: renombrar un .exe a .pdf
        # no basta. El content-type no se usa porque lo decide el cliente.
        return (
            archivo.nombre.lower().endswith(".pdf")
            and archivo.contenido.startswith(FIRMA_PDF)
        )

    @staticmethod
    def validar_archivos(
        archivos: dict[TipoDocumentoLegal, Optional[ArchivoRecibido]],
    ) -> None:
        """Completitud (Caso 5), formato (Caso 3) y tamaño (Caso 4), en ese orden."""
        if any(archivos.get(tipo) is None for tipo in TipoDocumentoLegal):
            raise DocumentosIncompletos()
        if not all(DocumentoLegal.es_pdf(a) for a in archivos.values()):
            raise FormatoDocumentoNoPermitido()
        if any(len(a.contenido) > TAMANO_MAXIMO_BYTES for a in archivos.values()):
            raise DocumentoExcedeTamano()

    @classmethod
    def desde_archivos(
        cls,
        vendedor_id: int,
        archivos: dict[TipoDocumentoLegal, Optional[ArchivoRecibido]],
        fecha_carga: datetime,
    ) -> list["DocumentoLegal"]:
        cls.validar_archivos(archivos)
        return [
            cls(
                id=None,
                vendedor_id=vendedor_id,
                tipo=tipo,
                nombre_archivo=archivos[tipo].nombre,
                contenido=archivos[tipo].contenido,
                fecha_carga=fecha_carga,
            )
            for tipo in TipoDocumentoLegal
        ]
