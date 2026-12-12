"""Acceso a la tabla Conexiones: paneles de la municipalidad conectados por WebSocket.

Las conexiones del chat ciudadano no se guardan aqui (ver docs/modelo-datos.md).
"""

from datetime import datetime
from typing import Any

from boto3.dynamodb.conditions import Key

from common.models import Conexion, RolConexion
from common.repositorios._dynamo import a_dynamo, ttl_desde
from common.repositorios.esquemas import CONEXION_TTL_HORAS, INDICE_ROL

ROL_PANEL: RolConexion = "municipalidad"


class RepositorioConexiones:
    def __init__(self, tabla) -> None:
        self._tabla = tabla

    def guardar(self, connection_id: str, identidad: str, ahora: datetime) -> Conexion:
        """Registra un panel recien conectado. Si el id ya existia, lo reemplaza."""
        conexion = Conexion(
            connection_id=connection_id,
            identidad=identidad,
            rol=ROL_PANEL,
            conectada=ahora,
            ttl=ttl_desde(ahora, CONEXION_TTL_HORAS),
        )
        self._tabla.put_item(Item=a_dynamo(conexion.model_dump()))
        return conexion

    def eliminar(self, connection_id: str) -> None:
        """Borra la conexion. No falla si ya no existe."""
        self._tabla.delete_item(Key={"connection_id": connection_id})

    def listar_panel(self, ahora: datetime) -> list[Conexion]:
        """Paneles conectados. Descarta las vencidas: el TTL de DynamoDB no borra al instante."""
        if ahora.tzinfo is None:
            raise ValueError("Las fechas deben tener zona horaria (usar UTC)")
        parametros: dict[str, Any] = {
            "IndexName": INDICE_ROL,
            "KeyConditionExpression": Key("rol").eq(ROL_PANEL),
        }
        conexiones: list[Conexion] = []
        while True:
            respuesta = self._tabla.query(**parametros)
            conexiones.extend(
                Conexion.model_validate(item)
                for item in respuesta["Items"]
                if int(item["ttl"]) > ahora.timestamp()
            )
            if "LastEvaluatedKey" not in respuesta:
                return conexiones
            parametros["ExclusiveStartKey"] = respuesta["LastEvaluatedKey"]

