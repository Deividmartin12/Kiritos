"""Estado puro de la conversacion y repositorio de Conversaciones."""
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from common.models import Clasificacion
from common.repositorios._dynamo import ConflictoDeEscritura
from common.repositorios.conversaciones import RepositorioConversaciones
from functions.chat_ws.conversacion import (
    MAX_MENSAJES,
    aplicar_clasificacion,
    aplicar_descripcion,
    aplicar_direccion,
    aplicar_foto,
    aplicar_punto_direccion,
    aplicar_ubicacion,
    avanzar_a,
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
    siguiente_paso,
)

AHORA = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
DESPUES = AHORA + timedelta(minutes=5)
LAT, LON = -12.0464, -77.0428
CLASIF = Clasificacion(tipo="atoro", severidad="media", confianza=0.8, resumen="rejilla tapada")


def nueva():
    return nueva_conversacion("id-1", "invitado", AHORA, connection_id="c1")


def con_datos(foto=True):
    c = aplicar_descripcion(nueva(), "Alcantarilla tapada", AHORA)
    c = aplicar_ubicacion(c, LAT, LON, AHORA)
    c = aplicar_foto(c, "fotos/id-1/1.jpg", AHORA) if foto else omitir_foto(c, AHORA)
    return aplicar_clasificacion(c, CLASIF, AHORA)


# --- siguiente_paso ---------------------------------------------------------------------


def test_conversacion_nueva_empieza_en_inicio():
    c = nueva()
    assert c.paso == "inicio"
    assert c.ttl == int((AHORA + timedelta(hours=24)).timestamp())
    assert siguiente_paso(c) == "inicio"


@pytest.mark.parametrize(
    ("datos", "esperado"),
    [
        ({}, "inicio"),
        ({"lat": LAT, "lon": LON}, "inicio"),  # sin descripcion
        ({"descripcion": "x"}, "ubicacion"),
        ({"descripcion": "x", "lat": LAT}, "ubicacion"),  # falta lon
        ({"descripcion": "x", "lat": LAT, "lon": LON}, "foto"),
        ({"descripcion": "x", "lat": LAT, "lon": LON, "foto_omitida": True}, "clasificando"),
        ({"descripcion": "x", "lat": LAT, "lon": LON, "foto_key": "k"}, "clasificando"),
        (
            {"descripcion": "x", "lat": LAT, "lon": LON, "foto_key": "k", "clasificacion": CLASIF},
            "cercanos",
        ),
    ],
)
def test_siguiente_paso_segun_datos(datos, esperado):
    c = nueva().model_copy(update=datos)
    assert siguiente_paso(c) == esperado


@pytest.mark.parametrize("paso", ["cercanos", "confirmacion", "guardado"])
def test_pasos_por_evento_se_conservan(paso):
    c = con_datos().model_copy(update={"paso": paso})
    assert siguiente_paso(c) == paso


# --- transiciones -----------------------------------------------------------------------


def test_varios_datos_saltan_pasos():
    c = aplicar_descripcion(nueva(), "Alcantarilla tapada en Av. Grau 450", AHORA)
    assert c.paso == "ubicacion"
    c = aplicar_ubicacion(c, LAT, LON, AHORA)
    assert c.paso == "foto"


def test_ubicacion_antes_que_descripcion_no_salta_la_descripcion():
    c = aplicar_ubicacion(nueva(), LAT, LON, AHORA)
    assert c.paso == "inicio"
    assert (c.lat, c.lon) == (LAT, LON)


def test_descripcion_se_recorta_y_no_puede_estar_vacia():
    assert aplicar_descripcion(nueva(), "  hola  ", AHORA).descripcion == "hola"
    with pytest.raises(ValueError, match="vacia"):
        aplicar_descripcion(nueva(), "   ", AHORA)


def test_descripcion_demasiado_larga_se_rechaza():
    with pytest.raises(ValidationError):
        aplicar_descripcion(nueva(), "x" * 1001, AHORA)


def test_ubicacion_fuera_de_rango_se_rechaza():
    with pytest.raises(ValidationError):
        aplicar_ubicacion(nueva(), 95, 0, AHORA)


def test_omitir_foto_avanza_sin_foto():
    c = aplicar_ubicacion(aplicar_descripcion(nueva(), "x", AHORA), LAT, LON, AHORA)
    c = omitir_foto(c, AHORA)
    assert c.foto_key is None
    assert c.foto_omitida
    assert c.paso == "clasificando"


