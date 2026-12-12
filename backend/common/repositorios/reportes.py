"""Acceso a la tabla Reportes (un registro por persona y envio)."""
from typing import Any

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from common.models import Reporte
from common.repositorios._dynamo import ConflictoDeEscritura, a_dynamo, es_condicion_fallida
from common.repositorios.esquemas import INDICE_IDENTIDAD


def _consultar_todo(tabla, **parametros) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    while True:
        respuesta = tabla.query(**parametros)
        items.extend(respuesta["Items"])
        if "LastEvaluatedKey" not in respuesta:
            return items
        parametros["ExclusiveStartKey"] = respuesta["LastEvaluatedKey"]


class RepositorioReportes:
    def __init__(self, tabla) -> None:
        self._tabla = tabla

    def guardar(self, reporte: Reporte) -> None:
        """Guarda un reporte nuevo. Falla si ya existe ese id en la incidencia."""
        try:
            self._tabla.put_item(
                Item=a_dynamo(reporte.model_dump()),
                ConditionExpression="attribute_not_exists(incidencia_id)",
            )
        except ClientError as e:
            if es_condicion_fallida(e):
                raise ConflictoDeEscritura(f"El reporte {reporte.id} ya existe") from e
            raise

    def obtener(self, incidencia_id: str, reporte_id: str) -> Reporte | None:
        item = self._tabla.get_item(
            Key={"incidencia_id": incidencia_id, "id": reporte_id}, ConsistentRead=True
        ).get("Item")
        return Reporte.model_validate(item) if item else None

    def listar_de_incidencia(self, incidencia_id: str) -> list[Reporte]:
        items = _consultar_todo(
            self._tabla,
            KeyConditionExpression=Key("incidencia_id").eq(incidencia_id),
            ConsistentRead=True,
        )
        return [Reporte.model_validate(i) for i in items]

    def identidades_de(self, incidencia_id: str) -> set[str]:
        """Personas distintas que ya reportaron en esa incidencia."""
        items = _consultar_todo(
            self._tabla,
            KeyConditionExpression=Key("incidencia_id").eq(incidencia_id),
            ProjectionExpression="identidad",
            ConsistentRead=True,
        )
        return {i["identidad"] for i in items}

    def listar_de_identidad(self, identidad: str, limite: int = 50) -> list[Reporte]:
        """Reportes de una persona, los mas recientes primero ("mis reportes")."""
        respuesta = self._tabla.query(
            IndexName=INDICE_IDENTIDAD,
            KeyConditionExpression=Key("identidad").eq(identidad),
            ScanIndexForward=False,
            Limit=limite,
        )
        return [Reporte.model_validate(i) for i in respuesta["Items"]]
