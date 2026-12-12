"""Mensajes del chat por WebSocket (contracts/mensajes-chat.md).

Todo mensaje es un objeto JSON con el campo `tipo`. Los modelos rechazan campos desconocidos.
"""
import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from common.models import EstadoIncidencia, Paso, Severidad, Tipo

# Limites. 1000 coincide con la descripcion del reporte (common/models.py).
MAX_TEXTO = 1000
MAX_BYTES_MENSAJE = 16_384  # Muy por debajo de los 128 KB del WebSocket de API Gateway.

AccionValor = Literal["omitir", "si", "no", "confirmar", "cancelar"]
TipoContenidoFoto = Literal["image/jpeg", "image/png"]
CodigoError = Literal[
    "mensaje_invalido",
    "demasiados_mensajes",
    "ubicacion_invalida",
    "foto_invalida",
    "servicio_no_disponible",
    "no_autorizado",
]


class _Mensaje(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- Cliente -> servidor ---------------------------------------------------------------


class TextoCliente(_Mensaje):
    tipo: Literal["texto"]
    texto: str = Field(min_length=1, max_length=MAX_TEXTO)


class UbicacionCliente(_Mensaje):
    tipo: Literal["ubicacion"]
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    origen: Literal["gps", "mapa"]


class AccionCliente(_Mensaje):
    """Pulsacion de un boton sugerido por el servidor."""

    tipo: Literal["accion"]
    valor: AccionValor


class PedirUrlFoto(_Mensaje):
    tipo: Literal["pedir_url_foto"]
    content_type: TipoContenidoFoto


class FotoSubida(_Mensaje):
    """Aviso de que la foto ya se subio a la URL prefirmada. El servidor lo verifica."""

    tipo: Literal["foto_subida"]
    foto_key: str = Field(min_length=1, max_length=300)


class Reanudar(_Mensaje):
    tipo: Literal["reanudar"]


TipoMensajeCliente = (
    TextoCliente | UbicacionCliente | AccionCliente | PedirUrlFoto | FotoSubida | Reanudar
)
MensajeCliente = Annotated[TipoMensajeCliente, Field(discriminator="tipo")]

# --- Servidor -> cliente ---------------------------------------------------------------


class Opcion(_Mensaje):
    valor: AccionValor
    etiqueta: str = Field(min_length=1, max_length=40)


class Bot(_Mensaje):
    tipo: Literal["bot"] = "bot"
    texto: str
    paso: Paso
    opciones: list[Opcion] = Field(default_factory=list)


class PedirUbicacion(_Mensaje):
    tipo: Literal["pedir_ubicacion"] = "pedir_ubicacion"
    texto: str
    # Si el GPS se deniega, el cliente ofrece marcar un punto en el mapa.
    permite_mapa: bool = True


class UrlSubida(_Mensaje):
    """URL prefirmada de S3 para subir la foto con un POST de formulario (multipart).

    El cliente envia todos los `campos` como campos del formulario, en ese orden, y el archivo en
    un ultimo campo llamado `file`. S3 rechaza lo que no cumpla el tipo o el tamano maximo.
    """

    tipo: Literal["url_subida"] = "url_subida"
    url: str
    campos: dict[str, str]
    foto_key: str
    content_type: TipoContenidoFoto
    expira_en: int = Field(gt=0, description="Segundos de validez de la URL")
    max_bytes: int = Field(gt=0)


class Resumen(_Mensaje):
    tipo: Literal["resumen"] = "resumen"
    texto: str
    opciones: list[Opcion] = Field(default_factory=list)


class Guardado(_Mensaje):
    tipo: Literal["guardado"] = "guardado"
    texto: str
    incidencia_id: str
    estado: EstadoIncidencia
    # Clasificacion del reporte: el cliente la usa para sugerir los numeros de emergencia.
    tipo_incidencia: Tipo
    severidad: Severidad


class ErrorServidor(_Mensaje):
    tipo: Literal["error"] = "error"
    codigo: CodigoError
    texto: str


MensajeServidor = Bot | PedirUbicacion | UrlSubida | Resumen | Guardado | ErrorServidor

# Tipos de mensaje de cada direccion (los usa el test que compara con el contrato).
TIPOS_CLIENTE = ("texto", "ubicacion", "accion", "pedir_url_foto", "foto_subida", "reanudar")
TIPOS_SERVIDOR = (
    "bot",
    "pedir_ubicacion",
    "url_subida",
    "resumen",
    "guardado",
    "error",
)

_ADAPTADOR_CLIENTE = TypeAdapter(MensajeCliente)


class MensajeInvalido(Exception):
    """El mensaje recibido no cumple el contrato."""


def parsear_mensaje_cliente(crudo: str | bytes) -> TipoMensajeCliente:
    """Convierte el cuerpo recibido en un mensaje validado o lanza MensajeInvalido."""
    if len(crudo) > MAX_BYTES_MENSAJE:
        raise MensajeInvalido("Mensaje demasiado grande")
    try:
        datos = json.loads(crudo)
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise MensajeInvalido("No es JSON valido") from e
    if not isinstance(datos, dict):
        raise MensajeInvalido("Se esperaba un objeto JSON")
    try:
        return _ADAPTADOR_CLIENTE.validate_python(datos)
    except ValidationError as e:
        raise MensajeInvalido(f"Mensaje fuera de contrato: {e.error_count()} error(es)") from e


def serializar(mensaje: MensajeServidor) -> str:
    """JSON listo para enviar al cliente."""
    return mensaje.model_dump_json()
