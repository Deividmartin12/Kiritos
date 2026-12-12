"""Guarda el reporte confirmado y lo agrupa en una incidencia.

Se puede repetir sin duplicar nada: el `reporte_id` lo fija la conversacion al confirmar, y la
incidencia nueva usa un id derivado de ese `reporte_id`. Si un intento anterior termino (o se
cayo a medias), repetirlo devuelve el mismo resultado. El estado inicial de la incidencia lo
calculan las reglas de `common.agrupacion` a partir de la foto, el conflicto y la confianza,
nunca el texto de la persona.
"""
import uuid
from dataclasses import dataclass

from common import geohash
from common.agrupacion import (
    ESTADOS_ABIERTOS,
    DatosReporte,
    Parametros,
    aplicar_reporte,
    crear_incidencia,
)
from common.models import Conversacion, EstadoIncidencia, Reporte
from common.repositorios._dynamo import ConflictoDeEscritura
from common.repositorios.guardado import GuardadoDeReportes, ReporteYaGuardado
from common.repositorios.incidencias import RepositorioIncidencias
from common.repositorios.reportes import RepositorioReportes

# Intentos si otra persona modifica la misma incidencia a la vez (cada intento relee y reaplica).
_INTENTOS = 5
_ESPACIO_DE_IDS = uuid.UUID("5e3b6f0a-7c1d-4a52-9a43-2f7d2b1c8e90")


@dataclass(frozen=True)
class ResultadoGuardado:
    incidencia_id: str
    estado: EstadoIncidencia
    unida: bool  # True si se sumo a una incidencia que ya existia


def id_de_incidencia_nueva(reporte_id: str) -> str:
    """Mismo `reporte_id`, misma incidencia nueva: permite repetir la creacion sin duplicarla."""
    return uuid.uuid5(_ESPACIO_DE_IDS, reporte_id).hex


def registrar_reporte(
    c: Conversacion,
    *,
    incidencias: RepositorioIncidencias,
    reportes: RepositorioReportes,
    guardado: GuardadoDeReportes,
    params: Parametros,
) -> ResultadoGuardado:
    if not c.reporte_id or c.paso != "guardado":
        raise ValueError("La conversacion no esta confirmada")
    if c.clasificacion is None or c.lat is None or c.lon is None or not c.descripcion:
        raise ValueError("Faltan datos del reporte")

    reporte_id = c.reporte_id
    destino = c.incidencia_cercana_id if c.cercanas_estado == "misma" else None
    propia = id_de_incidencia_nueva(reporte_id)

    def resultado_de(incidencia_id: str) -> ResultadoGuardado:
        registro = incidencias.obtener(incidencia_id)
        if registro is None:  # No deberia pasar: el reporte y la incidencia se guardan juntos
            raise ConflictoDeEscritura(f"No se encontro la incidencia {incidencia_id}")
        return ResultadoGuardado(incidencia_id, registro.incidencia.estado, incidencia_id == destino)

    # Un intento anterior pudo terminar: el reporte esta bajo la incidencia a la que se sumo o
    # bajo la que se creo.
    for candidata in filter(None, (destino, propia)):
        if reportes.obtener(candidata, reporte_id):
            return resultado_de(candidata)

    datos = DatosReporte(
        identidad=c.identidad,
        tipo_identidad=c.tipo_identidad,
        lat=c.lat,
        lon=c.lon,
        clasificacion=c.clasificacion,
        con_foto=c.foto_key is not None,
        fecha=c.actualizada,
    )

    def reporte_para(incidencia_id: str) -> Reporte:
        return Reporte(
            id=reporte_id,
            incidencia_id=incidencia_id,
            identidad=c.identidad,
            tipo_identidad=c.tipo_identidad,
            descripcion=c.descripcion,
            foto_key=c.foto_key,
            lat=c.lat,
            lon=c.lon,
            geohash=geohash.encode(c.lat, c.lon, params.precision),
            clasificacion=c.clasificacion,
            fecha=c.actualizada,
        )

    for _ in range(_INTENTOS):
        if destino:
            registro = incidencias.obtener(destino)
            sigue_valida = (
                registro is not None
                and registro.incidencia.estado in ESTADOS_ABIERTOS
                and registro.incidencia.tipo == c.clasificacion.tipo
            )
            if sigue_valida:
                actualizada = aplicar_reporte(
                    registro.incidencia, datos, reportes.identidades_de(destino), params
                )
                try:
                    guardado.sumar_reporte(actualizada, registro.version, reporte_para(destino))
                except ReporteYaGuardado:
                    return resultado_de(destino)
                except ConflictoDeEscritura:
                    continue  # Otro reporte toco la incidencia: releer y reaplicar
                return ResultadoGuardado(destino, actualizada.estado, True)
            # Se cerro o cambio mientras la persona confirmaba: el reporte abre una incidencia.
        nueva = crear_incidencia(datos, params, incidencia_id=propia)
        try:
            guardado.crear_incidencia_con_reporte(nueva, reporte_para(propia))
        except ReporteYaGuardado:
            return resultado_de(propia)
        except ConflictoDeEscritura:
            continue
        return ResultadoGuardado(propia, nueva.estado, False)
    raise ConflictoDeEscritura("La incidencia cambia demasiado rapido")
