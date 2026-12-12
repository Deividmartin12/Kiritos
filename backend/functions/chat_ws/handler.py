"""Lambda del chat ciudadano (API Gateway WebSocket): $connect, $disconnect y $default.

La conversacion se guarda por identidad, no por conexion (docs/decisiones.md #19). API Gateway no
permite enviar mensajes durante `$connect`, asi que el cliente manda `reanudar` al conectar y ahi
el bot saluda o retoma el paso en que iba. Las conexiones del chat ciudadano no se guardan aparte.

Contexto esperado del authorizer (lo define la infraestructura, chat_stack.py):
`sub` o `principalId` = identidad de Cognito; `tipo_identidad` = `invitado` o `cuenta`
(por defecto `invitado`).

El mismo WebSocket sirve al panel de la municipalidad (`?canal=panel`): esas conexiones se
registran en `Conexiones` y solo reciben avisos (ver functions/notificar_stream/panel.py).

"""
import functools
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from common import config
from common.agrupacion import DatosReporte, Parametros, claves_de_busqueda, elegir_incidencia
from common.auth import usuario_desde_evento
from common.geografia import dentro_de_peru
from common.logging import configurar_logs
from common.models import Clasificacion, Conversacion, Incidencia, Paso, TipoIdentidad
from common.repositorios._dynamo import ConflictoDeEscritura
from common.repositorios.conexiones import RepositorioConexiones
from common.repositorios.conversaciones import RegistroConversacion, RepositorioConversaciones
from common.repositorios.guardado import GuardadoDeReportes
from common.repositorios.incidencias import RepositorioIncidencias
from common.repositorios.limites import LimiteDeTasa
from common.repositorios.reportes import RepositorioReportes
from functions.chat_ws import respuestas
from functions.chat_ws.clasificador import clasificar_con_respaldo
from functions.chat_ws.conversacion import (
    PASOS_DE_FOTO,
    aplicar_clasificacion,
    aplicar_descripcion,
    aplicar_direccion,
    aplicar_foto,
    aplicar_punto_direccion,
    aplicar_ubicacion,
    confirmar,
    contar_mensaje,
    descartar_direccion,
    hay_conflicto_sin_resolver,
    limite_alcanzado,
    necesita_geocodificar,
    nueva_conversacion,
    omitir_foto,
    registrar_cercanas,
    resolver_conflicto,
    responder_cercana,
)
from functions.chat_ws.fotos import FotoInvalida, Fotos
from functions.chat_ws.geocodificador import GeocodificacionFallida, ResultadoGeocodificacion
from functions.chat_ws.geocodificador import geocodificar as geocodificar_direccion
from functions.chat_ws.interpretador import Interpretacion, intencion_por_reglas, interpretar
from functions.chat_ws.mensajes import (
    AccionCliente,
    FotoSubida,
    Guardado,
    MensajeInvalido,
    MensajeServidor,
    PedirUrlFoto,
    Reanudar,
    TextoCliente,
    TipoMensajeCliente,
    UbicacionCliente,
    UrlSubida,
    parsear_mensaje_cliente,
    serializar,
)
from functions.chat_ws.reportes import registrar_reporte
from functions.notificar_stream.panel import Panel, es_personal, pide_canal_panel

logger = logging.getLogger(__name__)

# Intentos al guardar si otro mensaje de la misma persona modifico la conversacion a la vez.
_INTENTOS_GUARDADO = 3

_OK = {"statusCode": 200}
_NO_AUTORIZADO = {"statusCode": 403}
_ERROR = {"statusCode": 500}
_LIMITADO = {"statusCode": 429}


