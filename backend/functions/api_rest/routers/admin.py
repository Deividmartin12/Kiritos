"""Rutas del panel de la municipalidad. Todas exigen el grupo 'municipalidad'."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict

from common.models import EstadoIncidencia, Incidencia, Reporte
from common.repositorios._dynamo import ConflictoDeEscritura
from common.repositorios.incidencias import RepositorioIncidencias
from common.repositorios.reportes import RepositorioReportes
from functions.api_rest.dependencias import exigir_municipalidad, repo_incidencias, repo_reportes

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(exigir_municipalidad)])

REINTENTOS_ESTADO = 3


class CambioEstado(BaseModel):
    model_config = ConfigDict(extra="forbid")
    estado: EstadoIncidencia


class DetalleIncidencia(BaseModel):
    incidencia: Incidencia
    reportes: list[Reporte]


def _o_404(registro):
    if registro is None:
        raise HTTPException(status_code=404, detail="Incidencia no encontrada")
    return registro


@router.get("/incidencias", response_model=list[Incidencia])
def listar_incidencias(
    repo: Annotated[RepositorioIncidencias, Depends(repo_incidencias)],
    estado: EstadoIncidencia = "pendiente_validacion",
    limite: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[Incidencia]:
    """Lista del panel por estado, de la mas reciente a la mas antigua."""
    return [r.incidencia for r in repo.listar_por_estado(estado, limite)]


@router.get("/incidencias/{incidencia_id}", response_model=DetalleIncidencia)
def detalle_incidencia(
    incidencia_id: str,
    incidencias: Annotated[RepositorioIncidencias, Depends(repo_incidencias)],
    reportes: Annotated[RepositorioReportes, Depends(repo_reportes)],
) -> DetalleIncidencia:
    """La incidencia con todos sus reportes (incluye identidad y `foto_key`)."""
    registro = _o_404(incidencias.obtener(incidencia_id))
    return DetalleIncidencia(
        incidencia=registro.incidencia,
        reportes=reportes.listar_de_incidencia(incidencia_id),
    )


@router.get("/incidencias/{incidencia_id}/reportes", response_model=list[Reporte])
def reportes_de_incidencia(
    incidencia_id: str,
    incidencias: Annotated[RepositorioIncidencias, Depends(repo_incidencias)],
    reportes: Annotated[RepositorioReportes, Depends(repo_reportes)],
) -> list[Reporte]:
    _o_404(incidencias.obtener(incidencia_id))
    return reportes.listar_de_incidencia(incidencia_id)


@router.patch("/incidencias/{incidencia_id}/estado", response_model=Incidencia)
def cambiar_estado(
    incidencia_id: str,
    cambio: CambioEstado,
    repo: Annotated[RepositorioIncidencias, Depends(repo_incidencias)],
) -> Incidencia:
    """Valida, atiende, resuelve o descarta. Usa el control de version de la incidencia."""
    for _ in range(REINTENTOS_ESTADO):
        registro = _o_404(repo.obtener(incidencia_id))
        actualizada = registro.incidencia.model_copy(update={"estado": cambio.estado})
        try:
            repo.actualizar(actualizada, registro.version)
        except ConflictoDeEscritura:
            continue
        return actualizada
    raise HTTPException(status_code=409, detail="La incidencia cambio mientras se actualizaba")
