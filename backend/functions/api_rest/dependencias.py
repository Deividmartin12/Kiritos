"""Dependencias de FastAPI: repositorios y control de acceso."""
from functools import lru_cache
from typing import Annotated

import boto3
from fastapi import Depends, HTTPException, Request

from common import config
from common.auth import Usuario, usuario_desde_evento
from common.repositorios.incidencias import RepositorioIncidencias
from common.repositorios.reportes import RepositorioReportes


@lru_cache
def _dynamodb():
    return boto3.resource("dynamodb")


@lru_cache
def firmador_fotos():
    """URLs de lectura de las fotos (solo las usa `/admin`)."""
    from functions.api_rest.fotos import FirmadorFotos

    return FirmadorFotos(config.bucket_fotos())


@lru_cache
def cliente_lugares():
    from common.lugares import crear_cliente

    return crear_cliente()


def repo_incidencias() -> RepositorioIncidencias:
    return RepositorioIncidencias(_dynamodb().Table(config.tabla_incidencias()))


def repo_reportes() -> RepositorioReportes:
    return RepositorioReportes(_dynamodb().Table(config.tabla_reportes()))


def usuario_actual(request: Request) -> Usuario:
    """Exige un token verificado por API Gateway (invitado o cuenta)."""
    usuario = usuario_desde_evento(request.scope.get("aws.event"))
    if usuario is None:
        raise HTTPException(status_code=401, detail="Autenticacion requerida")
    return usuario


def exigir_personal(usuario: Annotated[Usuario, Depends(usuario_actual)]) -> Usuario:
    """Solo trabajadores de la municipalidad. Se aplica a todo el router /admin."""
    if not usuario.es_personal:
        raise HTTPException(status_code=403, detail="Solo personal de la municipalidad")
    return usuario
