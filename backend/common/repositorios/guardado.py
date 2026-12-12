"""Guardado atomico de un reporte junto con su incidencia (una transaccion de DynamoDB).

Un reporte y su incidencia deben guardarse juntos: si solo se guardara uno, el conteo de reportes
y de personas de la incidencia no coincidiria con los reportes que hay. `TransactWriteItems`
escribe los dos o ninguno. Cada escritura es condicional:
- el reporte solo se crea si no existe (repetir un guardado no lo duplica);
- una incidencia nueva solo se crea si no existe;
- una incidencia existente solo se actualiza si su `version` es la esperada (concurrencia
  optimista, igual que `RepositorioIncidencias.actualizar`).
"""
from typing import Any

from botocore.exceptions import ClientError

from common.models import Incidencia, Reporte
from common.repositorios._dynamo import ConflictoDeEscritura, a_dynamo


class ReporteYaGuardado(Exception):
    """Ese reporte ya estaba guardado: un guardado anterior termino bien."""


def _motivos(error: ClientError) -> list[str]:
    """Codigos de cancelacion de cada operacion de la transaccion, en orden."""
    razones = error.response.get("CancellationReasons") or []
    return [r.get("Code", "None") for r in razones]


class GuardadoDeReportes:
    def __init__(self, cliente, tabla_incidencias: str, tabla_reportes: str) -> None:
        """`cliente` es el cliente de bajo nivel de DynamoDB que acepta valores de Python
        (`boto3.resource("dynamodb").meta.client`)."""
        self._cliente = cliente
        self._tabla_incidencias = tabla_incidencias
        self._tabla_reportes = tabla_reportes

    def _poner_reporte(self, reporte: Reporte) -> dict[str, Any]:
        return {
            "Put": {
                "TableName": self._tabla_reportes,
                "Item": a_dynamo(reporte.model_dump()),
                "ConditionExpression": "attribute_not_exists(incidencia_id)",
            }
        }

    def _ejecutar(self, operaciones: list[dict[str, Any]]) -> list[str]:
        """Ejecuta la transaccion. Devuelve los motivos de cancelacion, o [] si se guardo."""
        try:
            self._cliente.transact_write_items(TransactItems=operaciones)
        except ClientError as e:
            if e.response.get("Error", {}).get("Code") != "TransactionCanceledException":
                raise
            return _motivos(e) or ["Desconocido", "Desconocido"]
        return []

    def crear_incidencia_con_reporte(self, incidencia: Incidencia, reporte: Reporte) -> None:
        """Crea una incidencia nueva (version 1) y su primer reporte.

        Lanza ReporteYaGuardado si ya existian (un intento anterior termino bien) y
        ConflictoDeEscritura si la transaccion choco con otra y conviene reintentar.
        """
        item = a_dynamo(incidencia.model_dump())
        item["version"] = 1
        motivos = self._ejecutar(
            [
                {
                    "Put": {
                        "TableName": self._tabla_incidencias,
                        "Item": item,
                        "ConditionExpression": "attribute_not_exists(id)",
                    }
                },
                self._poner_reporte(reporte),
            ]
        )
        self._interpretar(motivos, version_en_juego=False)

    def sumar_reporte(
        self, incidencia: Incidencia, version_esperada: int, reporte: Reporte
    ) -> int:
        """Guarda el reporte y reemplaza la incidencia si su version sigue siendo la esperada.

        Devuelve la nueva version. Lanza ReporteYaGuardado si el reporte ya existia y
        ConflictoDeEscritura si otro proceso cambio la incidencia (hay que releer y reintentar).
        """
        item = a_dynamo(incidencia.model_dump())
        nueva = version_esperada + 1
        item["version"] = nueva
        motivos = self._ejecutar(
            [
                {
                    "Put": {
                        "TableName": self._tabla_incidencias,
                        "Item": item,
                        "ConditionExpression": "#v = :esperada",
                        "ExpressionAttributeNames": {"#v": "version"},
                        "ExpressionAttributeValues": {":esperada": version_esperada},
                    }
                },
                self._poner_reporte(reporte),
            ]
        )
        self._interpretar(motivos, version_en_juego=True)
        return nueva

    @staticmethod
    def _interpretar(motivos: list[str], *, version_en_juego: bool) -> None:
        """Traduce los motivos de cancelacion: [incidencia, reporte]."""
        if not motivos:
            return
        incidencia, reporte = (motivos + ["None", "None"])[:2]
        if reporte == "ConditionalCheckFailed":
            raise ReporteYaGuardado("El reporte ya estaba guardado")
        if incidencia == "ConditionalCheckFailed":
            if version_en_juego:
                raise ConflictoDeEscritura("La incidencia cambio (version distinta)")
            raise ReporteYaGuardado("La incidencia ya existia")  # Reintento de una creacion
        # TransactionConflict, ThrottlingError, etc.: otro proceso toca los mismos items.
        raise ConflictoDeEscritura(f"Transaccion cancelada: {incidencia}, {reporte}")