@dataclass
class Dependencias:
    """Lo externo, inyectable para las pruebas."""

    conversaciones: RepositorioConversaciones
    # Envia un mensaje a una conexion. No falla si la conexion ya se cerro.
    enviar: Callable[[str, MensajeServidor], None]
    # Entiende un texto libre en un paso. No lanza errores del modelo (ver interpretador.py).
    interpretar: Callable[[str, Paso], Interpretacion]
    # Ubica una direccion cerca de (lat, lon) de la persona. Lanza GeocodificacionFallida.
    geocodificar: Callable[[str, float, float], ResultadoGeocodificacion]
    # URL de subida, verificacion y lectura de la foto (S3).
    fotos: Fotos
    # Clasifica un reporte: (foto o None, descripcion) -> (clasificacion, uso de tokens).
    # No lanza errores del modelo: si falla devuelve la clasificacion de respaldo.
    clasificar: Callable[[bytes | None, str], tuple[Clasificacion, dict]]
    # Incidencias existentes, para buscar las cercanas.
    incidencias: RepositorioIncidencias
    reportes: RepositorioReportes
    # Escribe el reporte y su incidencia en una sola transaccion.
    guardado: GuardadoDeReportes
    # Cuenta los mensajes de cada persona y dice si ya envio demasiados.
    limite: LimiteDeTasa
    parametros: Parametros = field(default_factory=Parametros)
    ahora: Callable[[], datetime] = lambda: datetime.now(UTC)
    # Conexiones del panel de la municipalidad. None: este despliegue no atiende paneles.
    panel: Panel | None = None


def identidad_desde_evento(evento: dict[str, Any]) -> tuple[str, TipoIdentidad] | None:
    """Identidad y tipo de quien escribe, del contexto del authorizer. None si no hay."""
    usuario = usuario_desde_evento(evento)  # Claims anidadas (JWT)
    autorizador = (evento.get("requestContext") or {}).get("authorizer") or {}
    # Contexto plano de un authorizer Lambda de WebSocket: `sub`, o si no, `principalId`.
    identidad = (
        usuario.identidad if usuario else autorizador.get("sub") or autorizador.get("principalId")
    )
    if not identidad:
        return None
    tipo = autorizador.get("tipo_identidad")
    return str(identidad), "cuenta" if tipo == "cuenta" else "invitado"


@dataclass
class _Extras:
    """Resultados de lo que necesita entrada/salida (modelo, S3), calculados antes de `_procesar`.

    Se calculan una sola vez por mensaje, aunque el guardado se reintente.
    """

    interpretacion: Interpretacion | None = None
    url_foto: UrlSubida | None = None
    foto_verificada: bool = False
    foto_invalida: FotoInvalida | None = None
    clasificacion: Clasificacion | None = None
    cercana_buscada: bool = False
    cercana: Incidencia | None = None


def _decision(
    mensaje: TipoMensajeCliente, interpretacion: Interpretacion | None, validas: tuple[str, ...]
) -> str | None:
    """Lo que la persona respondio (boton o texto libre), si es una de las respuestas validas."""
    if isinstance(mensaje, AccionCliente):
        return mensaje.valor if mensaje.valor in validas else None
    if isinstance(mensaje, TextoCliente) and interpretacion is not None:
        return interpretacion.intencion if interpretacion.intencion in validas else None
    return None


def _afina_direccion(
    c: Conversacion, mensaje: TipoMensajeCliente, interpretacion: Interpretacion | None
) -> bool:
    """Texto con una calle o esquina, escrito despues de dar la ubicacion (foto o confirmacion)."""
    if not (isinstance(mensaje, TextoCliente) and interpretacion and interpretacion.direccion):
        return False
    if c.paso not in ("foto", "confirmacion") or hay_conflicto_sin_resolver(c):
        return False
    return interpretacion.intencion not in ("cancelar", "omitir", "confirmar", "si", "no")


