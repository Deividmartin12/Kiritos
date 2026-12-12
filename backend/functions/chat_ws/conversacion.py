"""Estado de la conversacion: logica pura, sin entrada/salida.

Todas las funciones reciben una Conversacion y devuelven una nueva. El paso siguiente se calcula
en codigo segun el primer dato obligatorio que falte; nunca lo decide el modelo.
"""
import uuid
from datetime import datetime
from typing import get_args

from common.models import Clasificacion, Conversacion, Paso, TipoIdentidad
from common.repositorios._dynamo import ttl_desde
from common.repositorios.esquemas import CONVERSACION_TTL_HORAS

ORDEN_PASOS: tuple[str, ...] = get_args(Paso)
# Lo que hay que borrar cuando cambia algo que afecta a la busqueda de incidencias cercanas.
_SIN_CERCANAS: dict = {
    "incidencia_cercana_id": None,
    "cercanas_estado": None,
    "cercana_reportes": None,
}
# Desde `cercanos` los pasos avanzan por eventos (respuestas del usuario), no por datos faltantes.
_PASOS_POR_EVENTO = ORDEN_PASOS[ORDEN_PASOS.index("cercanos") :]


# Pasos en los que se puede enviar o cambiar la foto: desde que se pide hasta la confirmacion.
PASOS_DE_FOTO = ("foto", "clasificando", "cercanos", "confirmacion")

# Tope de mensajes por conversacion. Una conversacion normal usa unos 10: el tope acota el costo
# de las llamadas al modelo si alguien escribe sin parar. Valor provisional.
MAX_MENSAJES = 60


def limite_alcanzado(c: Conversacion) -> bool:
    return c.mensajes >= MAX_MENSAJES


def contar_mensaje(c: Conversacion, ahora: datetime) -> Conversacion:
    """Cuenta un mensaje recibido. Tambien renueva `actualizada` y `ttl`: mientras la persona
    escribe, la conversacion no debe vencer aunque el mensaje no cambie ningun dato."""
    return c.model_copy(
        update={
            "mensajes": c.mensajes + 1,
            "actualizada": ahora,
            "ttl": ttl_desde(ahora, CONVERSACION_TTL_HORAS),
        }
    )


def nueva_conversacion(
    identidad: str, tipo_identidad: TipoIdentidad, ahora: datetime, connection_id: str | None = None
) -> Conversacion:
    return Conversacion(
        identidad=identidad,
        tipo_identidad=tipo_identidad,
        paso="inicio",
        connection_id=connection_id,
        actualizada=ahora,
        ttl=ttl_desde(ahora, CONVERSACION_TTL_HORAS),
    )


def siguiente_paso(c: Conversacion) -> Paso:
    """Primer paso cuyo dato obligatorio falta. Pura: solo mira los datos y el paso actual.

    inicio (descripcion) -> ubicacion (lat y lon) -> foto (clave u omitida, es opcional)
    -> clasificando (clasificacion). Despues se avanza solo por eventos: nunca retrocede.
    """
    if not c.descripcion:
        return "inicio"
    if c.lat is None or c.lon is None:
        return "ubicacion"
    if c.foto_key is None and not c.foto_omitida:
        return "foto"
    if c.clasificacion is None:
        return "clasificando"
    return c.paso if c.paso in _PASOS_POR_EVENTO else "cercanos"


def _actualizar(c: Conversacion, ahora: datetime, **cambios) -> Conversacion:
    """Aplica los cambios, valida el modelo, recalcula el paso y renueva `actualizada` y `ttl`."""
    datos = c.model_dump() | cambios
    datos["actualizada"] = ahora
    datos["ttl"] = ttl_desde(ahora, CONVERSACION_TTL_HORAS)
    parcial = Conversacion.model_validate(datos)
    return parcial.model_copy(update={"paso": siguiente_paso(parcial)})


def aplicar_descripcion(c: Conversacion, texto: str, ahora: datetime) -> Conversacion:
    """Fija la descripcion. Si cambia, la clasificacion y la incidencia cercana quedan viejas."""
    texto = texto.strip()
    if not texto:
        raise ValueError("La descripcion no puede estar vacia")
    if texto == c.descripcion:
        return _actualizar(c, ahora)
    return _actualizar(
        c,
        ahora,
        descripcion=texto,
        clasificacion=None,
        conflicto_resuelto=False,
        **_SIN_CERCANAS,
    )