def test_foto_subida_reemplaza_la_omision():
    c = omitir_foto(aplicar_ubicacion(aplicar_descripcion(nueva(), "x", AHORA), LAT, LON, AHORA), AHORA)
    c = aplicar_foto(c, "k", AHORA)
    assert (c.foto_key, c.foto_omitida) == ("k", False)


def test_foto_vacia_se_rechaza():
    with pytest.raises(ValueError, match="vacia"):
        aplicar_foto(nueva(), "", AHORA)


def test_clasificar_lleva_a_cercanos():
    assert con_datos().paso == "cercanos"


def test_cambiar_la_descripcion_obliga_a_clasificar_de_nuevo():
    c = avanzar_a(con_datos(), "confirmacion", AHORA).model_copy(
        update={"incidencia_cercana_id": "i9"}
    )
    c = aplicar_descripcion(c, "En realidad es una inundacion", DESPUES)
    assert c.clasificacion is None
    assert c.incidencia_cercana_id is None
    assert c.paso == "clasificando"
    # Y tras clasificar de nuevo pasa por `cercanos`, no salta a confirmacion.
    assert aplicar_clasificacion(c, CLASIF, DESPUES).paso == "cercanos"


def test_misma_descripcion_no_invalida_la_clasificacion():
    c = con_datos()
    assert aplicar_descripcion(c, "Alcantarilla tapada", DESPUES).clasificacion == CLASIF


def test_cambiar_la_foto_obliga_a_clasificar_de_nuevo():
    c = aplicar_foto(con_datos(), "otra.jpg", DESPUES)
    assert c.clasificacion is None
    assert c.paso == "clasificando"


def test_quitar_una_foto_ya_subida_obliga_a_clasificar_de_nuevo():
    c = omitir_foto(con_datos(foto=True), DESPUES)
    assert (c.foto_key, c.foto_omitida, c.clasificacion) == (None, True, None)
    assert c.paso == "clasificando"


def test_mover_la_ubicacion_vuelve_a_cercanos_sin_reclasificar():
    c = avanzar_a(con_datos(), "confirmacion", AHORA).model_copy(
        update={"incidencia_cercana_id": "i9"}
    )
    c = aplicar_ubicacion(c, LAT + 0.01, LON, DESPUES)
    assert c.paso == "cercanos"
    assert c.incidencia_cercana_id is None
    assert c.clasificacion == CLASIF


def test_misma_ubicacion_no_cambia_el_paso():
    c = avanzar_a(con_datos(), "confirmacion", AHORA)
    assert aplicar_ubicacion(c, LAT, LON, DESPUES).paso == "confirmacion"


def test_cada_transicion_renueva_actualizada_y_ttl():
    c = aplicar_descripcion(nueva(), "x", DESPUES)
    assert c.actualizada == DESPUES
    assert c.ttl == int((DESPUES + timedelta(hours=24)).timestamp())


def test_transiciones_no_modifican_la_original():
    original = nueva()
    aplicar_descripcion(original, "x", AHORA)
    assert original.descripcion is None


# --- avanzar_a --------------------------------------------------------------------------


def test_avanzar_a_confirmacion_y_guardado():
    c = avanzar_a(con_datos(), "confirmacion", DESPUES)
    assert c.paso == "confirmacion"
    assert c.actualizada == DESPUES
    assert avanzar_a(c, "guardado", DESPUES).paso == "guardado"


def test_avanzar_a_no_retrocede():
    c = avanzar_a(con_datos(), "confirmacion", AHORA)
    with pytest.raises(ValueError, match="retroceder"):
        avanzar_a(c, "cercanos", AHORA)


def test_avanzar_a_exige_los_datos_previos():
    c = aplicar_descripcion(nueva(), "x", AHORA)
    with pytest.raises(ValueError, match="Faltan datos"):
        avanzar_a(c, "confirmacion", AHORA)


@pytest.mark.parametrize("paso", ["inicio", "ubicacion", "foto", "clasificando"])
def test_avanzar_a_rechaza_pasos_por_datos(paso):
    with pytest.raises(ValueError, match="por datos"):
        avanzar_a(con_datos(), paso, AHORA)


# --- repositorio ------------------------------------------------------------------------


@pytest.fixture
def repo(dynamodb):
    return RepositorioConversaciones(dynamodb.Table("Conversaciones"))


