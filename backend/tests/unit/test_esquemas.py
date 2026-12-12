"""Verifica que las definiciones de tablas, los modelos y el TTL sean consistentes."""
from datetime import UTC, datetime, timedelta
from typing import Literal, get_origin

import pytest

from common.models import Clasificacion, Conexion, Conversacion, Incidencia, Limite, Reporte
from common.repositorios._dynamo import a_dynamo, ttl_desde
from common.repositorios.esquemas import TABLAS, TTL_POR_TABLA

MODELO_DE_TABLA = {
    "Incidencias": Incidencia,
    "Reportes": Reporte,
    "Conversaciones": Conversacion,
    "Conexiones": Conexion,
    "Limites": Limite,
}
AHORA = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)


def _atributos_clave(definicion: dict) -> set[str]:
    claves = {k["AttributeName"] for k in definicion["KeySchema"]}
    for indice in definicion.get("GlobalSecondaryIndexes", []):
        claves |= {k["AttributeName"] for k in indice["KeySchema"]}
    return claves


def test_hay_un_modelo_por_tabla():
    assert set(TABLAS) == set(MODELO_DE_TABLA)


@pytest.mark.parametrize("tabla", TABLAS)
def test_atributos_definidos_son_exactamente_los_usados_como_clave(tabla):
    """DynamoDB rechaza atributos definidos que ninguna clave usa, y claves sin definir."""
    definicion = TABLAS[tabla]
    definidos = {a["AttributeName"] for a in definicion["AttributeDefinitions"]}
    assert definidos == _atributos_clave(definicion)


@pytest.mark.parametrize("tabla", TABLAS)
def test_las_claves_existen_en_el_modelo_y_son_texto(tabla):
    campos = MODELO_DE_TABLA[tabla].model_fields
    for atributo in _atributos_clave(TABLAS[tabla]):
        assert atributo in campos, f"{tabla}.{atributo} no existe en el modelo"
        anotacion = campos[atributo].annotation
        assert anotacion in (str, datetime) or get_origin(anotacion) is Literal, (
            f"{tabla}.{atributo} se define como texto (S) pero el modelo usa {anotacion}"
        )


@pytest.mark.parametrize("tabla", TABLAS)
def test_tipos_de_atributo_son_texto(tabla):
    assert {a["AttributeType"] for a in TABLAS[tabla]["AttributeDefinitions"]} == {"S"}


@pytest.mark.parametrize(("tabla", "atributo"), TTL_POR_TABLA.items())
def test_el_atributo_ttl_es_un_entero_en_el_modelo(tabla, atributo):
    assert MODELO_DE_TABLA[tabla].model_fields[atributo].annotation is int


def test_se_crean_todas_las_tablas_con_sus_indices_y_ttl(dynamodb):
    cliente = dynamodb.meta.client
    assert set(cliente.list_tables()["TableNames"]) == set(TABLAS)
    for nombre, definicion in TABLAS.items():
        descripcion = cliente.describe_table(TableName=nombre)["Table"]
        esperados = {i["IndexName"] for i in definicion.get("GlobalSecondaryIndexes", [])}
        reales = {i["IndexName"] for i in descripcion.get("GlobalSecondaryIndexes", [])}
        assert reales == esperados
    for nombre, atributo in TTL_POR_TABLA.items():
        ttl = cliente.describe_time_to_live(TableName=nombre)["TimeToLiveDescription"]
        assert ttl["TimeToLiveStatus"] == "ENABLED" and ttl["AttributeName"] == atributo


def test_ttl_desde():
    assert ttl_desde(AHORA, 24) == int((AHORA + timedelta(hours=24)).timestamp())
    with pytest.raises(ValueError):
        ttl_desde(datetime(2026, 1, 10), 1)


def test_conversacion_completa_y_minima_sobreviven_a_dynamodb(dynamodb):
    tabla = dynamodb.Table("Conversaciones")
    completa = Conversacion(
        identidad="us-east-2:abc",
        tipo_identidad="invitado",
        paso="confirmacion",
        descripcion="agua en la calle",
        lat=-12.0464,
        lon=-77.0428,
        foto_key="fotos/abc/r1.jpg",
        clasificacion=Clasificacion(tipo="atoro", severidad="media", confianza=0.8, conflicto=True),
        incidencia_cercana_id="i1",
        connection_id="conn-1",
        actualizada=AHORA,
        ttl=ttl_desde(AHORA, 24),
    )
    minima = Conversacion(
        identidad="otra", tipo_identidad="cuenta", paso="inicio", actualizada=AHORA, ttl=1
    )
    for conversacion in (completa, minima):
        tabla.put_item(Item=a_dynamo(conversacion.model_dump()))
        item = tabla.get_item(Key={"identidad": conversacion.identidad})["Item"]
        assert Conversacion.model_validate(item) == conversacion


def test_conexion_y_consulta_por_rol(dynamodb):
    from boto3.dynamodb.conditions import Key

    tabla = dynamodb.Table("Conexiones")
    for i, rol_fecha in enumerate((AHORA, AHORA + timedelta(minutes=5))):
        conexion = Conexion(
            connection_id=f"c{i}",
            identidad=f"staff{i}",
            rol="municipalidad",
            conectada=rol_fecha,
            ttl=ttl_desde(rol_fecha, 3),
        )
        tabla.put_item(Item=a_dynamo(conexion.model_dump()))
    items = tabla.query(
        IndexName="por_rol", KeyConditionExpression=Key("rol").eq("municipalidad")
    )["Items"]
    assert {Conexion.model_validate(i).connection_id for i in items} == {"c0", "c1"}


@pytest.mark.parametrize("tabla", TABLAS)
def test_tablas_con_campo_ttl_en_el_modelo_tienen_el_ttl_configurado(tabla):
    """Independiente de TTL_POR_TABLA: si el modelo tiene `ttl`, la tabla debe usarlo."""
    tiene_campo = "ttl" in MODELO_DE_TABLA[tabla].model_fields
    assert (tabla in TTL_POR_TABLA) == tiene_campo