def _volver_a_cercanos(c: Conversacion) -> dict:
    """Si el punto cambia despues de `cercanos`, hay que buscar de nuevo en la zona nueva."""
    cambios: dict = dict(_SIN_CERCANAS)
    if c.paso in _PASOS_POR_EVENTO:
        cambios["paso"] = "cercanos"
    return cambios


def aplicar_direccion(c: Conversacion, direccion: str, ahora: datetime) -> Conversacion:
    """Guarda la direccion escrita, pendiente de geocodificar.

    Si ya habia una direccion que afino el punto, el punto vuelve a la ubicacion de la persona.
    """
    direccion = direccion.strip()
    if not direccion:
        raise ValueError("La direccion no puede estar vacia")
    if direccion == c.direccion:
        return _actualizar(c, ahora)
    cambios: dict = {"direccion": direccion, "direccion_estado": "pendiente"}
    if c.direccion_estado == "resuelta":
        cambios |= {"lat": c.lat_usuario, "lon": c.lon_usuario} | _volver_a_cercanos(c)
    return _actualizar(c, ahora, **cambios)


def aplicar_ubicacion(c: Conversacion, lat: float, lon: float, ahora: datetime) -> Conversacion:
    """Fija la ubicacion de la persona (GPS o mapa) y con ella el punto del incidente.

    Una direccion escrita queda pendiente: hay que validarla de nuevo contra la ubicacion nueva.
    """
    if (lat, lon) == (c.lat_usuario, c.lon_usuario):
        return _actualizar(c, ahora)
    return _actualizar(
        c,
        ahora,
        lat=lat,
        lon=lon,
        lat_usuario=lat,
        lon_usuario=lon,
        direccion_estado="pendiente" if c.direccion else None,
        **_volver_a_cercanos(c),
    )


def necesita_geocodificar(c: Conversacion) -> bool:
    """Hay una direccion por validar y ya se conoce la ubicacion de la persona."""
    anclada = c.lat_usuario is not None and c.lon_usuario is not None
    return c.direccion_estado == "pendiente" and anclada


def aplicar_punto_direccion(
    c: Conversacion, lat: float, lon: float, ahora: datetime
) -> Conversacion:
    """La direccion se geocodifico dentro del radio: ese punto pasa a ser el del incidente."""
    if c.direccion_estado != "pendiente":
        raise ValueError("No hay una direccion pendiente de geocodificar")
    return _actualizar(
        c, ahora, lat=lat, lon=lon, direccion_estado="resuelta", **_volver_a_cercanos(c)
    )


def descartar_direccion(c: Conversacion, ahora: datetime) -> Conversacion:
    """No se pudo usar la direccion: el punto sigue siendo la ubicacion de la persona."""
    if c.direccion_estado != "pendiente":
        raise ValueError("No hay una direccion pendiente de geocodificar")
    return _actualizar(c, ahora, direccion_estado="descartada")


def aplicar_foto(c: Conversacion, foto_key: str, ahora: datetime) -> Conversacion:
    """Registra la foto subida. Cambia la evidencia, asi que hay que clasificar de nuevo."""
    if not foto_key:
        raise ValueError("La clave de la foto no puede estar vacia")
    if foto_key == c.foto_key:
        return _actualizar(c, ahora)  # La misma foto otra vez: nada cambia
    return _actualizar(
        c,
        ahora,
        foto_key=foto_key,
        foto_omitida=False,
        clasificacion=None,
        conflicto_resuelto=False,
        **_SIN_CERCANAS,
    )


def omitir_foto(c: Conversacion, ahora: datetime) -> Conversacion:
    """La persona decide seguir sin foto. Omitir es valido."""
    if c.foto_key is None:
        return _actualizar(c, ahora, foto_omitida=True)
    # Quita una foto ya subida: la evidencia cambia y hay que clasificar de nuevo.
    return _actualizar(
        c,
        ahora,
        foto_key=None,
        foto_omitida=True,
        clasificacion=None,
        conflicto_resuelto=False,
        **_SIN_CERCANAS,
    )