def test_crear_y_leer_conserva_todos_los_datos(repo):
    c = avanzar_a(con_datos(), "confirmacion", AHORA).model_copy(
        update={"incidencia_cercana_id": "i9"}
    )
    assert repo.guardar(c, None) == 1
    registro = repo.obtener("id-1", AHORA)
    assert registro.version == 1
    assert registro.conversacion == c


def test_conversacion_sin_foto_ni_clasificacion_se_lee_igual(repo):
    c = nueva()
    repo.guardar(c, None)
    assert repo.obtener("id-1", AHORA).conversacion == c


def test_obtener_inexistente(repo):
    assert repo.obtener("nadie", AHORA) is None


def test_crear_dos_veces_falla(repo):
    repo.guardar(nueva(), None)
    with pytest.raises(ConflictoDeEscritura):
        repo.guardar(nueva(), None)


def test_actualizar_incrementa_la_version(repo):
    c = nueva()
    v = repo.guardar(c, None)
    v = repo.guardar(aplicar_descripcion(c, "x", AHORA), v)
    assert v == 2
    assert repo.obtener("id-1", AHORA).conversacion.descripcion == "x"


def test_actualizar_con_version_vieja_falla(repo):
    c = nueva()
    v = repo.guardar(c, None)
    repo.guardar(aplicar_descripcion(c, "a", AHORA), v)
    with pytest.raises(ConflictoDeEscritura):
        repo.guardar(aplicar_descripcion(c, "b", AHORA), v)
    assert repo.obtener("id-1", AHORA).conversacion.descripcion == "a"


def test_actualizar_inexistente_falla(repo):
    with pytest.raises(ConflictoDeEscritura):
        repo.guardar(nueva(), 1)


def test_conversacion_vencida_se_trata_como_inexistente(repo):
    c = nueva()
    repo.guardar(c, None)
    assert repo.obtener("id-1", AHORA + timedelta(hours=23)) is not None
    assert repo.obtener("id-1", AHORA + timedelta(hours=24)) is None
    assert repo.obtener("id-1", AHORA + timedelta(days=3)) is None


def test_reemplazar_sustituye_una_conversacion_vencida(repo):
    repo.guardar(nueva(), None)
    manana = AHORA + timedelta(days=2)
    # El registro vencido sigue en la tabla hasta que DynamoDB lo borre: crear falla.
    with pytest.raises(ConflictoDeEscritura):
        repo.guardar(nueva_conversacion("id-1", "invitado", manana), None)
    assert repo.reemplazar(nueva_conversacion("id-1", "invitado", manana)) == 1
    registro = repo.obtener("id-1", manana)
    assert registro.version == 1
    assert registro.conversacion.actualizada == manana


def test_eliminar(repo):
    repo.guardar(nueva(), None)
    repo.eliminar("id-1")
    assert repo.obtener("id-1", AHORA) is None
    repo.eliminar("id-1")  # Repetirlo no falla.


def test_obtener_exige_fecha_con_zona(repo):
    with pytest.raises(ValueError, match="zona"):
        repo.obtener("id-1", datetime(2026, 1, 10, 12, 0))


def test_conversaciones_de_personas_distintas_no_se_mezclan(repo):
    repo.guardar(nueva(), None)
    repo.guardar(nueva_conversacion("id-2", "cuenta", AHORA), None)
    assert repo.obtener("id-2", AHORA).conversacion.tipo_identidad == "cuenta"
    assert repo.obtener("id-1", AHORA).conversacion.tipo_identidad == "invitado"


# --- direccion y tope de mensajes -------------------------------------------------------


def test_aplicar_direccion_no_cambia_el_paso_ni_otros_datos():
    c = aplicar_descripcion(nueva(), "Alcantarilla tapada", AHORA)
    c = aplicar_direccion(c, "  Av. Grau 450  ", DESPUES)
    assert c.direccion == "Av. Grau 450"
    assert c.paso == "ubicacion"  # La ubicacion sigue siendo obligatoria.
    assert c.descripcion == "Alcantarilla tapada"


def test_aplicar_direccion_vacia_o_larga_se_rechaza():
    with pytest.raises(ValueError, match="vacia"):
        aplicar_direccion(nueva(), "  ", AHORA)
    with pytest.raises(ValidationError):
        aplicar_direccion(nueva(), "x" * 201, AHORA)


def test_contador_de_mensajes_y_limite():
    c = nueva()
    assert c.mensajes == 0
    assert not limite_alcanzado(c)
    assert contar_mensaje(c, AHORA).mensajes == 1
    assert c.mensajes == 0  # No modifica la original.
    assert limite_alcanzado(c.model_copy(update={"mensajes": MAX_MENSAJES}))
    assert not limite_alcanzado(c.model_copy(update={"mensajes": MAX_MENSAJES - 1}))


