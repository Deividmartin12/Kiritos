import boto3
import pytest
from moto import mock_aws

from common.repositorios.esquemas import TABLAS, TTL_POR_TABLA


@pytest.fixture
def dynamodb(monkeypatch):
    """DynamoDB simulado en memoria. Nunca usa credenciales ni recursos reales."""
    for variable in ("AWS_PROFILE", "AWS_SESSION_TOKEN"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-2")
    with mock_aws():
        recurso = boto3.resource("dynamodb", region_name="us-east-2")
        for nombre, definicion in TABLAS.items():
            recurso.create_table(TableName=nombre, **definicion)
        for nombre, atributo in TTL_POR_TABLA.items():
            recurso.meta.client.update_time_to_live(
                TableName=nombre,
                TimeToLiveSpecification={"Enabled": True, "AttributeName": atributo},
            )
        yield recurso
