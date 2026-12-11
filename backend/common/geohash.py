"""Geohash minimo, sin dependencias externas.

Una celda de precision p tiene 5*p bits: ceil(5p/2) de longitud y floor(5p/2) de latitud.
Para p=7 son unos 153 m x 153 m en el ecuador; el ancho se reduce con cos(latitud).
"""
import math

_BASE32 = "0123456789bcdefghjkmnpqrstuvwxyz"
_RADIO_TIERRA_M = 6_371_008.8
# Longitud minima de un grado de latitud (en los polos es algo mayor). Se usa para ser conservador.
_M_POR_GRADO_LAT = 110_574.0
_M_POR_GRADO_LON_ECUADOR = 111_320.0


def encode(lat: float, lon: float, precision: int = 7) -> str:
    if not -90 <= lat <= 90 or not -180 <= lon <= 180:
        raise ValueError(f"Coordenadas fuera de rango: {lat}, {lon}")
    if not 1 <= precision <= 12:
        raise ValueError("La precision debe estar entre 1 y 12")
    lat_rng, lon_rng = [-90.0, 90.0], [-180.0, 180.0]
    salida: list[str] = []
    bits = nbits = 0
    es_lon = True
    while len(salida) < precision:
        rng, valor = (lon_rng, lon) if es_lon else (lat_rng, lat)
        medio = (rng[0] + rng[1]) / 2
        if valor >= medio:
            bits = (bits << 1) | 1
            rng[0] = medio
        else:
            bits <<= 1
            rng[1] = medio
        es_lon = not es_lon
        nbits += 1
        if nbits == 5:
            salida.append(_BASE32[bits])
            bits = nbits = 0
    return "".join(salida)


def decode_bbox(geohash: str) -> tuple[float, float, float, float]:
    """Devuelve (lat_min, lat_max, lon_min, lon_max) de la celda."""
    if not geohash:
        raise ValueError("Geohash vacio")
    lat_rng, lon_rng = [-90.0, 90.0], [-180.0, 180.0]
    es_lon = True
    for caracter in geohash.lower():
        indice = _BASE32.find(caracter)
        if indice == -1:
            raise ValueError(f"Caracter invalido en geohash: {caracter!r}")
        for desplazamiento in range(4, -1, -1):
            rng = lon_rng if es_lon else lat_rng
            medio = (rng[0] + rng[1]) / 2
            if (indice >> desplazamiento) & 1:
                rng[0] = medio
            else:
                rng[1] = medio
            es_lon = not es_lon
    return lat_rng[0], lat_rng[1], lon_rng[0], lon_rng[1]


def decode(geohash: str) -> tuple[float, float]:
    """Centro de la celda (lat, lon)."""
    lat_min, lat_max, lon_min, lon_max = decode_bbox(geohash)
    return (lat_min + lat_max) / 2, (lon_min + lon_max) / 2


def vecinos(geohash: str) -> list[str]:
    """Hasta 8 celdas contiguas del mismo tamano. Maneja el cruce del antimeridiano y los polos."""
    lat_min, lat_max, lon_min, lon_max = decode_bbox(geohash)
    lat0, lon0 = (lat_min + lat_max) / 2, (lon_min + lon_max) / 2
    alto, ancho = lat_max - lat_min, lon_max - lon_min
    encontrados: list[str] = []
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dx == 0 and dy == 0:
                continue
            lat = lat0 + dy * alto
            if not -90 <= lat <= 90:
                continue
            lon = ((lon0 + dx * ancho + 180) % 360) - 180
            vecino = encode(lat, lon, len(geohash))
            if vecino != geohash and vecino not in encontrados:
                encontrados.append(vecino)
    return encontrados


def celda_con_vecinos(geohash: str) -> list[str]:
    return [geohash, *vecinos(geohash)]


def lado_minimo_m(geohash: str) -> float:
    """Lado mas corto de la celda en metros (conservador)."""
    lat_min, lat_max, lon_min, lon_max = decode_bbox(geohash)
    alto = (lat_max - lat_min) * _M_POR_GRADO_LAT
    lat_centro = math.radians((lat_min + lat_max) / 2)
    ancho = (lon_max - lon_min) * _M_POR_GRADO_LON_ECUADOR * math.cos(lat_centro)
    return min(alto, ancho)


def distancia_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distancia en metros por la formula de haversine."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * _RADIO_TIERRA_M * math.asin(math.sqrt(a))
