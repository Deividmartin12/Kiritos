"""Geocodificador de direcciones (Amazon Location Service, Places v2) con un cliente falso."""
import logging

import pytest
from botocore.exceptions import BotoCoreError, ClientError

from common import config
from functions.chat_ws.geocodificador import (
    MAX_DIRECCION,
    TIPOS_PRECISOS,
    GeocodificacionFallida,
    geocodificar,
)

LAT, LON = -12.0464, -77.0428  # Ubicacion de la persona (Lima)


def norte(metros: float) -> float:
    return LAT + metros / 110_574


def item(lat, lon=LON, tipo="PointAddress", etiqueta="Av. Grau 450, Barranco, Lima, Perú", pais="PER"):
    return {
        "PlaceId": "x",
        "PlaceType": tipo,
        "Title": etiqueta,
        "Address": {"Label": etiqueta, "Country": {"Code2": pais[:2], "Code3": pais, "Name": "x"}},
        "Position": [lon, lat],  # La API devuelve [longitud, latitud]
        "Distance": 1,  # El servicio da una distancia; el codigo no se fia de ella.
    }


class PlacesFalso:
    def __init__(self, items=None, error=None):
        self.items = items if items is not None else []
        self.error = error
        self.llamadas: list[dict] = []

    def geocode(self, **kwargs):
        self.llamadas.append(kwargs)
        if self.error:
            raise self.error
        return {"PricingBucket": "Core", "ResultItems": self.items}


def ubicar(items, direccion="Av. Grau 450", **kw):
    cliente = PlacesFalso(items)
    return geocodificar(direccion, LAT, LON, cliente=cliente, **kw), cliente


def fallo(cliente, direccion="Av. Grau 450", **kw) -> str:
    with pytest.raises(GeocodificacionFallida) as e:
        geocodificar(direccion, LAT, LON, cliente=cliente, **kw)
    return e.value.motivo


# --- Peticion ---------------------------------------------------------------------------


def test_la_peticion_usa_filtros_sesgo_y_uso_de_almacenamiento():
    _, cliente = ubicar([item(norte(500))])
    [llamada] = cliente.llamadas
    assert llamada["QueryText"] == "Av. Grau 450"
    assert llamada["BiasPosition"] == [LON, LAT]  # [longitud, latitud]
    assert llamada["Filter"]["IncludeCountries"] == ["PER"]
    assert set(llamada["Filter"]["IncludePlaceTypes"]) == set(TIPOS_PRECISOS)
    assert llamada["IntendedUse"] == "Storage"  # El punto se guarda: lo exige la documentacion.
    assert llamada["Language"] == "es"
    assert llamada["MaxResults"] == 5


def test_los_tipos_precisos_no_incluyen_calles_ni_divisiones_administrativas():
    for tipo in ("Street", "Locality", "District", "Region", "PostalCode", "Country"):
        assert tipo not in TIPOS_PRECISOS


def test_la_direccion_se_recorta_y_se_limpia_antes_de_enviarla():
    _, cliente = ubicar([item(norte(500))], direccion="  " + "a" * 500 + "  ")
    assert cliente.llamadas[0]["QueryText"] == "a" * MAX_DIRECCION


@pytest.mark.parametrize("direccion", ["", "   ", "\n"])
def test_direccion_vacia_falla_sin_llamar_al_servicio(direccion):
    cliente = PlacesFalso([item(norte(500))])
    assert fallo(cliente, direccion) == "sin_resultados"
    assert cliente.llamadas == []


# --- Resultado --------------------------------------------------------------------------


def test_devuelve_el_punto_etiqueta_tipo_y_distancia_calculada():
    resultado, _ = ubicar([item(norte(1000), tipo="InterpolatedAddress")])
    assert resultado.lat == pytest.approx(norte(1000))
    assert resultado.lon == LON
    assert resultado.etiqueta == "Av. Grau 450, Barranco, Lima, Perú"
    assert resultado.tipo == "InterpolatedAddress"
    assert resultado.distancia_m == pytest.approx(1000, rel=0.01)  # No el "Distance": 1 del servicio


def test_elige_el_resultado_valido_mas_cercano_a_la_persona():
    resultado, _ = ubicar([item(norte(3000)), item(norte(800)), item(norte(2000))])
    assert resultado.lat == pytest.approx(norte(800))


