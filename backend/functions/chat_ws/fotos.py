"""Fotos del reporte: URL prefirmada de subida (POST) y verificacion de lo subido.

La foto no pasa por el WebSocket. El servidor entrega una URL prefirmada de S3 de tipo POST: S3
mismo rechaza archivos de otro tipo o mayores que `MAX_BYTES` (una URL `PUT` no puede limitar el
tamano). Despues de subir, `verificar` comprueba tres cosas, porque el cliente podria mentir:
- la clave es de esta persona y tiene el formato que el servidor genera (nadie puede apuntar a la
  foto de otra persona ni a una ruta arbitraria del bucket);
- el objeto existe, no esta vacio y no supera el limite, y su tipo coincide con el de la clave;
- los primeros bytes son de verdad un JPEG o un PNG (el tipo declarado puede ser falso).
"""
import hashlib
import logging
import re
import uuid
from typing import Literal

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from functions.chat_ws.mensajes import TipoContenidoFoto, UrlSubida

logger = logging.getLogger(__name__)

MAX_BYTES = 5 * 1024 * 1024  # El frontend comprime antes de subir (ver subidaFoto.ts).
EXPIRA_EN = 300  # Segundos de validez de la URL
_EXTENSION: dict[str, str] = {"image/jpeg": "jpg", "image/png": "png"}
_TIPO_DE_EXTENSION = {ext: tipo for tipo, ext in _EXTENSION.items()}
_FIRMAS = {"jpg": b"\xff\xd8\xff", "png": b"\x89PNG\r\n\x1a\n"}

Motivo = Literal["clave", "no_existe", "tamano", "tipo", "servicio"]


class FotoInvalida(Exception):
    """La foto no se puede usar. `motivo` es para registrar y probar, no para mostrar."""

    def __init__(self, motivo: Motivo) -> None:
        super().__init__(motivo)
        self.motivo = motivo


def _prefijo(identidad: str) -> str:
    """Carpeta de la persona. Un hash evita caracteres raros y no expone la identidad en la clave."""
    return hashlib.sha256(identidad.encode()).hexdigest()[:32]


class Fotos:
    def __init__(self, bucket: str, cliente=None) -> None:
        self._bucket = bucket
        # Direccion virtual con la Region en el host: sin ella, S3 puede responder con una
        # redireccion que los navegadores no siguen en un POST.
        self._s3 = cliente or boto3.client(
            "s3", config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"})
        )

    def url_de_subida(self, identidad: str, content_type: TipoContenidoFoto) -> UrlSubida:
        """URL prefirmada para subir UNA foto, con clave nueva bajo la carpeta de la persona."""
        extension = _EXTENSION[content_type]
        clave = f"fotos/{_prefijo(identidad)}/{uuid.uuid4().hex}.{extension}"
        firmado = self._s3.generate_presigned_post(
            Bucket=self._bucket,
            Key=clave,
            Fields={"Content-Type": content_type},
            Conditions=[
                {"Content-Type": content_type},
                ["content-length-range", 1, MAX_BYTES],
            ],
            ExpiresIn=EXPIRA_EN,
        )
        return UrlSubida(
            url=firmado["url"],
            campos=firmado["fields"],
            foto_key=clave,
            content_type=content_type,
            expira_en=EXPIRA_EN,
            max_bytes=MAX_BYTES,
        )

    @staticmethod
    def _extension(identidad: str, foto_key: str) -> str:
        """Extension de una clave que el servidor genero para esta persona; si no, FotoInvalida."""
        coincidencia = re.fullmatch(
            rf"fotos/{_prefijo(identidad)}/[0-9a-f]{{32}}\.(jpg|png)", foto_key
        )
        if not coincidencia:
            raise FotoInvalida("clave")
        return coincidencia.group(1)

    def leer(self, identidad: str, foto_key: str) -> bytes:
        """Contenido de una foto ya verificada, para clasificarla. Lanza FotoInvalida si falla."""
        self._extension(identidad, foto_key)
        try:
            cuerpo = self._s3.get_object(Bucket=self._bucket, Key=foto_key)["Body"].read(
                MAX_BYTES + 1
            )
        except (ClientError, BotoCoreError) as e:
            logger.error("Fallo al leer una foto: %s", type(e).__name__)
            raise FotoInvalida("servicio") from e
        if not 1 <= len(cuerpo) <= MAX_BYTES:
            raise FotoInvalida("tamano")
        return cuerpo

    def verificar(self, identidad: str, foto_key: str) -> None:
        """Lanza FotoInvalida si la foto subida no sirve. No devuelve nada si todo esta bien."""
        extension = self._extension(identidad, foto_key)

        try:
            cabecera = self._s3.head_object(Bucket=self._bucket, Key=foto_key)
        except ClientError as e:
            if e.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                raise FotoInvalida("no_existe") from e
            logger.error("Fallo al verificar una foto: %s", type(e).__name__)
            raise FotoInvalida("servicio") from e
        except BotoCoreError as e:
            logger.error("Fallo al verificar una foto: %s", type(e).__name__)
            raise FotoInvalida("servicio") from e

        if not 1 <= cabecera["ContentLength"] <= MAX_BYTES:
            raise FotoInvalida("tamano")
        if cabecera.get("ContentType") != _TIPO_DE_EXTENSION[extension]:
            raise FotoInvalida("tipo")

        try:
            inicio = self._s3.get_object(Bucket=self._bucket, Key=foto_key, Range="bytes=0-15")
            inicio = inicio["Body"].read()
        except (ClientError, BotoCoreError) as e:
            logger.error("Fallo al leer una foto: %s", type(e).__name__)
            raise FotoInvalida("servicio") from e
        if not inicio.startswith(_FIRMAS[extension]):
            raise FotoInvalida("tipo")
