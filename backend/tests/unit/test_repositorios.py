from datetime import UTC, datetime, timedelta

import pytest

from common.agrupacion import (
    DatosReporte,
    Parametros,
    aplicar_reporte,
    claves_de_busqueda,
    crear_incidencia,
    elegir_incidencia,
)
from common.models import Atencion, Clasificacion, Reporte
from common.repositorios._dynamo import ConflictoDeEscritura, a_iso
from common.repositorios.incidencias import RepositorioIncidencias
from common.repositorios.reportes import RepositorioReportes

P = Parametros()
AHORA = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
LAT, LON = -12.0464, -77.0428


def norte(metros: float) -> float:
    return LAT + metros / 110_574


def datos(persona="a", tipo="inundacion", severidad="media", lat=LAT, fecha=AHORA, foto=True):
    return DatosReporte(
        identidad=persona,
        tipo_identidad="cuenta",
        lat=lat,
        lon=LON,
        clasificacion=Clasificacion(tipo=tipo, severidad=severidad, confianza=0.9),
        con_foto=foto,
        fecha=fecha,
    )


@pytest.fixture
def incidencias(dynamodb):
    return RepositorioIncidencias(dynamodb.Table("Incidencias"))


@pytest.fixture
def reportes(dynamodb):
    return RepositorioReportes(dynamodb.Table("Reportes"))


def reporte(rid="r1", incidencia_id="i1", persona="a", fecha=AHORA) -> Reporte:
    return Reporte(
        id=rid,
        incidencia_id=incidencia_id,
        identidad=persona,
        tipo_identidad="invitado",
        descripcion="agua en la calle",
        lat=LAT,
        lon=LON,
        geohash="6mc5qz5",
        clasificacion=Clasificacion(tipo="inundacion", severidad="alta", confianza=0.85, resumen="x"),
        fecha=fecha,
    )


# ---------- formato de fechas ----------
def test_formato_de_fecha_respeta_el_orden_cronologico():
    exacta = datetime(2026, 1, 10, 12, 0, 0, tzinfo=UTC)
    medio_segundo = exacta + timedelta(milliseconds=500)
    assert a_iso(exacta) < a_iso(medio_segundo)  # con ISO variable esto fallaria


def test_fecha_sin_zona_horaria_se_rechaza():
    with pytest.raises(ValueError):
        a_iso(datetime(2026, 1, 10))


# ---------- incidencias ----------
def test_crear_y_obtener_conserva_los_datos(incidencias):
    inc = crear_incidencia(datos(), P, incidencia_id="i1")
    assert incidencias.crear(inc) == 1
    registro = incidencias.obtener("i1")
    assert registro.incidencia == inc
    assert registro.version == 1


def test_obtener_inexistente(incidencias):
    assert incidencias.obtener("no-existe") is None


def test_crear_duplicada_falla(incidencias):
    inc = crear_incidencia(datos(), P, incidencia_id="i1")
    incidencias.crear(inc)
    with pytest.raises(ConflictoDeEscritura):
        incidencias.crear(inc)


def test_actualizar_con_la_version_correcta_incrementa_la_version(incidencias):
    inc = crear_incidencia(datos(), P, incidencia_id="i1")
    incidencias.crear(inc)
    nueva = aplicar_reporte(inc, datos("b"), {"a"}, P)
    assert incidencias.actualizar(nueva, version_esperada=1) == 2
    guardada = incidencias.obtener("i1")
    assert guardada.version == 2 and guardada.incidencia.num_reportes == 2


def test_actualizar_con_version_vieja_falla_y_no_pisa_el_dato(incidencias):
    inc = crear_incidencia(datos(), P, incidencia_id="i1")
    incidencias.crear(inc)
    incidencias.actualizar(aplicar_reporte(inc, datos("b"), {"a"}, P), version_esperada=1)
    # Un segundo proceso que leyo la version 1 intenta guardar su cambio.
    obsoleta = aplicar_reporte(inc, datos("c"), {"a"}, P)
    with pytest.raises(ConflictoDeEscritura):
        incidencias.actualizar(obsoleta, version_esperada=1)
    assert incidencias.obtener("i1").incidencia.num_personas == 2


def _crear(incidencias, iid, **kw):
    d = datos(**kw)
    inc = crear_incidencia(d, P, incidencia_id=iid)
    incidencias.crear(inc)
    return inc


def test_buscar_candidatas_encuentra_la_cercana_incluso_en_celda_vecina(incidencias):
    _crear(incidencias, "cerca", lat=norte(90))  # puede caer en una celda vecina
    claves = claves_de_busqueda(LAT, LON, P)
    ids = {r.incidencia.id for r in incidencias.buscar_candidatas(claves, AHORA - P.ventana)}
    assert ids == {"cerca"}


