from datetime import UTC, datetime, timedelta

import pytest

from common.agrupacion import (
    DatosReporte,
    Parametros,
    aplicar_reporte,
    calcular_prioridad,
    claves_de_busqueda,
    crear_incidencia,
    elegir_incidencia,
)
from common.models import Atencion, Clasificacion

P = Parametros()  # radio 100 m, ventana 4 h, umbral 3 personas
AHORA = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
LAT, LON = -12.0464, -77.0428  # Lima


ATENCION = Atencion(
    responsable="tercero", entidad="Bomberos", por="staff", fecha=datetime(2026, 1, 10, tzinfo=UTC)
)

def mover_norte(lat: float, metros: float) -> float:
    return lat + metros / 110_574


def datos(
    *,
    persona="a",
    tipo="inundacion",
    severidad="media",
    confianza=0.9,
    foto=True,
    conflicto=False,
    identidad="cuenta",
    lat=LAT,
    fecha=AHORA,
) -> DatosReporte:
    return DatosReporte(
        identidad=persona,
        tipo_identidad=identidad,
        lat=lat,
        lon=LON,
        clasificacion=Clasificacion(
            tipo=tipo, severidad=severidad, confianza=confianza, conflicto=conflicto
        ),
        con_foto=foto,
        fecha=fecha,
    )


# ---------- crear ----------
def test_crear_incidencia_empieza_pendiente():
    inc = crear_incidencia(datos(), P, incidencia_id="i1")
    assert inc.id == "i1" and inc.estado == "pendiente"
    assert (inc.num_reportes, inc.num_personas) == (1, 1)
    assert inc.prioridad == "media" and inc.geohash


@pytest.mark.parametrize(
    "kwargs",
    [
        {},  # Con foto, cuenta y confianza alta: igual queda pendiente
        {"foto": False},
        {"conflicto": True},
        {"confianza": 0.5},
        {"identidad": "invitado", "severidad": "alta"},
    ],
)
def test_toda_incidencia_nueva_queda_pendiente(kwargs):
    """Derivar lo decide el personal: nunca se deriva sola."""
    assert crear_incidencia(datos(**kwargs), P, incidencia_id="i1").estado == "pendiente"


# ---------- elegir ----------
def candidata(**cambios):
    base = crear_incidencia(datos(), P, incidencia_id="i1")
    return base.model_copy(update=cambios)


def test_elige_la_cercana_del_mismo_tipo_y_tiempo():
    inc = candidata()
    nuevo = datos(persona="b", lat=mover_norte(LAT, 50), fecha=AHORA + timedelta(minutes=30))
    assert elegir_incidencia(nuevo, [inc], P).id == "i1"


def test_no_elige_si_esta_fuera_del_radio_aunque_sea_celda_vecina():
    inc = candidata()
    assert elegir_incidencia(datos(lat=mover_norte(LAT, 140)), [inc], P) is None


def test_no_elige_otro_tipo():
    assert elegir_incidencia(datos(tipo="atoro"), [candidata()], P) is None


def test_no_elige_fuera_de_la_ventana_de_tiempo():
    nuevo = datos(fecha=AHORA + timedelta(hours=4, minutes=1))
    assert elegir_incidencia(nuevo, [candidata()], P) is None


@pytest.mark.parametrize("estado", ["pendiente", "atendido"])
def test_elige_incidencias_pendientes_y_atendidas(estado):
    """Una atendida sigue abierta: el riesgo persiste y los reportes nuevos se le suman."""
    assert elegir_incidencia(datos(), [candidata(estado=estado)], P).id == "i1"


def test_elige_la_mas_cercana():
    lejos = candidata(id="lejos", lat=mover_norte(LAT, 80))
    cerca = candidata(id="cerca", lat=mover_norte(LAT, 10))
    assert elegir_incidencia(datos(), [lejos, cerca], P).id == "cerca"


def test_fechas_sin_zona_horaria_se_rechazan():
    with pytest.raises(ValueError):
        elegir_incidencia(datos(fecha=datetime(2026, 1, 10, 12, 0)), [], P)


# ---------- aplicar ----------
def test_misma_persona_dos_veces_cuenta_una_sola_persona():
    inc = candidata()
    res = aplicar_reporte(inc, datos(persona="a"), {"a"}, P)
    assert res.num_reportes == 2 and res.num_personas == 1


def test_tres_personas_distintas_suben_la_prioridad_un_nivel():
    inc = candidata()  # severidad media, prioridad media
    res = aplicar_reporte(inc, datos(persona="c"), {"a", "b"}, P)
    assert res.num_personas == 3 and res.prioridad == "alta"


def test_la_prioridad_nunca_baja():
    inc = candidata(prioridad="alta", severidad="alta")
    res = aplicar_reporte(inc, datos(persona="a", severidad="baja"), {"a"}, P)
    assert res.prioridad == "alta" and res.severidad == "alta"


def test_severidad_toma_la_mayor_y_con_foto_se_acumula():
    inc = candidata(severidad="baja", prioridad="baja", con_foto=False)
    res = aplicar_reporte(inc, datos(persona="b", severidad="alta", foto=True), {"a"}, P)
    assert res.severidad == "alta" and res.con_foto is True


def test_la_ubicacion_de_anclaje_no_cambia_y_se_actualiza_ultimo_reporte():
    inc = candidata()
    nuevo = datos(persona="b", lat=mover_norte(LAT, 60), fecha=AHORA + timedelta(hours=1))
    res = aplicar_reporte(inc, nuevo, {"a"}, P)
    assert (res.lat, res.lon, res.geohash) == (inc.lat, inc.lon, inc.geohash)
    assert res.ultimo_reporte == nuevo.fecha


def test_aplicar_no_cambia_el_estado():
    inc = candidata(estado="atendido", atencion=ATENCION)
    nueva = aplicar_reporte(inc, datos(persona="b"), {"a"}, P)
    assert (nueva.estado, nueva.atencion) == ("atendido", ATENCION)  # Sumar no cambia quien atiende


# ---------- prioridad y busqueda ----------
@pytest.mark.parametrize(
    ("sev", "personas", "esperada"),
    [("baja", 1, "baja"), ("baja", 3, "media"), ("media", 3, "alta"), ("alta", 5, "alta")],
)
def test_calcular_prioridad(sev, personas, esperada):
    assert calcular_prioridad(sev, personas, P) == esperada


def test_claves_de_busqueda_devuelve_9_celdas():
    assert len(set(claves_de_busqueda(LAT, LON, P))) == 9


def test_radio_mayor_que_la_celda_es_rechazado():
    with pytest.raises(ValueError, match="supera el lado"):
        claves_de_busqueda(LAT, LON, Parametros(radio_m=300))


def test_a_latitud_alta_la_celda_es_mas_angosta():
    # A 60 grados el ancho de precision 7 es ~76 m: un radio de 100 m ya no es seguro.
    with pytest.raises(ValueError):
        claves_de_busqueda(60.0, 10.0, P)
