"""Rutas publicas (mapa). Sin autenticacion y sin datos de quien reporto ni fotos."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from common.agrupacion import ESTADOS_ABIERTOS
from common.models import EstadoIncidencia, Incidencia
from common.repositorios.incidencias import RepositorioIncidencias
from functions.api_rest.dependencias import repo_incidencias

router = APIRouter(prefix="/publico", tags=["publico"])


# Lo que nunca sale por la API publica.
_PRIVADO = {"atencion"}


@router.get(
    "/incidencias",
    response_model=list[Incidencia],
    response_model_exclude={"__all__": _PRIVADO},
)
def listar_incidencias(
    repo: Annotated[RepositorioIncidencias, Depends(repo_incidencias)],
    estado: EstadoIncidencia | None = None,
    limite: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[Incidencia]:
    """Incidencias abiertas, de la mas reciente a la mas antigua.

    `estado` filtra por uno de los estados abiertos (hoy, todos: pendiente y atendido).
    No devuelve `atencion`: lleva la identidad del trabajador y notas internas.
    """
    if estado is not None and estado not in ESTADOS_ABIERTOS:
        raise HTTPException(status_code=422, detail="Solo se publican incidencias abiertas")
    estados = [estado] if estado else sorted(ESTADOS_ABIERTOS)
    registros = [r for e in estados for r in repo.listar_por_estado(e, limite)]
    registros.sort(key=lambda r: r.incidencia.ultimo_reporte, reverse=True)
    return [r.incidencia for r in registros[:limite]]


@router.get(
    "/incidencias/{incidencia_id}", response_model=Incidencia, response_model_exclude=_PRIVADO
)
def obtener_incidencia(
    incidencia_id: str,
    repo: Annotated[RepositorioIncidencias, Depends(repo_incidencias)],
) -> Incidencia:
    registro = repo.obtener(incidencia_id)
    if registro is None or registro.incidencia.estado not in ESTADOS_ABIERTOS:
        raise HTTPException(status_code=404, detail="Incidencia no encontrada")
    return registro.incidencia