def test_las_transiciones_conservan_el_contador():
    c = contar_mensaje(contar_mensaje(nueva(), AHORA), AHORA)
    assert aplicar_descripcion(c, "x", AHORA).mensajes == 2


def test_direccion_y_contador_se_guardan_y_se_leen(repo):
    c = contar_mensaje(aplicar_direccion(nueva(), "Av. Grau 450", AHORA), AHORA)
    repo.guardar(c, None)
    leida = repo.obtener("id-1", AHORA).conversacion
    assert (leida.direccion, leida.mensajes) == ("Av. Grau 450", 1)


# --- direccion geocodificada ------------------------------------------------------------

REF = (-12.05, -77.04)  # Punto de la direccion, cerca de (LAT, LON)


def con_ubicacion():
    c = aplicar_descripcion(nueva(), "Alcantarilla tapada", AHORA)
    return aplicar_ubicacion(c, LAT, LON, AHORA)


def test_la_ubicacion_fija_el_punto_y_el_ancla():
    c = con_ubicacion()
    assert (c.lat, c.lon, c.lat_usuario, c.lon_usuario) == (LAT, LON, LAT, LON)
    assert c.direccion_estado is None
    assert not necesita_geocodificar(c)


def test_una_direccion_nueva_queda_pendiente_y_pide_geocodificar_si_hay_ancla():
    sin_ancla = aplicar_direccion(nueva(), "Av. Grau 450", AHORA)
    assert sin_ancla.direccion_estado == "pendiente"
    assert not necesita_geocodificar(sin_ancla)  # Falta la ubicacion de la persona.
    con_ancla = aplicar_direccion(con_ubicacion(), "Av. Grau 450", AHORA)
    assert necesita_geocodificar(con_ancla)


def test_la_ubicacion_que_llega_despues_deja_la_direccion_pendiente():
    c = aplicar_ubicacion(aplicar_direccion(nueva(), "Av. Grau 450", AHORA), LAT, LON, AHORA)
    assert c.direccion_estado == "pendiente"
    assert necesita_geocodificar(c)


def test_aplicar_punto_direccion_cambia_el_punto_pero_no_el_ancla():
    c = aplicar_punto_direccion(
        aplicar_direccion(con_ubicacion(), "Av. Grau 450", AHORA), *REF, AHORA
    )
    assert ((c.lat, c.lon), (c.lat_usuario, c.lon_usuario)) == (REF, (LAT, LON))
    assert c.direccion_estado == "resuelta"
    assert not necesita_geocodificar(c)


def test_descartar_direccion_conserva_el_punto_de_la_persona():
    c = descartar_direccion(aplicar_direccion(con_ubicacion(), "Av. Grau 450", AHORA), AHORA)
    assert ((c.lat, c.lon), c.direccion_estado) == ((LAT, LON), "descartada")
    assert not necesita_geocodificar(c)


def test_solo_se_resuelve_o_descarta_una_direccion_pendiente():
    c = con_ubicacion()
    with pytest.raises(ValueError, match="pendiente"):
        aplicar_punto_direccion(c, *REF, AHORA)
    with pytest.raises(ValueError, match="pendiente"):
        descartar_direccion(c, AHORA)


def test_la_misma_direccion_no_se_vuelve_a_pedir_geocodificar():
    c = descartar_direccion(aplicar_direccion(con_ubicacion(), "Av. Grau 450", AHORA), AHORA)
    assert aplicar_direccion(c, "Av. Grau 450", DESPUES).direccion_estado == "descartada"


def test_otra_direccion_despues_de_resolver_devuelve_el_punto_a_la_persona():
    c = aplicar_punto_direccion(
        aplicar_direccion(con_ubicacion(), "Av. Grau 450", AHORA), *REF, AHORA
    )
    c = aplicar_direccion(c, "Jr. Las Flores 120", DESPUES)
    assert ((c.lat, c.lon), c.direccion_estado) == ((LAT, LON), "pendiente")
    assert necesita_geocodificar(c)


def test_cambiar_el_punto_despues_de_cercanos_vuelve_a_cercanos():
    c = con_datos()  # paso = cercanos, con la persona en (LAT, LON)
    c = avanzar_a(c, "confirmacion", AHORA)
    c = aplicar_punto_direccion(aplicar_direccion(c, "Av. Grau 450", AHORA), *REF, AHORA)
    assert c.paso == "cercanos"
    assert c.incidencia_cercana_id is None


