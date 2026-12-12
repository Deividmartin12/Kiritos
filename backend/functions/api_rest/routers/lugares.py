"""Busqueda de lugares para ubicarse (Amazon Location Service). Abierta, como el chat de invitado.

Un invitado no tiene token (su id lo genera el navegador y no prueba nada), asi que no se puede
exigir uno. El costo se acota con la limitacion propia de esta ruta en API Gateway (infra).
"""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from common.lugares import LugaresNoDisponible, buscar_lugares, lugar_inverso
from functions.api_rest.dependencias import cliente_lugares

router = APIRouter(prefix="/publico/lugares", tags=["lugares"])


class LugarOut(BaseModel):
    lat: float
    lon: float
    etiqueta: str
    tipo: str


@router.get("/buscar", response_model=list[LugarOut])
def buscar(
    cliente: Annotated[object, Depends(cliente_lugares)],
    q: Annotated[str, Query(min_length=3, max_length=200)],
    lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
    lon: Annotated[float | None, Query(ge=-180, le=180)] = None,
) -> list[LugarOut]:
    """Hasta 5 lugares para el texto (calle y numero, esquina o referencia). `lat` y `lon`, juntos, favorecen lo cercano."""
    if (lat is None) != (lon is None):
        raise HTTPException(status_code=422, detail="Envia lat y lon juntos")
    try:
        lugares = buscar_lugares(q, lat, lon, cliente=cliente)
    except LugaresNoDisponible as e:
        raise HTTPException(status_code=502, detail="No pude consultar las direcciones ahora") from e
    return [LugarOut(**vars(x)) for x in lugares]


@router.get("/inversa", response_model=LugarOut)
def inversa(
    cliente: Annotated[object, Depends(cliente_lugares)],
    lat: Annotated[float, Query(ge=-90, le=90)],
    lon: Annotated[float, Query(ge=-180, le=180)],
) -> LugarOut:
    """La direccion mas cercana a unas coordenadas (para mostrar donde esta la persona)."""
    try:
        lugar = lugar_inverso(lat, lon, cliente=cliente)
    except LugaresNoDisponible as e:
        raise HTTPException(status_code=502, detail="No pude consultar las direcciones ahora") from e
    if lugar is None:
        raise HTTPException(status_code=404, detail="Sin direccion para ese punto")
    return LugarOut(**vars(lugar))
