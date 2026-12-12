"""Configuracion comun de logs. No registrar datos personales ni fotos.

Regla de oro: los logs de esta aplicacion solo llevan tipos de error, motivos fijos y contadores
(por ejemplo, el uso de tokens del modelo). Nunca el texto de una persona, una direccion, una
ubicacion, una identidad, un id de conexion ni una clave de foto.

Las librerias de AWS, en nivel DEBUG, escriben el contenido de cada peticion (la direccion que se
geocodifica, el texto que se manda al modelo, etc.). Por eso se mantienen en WARNING aunque se
pida DEBUG para el resto del codigo.
"""
import logging
import os

_NIVELES = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
_LIBRERIAS_RUIDOSAS = ("boto3", "botocore", "urllib3", "s3transfer")


def configurar_logs() -> None:
    """Fija el nivel desde LOG_LEVEL (INFO por defecto). Se puede llamar varias veces."""
    nivel = os.environ.get("LOG_LEVEL", "INFO").upper()
    if nivel not in _NIVELES:
        nivel = "INFO"
    logging.getLogger().setLevel(nivel)
    for nombre in _LIBRERIAS_RUIDOSAS:
        logging.getLogger(nombre).setLevel(max(logging.WARNING, logging.getLogger().level))