def test_salta_los_resultados_invalidos_y_usa_el_primero_valido():
    resultado, _ = ubicar(
        [
            item(norte(100), tipo="Street"),  # Calle entera: impreciso
            item(norte(100), pais="ECU"),  # Otro pais
            item(norte(50_000)),  # Fuera del radio
            {"PlaceType": "PointAddress"},  # Incompleto
            item(norte(1500), tipo="PointOfInterest"),
        ]
    )
    assert resultado.lat == pytest.approx(norte(1500))


@pytest.mark.parametrize("tipo", TIPOS_PRECISOS)
def test_acepta_cada_tipo_preciso(tipo):
    resultado, _ = ubicar([item(norte(500), tipo=tipo)])
    assert resultado.tipo == tipo


# --- Rechazos ---------------------------------------------------------------------------


def test_sin_resultados():
    assert fallo(PlacesFalso([])) == "sin_resultados"


@pytest.mark.parametrize("tipo", ["Street", "Locality", "District", "Region", "PostalCode"])
def test_aunque_el_servicio_devuelva_un_tipo_impreciso_se_rechaza(tipo):
    assert fallo(PlacesFalso([item(norte(100), tipo=tipo)])) == "sin_resultados"


@pytest.mark.parametrize("pais", ["ECU", "COL", "BRA", "BOL", "CHL"])
def test_resultados_de_otro_pais_se_rechazan(pais):
    assert fallo(PlacesFalso([item(norte(100), pais=pais)])) == "sin_resultados"


def test_un_resultado_del_pais_pero_con_coordenadas_fuera_de_peru_se_rechaza():
    assert fallo(PlacesFalso([item(0.0, 0.0)])) == "sin_resultados"


def test_fuera_del_radio_se_rechaza_con_su_propio_motivo():
    assert fallo(PlacesFalso([item(norte(6000))])) == "fuera_del_radio"


def test_el_radio_es_un_limite_inclusivo_y_se_puede_cambiar():
    cliente = PlacesFalso([item(norte(2500))])
    assert fallo(cliente, radio_km=2.0) == "fuera_del_radio"
    assert geocodificar("x", LAT, LON, cliente=cliente, radio_km=3.0).lat == pytest.approx(
        norte(2500)
    )


def test_el_radio_por_defecto_es_5_km(monkeypatch):
    monkeypatch.delenv("RADIO_DIRECCION_KM", raising=False)
    assert geocodificar("x", LAT, LON, cliente=PlacesFalso([item(norte(4900))]))
    assert fallo(PlacesFalso([item(norte(5200))])) == "fuera_del_radio"


def test_el_radio_se_lee_de_la_variable_de_entorno(monkeypatch):
    monkeypatch.setenv("RADIO_DIRECCION_KM", "1")
    assert fallo(PlacesFalso([item(norte(2000))])) == "fuera_del_radio"


@pytest.mark.parametrize("valor", ["0", "-3", "101", "abc"])
def test_radio_invalido_en_la_configuracion_no_se_ignora(monkeypatch, valor):
    monkeypatch.setenv("RADIO_DIRECCION_KM", valor)
    with pytest.raises(ValueError):
        config.radio_direccion_km()


# --- Fallos del servicio ----------------------------------------------------------------


@pytest.mark.parametrize(
    "error",
    [
        ClientError({"Error": {"Code": "ThrottlingException", "Message": "x"}}, "Geocode"),
        ClientError({"Error": {"Code": "AccessDeniedException", "Message": "x"}}, "Geocode"),
        ClientError({"Error": {"Code": "ValidationException", "Message": "x"}}, "Geocode"),
        BotoCoreError(),
    ],
)
def test_errores_del_servicio_se_convierten_en_un_motivo(error):
    assert fallo(PlacesFalso(error=error)) == "servicio"


def test_respuesta_sin_la_lista_de_resultados_es_fallo_del_servicio():
    class Raro:
        def geocode(self, **_):
            return {"PricingBucket": "Core"}

    assert fallo(Raro()) == "servicio"


def test_el_log_de_un_fallo_no_incluye_la_direccion(caplog):
    error = ClientError({"Error": {"Code": "ThrottlingException", "Message": "x"}}, "Geocode")
    with caplog.at_level(logging.INFO):
        fallo(PlacesFalso(error=error), direccion="Calle SECRETA 123")
    assert "SECRETA" not in caplog.text
    assert "ClientError" in caplog.text