def _procesar_foto(
    c: Conversacion, mensaje: TipoMensajeCliente, extras: _Extras, ahora: datetime
) -> tuple[Conversacion, list[MensajeServidor]] | None:
    """Mensajes del paso de la foto, o None si el mensaje no es de la foto."""
    if isinstance(mensaje, PedirUrlFoto) and extras.url_foto:
        return c, [extras.url_foto]
    if isinstance(mensaje, FotoSubida):
        if extras.foto_invalida:
            if extras.foto_invalida.motivo == "servicio":
                return c, [respuestas.error_servicio()]
            return c, [respuestas.error_foto_invalida(), respuestas.pedir_foto()]
        c = aplicar_foto(c, mensaje.foto_key, ahora)
        return c, [respuestas.para_paso(c)]
    quiere_omitir = (
        isinstance(mensaje, AccionCliente) and mensaje.valor == "omitir"
    ) or (
        isinstance(mensaje, TextoCliente)
        and extras.interpretacion is not None
        and extras.interpretacion.intencion == "omitir"
    )
    if quiere_omitir and c.paso == "foto":  # Omitir solo cuando aun se esta decidiendo la foto
        c = omitir_foto(c, ahora)
        return c, [respuestas.para_paso(c)]
    return None


def _procesar(
    c: Conversacion, mensaje: TipoMensajeCliente, extras: _Extras, ahora: datetime
) -> tuple[Conversacion, list[MensajeServidor]]:
    """Aplica un mensaje a la conversacion y devuelve las respuestas. Sin entrada/salida."""
    interpretacion = extras.interpretacion
    if isinstance(mensaje, Reanudar):
        con_avance = bool(c.descripcion) or c.lat is not None
        aviso = [respuestas.retomando(c)] if con_avance else []
        return c, [*aviso, respuestas.para_paso(c)]
    if c.paso in PASOS_DE_FOTO and (resultado := _procesar_foto(c, mensaje, extras, ahora)):
        return resultado
    es_descripcion = (
        isinstance(mensaje, TextoCliente)
        and c.paso == "inicio"
        and interpretacion is not None
        and interpretacion.descripcion
    )
    if es_descripcion:
        c = aplicar_descripcion(c, interpretacion.descripcion, ahora)
        if interpretacion.direccion:
            c = aplicar_direccion(c, interpretacion.direccion, ahora)
        return c, [respuestas.para_paso(c)]
    if c.paso != "guardado" and _decision(mensaje, interpretacion, ("cancelar",)):
        # Empezar de cero: conversacion nueva (contador de mensajes incluido). El limite de tasa
        # por persona vive aparte y no se reinicia, asi que cancelar no sirve para saltarselo.
        nueva = nueva_conversacion(c.identidad, c.tipo_identidad, ahora, c.connection_id)
        return nueva, [respuestas.cancelado()]
    if isinstance(mensaje, UbicacionCliente):
        if not dentro_de_peru(mensaje.lat, mensaje.lon):
            return c, [respuestas.error_ubicacion_fuera_de_peru(), respuestas.para_paso(c)]
        c = aplicar_ubicacion(c, mensaje.lat, mensaje.lon, ahora)
        return c, [respuestas.tras_ubicacion(c)]
    if isinstance(mensaje, TextoCliente) and c.paso == "ubicacion":
        # La ubicacion es obligatoria; una direccion escrita solo la afina (no la reemplaza).
        if interpretacion is not None and interpretacion.direccion:
            c = aplicar_direccion(c, interpretacion.direccion, ahora)
            return c, [respuestas.direccion_anotada(), respuestas.ubicacion_obligatoria()]
        return c, [respuestas.ubicacion_obligatoria()]
    if _afina_direccion(c, mensaje, interpretacion):
        # Con la ubicacion ya dada, una calle o esquina escrita afina el punto del incidente
        # (la persona puede vivir en un lugar y el problema estar en la esquina).
        c = aplicar_direccion(c, interpretacion.direccion, ahora)
        if c.paso == "confirmacion" and c.direccion_estado == "pendiente":
            return c, []  # El handler geocodifica y luego responde con lo que siga
        return c, [respuestas.para_paso(c)]
    if c.paso == "cercanos" and c.cercanas_estado == "preguntada":
        decision = _decision(mensaje, interpretacion, ("si", "no"))
        if decision:
            c = responder_cercana(c, decision == "si", ahora)
            return c, [respuestas.para_paso(c)]
    if c.paso == "confirmacion":
        if hay_conflicto_sin_resolver(c):
            decision = _decision(mensaje, interpretacion, ("si", "no"))
            if decision == "si":  # La foto es correcta: se sigue con ella
                c = resolver_conflicto(c, ahora)
                return c, [respuestas.para_paso(c)]
            if decision == "no":  # Se descarta la foto: se vuelve a clasificar con el texto
                c = omitir_foto(c, ahora)
                return c, [respuestas.sin_la_foto(), respuestas.para_paso(c)]
        elif _decision(mensaje, interpretacion, ("confirmar", "si")):
            return confirmar(c, ahora), []  # El handler guarda y responde con el resultado
    # Los demas mensajes se interpretan en las tareas 4 a 10: por ahora se repite la pregunta.
    if c.paso == "inicio":  # Un saludo o una pregunta: basta con invitar a contar el problema
        return c, [respuestas.para_paso(c)]
    return c, [respuestas.no_entendido(c), respuestas.para_paso(c)]


