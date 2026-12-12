"""Lectura de las fotos de los reportes para el panel de la municipalidad.

El bucket es privado: el panel recibe, por cada reporte con foto, una URL prefirmada de lectura
(GET) que vence en pocos minutos. Solo la genera el router `/admin` (personal de la
municipalidad); el mapa publico nunca recibe fotos (docs/decisiones.md #18).
"""
import re

import boto3
from botocore.config import Config

# Lo justo para ver el detalle. Si el panel queda abierto mas tiempo, se vuelve a pedir.
EXPIRA_EN = 15 * 60

# Las claves que genera el chat (`functions/chat_ws/fotos.py`): nada fuera de `fotos/`.
_CLAVE = re.compile(r"fotos/[0-9a-f]{32}/[0-9a-f]{32}\.(jpg|png)")


class FirmadorFotos:
    def __init__(self, bucket: str, cliente=None) -> None:
        self._bucket = bucket
        # Igual que la subida: firma v4 y direccion virtual con la Region en el host.
        self._s3 = cliente or boto3.client(
            "s3", config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"})
        )

    def url(self, clave: str | None) -> str | None:
        """URL de lectura de la foto, o None si el reporte no tiene una clave valida."""
        if not clave or not _CLAVE.fullmatch(clave):
            return None
        return self._s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": self._bucket, "Key": clave},
            ExpiresIn=EXPIRA_EN,
        )
