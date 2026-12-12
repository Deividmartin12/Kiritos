"""Lambda Notificar: lee el Stream de `Incidencias` y avisa a los paneles conectados.

Disparo: DynamoDB Stream de `Incidencias` (NEW_AND_OLD_IMAGES), ver docs/decisiones.md #8.
Variables: `WS_ENDPOINT` (https://{api}.execute-api.{region}.amazonaws.com/{stage}) y
`TABLA_CONEXIONES`.

Un aviso que no llega no detiene el Stream: el panel recarga la lista al reconectar.
"""

import functools
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from pydantic import ValidationError

from common import config
from common.logging import configurar_logs
from common.repositorios.conexiones import RepositorioConexiones
from functions.notificar_stream.avisos import aviso_desde_registro, serializar_aviso

logger = logging.getLogger(__name__)


@dataclass
class Dependencias:
    conexiones: RepositorioConexiones
    # Envia texto a una conexion. Devuelve False si la conexion ya no existe.
    enviar: Callable[[str, str], bool]
    ahora: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))


def procesar(evento: dict[str, Any], deps: Dependencias) -> dict[str, int]:
    """Envia un aviso por cada cambio de incidencia a cada panel conectado."""
    avisos = []
    for registro in evento.get("Records") or []:
        try:
            aviso = aviso_desde_registro(registro)
        except ValidationError:
            logger.error("Registro del Stream con una incidencia invalida")
            continue
        if aviso:
            avisos.append(serializar_aviso(aviso))
    if not avisos:
        return {"avisos": 0, "enviados": 0}

    enviados = 0
    for conexion in deps.conexiones.listar_panel(deps.ahora()):
        for texto in avisos:
            try:
                if not deps.enviar(conexion.connection_id, texto):
                    deps.conexiones.eliminar(conexion.connection_id)
                    break  # Ya no existe: no se le envia el resto
                enviados += 1
            except Exception as e:  # noqa: BLE001 - un panel caido no debe frenar a los demas
                logger.error("No se pudo avisar a un panel: %s", type(e).__name__)
                break
    logger.info("Avisos al panel: %d avisos, %d envios", len(avisos), enviados)
    return {"avisos": len(avisos), "enviados": enviados}


@functools.lru_cache(maxsize=1)
def _servicios() -> Dependencias:
    import boto3

    cliente = boto3.client("apigatewaymanagementapi", endpoint_url=config.ws_endpoint())

    def enviar(connection_id: str, texto: str) -> bool:
        try:
            cliente.post_to_connection(ConnectionId=connection_id, Data=texto.encode())
        except cliente.exceptions.GoneException:
            return False
        return True

    tabla = boto3.resource("dynamodb").Table(config.tabla_conexiones())
    return Dependencias(conexiones=RepositorioConexiones(tabla), enviar=enviar)


def manejador(evento: dict[str, Any], _contexto: Any = None) -> dict[str, int]:
    """Punto de entrada de la Lambda (`functions.notificar_stream.handler.manejador`)."""
    configurar_logs()
    return procesar(evento, _servicios())