def _cargar(
    deps: Dependencias, identidad: str, tipo: TipoIdentidad, connection_id: str, ahora: datetime
) -> RegistroConversacion:
    """La conversacion vigente de la persona, o una nueva si no hay."""
    registro = deps.conversaciones.obtener(identidad, ahora)
    if registro:
        return registro
    nueva = nueva_conversacion(identidad, tipo, ahora, connection_id)
    try:
        return RegistroConversacion(nueva, deps.conversaciones.guardar(nueva, None))
    except ConflictoDeEscritura:
        # Otro mensaje la creo a la vez, o queda un registro vencido que DynamoDB aun no borra.
        registro = deps.conversaciones.obtener(identidad, ahora)
        if registro:
            return registro
        return RegistroConversacion(nueva, deps.conversaciones.reemplazar(nueva))


def _ubicar_direccion(
    deps: Dependencias, c: Conversacion, ahora: datetime, ubicadas: dict
) -> tuple[Conversacion, MensajeServidor]:
    """Geocodifica la direccion pendiente. Si no sirve, la conversacion sigue con el GPS."""
    clave = (c.direccion, c.lat_usuario, c.lon_usuario)
    if clave not in ubicadas:  # No se vuelve a consultar si se reintenta el guardado
        try:
            ubicadas[clave] = deps.geocodificar(c.direccion, c.lat_usuario, c.lon_usuario)
        except GeocodificacionFallida as e:
            ubicadas[clave] = e
    resultado = ubicadas[clave]
    if isinstance(resultado, GeocodificacionFallida):
        aviso = respuestas.direccion_no_ubicada(c, por_servicio=resultado.motivo == "servicio")
        return descartar_direccion(c, ahora), aviso
    c = aplicar_punto_direccion(c, resultado.lat, resultado.lon, ahora)
    return c, respuestas.direccion_ubicada(c, resultado.etiqueta)


def _es_cancelar_sin_modelo(mensaje: TipoMensajeCliente) -> bool:
    """Cancelar siempre se puede, incluso con el tope de mensajes alcanzado. Sin llamar al modelo."""
    if isinstance(mensaje, AccionCliente):
        return mensaje.valor == "cancelar"
    return isinstance(mensaje, TextoCliente) and intencion_por_reglas(mensaje.texto) == "cancelar"


def _esperando_respuesta(c: Conversacion) -> bool:
    """Se espera un si, un no o una confirmacion escritos."""
    return c.paso == "confirmacion" or (c.paso == "cercanos" and c.cercanas_estado == "preguntada")


def _preparar(
    deps: Dependencias,
    identidad: str,
    c: Conversacion,
    mensaje: TipoMensajeCliente,
    extras: _Extras,
) -> None:
    """Hace la entrada/salida que el mensaje necesita (modelo, S3), si no se hizo ya."""
    if (
        isinstance(mensaje, TextoCliente)
        and (c.paso in ("inicio", "ubicacion", "foto") or _esperando_respuesta(c))
        and extras.interpretacion is None
    ):
        extras.interpretacion = deps.interpretar(mensaje.texto, c.paso)
    if c.paso not in PASOS_DE_FOTO:
        return
    if isinstance(mensaje, PedirUrlFoto) and extras.url_foto is None:
        extras.url_foto = deps.fotos.url_de_subida(identidad, mensaje.content_type)
    if isinstance(mensaje, FotoSubida) and not extras.foto_verificada:
        try:
            deps.fotos.verificar(identidad, mensaje.foto_key)
        except FotoInvalida as e:
            extras.foto_invalida = e
        extras.foto_verificada = True


