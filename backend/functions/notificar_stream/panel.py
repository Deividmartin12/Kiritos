"""Conexiones del panel de la municipalidad sobre el mismo WebSocket del chat.

API Gateway envia `$connect` y `$disconnect` a una sola Lambda (la del chat), asi que esta logica
se invoca desde `functions/chat_ws/handler.py`. Vive aqui porque es la parte del aviso al panel.

El panel abre el WebSocket con `?canal=panel`. Contexto esperado del authorizer (chat_stack.py):
`sub` = identidad de Cognito, `grupos` = grupos de Cognito (por ejemplo "municipalidad") y
`canal` = "panel" si la conexion se abrio con ese parametro. Un panel no conversa con el bot.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from common.auth import GRUPOS_PERSONAL, leer_grupos, usuario_desde_evento
from common.repositorios.conexiones import RepositorioConexiones

logger = logging.getLogger(__name__)

CANAL_PANEL = "panel"


@dataclass
class Panel:
    conexiones: RepositorioConexiones
    ahora: Callable[[], datetime] = lambda: datetime.now(UTC)

    def registrar(self, connection_id: str, identidad: str) -> None:
        self.conexiones.guardar(connection_id, identidad, self.ahora())

    def quitar(self, connection_id: str) -> None:
        self.conexiones.eliminar(connection_id)


def _autorizador(evento: dict[str, Any]) -> dict[str, Any]:
    return (evento.get("requestContext") or {}).get("authorizer") or {}


def pide_canal_panel(evento: dict[str, Any]) -> bool:
    """La conexion es (o pide ser) del panel: `?canal=panel` en `$connect`, o el authorizer."""
    consulta = evento.get("queryStringParameters") or {}
    return consulta.get("canal") == CANAL_PANEL or _autorizador(evento).get("canal") == CANAL_PANEL


def es_personal(evento: dict[str, Any]) -> bool:
    """Trabajador de la municipalidad, segun las claims (JWT) o el contexto plano del authorizer."""
    usuario = usuario_desde_evento(evento)
    grupos = usuario.grupos if usuario else leer_grupos(_autorizador(evento).get("grupos"))
    return bool(grupos & GRUPOS_PERSONAL)
