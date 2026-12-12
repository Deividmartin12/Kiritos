"""CRUD de operadores. Solo el gerente. Las cuentas viven en Cognito (grupo `operador`)."""
from typing import Annotated
from urllib.parse import unquote

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field

from common.repositorios.operadores import (
    Operador,
    OperadorEstadoInvalido,
    OperadorNoEncontrado,
    OperadorYaExiste,
    RepositorioOperadores,
)
from functions.api_rest.dependencias import exigir_gerente, repo_operadores

router = APIRouter(
    prefix="/gerente/operadores", tags=["gerente"], dependencies=[Depends(exigir_gerente)]
)

# Validacion simple de correo; la verificacion real la hace Cognito.
_CORREO = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"

Repo = Annotated[RepositorioOperadores, Depends(repo_operadores)]


class NuevoOperador(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    correo: str = Field(pattern=_CORREO, max_length=254)
    nombre: str | None = Field(default=None, max_length=100)


class CambioOperador(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    nombre: str | None = Field(default=None, min_length=1, max_length=100)
    habilitado: bool | None = None


def _correo(valor: str) -> str:
    return unquote(valor).strip().lower()


def _no_encontrado() -> HTTPException:
    return HTTPException(status_code=404, detail="Operador no encontrado")


@router.get("", response_model=list[Operador])
def listar(repo: Repo) -> list[Operador]:
    return repo.listar()


@router.post("", response_model=Operador, status_code=201)
def crear(datos: NuevoOperador, repo: Repo) -> Operador:
    """Crea la cuenta. Cognito envia al correo una clave temporal."""
    try:
        return repo.crear(datos.correo.lower(), datos.nombre)
    except OperadorYaExiste:
        raise HTTPException(status_code=409, detail="Ya existe una cuenta con ese correo") from None


@router.get("/{correo}", response_model=Operador)
def obtener(correo: str, repo: Repo) -> Operador:
    try:
        return repo.obtener(_correo(correo))
    except OperadorNoEncontrado:
        raise _no_encontrado() from None


@router.patch("/{correo}", response_model=Operador)
def actualizar(correo: str, cambio: CambioOperador, repo: Repo) -> Operador:
    """Cambia el nombre o habilita/deshabilita la cuenta (deshabilitar cierra sus sesiones)."""
    if cambio.nombre is None and cambio.habilitado is None:
        raise HTTPException(status_code=422, detail="Indicar nombre, habilitado o ambos")
    try:
        return repo.actualizar(_correo(correo), cambio.nombre, cambio.habilitado)
    except OperadorNoEncontrado:
        raise _no_encontrado() from None


@router.post("/{correo}/reenviar-invitacion", status_code=204)
def reenviar_invitacion(correo: str, repo: Repo) -> Response:
    try:
        repo.reenviar_invitacion(_correo(correo))
    except OperadorNoEncontrado:
        raise _no_encontrado() from None
    except OperadorEstadoInvalido as e:
        raise HTTPException(status_code=409, detail=str(e)) from None
    return Response(status_code=204)


@router.delete("/{correo}", status_code=204)
def eliminar(correo: str, repo: Repo) -> Response:
    try:
        repo.eliminar(_correo(correo))
    except OperadorNoEncontrado:
        raise _no_encontrado() from None
    return Response(status_code=204)