def _buscar_cercana(
    deps: Dependencias, identidad: str, tipo: TipoIdentidad, c: Conversacion, ahora: datetime
) -> Incidencia | None:
    """La incidencia abierta, del mismo tipo, cercana y reciente que mas se acerca al reporte.

    Si la consulta falla se sigue sin sugerencia: lo peor es una incidencia duplicada, que el
    personal puede unir (docs/modelo-datos.md). No se bloquea el reporte por esto.
    """
    datos = DatosReporte(
        identidad=identidad,
        tipo_identidad=tipo,
        lat=c.lat,
        lon=c.lon,
        clasificacion=c.clasificacion,
        con_foto=c.foto_key is not None,
        fecha=ahora,
    )
    try:
        celdas = claves_de_busqueda(c.lat, c.lon, deps.parametros)
        candidatas = deps.incidencias.buscar_candidatas(
            celdas, ahora - deps.parametros.ventana, tipo=c.clasificacion.tipo
        )
    except (ClientError, BotoCoreError) as e:
        logger.error("Fallo al buscar incidencias cercanas: %s", type(e).__name__)
        return None
    return elegir_incidencia(datos, [r.incidencia for r in candidatas], deps.parametros)


def _finalizar(deps: Dependencias, identidad: str, c: Conversacion) -> Guardado:
    """Guarda el reporte confirmado y cierra la conversacion. Se puede repetir sin duplicar.

    Si se cae a mitad, la conversacion queda en `guardado` con su `reporte_id` y cualquier mensaje
    posterior lo completa.
    """
    resultado = registrar_reporte(
        c,
        incidencias=deps.incidencias,
        reportes=deps.reportes,
        guardado=deps.guardado,
        params=deps.parametros,
    )
    deps.conversaciones.eliminar(identidad)  # La proxima vez empieza un reporte nuevo
    return respuestas.guardado(
        resultado.incidencia_id, resultado.estado, resultado.unida, c.clasificacion
    )


def _clasificar(deps: Dependencias, identidad: str, c: Conversacion) -> Clasificacion:
    """Clasifica con la descripcion y, si hay, la foto. Sin foto legible, solo con el texto."""
    foto = None
    if c.foto_key:
        try:
            foto = deps.fotos.leer(identidad, c.foto_key)
        except FotoInvalida as e:
            logger.error("No se pudo leer la foto para clasificar: %s", e.motivo)
    clasificacion, uso = deps.clasificar(foto, c.descripcion or "")
    logger.info("Reporte clasificado (uso del modelo: %s)", uso)
    return clasificacion


