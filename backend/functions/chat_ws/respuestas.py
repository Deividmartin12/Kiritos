"""Plantillas de las respuestas del bot.

Todo el texto que ve la persona sale de aqui, nunca del modelo. Las plantillas no repiten lo que
escribio la persona: asi un texto malicioso no puede hacer que el bot diga algo arbitrario.
"""
from common.models import Clasificacion, Conversacion, EstadoIncidencia
from functions.chat_ws.conversacion import hay_conflicto_sin_resolver
from functions.chat_ws.mensajes import (
    Bot,
    ErrorServidor,
    Guardado,
    MensajeServidor,
    Opcion,
    PedirUbicacion,
    Resumen,
)

AVISO_SEGURIDAD = "Si hay peligro, no te acerques a la zona."


def saludo() -> Bot:
    return Bot(
        paso="inicio",
        texto=(
            "Hola, soy el asistente para reportar incidencias urbanas como inundaciones o "
            "alcantarillas tapadas. Cuéntame qué está ocurriendo con tus palabras. "
            + AVISO_SEGURIDAD
        ),
    )


def pedir_ubicacion() -> PedirUbicacion:
    return PedirUbicacion(
        texto=(
            "Gracias. Ahora necesito saber dónde ocurre. Usa tu ubicación actual (o márcala en el mapa) y, si el "
            "problema está en otra calle o esquina, escríbela después."
        ),
        permite_mapa=True,
    )


def ubicacion_obligatoria() -> PedirUbicacion:
    return PedirUbicacion(
        texto=(
            "Necesito la ubicación para registrar el reporte. Usa tu ubicación actual; si no "
            "puedes o no quieres usar el GPS, marca el punto en el mapa."
        ),
        permite_mapa=True,
    )


def pedir_descripcion_tras_ubicacion() -> Bot:
    return Bot(
        paso="inicio",
        texto=(
            "Recibí tu ubicación. Cuéntame qué está ocurriendo y, si el problema está en otra "
            "calle o esquina, dime cuál."
        ),
    )


def tras_ubicacion(c: Conversacion) -> MensajeServidor:
    """Respuesta despues de recibir un punto: sigue con lo que falte."""
    if c.paso == "inicio":  # La persona dio la ubicacion antes que la descripcion.
        return pedir_descripcion_tras_ubicacion()
    return para_paso(c)


def direccion_anotada() -> Bot:
    return Bot(
        paso="ubicacion",
        texto="Anoté la dirección. Igual necesito tu ubicación para registrar el reporte.",
    )


def direccion_ubicada(c: Conversacion, etiqueta: str) -> Bot:
    """`etiqueta` viene de Location Service, no de la persona ni del modelo."""
    return Bot(
        paso=c.paso,
        texto=f"Ubiqué la dirección: {etiqueta[:150]}. Usaré ese punto para el reporte.",
    )


def direccion_no_ubicada(c: Conversacion, *, por_servicio: bool = False) -> Bot:
    causa = "No pude consultar la dirección ahora." if por_servicio else (
        "No pude ubicar esa dirección cerca de ti."
    )
    return Bot(paso=c.paso, texto=f"{causa} Usaré tu ubicación para el reporte.")


def pedir_foto() -> Bot:
    return Bot(
        paso="foto",
        texto=(
            "Si puedes hacerlo sin riesgo, una foto ayuda a atender más rápido. "
            "Si no, puedes omitirla. Si el problema está en otra calle o esquina, escríbela."
        ),
        opciones=[Opcion(valor="omitir", etiqueta="Omitir")],
    )


def clasificando() -> Bot:
    return Bot(paso="clasificando", texto="Estoy revisando tu reporte, un momento.")


def pregunta_cercana(c: Conversacion) -> Bot:
    n = c.cercana_reportes or 1
    hay = "Hay 1 reporte cercano" if n == 1 else f"Hay {n} reportes cercanos"
    return Bot(
        paso="cercanos",
        texto=f"{hay} del mismo tipo en esta zona. ¿Es la misma situación?",
        opciones=[
            Opcion(valor="si", etiqueta="Sí, es la misma"),
            Opcion(valor="no", etiqueta="No, es otra"),
        ],
    )


# Como se nombra cada tipo ante la persona. Es texto fijo: nunca sale del modelo.
_TIPO = {
    "inundacion": "una inundación",
    "atoro": "una alcantarilla o desagüe tapado",
    "otro": "otra situación",
}


def pregunta_conflicto(c: Conversacion) -> Bot:
    """La foto y el texto se contradicen. La clasificacion sigue lo que muestra la foto."""
    return Bot(
        paso="confirmacion",
        texto=(
            "Tu descripción y la foto no parecen coincidir. "
            f"Según la foto, parece {_TIPO[c.clasificacion.tipo]}. ¿Es correcto?"
        ),
        opciones=[
            Opcion(valor="si", etiqueta="Sí, es correcto"),
            Opcion(valor="no", etiqueta="No, usar solo mi descripción"),
        ],
    )