def test_ubicacion_y_estado_de_direccion_se_guardan_y_se_leen(repo):
    c = aplicar_punto_direccion(
        aplicar_direccion(con_ubicacion(), "Av. Grau 450", AHORA), *REF, AHORA
    )
    repo.guardar(c, None)
    assert repo.obtener("id-1", AHORA).conversacion == c


# --- incidencias cercanas ---------------------------------------------------------------


def clasificada():
    """Conversacion que ya llego a `cercanos`, sin buscar todavia."""
    c = con_datos()
    assert (c.paso, c.cercanas_estado) == ("cercanos", None)
    return c


def test_sin_incidencia_cercana_pasa_directo_a_la_confirmacion():
    c = registrar_cercanas(clasificada(), None, None, DESPUES)
    assert (c.paso, c.cercanas_estado, c.incidencia_cercana_id) == (
        "confirmacion",
        "sin_cercanas",
        None,
    )


def test_con_una_incidencia_cercana_queda_esperando_la_respuesta():
    c = registrar_cercanas(clasificada(), "inc-9", 4, DESPUES)
    assert (c.paso, c.cercanas_estado) == ("cercanos", "preguntada")
    assert (c.incidencia_cercana_id, c.cercana_reportes) == ("inc-9", 4)


def test_responder_que_es_la_misma_conserva_la_incidencia_y_sigue():
    c = responder_cercana(registrar_cercanas(clasificada(), "inc-9", 4, AHORA), True, DESPUES)
    assert (c.paso, c.cercanas_estado, c.incidencia_cercana_id) == ("confirmacion", "misma", "inc-9")


def test_responder_que_es_otra_descarta_la_incidencia_y_sigue():
    c = responder_cercana(registrar_cercanas(clasificada(), "inc-9", 4, AHORA), False, DESPUES)
    assert (c.paso, c.cercanas_estado) == ("confirmacion", "distinta")
    assert (c.incidencia_cercana_id, c.cercana_reportes) == (None, None)


def test_las_transiciones_de_cercanas_exigen_el_estado_correcto():
    with pytest.raises(ValueError, match="pendiente"):
        registrar_cercanas(con_datos().model_copy(update={"paso": "foto"}), None, None, AHORA)
    ya_buscada = registrar_cercanas(clasificada(), "inc-9", 2, AHORA)
    with pytest.raises(ValueError, match="pendiente"):
        registrar_cercanas(ya_buscada, None, None, AHORA)
    with pytest.raises(ValueError, match="por confirmar"):
        responder_cercana(clasificada(), True, AHORA)
    respondida = responder_cercana(ya_buscada, True, AHORA)
    with pytest.raises(ValueError, match="por confirmar"):
        responder_cercana(respondida, False, AHORA)


@pytest.mark.parametrize("cambio", ["descripcion", "foto", "omitir_foto", "ubicacion", "punto"])
def test_cualquier_cambio_que_afecte_la_busqueda_la_borra(cambio):
    c = responder_cercana(registrar_cercanas(clasificada(), "inc-9", 4, AHORA), True, AHORA)
    if cambio == "descripcion":
        c = aplicar_descripcion(c, "Ahora es una inundacion", DESPUES)
    elif cambio == "foto":
        c = aplicar_foto(c, "otra.jpg", DESPUES)
    elif cambio == "omitir_foto":
        c = omitir_foto(c, DESPUES)
    elif cambio == "ubicacion":
        c = aplicar_ubicacion(c, LAT + 0.01, LON, DESPUES)
    else:
        c = aplicar_punto_direccion(aplicar_direccion(c, "Av. Grau 450", AHORA), *REF, DESPUES)
    assert (c.incidencia_cercana_id, c.cercanas_estado, c.cercana_reportes) == (None, None, None)


def test_tras_cambiar_la_ubicacion_se_busca_de_nuevo_sin_reclasificar():
    c = responder_cercana(registrar_cercanas(clasificada(), "inc-9", 4, AHORA), True, AHORA)
    c = aplicar_ubicacion(c, LAT + 0.01, LON, DESPUES)
    assert (c.paso, c.cercanas_estado) == ("cercanos", None)
    assert c.clasificacion == CLASIF


