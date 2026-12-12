"""Acceso a la tabla Conversaciones (una por identidad, con TTL)."""
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from botocore.exceptions import ClientError

from common.models import Conversacion
from common.repositorios._dynamo import ConflictoDeEscritura, a_dynamo, es_condicion_fallida


@dataclass(frozen=True)
class RegistroConversacion:
    """Una conversacion con su version de escritura (control de concurrencia optimista)."""

    conversacion: Conversacion
    version: int


def _a_registro(item: dict[str, Any]) -> RegistroConversacion:
    datos = dict(item)
    version = int(datos.pop("version"))
    return RegistroConversacion(Conversacion.model_validate(datos), version)


class RepositorioConversaciones:
    def __init__(self, tabla) -> None:
        self._tabla = tabla

    def obtener(self, identidad: str, ahora: datetime) -> RegistroConversacion | None:
        """Lee la conversacion de una persona.

        DynamoDB tarda hasta 48 h en borrar un registro vencido, asi que una conversacion con
        `ttl` pasado se trata como inexistente (ver docs/modelo-datos.md).
        """
        if ahora.tzinfo is None:
            raise ValueError("Las fechas deben tener zona horaria (usar UTC)")
        item = self._tabla.get_item(Key={"identidad": identidad}, ConsistentRead=True).get("Item")
        if not item or int(item["ttl"]) <= ahora.timestamp():
            return None
        return _a_registro(item)

    def guardar(self, conversacion: Conversacion, version_esperada: int | None) -> int:
        """Guarda la conversacion y devuelve la nueva version.

        `version_esperada=None` crea el registro y falla si ya existe (o si hay uno vencido
        que DynamoDB aun no borro: en ese caso usar `reemplazar`). Con un numero, solo
        escribe si la version guardada es esa. Si otro proceso la cambio antes, lanza
        ConflictoDeEscritura: quien llama debe releer y reintentar.
        """
        item = a_dynamo(conversacion.model_dump())
        nueva = 1 if version_esperada is None else version_esperada + 1
        item["version"] = nueva
        if version_esperada is None:
            condicion: dict[str, Any] = {"ConditionExpression": "attribute_not_exists(identidad)"}
        else:
            condicion = {
                "ConditionExpression": "#v = :esperada",
                "ExpressionAttributeNames": {"#v": "version"},
                "ExpressionAttributeValues": {":esperada": version_esperada},
            }
        try:
            self._tabla.put_item(Item=item, **condicion)
        except ClientError as e:
            if es_condicion_fallida(e):
                raise ConflictoDeEscritura(
                    f"La conversacion de {conversacion.identidad} cambio "
                    f"(version esperada {version_esperada})"
                ) from e
            raise
        return nueva

    def reemplazar(self, conversacion: Conversacion) -> int:
        """Escribe la conversacion con version 1, sin condicion.

        Para empezar de nuevo (reiniciar, o sustituir una conversacion vencida o terminada).
        """
        item = a_dynamo(conversacion.model_dump())
        item["version"] = 1
        self._tabla.put_item(Item=item)
        return 1

    def eliminar(self, identidad: str) -> None:
        self._tabla.delete_item(Key={"identidad": identidad})
