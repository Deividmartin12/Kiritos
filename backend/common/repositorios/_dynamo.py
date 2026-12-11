"""Utilidades comunes para los repositorios de DynamoDB."""
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from botocore.exceptions import ClientError


class ConflictoDeEscritura(Exception):
    """La condicion de la escritura no se cumplio (ya existe, o la version cambio)."""


def a_iso(fecha: datetime) -> str:
    """ISO 8601 UTC de formato fijo (siempre con microsegundos).

    Se usa como clave de orden: con formato variable el orden alfabetico no coincide con el
    cronologico ("12:00:00Z" se ordena despues de "12:00:00.5Z").
    """
    if fecha.tzinfo is None:
        raise ValueError("Las fechas deben tener zona horaria (usar UTC)")
    return fecha.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def ttl_desde(fecha: datetime, horas: float) -> int:
    """Segundos desde epoch en que DynamoDB puede borrar el registro (atributo TTL)."""
    if fecha.tzinfo is None:
        raise ValueError("Las fechas deben tener zona horaria (usar UTC)")
    return int(fecha.timestamp() + horas * 3600)


def a_dynamo(valor: Any) -> Any:
    """Convierte a tipos que DynamoDB acepta: sin float, fechas como texto, sin None."""
    if isinstance(valor, datetime):
        return a_iso(valor)
    if isinstance(valor, float):
        return Decimal(str(valor))
    if isinstance(valor, dict):
        return {k: a_dynamo(v) for k, v in valor.items() if v is not None}
    if isinstance(valor, list | tuple | set):
        return [a_dynamo(v) for v in valor]
    return valor


def es_condicion_fallida(error: ClientError) -> bool:
    return error.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException"
