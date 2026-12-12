"""Autorizador Lambda del WebSocket (solo la ruta `$connect`). Lo define la infraestructura.

API Gateway no valida JWT en un WebSocket y el navegador no puede enviar cabeceras al abrirlo,
asi que las credenciales viajan en la URL (`wss://.../prod?canal=...`). Este autorizador decide
quien es y deja el resultado en el contexto que despues leen `chat_ws` y `notificar_stream`.

Parametros de la URL:
- `canal=panel&token=<ID token de Cognito>`: trabajador de la municipalidad. Exige un token
  valido (firma, emisor, cliente, vigencia, `token_use=id`) y el grupo `municipalidad`.
- `canal=chat&invitado=<id>`: ciudadano sin cuenta. El id lo genera el navegador (16 a 64
  caracteres, letras, numeros, `-` y `_`) y se guarda en el. No prueba nada: sirve para retomar
  la conversacion, no para autenticar. Quien invente ids nuevos esquiva el limite por persona,
  y para eso estan la limitacion de la etapa y el limite de concurrencia (docs/decisiones.md #26).
- `canal=chat&token=<ID token>`: ciudadano con cuenta. Un token invalido se rechaza, no se
  trata como invitado.

`canal` va siempre: es la fuente de identidad de la ruta y API Gateway rechaza la conexion si
falta. Los resultados no se guardan en cache (el WebSocket no lo ofrece): el cache por `canal`
mezclaria a las personas.

Los logs solo llevan motivos fijos: nunca el token, la identidad ni el id de invitado.
"""

import logging
import re
from functools import lru_cache
from typing import Any

import jwt

from common import config
from common.auth import GRUPO_MUNICIPALIDAD, leer_grupos
from common.logging import configurar_logs

logger = logging.getLogger(__name__)

CANAL_PANEL = "panel"
CANAL_CHAT = "chat"

_INVITADO = re.compile(r"[A-Za-z0-9_-]{16,64}")
# Los ID tokens de Cognito se firman con RS256. Cualquier otro algoritmo se rechaza.
_ALGORITMOS = ["RS256"]


@lru_cache(maxsize=1)
def _emisor() -> str:
    pool = config.user_pool_id()
    return f"https://cognito-idp.{pool.split('_')[0]}.amazonaws.com/{pool}"


@lru_cache(maxsize=1)
def _claves() -> jwt.PyJWKClient:
    """Claves publicas del User Pool. El cliente las guarda y las vuelve a pedir si cambian."""
    return jwt.PyJWKClient(f"{_emisor()}/.well-known/jwks.json", cache_keys=True)


def validar_token(token: str) -> dict[str, Any] | None:
    """Las claims de un ID token valido del User Pool, o None."""
    if not token:
        return None
    try:
        clave = _claves().get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            clave.key,
            algorithms=_ALGORITMOS,
            audience=config.cliente_web_id(),
            issuer=_emisor(),
            options={"require": ["exp", "iss", "aud", "sub"]},
        )
    except jwt.PyJWTError as e:  # Firma, vigencia, emisor, cliente o descarga de claves
        logger.info("Token rechazado: %s", type(e).__name__)
        return None
    if claims.get("token_use") != "id":
        logger.info("Token rechazado: no es un ID token")
        return None
    return claims


def _politica(efecto: str, principal: str, recurso: str, contexto: dict[str, Any]) -> dict:
    return {
        "principalId": principal,
        "policyDocument": {
            "Version": "2012-10-17",
            "Statement": [{"Action": "execute-api:Invoke", "Effect": efecto, "Resource": recurso}],
        },
        "context": contexto,
    }


def _denegar(recurso: str, motivo: str) -> dict:
    logger.info("Conexion rechazada: %s", motivo)
    return _politica("Deny", "denegado", recurso, {})


def procesar(
    evento: dict[str, Any], validar=validar_token
) -> dict[str, Any]:
    """Respuesta del autorizador para un evento `$connect`."""
    recurso = evento.get("methodArn", "")
    consulta = evento.get("queryStringParameters") or {}
    canal = consulta.get("canal")
    token = consulta.get("token") or ""

    if canal == CANAL_PANEL:
        claims = validar(token)
        if claims is None:
            return _denegar(recurso, "token del panel invalido")
        grupos = leer_grupos(claims.get("cognito:groups"))
        if GRUPO_MUNICIPALIDAD not in grupos:
            return _denegar(recurso, "la cuenta no es de la municipalidad")
        sub = str(claims["sub"])
        contexto = {
            "sub": sub,
            "tipo_identidad": "cuenta",
            "canal": CANAL_PANEL,
            "grupos": ",".join(sorted(grupos)),
        }
        return _politica("Allow", sub, recurso, contexto)

    if canal == CANAL_CHAT:
        if token:
            claims = validar(token)
            if claims is None:
                return _denegar(recurso, "token del chat invalido")
            sub = str(claims["sub"])
            return _politica(
                "Allow", sub, recurso, {"sub": sub, "tipo_identidad": "cuenta", "canal": CANAL_CHAT}
            )
        invitado = consulta.get("invitado") or ""
        if not _INVITADO.fullmatch(invitado):
            return _denegar(recurso, "id de invitado invalido")
        sub = f"invitado-{invitado}"
        return _politica(
            "Allow", sub, recurso, {"sub": sub, "tipo_identidad": "invitado", "canal": CANAL_CHAT}
        )

    return _denegar(recurso, "canal desconocido")


def manejador(evento: dict[str, Any], _contexto: Any = None) -> dict[str, Any]:
    """Punto de entrada de la Lambda (`functions.autorizador_ws.handler.manejador`)."""
    configurar_logs()
    return procesar(evento)
