"""Agrupacion de reportes en incidencias por cercania, tipo y tiempo. Logica pura: sin AWS.

Orquestacion esperada en la Lambda (los repositorios se escriben aparte):
  1. claves = claves_de_busqueda(lat, lon, params)        -> consultar el GSI por geohash
  2. candidatas = incidencias abiertas en esas celdas
  3. elegida = elegir_incidencia(datos, candidatas, params)
  4. si elegida: identidades = identidades ya registradas en Reportes de esa incidencia
        incidencia = aplicar_reporte(elegida, datos, identidades, params)
     si no:      incidencia = crear_incidencia(datos, params)
  5. guardar con escritura condicional (evita duplicados por reportes simultaneos)

Todas las fechas deben tener zona horaria (usar UTC).
"""
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

from common import geohash
from common.models import (
    Clasificacion,
    EstadoIncidencia,
    Incidencia,
    Prioridad,
    Severidad,
    TipoIdentidad,
)

_ORDEN: tuple[str, ...] = ("baja", "media", "alta")
ESTADOS_ABIERTOS: frozenset[str] = frozenset({"pendiente_validacion", "validada", "en_atencion"})


@dataclass(frozen=True)
class Parametros:
    """Valores de partida. Calibrar con datos reales y con la municipalidad (docs/decisiones.md)."""

    precision: int = 7
    radio_m: float = 100.0
    ventana: timedelta = timedelta(hours=4)
    umbral_personas: int = 3
    confianza_validacion: float = 0.8

    def __post_init__(self) -> None:
        if self.radio_m <= 0 or self.umbral_personas < 2 or self.ventana <= timedelta(0):
            raise ValueError("Parametros de agrupacion invalidos")


@dataclass(frozen=True)
class DatosReporte:
    """Un reporte ya clasificado, antes de asignarle una incidencia."""

    identidad: str
    tipo_identidad: TipoIdentidad
    lat: float
    lon: float
    clasificacion: Clasificacion
    con_foto: bool
    fecha: datetime


def _exigir_zona_horaria(*fechas: datetime) -> None:
    if any(f.tzinfo is None for f in fechas):
        raise ValueError("Las fechas deben tener zona horaria (usar UTC)")


def _mayor(a: str, b: str) -> str:
    return a if _ORDEN.index(a) >= _ORDEN.index(b) else b


def claves_de_busqueda(lat: float, lon: float, params: Parametros) -> list[str]:
    """Celda del reporte y sus vecinas, para consultar el GSI por geohash.

    Falla si el radio supera el lado de la celda en esa latitud: la busqueda 3x3 podria
    perder incidencias cercanas. En ese caso, bajar la precision o el radio.
    """
    celda = geohash.encode(lat, lon, params.precision)
    lado = geohash.lado_minimo_m(celda)
    if params.radio_m > lado:
        raise ValueError(
            f"radio_m={params.radio_m} supera el lado de la celda ({lado:.0f} m) "
            f"con precision {params.precision} en esta latitud. Bajar el radio o la precision."
        )
    return geohash.celda_con_vecinos(celda)


def calcular_prioridad(severidad: Severidad, num_personas: int, params: Parametros) -> Prioridad:
    """Severidad, subida un nivel si hay suficientes personas distintas."""
    indice = _ORDEN.index(severidad)
    if num_personas >= params.umbral_personas:
        indice = min(indice + 1, len(_ORDEN) - 1)
    return _ORDEN[indice]  # type: ignore[return-value]


def estado_inicial(datos: DatosReporte, params: Parametros) -> EstadoIncidencia:
    """Conservador: solo se valida sola con foto, sin conflicto y con confianza alta.

    Regla provisional: un invitado con severidad alta queda pendiente (por decidir con la
    municipalidad, ver docs/flujo-conversacion.md).
    """
    c = datos.clasificacion
    if not datos.con_foto or c.conflicto or c.confianza < params.confianza_validacion:
        return "pendiente_validacion"
    if datos.tipo_identidad == "invitado" and c.severidad == "alta":
        return "pendiente_validacion"
    return "validada"


def elegir_incidencia(
    datos: DatosReporte, candidatas: Iterable[Incidencia], params: Parametros
) -> Incidencia | None:
    """La incidencia abierta, del mismo tipo, dentro del radio y la ventana, mas cercana."""
    _exigir_zona_horaria(datos.fecha)
    limite = datos.fecha - params.ventana
    mejor: tuple[float, Incidencia] | None = None
    for inc in candidatas:
        _exigir_zona_horaria(inc.ultimo_reporte)
        if inc.estado not in ESTADOS_ABIERTOS or inc.tipo != datos.clasificacion.tipo:
            continue
        if inc.ultimo_reporte < limite:
            continue
        d = geohash.distancia_m(datos.lat, datos.lon, inc.lat, inc.lon)
        if d > params.radio_m:
            continue
        if mejor is None or d < mejor[0] or (d == mejor[0] and inc.ultimo_reporte > mejor[1].ultimo_reporte):
            mejor = (d, inc)
    return mejor[1] if mejor else None


def crear_incidencia(
    datos: DatosReporte, params: Parametros, *, incidencia_id: str | None = None
) -> Incidencia:
    _exigir_zona_horaria(datos.fecha)
    c = datos.clasificacion
    return Incidencia(
        id=incidencia_id or uuid.uuid4().hex,
        tipo=c.tipo,
        severidad=c.severidad,
        prioridad=calcular_prioridad(c.severidad, 1, params),
        num_reportes=1,
        num_personas=1,
        con_foto=datos.con_foto,
        lat=datos.lat,
        lon=datos.lon,
        geohash=geohash.encode(datos.lat, datos.lon, params.precision),
        estado=estado_inicial(datos, params),
        creada=datos.fecha,
        ultimo_reporte=datos.fecha,
    )


def aplicar_reporte(
    incidencia: Incidencia,
    datos: DatosReporte,
    identidades_previas: Iterable[str],
    params: Parametros,
) -> Incidencia:
    """Suma un reporte a una incidencia existente.

    - La ubicacion y el geohash de la incidencia no cambian (punto de anclaje estable).
    - La severidad es la mayor vista; la prioridad nunca baja.
    - El estado no cambia aqui (validar o descartar queda para el personal).
    """
    _exigir_zona_horaria(datos.fecha, incidencia.ultimo_reporte)
    personas = set(identidades_previas) | {datos.identidad}
    severidad = _mayor(incidencia.severidad, datos.clasificacion.severidad)
    prioridad = _mayor(incidencia.prioridad, calcular_prioridad(severidad, len(personas), params))
    return Incidencia.model_validate(
        {
            **incidencia.model_dump(),
            "severidad": severidad,
            "prioridad": prioridad,
            "num_reportes": incidencia.num_reportes + 1,
            "num_personas": len(personas),
            "con_foto": incidencia.con_foto or datos.con_foto,
            "ultimo_reporte": max(incidencia.ultimo_reporte, datos.fecha),
        }
    )
