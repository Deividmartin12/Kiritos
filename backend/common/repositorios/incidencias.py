"""Acceso a la tabla Incidencias (casos agrupados)."""
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from boto3.dynamodb.conditions import Attr, Key
from botocore.exceptions import ClientError

from common.agrupacion import ESTADOS_ABIERTOS
from common.models import EstadoIncidencia, Incidencia
from common.repositorios._dynamo import (
    ConflictoDeEscritura,
    a_dynamo,
    a_iso,
    es_condicion_fallida,
)
from common.repositorios.esquemas import INDICE_ESTADO, INDICE_GEOHASH


@dataclass(frozen=True)
class Registro:
    """Una incidencia con su version de escritura (control de concurrencia optimista)."""

    incidencia: Incidencia
    version: int


def _a_registro(item: dict[str, Any]) -> Registro:
    datos = dict(item)
    version = int(datos.pop("version"))
    return Registro(Incidencia.model_validate(datos), version)


def _consultar_todo(tabla, **parametros) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    while True:
        respuesta = tabla.query(**parametros)
        items.extend(respuesta["Items"])
        if "LastEvaluatedKey" not in respuesta:
            return items
        parametros["ExclusiveStartKey"] = respuesta["LastEvaluatedKey"]


class RepositorioIncidencias:
    def __init__(self, tabla) -> None:
        self._tabla = tabla

    def crear(self, incidencia: Incidencia) -> int:
        """Guarda una incidencia nueva con version 1. Falla si el id ya existe."""
        item = a_dynamo(incidencia.model_dump())
        item["version"] = 1
        try:
            self._tabla.put_item(Item=item, ConditionExpression="attribute_not_exists(id)")
        except ClientError as e:
            if es_condicion_fallida(e):
                raise ConflictoDeEscritura(f"La incidencia {incidencia.id} ya existe") from e
            raise
        return 1

    def obtener(self, incidencia_id: str) -> Registro | None:
        respuesta = self._tabla.get_item(Key={"id": incidencia_id}, ConsistentRead=True)
        item = respuesta.get("Item")
        return _a_registro(item) if item else None

    def actualizar(self, incidencia: Incidencia, version_esperada: int) -> int:
        """Reemplaza la incidencia solo si la version guardada es la esperada.

        Devuelve la nueva version. Si otro proceso la modifico antes, lanza
        ConflictoDeEscritura: quien llama debe releer y reintentar.
        """
        item = a_dynamo(incidencia.model_dump())
        nueva = version_esperada + 1
        item["version"] = nueva
        try:
            self._tabla.put_item(
                Item=item,
                ConditionExpression="#v = :esperada",
                ExpressionAttributeNames={"#v": "version"},
                ExpressionAttributeValues={":esperada": version_esperada},
            )
        except ClientError as e:
            if es_condicion_fallida(e):
                raise ConflictoDeEscritura(
                    f"La incidencia {incidencia.id} cambio (version esperada {version_esperada})"
                ) from e
            raise
        return nueva

    def buscar_candidatas(
        self, geohashes: Iterable[str], desde: datetime, tipo: str | None = None
    ) -> list[Registro]:
        """Incidencias abiertas en esas celdas con ultimo reporte desde `desde`.

        Consulta el indice por geohash, que es eventualmente consistente: una incidencia
        recien creada puede tardar un instante en aparecer.
        """
        filtro = Attr("estado").is_in(sorted(ESTADOS_ABIERTOS))
        if tipo:
            filtro = filtro & Attr("tipo").eq(tipo)
        encontradas: dict[str, Registro] = {}
        for celda in dict.fromkeys(geohashes):
            items = _consultar_todo(
                self._tabla,
                IndexName=INDICE_GEOHASH,
                KeyConditionExpression=Key("geohash").eq(celda)
                & Key("ultimo_reporte").gte(a_iso(desde)),
                FilterExpression=filtro,
            )
            for item in items:
                registro = _a_registro(item)
                encontradas[registro.incidencia.id] = registro
        return list(encontradas.values())

    def listar_por_estado(self, estado: EstadoIncidencia, limite: int = 100) -> list[Registro]:
        """Las mas recientes primero. Para el panel de la municipalidad."""
        respuesta = self._tabla.query(
            IndexName=INDICE_ESTADO,
            KeyConditionExpression=Key("estado").eq(estado),
            ScanIndexForward=False,
            Limit=limite,
        )
        return [_a_registro(i) for i in respuesta["Items"]]
