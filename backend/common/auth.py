"""Identidad de quien llama a la API, leida de las claims del token ya verificado.

API Gateway valida el JWT de Cognito antes de invocar la Lambda; aqui solo se leen las claims.
Se aceptan los dos formatos de evento: HTTP API (`authorizer.jwt.claims`) y REST API
(`authorizer.claims`).
"""
from dataclasses import dataclass
from typing import Any

# Personal de la municipalidad: un solo rol, el grupo de Cognito `municipalidad`. Da acceso al
# panel completo (lista, mapa, estado, prioridad y dashboard). Las cuentas se crean fuera de la
# app (consola o CLI de Cognito).
GRUPO_MUNICIPALIDAD = "municipalidad"
GRUPOS_PERSONAL = frozenset({GRUPO_MUNICIPALIDAD})


@dataclass(frozen=True)
class Usuario:
    identidad: str
    grupos: frozenset[str]

    @property
    def es_personal(self) -> bool:
        """Es trabajador de la municipalidad (grupo `municipalidad`)."""
        return bool(self.grupos & GRUPOS_PERSONAL)


def _grupos(valor: Any) -> frozenset[str]:
    """`cognito:groups` llega como lista, como "a,b" o como "[a b]" segun el tipo de API."""
    if not valor:
        return frozenset()
    if isinstance(valor, list | tuple | set | frozenset):
        return frozenset(str(g) for g in valor)
    texto = str(valor).strip().strip("[]")
    return frozenset(g for g in texto.replace(",", " ").split() if g)


def leer_grupos(valor: Any) -> frozenset[str]:
    """Grupos de Cognito en cualquiera de sus formatos (lista, "a,b" o "[a b]")."""
    return _grupos(valor)


def usuario_desde_evento(evento: dict[str, Any] | None) -> Usuario | None:
    """Devuelve el usuario del evento de API Gateway, o None si no hay token verificado."""
    autorizador = ((evento or {}).get("requestContext") or {}).get("authorizer") or {}
    claims = (autorizador.get("jwt") or {}).get("claims") or autorizador.get("claims") or {}
    identidad = claims.get("sub")
    if not identidad:
        return None
    return Usuario(identidad=str(identidad), grupos=_grupos(claims.get("cognito:groups")))
