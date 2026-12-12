"""Validacion de la configuracion de la Lambda al arrancar."""
import pytest

from common import config
from common.config import ConfiguracionInvalida, validar_entorno


@pytest.fixture
def entorno_valido(monkeypatch):
    monkeypatch.setenv("BUCKET_FOTOS", "fotos-del-chat")
    monkeypatch.setenv("MODELO_ID", "modelo-de-prueba")
    monkeypatch.delenv("RADIO_DIRECCION_KM", raising=False)


def test_un_entorno_completo_es_valido(entorno_valido):
    validar_entorno()


def test_los_nombres_de_las_tablas_tienen_valor_por_defecto(entorno_valido, monkeypatch):
    for variable in ("TABLA_INCIDENCIAS", "TABLA_REPORTES", "TABLA_CONVERSACIONES", "TABLA_LIMITES"):
        monkeypatch.delenv(variable, raising=False)
    validar_entorno()
    assert config.tabla_conversaciones() == "Conversaciones"
    assert config.tabla_limites() == "Limites"


def test_los_nombres_de_las_tablas_se_leen_del_entorno(entorno_valido, monkeypatch):
    monkeypatch.setenv("TABLA_REPORTES", "Reportes-prod")
    assert config.tabla_reportes() == "Reportes-prod"


@pytest.mark.parametrize("faltante", config.VARIABLES_OBLIGATORIAS)
def test_falta_una_variable_obligatoria(entorno_valido, monkeypatch, faltante):
    monkeypatch.delenv(faltante)
    with pytest.raises(ConfiguracionInvalida, match=faltante):
        validar_entorno()


@pytest.mark.parametrize("valor", ["", "   "])
def test_una_variable_vacia_cuenta_como_faltante(entorno_valido, monkeypatch, valor):
    monkeypatch.setenv("MODELO_ID", valor)
    with pytest.raises(ConfiguracionInvalida, match="MODELO_ID"):
        validar_entorno()


def test_se_informan_todos_los_problemas_a_la_vez(monkeypatch):
    monkeypatch.delenv("BUCKET_FOTOS", raising=False)
    monkeypatch.delenv("MODELO_ID", raising=False)
    monkeypatch.setenv("RADIO_DIRECCION_KM", "mucho")
    with pytest.raises(ConfiguracionInvalida) as error:
        validar_entorno()
    mensaje = str(error.value)
    assert "BUCKET_FOTOS" in mensaje and "MODELO_ID" in mensaje and "RADIO_DIRECCION_KM" in mensaje


@pytest.mark.parametrize("valor", ["0", "-1", "101", "abc", "nan"])
def test_un_radio_invalido_se_detecta_al_arrancar(entorno_valido, monkeypatch, valor):
    monkeypatch.setenv("RADIO_DIRECCION_KM", valor)
    with pytest.raises(ConfiguracionInvalida, match="RADIO_DIRECCION_KM"):
        validar_entorno()


def test_un_radio_valido_se_acepta(entorno_valido, monkeypatch):
    monkeypatch.setenv("RADIO_DIRECCION_KM", "2.5")
    validar_entorno()
    assert config.radio_direccion_km() == 2.5


def test_el_mensaje_no_incluye_los_valores_de_las_variables(entorno_valido, monkeypatch):
    monkeypatch.setenv("RADIO_DIRECCION_KM", "valor-secreto-123")
    with pytest.raises(ConfiguracionInvalida) as error:
        validar_entorno()
    assert "valor-secreto-123" not in str(error.value)
