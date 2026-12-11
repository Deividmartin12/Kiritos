"""Rutas de la persona autenticada (invitado o cuenta). Solo ve sus propios datos."""
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from common.auth import Usuario
from common.models import Reporte
from common.repositorios.reportes import RepositorioReportes
from functions.api_rest.dependencias import repo_reportes, usuario_actual

router = APIRouter(prefix="/ciudadano", tags=["ciudadano"])


@router.get("/reportes", response_model=list[Reporte])
def mis_reportes(
    usuario: Annotated[Usuario, Depends(usuario_actual)],
    repo: Annotated[RepositorioReportes, Depends(repo_reportes)],
    limite: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[Reporte]:
    """Reportes de quien llama, del mas reciente al mas antiguo. La identidad sale del token."""
    return repo.listar_de_identidad(usuario.identidad, limite)
