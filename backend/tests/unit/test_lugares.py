"""Busqueda de lugares con Amazon Location (cliente simulado)."""
import pytest
from fastapi.testclient import TestClient

from common.auth import Usuario
from common.lugares import LugaresNoDisponible, buscar_lugares, lugar_inverso
from dev_simulados import LugaresSimulados
from functions.api_rest import dependencias
from functions.api_rest.main import app

LIMA = (-12.0464, -77.0428)


def test_buscar_devuelve_lugares_en_peru_y_pide_almacenamiento():
    cliente = LugaresSimulados()
    [lugar] = buscar_lugares("Av. Grau 450", *LIMA, cliente=cliente)
    assert (lugar.lat, lugar.lon) == (-12.141, -77.0225)
    assert "Barranco" in lugar.etiqueta
    pedido = cliente.llamadas[0]
    assert pedido["IntendedUse"] == "Storage"  # El punto elegido se guarda en el reporte
    assert pedido["BiasPosition"] == [LIMA[1], LIMA[0]]  # [longitud, latitud]
    assert pedido["Filter"] == {"IncludeCountries": ["PER"]}


def test_buscar_sin_ubicacion_no_envia_sesgo():
    cliente = LugaresSimulados()
    buscar_lugares("Av. Grau 450", cliente=cliente)
    assert "BiasPosition" not in cliente.llamadas[0]


def test_buscar_texto_vacio_no_llama_al_servicio():
    cliente = LugaresSimulados()
    assert buscar_lugares("   ", cliente=cliente) == []
    assert cliente.llamadas == []


def test_buscar_descarta_resultados_de_otro_pais():
    class Fuera:
        def geocode(self, **_):
            return {"ResultItems": [{
                "PlaceType": "PointAddress", "Position": [-58.38, -34.6],
                "Address": {"Label": "Buenos Aires", "Country": {"Code3": "ARG"}},
            }]}
    assert buscar_lugares("Florida 100", cliente=Fuera()) == []


def test_si_el_servicio_cae_se_avisa_sin_el_texto():
    cliente = LugaresSimulados()
    cliente.caido = True
    with pytest.raises(LugaresNoDisponible) as e:
        buscar_lugares("Av. Grau 450", cliente=cliente)
    assert "Grau" not in str(e.value)


def test_inversa_devuelve_la_direccion_y_fuera_de_peru_nada():
    cliente = LugaresSimulados()
    assert lugar_inverso(*LIMA, cliente=cliente) is not None
    assert cliente.llamadas[0]["IntendedUse"] == "SingleUse"
    assert lugar_inverso(-34.6, -58.38, cliente=cliente) is None
    assert len(cliente.llamadas) == 1  # Fuera de Peru no se consulta


@pytest.fixture
def api():
    lugares = LugaresSimulados()
    app.dependency_overrides[dependencias.cliente_lugares] = lambda: lugares
    quien = {"usuario": Usuario("ana", frozenset())}

    def usuario():
        from fastapi import HTTPException
        if quien["usuario"] is None:
            raise HTTPException(status_code=401, detail="Autenticacion requerida")
        return quien["usuario"]

    app.dependency_overrides[dependencias.usuario_actual] = usuario
    cliente = TestClient(app)
    cliente.quien, cliente.lugares = quien, lugares
    yield cliente
    app.dependency_overrides.pop(dependencias.cliente_lugares, None)
    app.dependency_overrides.pop(dependencias.usuario_actual, None)


def test_api_buscar(api):
    r = api.get("/ciudadano/lugares/buscar", params={"q": "Av. Grau 450", "lat": LIMA[0], "lon": LIMA[1]})
    assert r.status_code == 200
    [lugar] = r.json()
    assert lugar["tipo"] == "PointAddress" and "Barranco" in lugar["etiqueta"]


def test_api_buscar_exige_token_y_validar_parametros(api):
    api.quien["usuario"] = None
    assert api.get("/ciudadano/lugares/buscar", params={"q": "Av. Grau 450"}).status_code == 401
    api.quien["usuario"] = Usuario("ana", frozenset())
    assert api.get("/ciudadano/lugares/buscar", params={"q": "ab"}).status_code == 422
    assert api.get("/ciudadano/lugares/buscar", params={"q": "Av. Grau 450", "lat": 1}).status_code == 422
    assert api.get("/ciudadano/lugares/buscar", params={"q": "x" * 201}).status_code == 422


def test_api_si_el_servicio_cae_responde_502_sin_el_texto(api):
    api.lugares.caido = True
    r = api.get("/ciudadano/lugares/buscar", params={"q": "Av. Grau 450"})
    assert r.status_code == 502 and "Grau" not in r.text


def test_api_inversa(api):
    r = api.get("/ciudadano/lugares/inversa", params={"lat": LIMA[0], "lon": LIMA[1]})
    assert r.status_code == 200 and r.json()["etiqueta"]
    assert api.get("/ciudadano/lugares/inversa", params={"lat": -34.6, "lon": -58.38}).status_code == 404
    assert api.get("/ciudadano/lugares/inversa", params={"lat": 200, "lon": 0}).status_code == 422