def test_tras_cambiar_la_foto_hay_que_clasificar_y_buscar_de_nuevo():
    c = responder_cercana(registrar_cercanas(clasificada(), "inc-9", 4, AHORA), True, AHORA)
    c = aplicar_foto(c, "otra.jpg", DESPUES)
    assert (c.paso, c.clasificacion, c.cercanas_estado) == ("clasificando", None, None)


def test_el_estado_de_cercanas_se_guarda_y_se_lee(repo):
    c = registrar_cercanas(clasificada(), "inc-9", 4, AHORA)
    repo.guardar(c, None)
    assert repo.obtener("id-1", AHORA).conversacion == c


# --- confirmacion y conflicto -----------------------------------------------------------

CON_CONFLICTO = CLASIF.model_copy(update={"conflicto": True})


def lista_para_confirmar(clasificacion=CLASIF):
    c = aplicar_descripcion(nueva(), "Alcantarilla tapada", AHORA)
    c = aplicar_ubicacion(c, LAT, LON, AHORA)
    c = aplicar_foto(c, "fotos/x/1.jpg", AHORA)
    c = aplicar_clasificacion(c, clasificacion, AHORA)
    return registrar_cercanas(c, None, None, AHORA)


def test_confirmar_fija_el_id_del_reporte_y_pasa_a_guardado():
    c = confirmar(lista_para_confirmar(), DESPUES)
    assert c.paso == "guardado"
    assert len(c.reporte_id) == 32
    assert c.actualizada == DESPUES  # Es la hora de la confirmacion


def test_cada_confirmacion_genera_un_id_distinto():
    assert confirmar(lista_para_confirmar(), AHORA).reporte_id != (
        confirmar(lista_para_confirmar(), AHORA).reporte_id
    )


@pytest.mark.parametrize("paso", ["inicio", "ubicacion", "foto", "clasificando", "cercanos"])
def test_solo_se_confirma_en_el_paso_de_confirmacion(paso):
    c = lista_para_confirmar().model_copy(update={"paso": paso})
    with pytest.raises(ValueError, match="confirmacion"):
        confirmar(c, AHORA)


def test_no_se_puede_confirmar_con_un_conflicto_sin_resolver():
    c = lista_para_confirmar(CON_CONFLICTO)
    assert hay_conflicto_sin_resolver(c)
    with pytest.raises(ValueError, match="conflicto"):
        confirmar(c, AHORA)


def test_resolver_el_conflicto_permite_confirmar_y_conserva_la_marca():
    c = resolver_conflicto(lista_para_confirmar(CON_CONFLICTO), DESPUES)
    assert not hay_conflicto_sin_resolver(c)
    assert c.clasificacion.conflicto is True  # El personal sigue viendo el conflicto
    assert confirmar(c, DESPUES).paso == "guardado"


def test_resolver_sin_conflicto_o_dos_veces_falla():
    with pytest.raises(ValueError, match="conflicto"):
        resolver_conflicto(lista_para_confirmar(), AHORA)
    resuelto = resolver_conflicto(lista_para_confirmar(CON_CONFLICTO), AHORA)
    with pytest.raises(ValueError, match="conflicto"):
        resolver_conflicto(resuelto, AHORA)


@pytest.mark.parametrize("cambio", ["descripcion", "foto", "omitir_foto"])
def test_cambiar_la_evidencia_o_el_texto_reabre_el_conflicto(cambio):
    c = resolver_conflicto(lista_para_confirmar(CON_CONFLICTO), AHORA)
    if cambio == "descripcion":
        c = aplicar_descripcion(c, "Otra descripcion", DESPUES)
    elif cambio == "foto":
        c = aplicar_foto(c, "otra.jpg", DESPUES)
    else:
        c = omitir_foto(c, DESPUES)
    assert c.conflicto_resuelto is False


def test_cambiar_la_ubicacion_no_reabre_el_conflicto():
    c = resolver_conflicto(lista_para_confirmar(CON_CONFLICTO), AHORA)
    assert aplicar_ubicacion(c, LAT + 0.01, LON, DESPUES).conflicto_resuelto is True


def test_sin_clasificacion_no_hay_conflicto():
    assert not hay_conflicto_sin_resolver(nueva())


def test_el_id_del_reporte_se_guarda_y_se_lee(repo):
    c = confirmar(lista_para_confirmar(), AHORA)
    repo.guardar(c, None)
    leida = repo.obtener("id-1", AHORA).conversacion
    assert (leida.paso, leida.reporte_id) == ("guardado", c.reporte_id)
