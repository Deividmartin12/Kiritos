"""Avisos en vivo al panel de la municipalidad (contracts/mensajes-chat.md, "Avisos al panel").

Cada registro del Stream de `Incidencias` se traduce en, como mucho, un aviso `incidencia`.
"""

from typing import Any, Literal

from boto3.dynamodb.types import TypeDeserializer
from pydantic import BaseModel, ConfigDict

from common.models import Incidencia

# nueva: se creo la incidencia. reporte: se le unio otro reporte. cambio: el personal la edito.
MotivoAviso = Literal["nueva", "reporte", "cambio"]

TIPOS_AVISO = ("incidencia",)

_DESERIALIZADOR = TypeDeserializer()
# Atributos internos de la tabla que no son parte de la incidencia.
_INTERNOS = ("version",)


class AvisoIncidencia(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tipo: Literal["incidencia"] = "incidencia"
    motivo: MotivoAviso
    incidencia: Incidencia


def _incidencia(imagen: dict[str, Any] | None) -> Incidencia | None:
    if not imagen:
        return None
    datos = {k: _DESERIALIZADOR.deserialize(v) for k, v in imagen.items() if k not in _INTERNOS}
    return Incidencia.model_validate(datos)


def aviso_desde_registro(registro: dict[str, Any]) -> AvisoIncidencia | None:
    """El aviso de un registro del Stream, o None si no hay nada que avisar.

    No se avisa de borrados ni de escrituras que no cambian la incidencia (solo la version).
    """
    evento = registro.get("eventName")
    cambios = registro.get("dynamodb") or {}
    nueva = _incidencia(cambios.get("NewImage"))
    if nueva is None or evento not in ("INSERT", "MODIFY"):
        return None
    if evento == "INSERT":
        return AvisoIncidencia(motivo="nueva", incidencia=nueva)
    anterior = _incidencia(cambios.get("OldImage"))
    if anterior is None:
        return AvisoIncidencia(motivo="cambio", incidencia=nueva)
    if anterior == nueva:
        return None
    motivo: MotivoAviso = "reporte" if nueva.num_reportes > anterior.num_reportes else "cambio"
    return AvisoIncidencia(motivo=motivo, incidencia=nueva)


def serializar_aviso(aviso: AvisoIncidencia) -> str:
    return aviso.model_dump_json()
