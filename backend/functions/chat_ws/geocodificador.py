"""Convierte una direccion escrita en un punto, con Amazon Location Service (Places v2, Geocode).

La direccion solo afina el punto del incidente: la ubicacion de la persona (GPS o mapa) es
obligatoria y es el ancla. Un resultado se acepta si cumple TODO esto, verificado en codigo y no
solo con los filtros del servicio:
- esta en Peru (pais PER y dentro del area permitida);
- es un lugar preciso (direccion, interseccion o punto de interes), no una calle entera ni un
  distrito, que dejarian un punto peor que el GPS;
- queda a menos de `radio_direccion_km` de la ubicacion de la persona.
Si no hay ningun resultado asi, falla con GeocodificacionFallida y el chat conserva el GPS.
"""
import logging
from dataclasses import dataclass
from typing import Literal

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from common import config
from common.geografia import dentro_de_peru
from common.geohash import distancia_m

logger = logging.getLogger(__name__)

MAX_DIRECCION = 200  # Limite de `QueryText` en la API.
MAX_RESULTADOS = 5

# Tipos precisos. `Street` (una calle sin numero) y las divisiones administrativas quedan fuera.
TIPOS_PRECISOS = (
    "PointAddress",
    "InterpolatedAddress",
    "SecondaryAddress",
    "Intersection",
    "PointOfInterest",
)

Motivo = Literal["sin_resultados", "fuera_del_radio", "servicio"]


@dataclass(frozen=True)
class ResultadoGeocodificacion:
    lat: float
    lon: float
    etiqueta: str  # Texto del servicio, por ejemplo "Av. Grau 450, Barranco, Lima, Perú"
    tipo: str
    distancia_m: float  # Hasta la ubicacion de la persona


class GeocodificacionFallida(Exception):
    def __init__(self, motivo: Motivo) -> None:
        super().__init__(motivo)
        self.motivo = motivo


def _candidato(item: dict) -> tuple[float, float, str, str] | None:
    """(lat, lon, etiqueta, tipo) de un resultado, o None si esta incompleto."""
    try:
        lon, lat = item["Position"]
        lat, lon = float(lat), float(lon)
        etiqueta = str(item["Address"]["Label"])
        tipo = str(item["PlaceType"])
        pais = item["Address"]["Country"]["Code3"]
    except (KeyError, TypeError, ValueError):
        return None
    return (lat, lon, etiqueta, tipo) if pais == "PER" else None


def geocodificar(
    direccion: str,
    lat_usuario: float,
    lon_usuario: float,
    *,
    radio_km: float | None = None,
    cliente=None,
) -> ResultadoGeocodificacion:
    """El punto de `direccion` mas cercano a la persona que cumpla las reglas del modulo."""
    direccion = direccion.strip()[:MAX_DIRECCION]
    if not direccion:
        raise GeocodificacionFallida("sin_resultados")
    radio_km = radio_km if radio_km is not None else config.radio_direccion_km()
    cliente = cliente or boto3.client("geo-places")

    try:
        respuesta = cliente.geocode(
            QueryText=direccion,
            BiasPosition=[lon_usuario, lat_usuario],  # Orden de la API: [longitud, latitud]
            MaxResults=MAX_RESULTADOS,
            Filter={"IncludeCountries": ["PER"], "IncludePlaceTypes": list(TIPOS_PRECISOS)},
            Language="es",
            # El punto se guarda en la conversacion y en el reporte: la documentacion exige
            # `Storage` cuando se almacenan resultados (incluso como cache).
            IntendedUse="Storage",
        )
        items = respuesta["ResultItems"]
    except (BotoCoreError, ClientError, KeyError, TypeError) as e:
        # Solo el tipo: la excepcion podria incluir la direccion escrita por la persona.
        logger.error("Fallo al geocodificar una direccion: %s", type(e).__name__)
        raise GeocodificacionFallida("servicio") from e

    validos: list[ResultadoGeocodificacion] = []
    hubo_en_peru = False
    for item in items:
        candidato = _candidato(item)
        if not candidato:
            continue
        lat, lon, etiqueta, tipo = candidato
        if tipo not in TIPOS_PRECISOS or not dentro_de_peru(lat, lon):
            continue
        hubo_en_peru = True
        distancia = distancia_m(lat_usuario, lon_usuario, lat, lon)
        if distancia <= radio_km * 1000:
            validos.append(ResultadoGeocodificacion(lat, lon, etiqueta, tipo, distancia))

    if validos:
        return min(validos, key=lambda r: r.distancia_m)
    raise GeocodificacionFallida("fuera_del_radio" if hubo_en_peru else "sin_resultados")
