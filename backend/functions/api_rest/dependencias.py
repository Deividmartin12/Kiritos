"""Dependencias de FastAPI: repositorios y control de acceso."""
from functools import lru_cache
from typing import Annotated

import boto3
from fastapi import Depends, HTTPException, Request

from common import config
from common.auth import GRUPO_GERENTE, Usuario, usuario_desde_evento
from common.repositorios.incidencias import RepositorioIncidencias
from common.repositorios.operadores import RepositorioOperadores
from common.repositorios.reportes import RepositorioReportes


@lru_cache
def _dynamodb():
    return boto3.resource("dynamodb")


@lru_cache
def cliente_lugares():
    from common.lugares import crear_cliente

    return crear_cliente()


def repo_incidencias() -> RepositorioIncidencias:
    return RepositorioIncidencias(_dynamodb().Table(config.tabla_incidencias()))


def repo_reportes() -> RepositorioReportes:
    return RepositorioReportes(_dynamodb().Table(config.tabla_reportes()))


def repo_operadores() -> RepositorioOperadores:
    return RepositorioOperadores(boto3.client("cognito-idp"), config.user_pool_id())


def usuario_actual(request: Request) -> Usuario:
    """Exige un token verificado por API Gateway (invitado o cuenta)."""
    usuario = usuario_desde_evento(request.scope.get("aws.event"))
    if usuario is None:
        raise HTTPException(status_code=401, detail="Autenticacion requerida")
    return usuario


def exigir_personal(usuario: Annotated[Usuario, Depends(usuario_actual)]) -> Usuario:
    """Verifica el rol operador o gerente. Se aplica a todo el router /admin."""
    if not usuario.es_personal:
        raise HTTPException(status_code=403, detail="Solo personal de la municipalidad")
    return usuario


def exigir_gerente(usuario: Annotated[Usuario, Depends(usuario_actual)]) -> Usuario:
    """Solo el gerente. Se aplica al router de gestion de operadores."""
    if GRUPO_GERENTE not in usuario.grupos:
        raise HTTPException(status_code=403, detail="Solo el gerente puede gestionar operadores")
    return usuario