def _atender_mensaje(
    deps: Dependencias, identidad: str, tipo: TipoIdentidad, connection_id: str, cuerpo: str
) -> None:
    try:
        mensaje = parsear_mensaje_cliente(cuerpo)
    except MensajeInvalido:
        deps.enviar(connection_id, respuestas.error_mensaje_invalido())
        return

    extras = _Extras()
    ubicadas: dict = {}  # Geocodificacion, tambien una sola vez
    for _ in range(_INTENTOS_GUARDADO):
        ahora = deps.ahora()
        registro = _cargar(deps, identidad, tipo, connection_id, ahora)
        conversacion = registro.conversacion
        if conversacion.connection_id != connection_id:
            conversacion = conversacion.model_copy(update={"connection_id": connection_id})
        if conversacion.paso == "guardado":
            # Un guardado anterior quedo a medias, o se confirmo dos veces: se completa y se
            # responde con el mismo resultado (el mensaje de ahora ya no importa).
            deps.enviar(connection_id, _finalizar(deps, identidad, conversacion))
            return
        if limite_alcanzado(conversacion) and not _es_cancelar_sin_modelo(mensaje):
            deps.enviar(connection_id, respuestas.error_demasiados_mensajes())
            return
        _preparar(deps, identidad, conversacion, mensaje, extras)
        nueva, salida = _procesar(conversacion, mensaje, extras, ahora)
        if necesita_geocodificar(nueva):
            nueva, aviso = _ubicar_direccion(deps, nueva, ahora, ubicadas)
            salida = [aviso, *salida]
            if nueva.paso == "confirmacion" and nueva.direccion_estado == "descartada":
                salida.append(respuestas.para_paso(nueva))  # Sigue en el resumen: se repite
        antes = (nueva.paso, nueva.cercanas_estado)
        if nueva.paso == "clasificando" and nueva.clasificacion is None:
            if extras.clasificacion is None:  # Una sola vez, aunque se reintente el guardado
                extras.clasificacion = _clasificar(deps, identidad, nueva)
            nueva = aplicar_clasificacion(nueva, extras.clasificacion, ahora)
        if nueva.paso == "cercanos" and nueva.cercanas_estado is None:
            if not extras.cercana_buscada:  # Idem
                extras.cercana = _buscar_cercana(deps, identidad, tipo, nueva, ahora)
                extras.cercana_buscada = True
            cercana = extras.cercana
            nueva = registrar_cercanas(
                nueva, cercana.id if cercana else None, cercana.num_reportes if cercana else None, ahora
            )
        if (nueva.paso, nueva.cercanas_estado) != antes:
            salida = [*salida, respuestas.para_paso(nueva)]  # Se avanzo: decir lo que sigue
        nueva = contar_mensaje(nueva, ahora)
        try:
            deps.conversaciones.guardar(nueva, registro.version)
        except ConflictoDeEscritura:
            continue
        if nueva.paso == "guardado":  # Confirmado: solo una confirmacion llega hasta aqui
            salida = [_finalizar(deps, identidad, nueva)]
        for respuesta in salida:
            deps.enviar(connection_id, respuesta)
        return
    raise ConflictoDeEscritura("La conversacion cambia demasiado rapido")


def _atender_panel(
    evento: dict[str, Any], deps: Dependencias, ruta: str, connection_id: str, identidad: str
) -> dict[str, Any]:
    """Un panel solo se registra al conectar. Sus mensajes no van al bot."""
    if deps.panel is None or not es_personal(evento):
        return _NO_AUTORIZADO
    if ruta != "$connect":
        return _OK
    try:
        deps.panel.registrar(connection_id, identidad)
    except Exception as e:  # noqa: BLE001
        logger.error("No se pudo registrar el panel: %s", type(e).__name__)
        return _ERROR
    return _OK


def procesar(evento: dict[str, Any], deps: Dependencias) -> dict[str, Any]:
    """Atiende un evento de API Gateway WebSocket."""
    contexto = evento.get("requestContext") or {}
    ruta = contexto.get("routeKey")
    connection_id = contexto.get("connectionId")
    quien = identidad_desde_evento(evento)

    if ruta == "$disconnect":
        # La conversacion queda guardada por identidad. Si era un panel, se borra su conexion.
        if deps.panel and connection_id:
            try:
                deps.panel.quitar(connection_id)
            except Exception as e:  # noqa: BLE001 - el TTL la borra igual
                logger.error("No se pudo borrar la conexion del panel: %s", type(e).__name__)
        return _OK
    if not quien or not connection_id:
        if ruta == "$default" and connection_id:
            deps.enviar(connection_id, respuestas.error_no_autorizado())
        return _NO_AUTORIZADO
    if pide_canal_panel(evento):
        return _atender_panel(evento, deps, ruta, connection_id, quien[0])
    if ruta == "$connect":
        return _OK
    if ruta != "$default":
        return _OK

    identidad, tipo = quien
    try:
        if not deps.limite.permitir(identidad, deps.ahora()):
            deps.enviar(connection_id, respuestas.error_muy_rapido())
            return _LIMITADO
        _atender_mensaje(deps, identidad, tipo, connection_id, evento.get("body") or "")
    except Exception as e:  # noqa: BLE001 - el cliente debe recibir un error, no un corte
        # Solo el tipo: el texto de la excepcion puede incluir lo que escribio la persona.
        logger.error("Fallo al atender un mensaje del chat: %s", type(e).__name__)
        try:
            deps.enviar(connection_id, respuestas.error_servicio())
        except Exception as e2:  # noqa: BLE001
            logger.error("No se pudo avisar del fallo: %s", type(e2).__name__)
        return _ERROR
    return _OK


