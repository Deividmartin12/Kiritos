"""Area geografica aceptada (por ahora, todo el Peru)."""
import pytest

from common.geografia import LAT_MAX, LAT_MIN, LON_MAX, LON_MIN, dentro_de_peru


@pytest.mark.parametrize(
    ("lat", "lon"),
    [
        (-12.0464, -77.0428),  # Lima
        (-13.53, -71.97),  # Cusco
        (-3.75, -73.25),  # Iquitos
        (-18.01, -70.25),  # Tacna
        (-3.57, -80.45),  # Tumbes
        (-12.59, -69.18),  # Puerto Maldonado
        (-5.19, -80.63),  # Piura
        (-15.84, -70.02),  # Puno
    ],
)
def test_ciudades_peruanas_estan_dentro(lat, lon):
    assert dentro_de_peru(lat, lon)


@pytest.mark.parametrize(
    ("lat", "lon"),
    [(0, 0), (4.71, -74.07), (-33.45, -70.66), (-16.5, -68.15), (-3.1, -60.0), (40.4, -3.7)],
)
def test_lugares_lejanos_estan_fuera(lat, lon):
    assert not dentro_de_peru(lat, lon)


def test_los_bordes_del_cuadro_estan_dentro_y_un_paso_mas_alla_fuera():
    assert dentro_de_peru(LAT_MIN, LON_MIN)
    assert dentro_de_peru(LAT_MAX, LON_MAX)
    assert not dentro_de_peru(LAT_MIN - 0.001, LON_MIN)
    assert not dentro_de_peru(LAT_MAX + 0.001, LON_MAX)
    assert not dentro_de_peru(LAT_MIN, LON_MIN - 0.001)
    assert not dentro_de_peru(LAT_MAX, LON_MAX + 0.001)