def test_buscar_candidatas_filtra_estado_tiempo_tipo_y_lejania(incidencias):
    _crear(incidencias, "ok")
    _crear(incidencias, "otro_tipo", tipo="atoro")
    _crear(incidencias, "vieja", fecha=AHORA - timedelta(hours=10))
    _crear(incidencias, "lejos", lat=norte(5000))
    atendida = _crear(incidencias, "atendida", lat=norte(20))
    incidencias.actualizar(
        atendida.model_copy(
            update={
                "estado": "atendido",
                "atencion": Atencion(responsable="municipalidad", por="staff", fecha=AHORA),
            }
        ),
        1,
    )

    claves = claves_de_busqueda(LAT, LON, P)
    encontradas = incidencias.buscar_candidatas(claves, AHORA - P.ventana, tipo="inundacion")
    # Una atendida sigue abierta: tambien es candidata, y se lee con quien la atiende.
    assert {r.incidencia.id for r in encontradas} == {"ok", "atendida"}
    [leida] = [r.incidencia for r in encontradas if r.incidencia.id == "atendida"]
    assert leida.atencion.responsable == "municipalidad"


def test_buscar_candidatas_no_repite_incidencias(incidencias):
    _crear(incidencias, "i1")
    claves = claves_de_busqueda(LAT, LON, P) * 2  # claves repetidas
    assert len(incidencias.buscar_candidatas(claves, AHORA - P.ventana)) == 1


def test_listar_por_estado_ordena_de_mas_reciente_a_mas_antigua(incidencias):
    _crear(incidencias, "vieja", fecha=AHORA - timedelta(hours=2))
    _crear(incidencias, "nueva", fecha=AHORA)
    ids = [r.incidencia.id for r in incidencias.listar_por_estado("pendiente")]
    assert ids == ["nueva", "vieja"]


# ---------- reportes ----------
def test_guardar_y_listar_reportes_de_una_incidencia(reportes):
    r = reporte()
    reportes.guardar(r)
    assert reportes.listar_de_incidencia("i1") == [r]


def test_guardar_reporte_duplicado_falla(reportes):
    reportes.guardar(reporte())
    with pytest.raises(ConflictoDeEscritura):
        reportes.guardar(reporte())


def test_identidades_distintas(reportes):
    reportes.guardar(reporte("r1", persona="a"))
    reportes.guardar(reporte("r2", persona="a"))
    reportes.guardar(reporte("r3", persona="b"))
    reportes.guardar(reporte("r4", incidencia_id="otra", persona="z"))
    assert reportes.identidades_de("i1") == {"a", "b"}


def test_reporte_sin_foto_ni_descripcion_se_guarda(reportes):
    r = reporte().model_copy(update={"descripcion": None, "foto_key": None})
    reportes.guardar(r)
    assert reportes.listar_de_incidencia("i1")[0].foto_key is None


def test_mis_reportes_ordenados_por_fecha(reportes):
    reportes.guardar(reporte("r1", incidencia_id="i1", persona="a", fecha=AHORA))
    reportes.guardar(reporte("r2", incidencia_id="i2", persona="a", fecha=AHORA + timedelta(hours=1)))
    reportes.guardar(reporte("r3", incidencia_id="i3", persona="b", fecha=AHORA))
    assert [r.id for r in reportes.listar_de_identidad("a")] == ["r2", "r1"]


# ---------- punta a punta ----------
def test_flujo_completo_de_agrupacion_con_tres_personas(incidencias, reportes):
    """Tres personas reportan lo mismo: una sola incidencia, prioridad sube un nivel."""

    def registrar(d: DatosReporte, rid: str) -> str:
        claves = claves_de_busqueda(d.lat, d.lon, P)
        registros = {r.incidencia.id: r for r in incidencias.buscar_candidatas(claves, d.fecha - P.ventana)}
        elegida = elegir_incidencia(d, [r.incidencia for r in registros.values()], P)
        if elegida is None:
            inc = crear_incidencia(d, P)
            incidencias.crear(inc)
        else:
            previas = reportes.identidades_de(elegida.id)
            inc = aplicar_reporte(elegida, d, previas, P)
            incidencias.actualizar(inc, registros[elegida.id].version)
        reportes.guardar(
            Reporte(
                id=rid, incidencia_id=inc.id, identidad=d.identidad, tipo_identidad=d.tipo_identidad,
                lat=d.lat, lon=d.lon, geohash=inc.geohash, clasificacion=d.clasificacion, fecha=d.fecha,
            )
        )
        return inc.id

    id1 = registrar(datos("a"), "r1")
    id2 = registrar(datos("b", lat=norte(30), fecha=AHORA + timedelta(minutes=10)), "r2")
    id3 = registrar(datos("c", lat=norte(60), fecha=AHORA + timedelta(minutes=20)), "r3")
    id4 = registrar(datos("a", lat=norte(10), fecha=AHORA + timedelta(minutes=30)), "r4")
    lejana = registrar(datos("d", lat=norte(2000), fecha=AHORA + timedelta(minutes=40)), "r5")

    assert id1 == id2 == id3 == id4
    assert lejana != id1
    final = incidencias.obtener(id1).incidencia
    assert (final.num_reportes, final.num_personas) == (4, 3)
    assert final.prioridad == "alta" and final.severidad == "media"
    assert len(reportes.listar_de_incidencia(id1)) == 4