def aplicar_clasificacion(
    c: Conversacion, clasificacion: Clasificacion, ahora: datetime
) -> Conversacion:
    return _actualizar(c, ahora, clasificacion=clasificacion)


def avanzar_a(c: Conversacion, paso: Paso, ahora: datetime) -> Conversacion:
    """Mueve la conversacion a un paso por evento (`cercanos`, `confirmacion`, `guardado`).

    Solo avanza y solo si ya estan todos los datos de los pasos anteriores.
    """
    if paso not in _PASOS_POR_EVENTO:
        raise ValueError(f"El paso {paso!r} se calcula por datos, no por evento")
    minimo = siguiente_paso(c)
    if minimo not in _PASOS_POR_EVENTO:
        raise ValueError(f"Faltan datos del paso {minimo!r}")
    if ORDEN_PASOS.index(paso) < ORDEN_PASOS.index(c.paso):
        raise ValueError(f"No se puede retroceder de {c.paso!r} a {paso!r}")
    datos = c.model_dump() | {"paso": paso, "actualizada": ahora}
    datos["ttl"] = ttl_desde(ahora, CONVERSACION_TTL_HORAS)
    return Conversacion.model_validate(datos)


def registrar_cercanas(
    c: Conversacion, incidencia_id: str | None, num_reportes: int | None, ahora: datetime
) -> Conversacion:
    """Anota el resultado de buscar incidencias cercanas.

    Sin incidencia, pasa directo a la confirmacion. Con una, queda esperando el si o el no.
    """
    if c.paso != "cercanos" or c.cercanas_estado is not None:
        raise ValueError("No hay una busqueda de incidencias cercanas pendiente")
    if incidencia_id is None:
        c = _actualizar(c, ahora, cercanas_estado="sin_cercanas")
        return avanzar_a(c, "confirmacion", ahora)
    return _actualizar(
        c,
        ahora,
        incidencia_cercana_id=incidencia_id,
        cercanas_estado="preguntada",
        cercana_reportes=num_reportes,
    )


def responder_cercana(c: Conversacion, es_la_misma: bool, ahora: datetime) -> Conversacion:
    """La persona dice si es la misma situacion. Despues sigue la confirmacion."""
    if c.paso != "cercanos" or c.cercanas_estado != "preguntada":
        raise ValueError("No hay una incidencia cercana por confirmar")
    if es_la_misma:
        cambios: dict = {"cercanas_estado": "misma"}
    else:
        cambios = {
            "cercanas_estado": "distinta",
            "incidencia_cercana_id": None,
            "cercana_reportes": None,
        }
    return avanzar_a(_actualizar(c, ahora, **cambios), "confirmacion", ahora)


def hay_conflicto_sin_resolver(c: Conversacion) -> bool:
    """La foto y el texto se contradicen y la persona aun no dijo cual es correcto."""
    return c.clasificacion is not None and c.clasificacion.conflicto and not c.conflicto_resuelto


def resolver_conflicto(c: Conversacion, ahora: datetime) -> Conversacion:
    """La persona dice que la foto es correcta. La clasificacion se queda tal cual (con su
    marca de conflicto, que el personal ve) y el reporte seguira pendiente de validacion."""
    if c.paso != "confirmacion" or not hay_conflicto_sin_resolver(c):
        raise ValueError("No hay un conflicto por resolver")
    return _actualizar(c, ahora, conflicto_resuelto=True)


def confirmar(c: Conversacion, ahora: datetime) -> Conversacion:
    """La persona confirma el reporte. Fija el id del reporte y pasa a `guardado`.

    El guardado real lo hace el handler despues de escribir esta conversacion con una escritura
    condicional: asi, si llegan dos confirmaciones a la vez, solo una crea el reporte.
    """
    if c.paso != "confirmacion":
        raise ValueError("Solo se confirma en el paso de confirmacion")
    if hay_conflicto_sin_resolver(c):
        raise ValueError("Hay un conflicto entre la foto y el texto por resolver")
    c = _actualizar(c, ahora, reporte_id=uuid.uuid4().hex)
    return avanzar_a(c, "guardado", ahora)
