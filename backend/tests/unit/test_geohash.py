import math
import random

import pytest

from common import geohash


def test_codificacion_con_valores_de_referencia():
    # Valores publicados (Wikipedia, "Geohash").
    assert geohash.encode(57.64911, 10.40744, 11) == "u4pruydqqvj"
    assert geohash.encode(42.6, -5.6, 5) == "ezs42"


def test_decodificacion_centro_de_referencia():
    lat, lon = geohash.decode("ezs42")
    assert lat == pytest.approx(42.605, abs=0.01)
    assert lon == pytest.approx(-5.603, abs=0.01)


def test_ida_y_vuelta_cae_dentro_de_la_celda():
    random.seed(1)
    for _ in range(200):
        lat, lon = random.uniform(-85, 85), random.uniform(-179, 179)
        lat_min, lat_max, lon_min, lon_max = geohash.decode_bbox(geohash.encode(lat, lon, 7))
        assert lat_min <= lat <= lat_max
        assert lon_min <= lon <= lon_max


def test_rangos_invalidos():
    with pytest.raises(ValueError):
        geohash.encode(91, 0)
    with pytest.raises(ValueError):
        geohash.encode(0, 181)
    with pytest.raises(ValueError):
        geohash.encode(0, 0, 0)
    with pytest.raises(ValueError):
        geohash.decode_bbox("ezs4a")  # 'a' no existe en el alfabeto


def test_ocho_vecinos_distintos_y_simetricos():
    centro = geohash.encode(-12.0464, -77.0428, 7)  # Lima
    vs = geohash.vecinos(centro)
    assert len(vs) == 8 and len(set(vs)) == 8 and centro not in vs
    for v in vs:
        assert centro in geohash.vecinos(v)


def test_vecinos_cruzan_el_antimeridiano():
    este = geohash.encode(0.0, 179.9999, 5)
    oeste = geohash.encode(0.0, -179.9999, 5)
    assert oeste in geohash.vecinos(este)


def test_vecinos_en_el_polo_son_menos_de_ocho():
    polo = geohash.encode(89.9999, 10.0, 5)
    assert 0 < len(geohash.vecinos(polo)) < 8


def test_ancho_de_celda_precision_7_cerca_del_ecuador():
    celda = geohash.encode(0.0, -78.5, 7)
    assert geohash.lado_minimo_m(celda) == pytest.approx(150, abs=5)


def test_distancia_haversine():
    # Un grado de latitud ~ 111 km.
    assert geohash.distancia_m(0, 0, 1, 0) == pytest.approx(111_195, rel=0.005)
    assert geohash.distancia_m(10, 20, 10, 20) == 0


def test_todo_punto_dentro_del_lado_minimo_cae_en_las_9_celdas():
    """Garantia que justifica buscar solo celda + vecinas."""
    random.seed(7)
    for lat in (-12.0, 0.0, 35.0, 55.0):
        for _ in range(300):
            lon = random.uniform(-100, 100)
            celda = geohash.encode(lat, lon, 7)
            lado = geohash.lado_minimo_m(celda)
            distancia = random.uniform(0, lado)
            rumbo = random.uniform(0, 2 * math.pi)
            lat2 = lat + (distancia * math.cos(rumbo)) / 110_574
            lon2 = lon + (distancia * math.sin(rumbo)) / (111_320 * math.cos(math.radians(lat)))
            assert geohash.encode(lat2, lon2, 7) in geohash.celda_con_vecinos(celda)
