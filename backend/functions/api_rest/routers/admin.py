"""Rutas del panel de la municipalidad. Todas exigen el grupo `municipalidad`."""
from typing import Annotated, get_args

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, model_validator

from common.models import EstadoIncidencia, Incidencia, Prioridad, Reporte
from common.repositorios._dynamo import ConflictoDeEscritura
from common.repositorios.incidencias import RepositorioIncidencias
from common.repositorios.reportes import RepositorioReportes
from functions.api_rest.dependencias import (
    exigir_personal,
    firmador_fotos,
    repo_incidencias,
    repo_reportes,
)
from functions.api_rest.fotos import FirmadorFotos

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(exigir_personal)])

REINTENTOS_ESTADO = 3


class CambioEstado(BaseModel):
    model_config = ConfigDict(extra="forbid")
    estado: EstadoIncidencia


class CambioIncidencia(BaseModel):
    """Cambios que hace el personal: estado, prioridad o ambos (al menos uno)."""

    model_config = ConfigDict(extra="forbid")
    estado: EstadoIncidencia | None = None
    prioridad: Prioridad | None = None

    @model_validator(mode="after")
    def _alguno(self):
        if self.estado is None and self.prioridad is None:
            raise ValueError("Indicar estado, prioridad o ambos")
        return self


class ReporteAdmin(Reporte):
    """El reporte con la URL para ver su foto (vence en minutos; no se guarda)."""

    foto_url: str | None = None


class DetalleIncidencia(BaseModel):
    incidencia: Incidencia
    reportes: list[ReporteAdmin]


def _con_foto(reportes: list[Reporte], firmador: FirmadorFotos) -> list[ReporteAdmin]:
    return [
        ReporteAdmin(**r.model_dump(), foto_url=firmador.url(r.foto_key)) for r in reportes
    ]


def _o_404(registro):
    if registro is None:
        raise HTTPException(status_code=404, detail="Incidencia no encontrada")
    return registro


@router.get("/incidencias", response_model=list[Incidencia])
def listar_incidencias(
    repo: Annotated[RepositorioIncidencias, Depends(repo_incidencias)],
    estado: EstadoIncidencia | None = None,
    limite: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[Incidencia]:
    """Lista del panel, de la mas reciente a la mas antigua.

    Sin `estado` devuelve todos los estados (hasta `limite` por estado).
    """
    estados = [estado] if estado else list(get_args(EstadoIncidencia))
    registros = [r for e in estados for r in repo.listar_por_estado(e, limite)]
    registros.sort(key=lambda r: r.incidencia.ultimo_reporte, reverse=True)
    return [r.incidencia for r in registros]


@router.get("/incidencias/{incidencia_id}", response_model=DetalleIncidencia)
def detalle_incidencia(
    incidencia_id: str,
    incidencias: Annotated[RepositorioIncidencias, Depends(repo_incidencias)],
    reportes: Annotated[RepositorioReportes, Depends(repo_reportes)],
    firmador: Annotated[FirmadorFotos, Depends(firmador_fotos)],
) -> DetalleIncidencia:
    """La incidencia con todos sus reportes (identidad, `foto_key` y `foto_url` para verla)."""
    registro = _o_404(incidencias.obtener(incidencia_id))
    return DetalleIncidencia(
        incidencia=registro.incidencia,
        reportes=_con_foto(reportes.listar_de_incidencia(incidencia_id), firmador),
    )


@router.get("/incidencias/{incidencia_id}/reportes", response_model=list[ReporteAdmin])
def reportes_de_incidencia(
    incidencia_id: str,
    incidencias: Annotated[RepositorioIncidencias, Depends(repo_incidencias)],
    reportes: Annotated[RepositorioReportes, Depends(repo_reportes)],
    firmador: Annotated[FirmadorFotos, Depends(firmador_fotos)],
) -> list[ReporteAdmin]:
    _o_404(incidencias.obtener(incidencia_id))
    return _con_foto(reportes.listar_de_incidencia(incidencia_id), firmador)


def _aplicar_cambio(repo: RepositorioIncidencias, incidencia_id: str, cambios: dict):
    """Aplica los cambios con el control de version de la incidencia (reintenta si choca)."""
    for _ in range(REINTENTOS_ESTADO):
        registro = _o_404(repo.obtener(incidencia_id))
        actualizada = registro.incidencia.model_copy(update=cambios)
        try:
            repo.actualizar(actualizada, registro.version)
        except ConflictoDeEscritura:
            continue
        return actualizada
    raise HTTPException(status_code=409, detail="La incidencia cambio mientras se actualizaba")


@router.patch("/incidencias/{incidencia_id}", response_model=Incidencia)
def cambiar_incidencia(
    incidencia_id: str,
    cambio: CambioIncidencia,
    repo: Annotated[RepositorioIncidencias, Depends(repo_incidencias)],
) -> Incidencia:
    """Cambia estado y/o prioridad. El personal puede corregir la prioridad automatica."""
    return _aplicar_cambio(repo, incidencia_id, cambio.model_dump(exclude_none=True))


@router.patch("/incidencias/{incidencia_id}/estado", response_model=Incidencia)
def cambiar_estado(
    incidencia_id: str,
    cambio: CambioEstado,
    repo: Annotated[RepositorioIncidencias, Depends(repo_incidencias)],
) -> Incidencia:
    """Valida, atiende, resuelve o descarta. Usa el control de version de la incidencia."""
    return _aplicar_cambio(repo, incidencia_id, {"estado": cambio.estado})