def sin_la_foto() -> Bot:
    return Bot(paso="clasificando", texto="Entendido, seguiré solo con tu descripción.")


def resumen(c: Conversacion) -> Resumen:
    """Resumen para confirmar. Solo usa datos fijos del reporte, no repite lo que escribio."""
    k = c.clasificacion
    lineas = [
        "Revisa tu reporte:",
        f"• Qué: {_TIPO[k.tipo]}",
        f"• Gravedad: {k.severidad}",
        "• Ubicación: la dirección que escribiste"
        if c.direccion_estado == "resuelta"
        else "• Ubicación: la que compartiste",
        f"• Foto: {'sí' if c.foto_key else 'no'}",
        "• Se sumará a un reporte cercano que ya existe"
        if c.cercanas_estado == "misma"
        else "• Se registrará como un reporte nuevo",
    ]
    if not c.foto_key:
        lineas.append("Sin foto, el personal revisará tu reporte antes de derivarlo.")
    return Resumen(
        texto="\n".join(lineas),
        opciones=[Opcion(valor="confirmar", etiqueta="Confirmar y enviar")],
    )


def guardado(
    incidencia_id: str, estado: EstadoIncidencia, unida: bool, clasificacion: Clasificacion
) -> Guardado:
    texto = (
        "Listo, sumé tu reporte a uno que ya existía en la zona."
        if unida
        else "Listo, registré tu reporte."
    )
    texto += " Gracias por avisar."
    if estado == "pendiente":
        texto += " El personal lo revisará pronto."
    else:  # Se sumo a una incidencia ya derivada
        texto += " Ya fue derivado a la institución que corresponde."
    return Guardado(
        texto=texto,
        incidencia_id=incidencia_id,
        estado=estado,
        tipo_incidencia=clasificacion.tipo,
        severidad=clasificacion.severidad,
    )


def retomando(c: Conversacion) -> Bot:
    return Bot(paso=c.paso, texto="Retomemos donde ibas.")


def cancelado() -> Bot:
    return Bot(
        paso="inicio",
        texto=(
            "Listo, cancelé este reporte. Cuando quieras empezar otro, cuéntame qué está "
            "ocurriendo."
        ),
    )


def no_entendido(c: Conversacion) -> Bot:
    return Bot(paso=c.paso, texto="No pude usar ese mensaje en este momento.")


def para_paso(c: Conversacion) -> MensajeServidor:
    """La pregunta que corresponde al paso actual de la conversacion."""
    if c.paso == "inicio":
        return saludo()
    if c.paso == "ubicacion":
        return pedir_ubicacion()
    if c.paso == "foto":
        return pedir_foto()
    if c.paso == "clasificando":
        return clasificando()
    if c.paso == "cercanos":
        # Mientras se busca no hay pregunta que hacer: el handler resuelve la busqueda enseguida.
        return pregunta_cercana(c) if c.cercanas_estado == "preguntada" else clasificando()
    if c.paso == "confirmacion":
        return pregunta_conflicto(c) if hay_conflicto_sin_resolver(c) else resumen(c)
    # `guardado` no tiene pregunta: el handler responde con el resultado.
    raise NotImplementedError(f"Sin respuesta para el paso {c.paso!r}")


# --- Errores (codigos del contrato: contracts/mensajes-chat.md) -------------------------


def error_mensaje_invalido() -> ErrorServidor:
    return ErrorServidor(
        codigo="mensaje_invalido", texto="No entendí el mensaje. Intenta de nuevo."
    )


def error_ubicacion_fuera_de_peru() -> ErrorServidor:
    return ErrorServidor(
        codigo="ubicacion_invalida",
        texto="Esa ubicación está fuera de Perú. Revisa el punto e inténtalo de nuevo.",
    )


def error_foto_invalida() -> ErrorServidor:
    return ErrorServidor(
        codigo="foto_invalida",
        texto="No pude usar esa foto. Prueba con otra (JPEG o PNG) o puedes omitirla.",
    )


def error_servicio() -> ErrorServidor:
    return ErrorServidor(
        codigo="servicio_no_disponible",
        texto=(
            "Tuvimos un problema y no pudimos procesar tu mensaje. Lo que enviaste antes sigue "
            "guardado; intenta de nuevo en un momento."
        ),
    )


def error_demasiados_mensajes() -> ErrorServidor:
    return ErrorServidor(
        codigo="demasiados_mensajes",
        texto=(
            "Llegaste al límite de mensajes de esta conversación. Escribe «cancelar» para "
            "empezar un reporte nuevo."
        ),
    )


def error_muy_rapido() -> ErrorServidor:
    return ErrorServidor(
        codigo="demasiados_mensajes",
        texto="Estás enviando mensajes muy rápido. Espera un momento e inténtalo de nuevo.",
    )


def error_no_autorizado() -> ErrorServidor:
    return ErrorServidor(codigo="no_autorizado", texto="No pudimos identificar tu sesión.")