@functools.lru_cache(maxsize=8)
def _cliente_apigw(endpoint: str):
    import boto3

    return boto3.client("apigatewaymanagementapi", endpoint_url=endpoint)


def _enviador_apigw(evento: dict[str, Any]) -> Callable[[str, MensajeServidor], None]:
    contexto = evento["requestContext"]
    cliente = _cliente_apigw(f"https://{contexto['domainName']}/{contexto['stage']}")

    def enviar(connection_id: str, mensaje: MensajeServidor) -> None:
        try:
            cliente.post_to_connection(
                ConnectionId=connection_id, Data=serializar(mensaje).encode()
            )
        except cliente.exceptions.GoneException:
            logger.info("Conexion cerrada antes de responder")

    return enviar


@functools.lru_cache(maxsize=1)
def _servicios() -> dict[str, Any]:
    """Clientes de AWS. Se crean una vez por contenedor de Lambda y se reutilizan.

    Valida la configuracion antes: si falta algo, la primera invocacion falla con un mensaje que
    lista todo lo que hay que corregir.
    """
    import boto3

    config.validar_entorno()
    dynamodb = boto3.resource("dynamodb")
    return {
        "dynamodb": dynamodb,
        # Reintentos adaptativos para errores transitorios (throttling, servicio no disponible).
        # Espera corta: API Gateway WebSocket aguarda la respuesta como maximo 29 s.
        "bedrock": boto3.client(
            "bedrock-runtime",
            config=Config(read_timeout=10, retries={"max_attempts": 3, "mode": "adaptive"}),
        ),
        "lugares": boto3.client("geo-places"),
        "fotos": Fotos(config.bucket_fotos()),
    }


def construir_dependencias(
    servicios: dict[str, Any], enviar: Callable[[str, MensajeServidor], None]
) -> Dependencias:
    """Une los servicios (reales o simulados) con los repositorios y la logica del chat.

    `servicios` lleva `dynamodb` (recurso), `bedrock` y `lugares` (clientes) y `fotos`. Asi la
    Lambda y el servidor local de desarrollo comparten el mismo cableado.
    """
    dynamodb, bedrock, lugares = servicios["dynamodb"], servicios["bedrock"], servicios["lugares"]
    return Dependencias(
        conversaciones=RepositorioConversaciones(dynamodb.Table(config.tabla_conversaciones())),
        reportes=RepositorioReportes(dynamodb.Table(config.tabla_reportes())),
        guardado=GuardadoDeReportes(
            dynamodb.meta.client, config.tabla_incidencias(), config.tabla_reportes()
        ),
        limite=LimiteDeTasa(dynamodb.Table(config.tabla_limites())),
        enviar=enviar,
        interpretar=lambda texto, paso: interpretar(texto, paso, cliente=bedrock),
        geocodificar=lambda direccion, lat, lon: geocodificar_direccion(
            direccion, lat, lon, cliente=lugares
        ),
        fotos=servicios["fotos"],
        incidencias=RepositorioIncidencias(dynamodb.Table(config.tabla_incidencias())),
        clasificar=lambda foto, descripcion: clasificar_con_respaldo(
            foto, descripcion, cliente=bedrock
        ),
        panel=Panel(RepositorioConexiones(dynamodb.Table(config.tabla_conexiones()))),
    )


def manejador(evento: dict[str, Any], _contexto: Any = None) -> dict[str, Any]:
    """Punto de entrada de la Lambda (`functions.chat_ws.handler.manejador`)."""
    configurar_logs()
    return procesar(evento, construir_dependencias(_servicios(), _enviador_apigw(evento)))
