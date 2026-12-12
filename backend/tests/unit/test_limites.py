"""Limite de tasa por persona (contadores en la tabla Limites, con moto)."""
import logging
from datetime import UTC, datetime, timedelta

import pytest
from botocore.exceptions import BotoCoreError, ClientError

from common.models import Limite
from common.repositorios.limites import VENTANAS_POR_DEFECTO, LimiteDeTasa

AHORA = datetime(2026, 1, 10, 12, 0, 30, tzinfo=UTC)


@pytest.fixture
def tabla(dynamodb):
    return dynamodb.Table("Limites")


def limite(tabla, *ventanas):
    return LimiteDeTasa(tabla, ventanas or ((60, 3),))


def test_permite_hasta_el_maximo_y_bloquea_el_siguiente(tabla):
    lim = limite(tabla)
    assert [lim.permitir("ana", AHORA) for _ in range(5)] == [True, True, True, False, False]


def test_el_contador_se_reinicia_en_la_ventana_siguiente(tabla):
    lim = limite(tabla)
    for _ in range(4):
        lim.permitir("ana", AHORA)
    assert lim.permitir("ana", AHORA) is False
    assert lim.permitir("ana", AHORA + timedelta(seconds=60)) is True  # Ventana nueva


def test_cada_persona_tiene_su_propio_contador(tabla):
    lim = limite(tabla)
    for _ in range(4):
        lim.permitir("ana", AHORA)
    assert lim.permitir("ana", AHORA) is False
    assert lim.permitir("beto", AHORA) is True


def test_con_dos_ventanas_basta_que_una_se_pase(tabla):
    lim = limite(tabla, (60, 100), (3600, 4))
    # Cinco mensajes en cinco minutos distintos: ninguno pasa el limite por minuto, pero si el
    # de la hora
    resultados = [lim.permitir("ana", AHORA + timedelta(minutes=i)) for i in range(6)]
    assert resultados == [True, True, True, True, False, False]


def test_los_limites_por_defecto_son_holgados_para_una_conversacion_normal():
    por_minuto, por_hora = VENTANAS_POR_DEFECTO
    assert por_minuto == (60, 20)
    assert por_hora == (3600, 200)


def test_los_contadores_no_llevan_la_identidad_en_claro_y_caducan(tabla):
    limite(tabla).permitir("us-east-2:identidad-secreta", AHORA)
    [item] = tabla.scan()["Items"]
    assert "identidad-secreta" not in item["clave"]
    assert Limite.model_validate(item).cuenta == 1  # Cumple el modelo de la tabla
    assert int(item["ttl"]) > AHORA.timestamp()  # Se borra solo, pero despues de la ventana


def test_cada_ventana_deja_su_propio_registro(tabla):
    limite(tabla, (60, 5), (3600, 50)).permitir("ana", AHORA)
    assert tabla.scan()["Count"] == 2


def test_si_la_tabla_falla_se_deja_pasar_y_se_registra_solo_el_tipo(tabla, caplog):
    class Rota:
        def update_item(self, **_):
            raise ClientError({"Error": {"Code": "ThrottlingException", "Message": "SECRETO"}}, "x")

    lim = LimiteDeTasa(Rota(), ((60, 3),))
    with caplog.at_level(logging.INFO):
        assert lim.permitir("ana", AHORA) is True
    assert "ClientError" in caplog.text
    assert "SECRETO" not in caplog.text


def test_un_error_de_botocore_tambien_deja_pasar(tabla):
    class Rota:
        def update_item(self, **_):
            raise BotoCoreError()

    assert LimiteDeTasa(Rota(), ((60, 3),)).permitir("ana", AHORA) is True


def test_la_fecha_debe_tener_zona_horaria(tabla):
    with pytest.raises(ValueError, match="zona"):
        limite(tabla).permitir("ana", datetime(2026, 1, 10, 12, 0))


@pytest.mark.parametrize("ventanas", [(), ((0, 5),), ((60, 0),), ((-1, 5),)])
def test_ventanas_invalidas_se_rechazan(tabla, ventanas):
    with pytest.raises(ValueError):
        LimiteDeTasa(tabla, ventanas)
