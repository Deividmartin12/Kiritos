"""Busqueda de lugares con Amazon Location Service (Places v2), para la pantalla de ubicacion.

- `buscar_lugares`: calle y numero (o lugar) escritos por la persona -> hasta 5 puntos.
- `lugar_inverso`: coordenadas del GPS -> direccion legible.
Solo se aceptan resultados en Peru. El texto escrito no se registra en logs.
"""
import logging
from dataclasses import dataclass

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from common.geografia import dentro_de_peru

logger = logging.getLogger(__name__)

MAX_TEXTO = 200  # Limite de `QueryText` en la API
MAX_RESULTADOS = 5


@dataclass(frozen=True)
class Lugar:
    lat: float
    lon: float
    etiqueta: str
    tipo: str


class LugaresNoDisponible(Exception):
    """El servicio fallo (red, permisos, limite). No lleva el texto de la persona."""


def crear_cliente():
    """Reintentos adaptativos y espera corta: la persona esta mirando la pantalla."""
    return boto3.client(
        "geo-places", config=Config(read_timeout=5, retries={"max_attempts": 3, "mode": "adaptive"})
    )


def _lugar(item: dict) -> Lugar | None:
    try:
        lon, lat = item["Position"]
        lat, lon = float(lat), float(lon)
        etiqueta = str(item["Address"]["Label"])
        tipo = str(item["PlaceType"])
        pais = item["Address"]["Country"]["Code3"]
    except (KeyError, TypeError, ValueError):
        return None
    if pais != "PER" or not dentro_de_peru(lat, lon):
        return None
    return Lugar(lat, lon, etiqueta, tipo)


def buscar_lugares(
    texto: str, lat: float | None = None, lon: float | None = None, *, cliente=None
) -> list[Lugar]:
    texto = texto.strip()[:MAX_TEXTO]
    if not texto:
        return []
    cliente = cliente or crear_cliente()
    pedido: dict = {
        "QueryText": texto,
        "MaxResults": MAX_RESULTADOS,
        "Filter": {"IncludeCountries": ["PER"]},
        "Language": "es",
        # La persona elige un resultado y su punto se guarda en el reporte: exige `Storage`.
        "IntendedUse": "Storage",
    }
    if lat is not None and lon is not None:
        pedido["BiasPosition"] = [lon, lat]  # Orden de la API: [longitud, latitud]
    try:
        items = cliente.geocode(**pedido)["ResultItems"]
    except (BotoCoreError, ClientError, KeyError, TypeError) as e:
        logger.error("Fallo la busqueda de lugares: %s", type(e).__name__)
        raise LugaresNoDisponible from e
    return [lugar for item in items if (lugar := _lugar(item))]


def lugar_inverso(lat: float, lon: float, *, cliente=None) -> Lugar | None:
    """La direccion mas cercana al punto, o None si no hay una en Peru."""
    if not dentro_de_peru(lat, lon):
        return None
    cliente = cliente or crear_cliente()
    try:
        items = cliente.reverse_geocode(
            QueryPosition=[lon, lat], MaxResults=1, Language="es", IntendedUse="SingleUse"
        )["ResultItems"]
    except (BotoCoreError, ClientError, KeyError, TypeError) as e:
        logger.error("Fallo la busqueda inversa: %s", type(e).__name__)
        raise LugaresNoDisponible from e
    for item in items:
        if lugar := _lugar(item):
            return lugar
    return None
