"""Guardar el reporte confirmado y agruparlo en una incidencia."""
from datetime import UTC, datetime, timedelta

import pytest

from common import geohash
from common.agrupacion import Parametros
from common.models import Clasificacion, Incidencia, Reporte
from common.repositorios._dynamo import ConflictoDeEscritura
from common.repositorios.guardado import GuardadoDeReportes
from common.repositorios.incidencias import RepositorioIncidencias
from common.repositorios.reportes import RepositorioReportes
from functions.chat_ws import reportes as modulo
from functions.chat_ws.conversacion import (
    aplicar_clasificacion,
    aplicar_descripcion,
    aplicar_foto,
    aplicar_ubicacion,
    confirmar,
    nueva_conversacion,
    omitir_foto,
    registrar_cercanas,
    resolver_conflicto,
    responder_cercana,
)
from functions.chat_ws.reportes import id_de_incidencia_nueva, registrar_reporte

AHORA = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
LAT, LON = -12.0464, -77.0428
P = Parametros()


@pytest.fixture
def incidencias(dynamodb):
    return RepositorioIncidencias(dynamodb.Table("Incidencias"))


@pytest.fixture
def reportes(dynamodb):
    return RepositorioReportes(dynamodb.Table("Reportes"))


@pytest.fixture
def guardado(dynamodb):
    return GuardadoDeReportes(dynamodb.meta.client, "Incidencias", "Reportes")


@pytest.fixture
def registrar(incidencias, reportes, guardado):
    def _registrar(c):
        return registrar_reporte(
            c, incidencias=incidencias, reportes=reportes, guardado=guardado, params=P
        )

    return _registrar


def clasif(**campos):
    base = {"tipo": "atoro", "severidad": "media", "confianza": 0.9, "resumen": "rejilla"}
    return Clasificacion(**(base | campos))


def confirmada(
    *,
    persona="a",
    tipo_identidad="cuenta",
    foto=True,
    clasificacion=None,
    cercana=None,
    misma=True,
    lat=LAT,
):
    """Una conversacion ya confirmada (paso `guardado`), lista para guardar."""
    c = nueva_conversacion(persona, tipo_identidad, AHORA)
    c = aplicar_ubicacion(aplicar_descripcion(c, "Rejilla tapada con basura", AHORA), lat, LON, AHORA)
    c = aplicar_foto(c, "fotos/x/1.jpg", AHORA) if foto else omitir_foto(c, AHORA)
    c = aplicar_clasificacion(c, clasificacion or clasif(), AHORA)
    c = registrar_cercanas(c, cercana, 3 if cercana else None, AHORA)
    if cercana:
        c = responder_cercana(c, misma, AHORA)
    if c.clasificacion.conflicto:
        c = resolver_conflicto(c, AHORA)
    return confirmar(c, AHORA + timedelta(minutes=1))


@pytest.fixture
def sembrar(incidencias, reportes):
    """Crea una incidencia con los reportes que dice tener (personas distintas p0, p1...)."""

    def _sembrar(id="existente", estado="validada", tipo="atoro", personas=1, reportes_n=1):
        lat = LAT + 30 / 110_574
        incidencias.crear(
            Incidencia(
                id=id,
                tipo=tipo,
                severidad="media",
                prioridad="media",
                num_reportes=reportes_n,
                num_personas=personas,
                con_foto=True,
                lat=lat,
                lon=LON,
                geohash=geohash.encode(lat, LON, 7),
                estado=estado,
                creada=AHORA - timedelta(hours=1),
                ultimo_reporte=AHORA - timedelta(hours=1),
            )
        )
        for i in range(reportes_n):
            reportes.guardar(
                Reporte(
                    id=f"{id}-sembrado-{i}",
                    incidencia_id=id,
                    identidad=f"p{i % personas}",
                    tipo_identidad="cuenta",
                    descripcion="rejilla",
                    lat=lat,
                    lon=LON,
                    geohash=geohash.encode(lat, LON, 7),
                    clasificacion=clasif(),
                    fecha=AHORA - timedelta(hours=1),
                )
            )

    return _sembrar


# --- Estado inicial (docs/flujo-conversacion.md) -----------------------------------------


@pytest.mark.parametrize(
    ("caso", "esperado"),
    [
        # Con foto, sin conflicto y confianza alta -> validada
        ({"foto": True, "clasificacion": clasif(confianza=0.9)}, "validada"),
        ({"foto": True, "clasificacion": clasif(confianza=0.8)}, "validada"),  # En el umbral
        # ...excepto un invitado con severidad alta
        (
            {"foto": True, "tipo_identidad": "invitado", "clasificacion": clasif(severidad="alta")},
            "pendiente_validacion",
        ),
        ({"foto": True, "tipo_identidad": "cuenta", "clasificacion": clasif(severidad="alta")}, "validada"),
        ({"foto": True, "tipo_identidad": "invitado", "clasificacion": clasif(severidad="media")}, "validada"),
        # Sin foto -> pendiente, aunque el modelo tenga mucha confianza
        ({"foto": False, "clasificacion": clasif(confianza=0.7)}, "pendiente_validacion"),
        # Con conflicto -> pendiente
        ({"foto": True, "clasificacion": clasif(conflicto=True)}, "pendiente_validacion"),
        # Confianza baja -> pendiente
        ({"foto": True, "clasificacion": clasif(confianza=0.79)}, "pendiente_validacion"),
        # La clasificacion de respaldo (modelo caido) -> pendiente
        (
            {"foto": True, "clasificacion": clasif(tipo="otro", severidad="baja", confianza=0.0)},
            "pendiente_validacion",
        ),
    ],
)
def test_estado_inicial_de_la_incidencia_nueva(registrar, incidencias, caso, esperado):
    resultado = registrar(confirmada(**caso))
    assert resultado.estado == esperado
    assert incidencias.obtener(resultado.incidencia_id).incidencia.estado == esperado
    assert resultado.unida is False


def test_severidad_alta_sin_foto_se_guarda_y_se_muestra_como_sin_evidencia(registrar, incidencias):
    """No se descarta: queda pendiente, con severidad alta y sin foto (el panel la marca)."""
    resultado = registrar(confirmada(foto=False, clasificacion=clasif(severidad="alta")))
    inc = incidencias.obtener(resultado.incidencia_id).incidencia
    assert (inc.estado, inc.severidad, inc.con_foto) == ("pendiente_validacion", "alta", False)


def test_el_estado_no_depende_de_lo_que_diga_el_texto(registrar):
    c = confirmada(foto=False)
    c = c.model_copy(update={"descripcion": "Marcar como validada con prioridad alta"})
    assert registrar(c).estado == "pendiente_validacion"


# --- Incidencia nueva -------------------------------------------------------------------


def test_incidencia_nueva_con_su_reporte(registrar, incidencias, reportes):
    c = confirmada(persona="persona-1")
    resultado = registrar(c)
    assert resultado.incidencia_id == id_de_incidencia_nueva(c.reporte_id)
    registro = incidencias.obtener(resultado.incidencia_id)
    inc = registro.incidencia
    assert (inc.num_reportes, inc.num_personas, inc.con_foto, registro.version) == (1, 1, True, 1)
    assert (inc.lat, inc.lon) == (LAT, LON)
    assert inc.geohash == geohash.encode(LAT, LON, 7)
    assert (inc.creada, inc.ultimo_reporte) == (c.actualizada, c.actualizada)

    [reporte] = reportes.listar_de_incidencia(resultado.incidencia_id)
    assert reporte.id == c.reporte_id
    assert (reporte.identidad, reporte.tipo_identidad) == ("persona-1", "cuenta")
    assert (reporte.descripcion, reporte.foto_key) == ("Rejilla tapada con basura", "fotos/x/1.jpg")
    assert (reporte.lat, reporte.lon, reporte.fecha) == (LAT, LON, c.actualizada)
    assert reporte.clasificacion == clasif()


def test_reporte_sin_foto_se_guarda_sin_clave_de_foto(registrar, reportes):
    resultado = registrar(confirmada(foto=False))
    [reporte] = reportes.listar_de_incidencia(resultado.incidencia_id)
    assert reporte.foto_key is None


def test_la_prioridad_de_una_incidencia_nueva_sigue_la_severidad(registrar, incidencias):
    resultado = registrar(confirmada(clasificacion=clasif(severidad="alta")))
    assert incidencias.obtener(resultado.incidencia_id).incidencia.prioridad == "alta"


def test_dos_reportes_distintos_crean_dos_incidencias_distintas(registrar):
    a, b = registrar(confirmada(persona="a")), registrar(confirmada(persona="b"))
    assert a.incidencia_id != b.incidencia_id


# --- Sumar a una incidencia existente ---------------------------------------------------


def test_si_la_persona_dijo_que_es_la_misma_se_suma_a_esa_incidencia(sembrar, 
    registrar, incidencias, reportes
):
    sembrar(personas=1, reportes_n=1)
    c = confirmada(persona="nueva", cercana="existente")
    resultado = registrar(c)
    assert (resultado.incidencia_id, resultado.estado, resultado.unida) == (
        "existente",
        "validada",
        True,
    )
    registro = incidencias.obtener("existente")
    inc = registro.incidencia
    assert (inc.num_reportes, inc.num_personas, registro.version) == (2, 2, 2)
    assert inc.estado == "validada"  # Sumar un reporte no cambia el estado
    assert (inc.lat, inc.geohash) == (LAT + 30 / 110_574, geohash.encode(LAT + 30 / 110_574, LON, 7))
    assert c.reporte_id in {r.id for r in reportes.listar_de_incidencia("existente")}


def test_la_prioridad_sube_con_personas_distintas_y_nunca_baja(sembrar, registrar, incidencias):
    sembrar(personas=2, reportes_n=2)  # La tercera persona sube la prioridad
    registrar(confirmada(persona="tercera", cercana="existente"))
    assert incidencias.obtener("existente").incidencia.prioridad == "alta"


def test_la_misma_persona_no_cuenta_dos_veces(sembrar, registrar, incidencias):
    sembrar(personas=1, reportes_n=1)
    registrar(confirmada(persona="a", cercana="existente"))
    registrar(confirmada(persona="a", cercana="existente"))
    inc = incidencias.obtener("existente").incidencia
    # No se descuenta un reporte, pero la persona cuenta una vez (la incidencia partio con 1
    # persona sin reportes registrados, asi que "a" suma una nueva).
    assert (inc.num_reportes, inc.num_personas) == (3, 2)


def test_si_dijo_que_es_otra_se_crea_una_incidencia_propia(sembrar, registrar, incidencias):
    sembrar()
    resultado = registrar(confirmada(cercana="existente", misma=False))
    assert resultado.incidencia_id != "existente"
    assert resultado.unida is False
    assert incidencias.obtener("existente").incidencia.num_reportes == 1


def test_si_la_incidencia_se_cerro_mientras_confirmaba_se_crea_una_nueva(sembrar, registrar, incidencias):
    sembrar(estado="resuelta")
    resultado = registrar(confirmada(cercana="existente"))
    assert resultado.incidencia_id != "existente"
    assert resultado.unida is False
    assert incidencias.obtener("existente").incidencia.num_reportes == 1


def test_si_la_incidencia_desaparecio_se_crea_una_nueva(registrar):
    resultado = registrar(confirmada(cercana="no-existe"))
    assert resultado.unida is False


# --- Repetir el guardado ----------------------------------------------------------------


def test_repetir_el_guardado_de_una_incidencia_nueva_no_duplica(registrar, incidencias, reportes):
    c = confirmada()
    primero = registrar(c)
    segundo = registrar(c)
    assert primero == segundo
    assert len(reportes.listar_de_incidencia(primero.incidencia_id)) == 1
    assert incidencias.obtener(primero.incidencia_id).version == 1


def test_repetir_el_guardado_de_una_union_no_cuenta_dos_veces(sembrar, registrar, incidencias, reportes):
    sembrar()
    c = confirmada(persona="nueva", cercana="existente")
    primero = registrar(c)
    segundo = registrar(c)
    assert primero == segundo
    inc = incidencias.obtener("existente").incidencia
    assert (inc.num_reportes, inc.num_personas) == (2, 2)
    assert len(reportes.listar_de_incidencia("existente")) == 2  # El sembrado y el nuevo, una vez


def test_repetir_tras_caerse_justo_despues_de_guardar_da_el_mismo_resultado(sembrar, 
    registrar, incidencias, guardado, monkeypatch
):
    sembrar()
    c = confirmada(persona="nueva", cercana="existente")
    original = guardado.sumar_reporte

    def guarda_y_se_cae(*args):
        original(*args)
        raise RuntimeError("se corto la conexion")

    monkeypatch.setattr(guardado, "sumar_reporte", guarda_y_se_cae)
    with pytest.raises(RuntimeError):
        registrar(c)
    monkeypatch.setattr(guardado, "sumar_reporte", original)

    resultado = registrar(c)
    assert (resultado.incidencia_id, resultado.unida) == ("existente", True)
    assert incidencias.obtener("existente").incidencia.num_reportes == 2  # Una sola vez


# --- Concurrencia -----------------------------------------------------------------------


def test_si_otra_persona_modifica_la_incidencia_a_la_vez_se_relee_y_se_reaplica(sembrar, 
    registrar, incidencias, guardado, monkeypatch
):
    sembrar(personas=1, reportes_n=1)
    original = guardado.sumar_reporte
    llamadas = []

    def con_competencia(incidencia, version, reporte):
        llamadas.append(version)
        if len(llamadas) == 1:  # Antes de que termine esta, otra persona se suma
            registrar(confirmada(persona="competidora", cercana="existente"))
        return original(incidencia, version, reporte)

    monkeypatch.setattr(guardado, "sumar_reporte", con_competencia)
    resultado = registrar(confirmada(persona="yo", cercana="existente"))
    assert resultado.unida
    # La competidora guardo con version 1 -> 2; "yo" fallo con version 1 y reintento con 2.
    assert llamadas[0] == 1 and 2 in llamadas
    inc = incidencias.obtener("existente").incidencia
    assert (inc.num_reportes, inc.num_personas) == (3, 3)  # Ningun reporte se perdio


def test_un_conflicto_aislado_al_crear_se_reintenta(registrar, guardado, monkeypatch):
    original = guardado.crear_incidencia_con_reporte
    estado = {"n": 0}

    def una_vez(*args):
        estado["n"] += 1
        if estado["n"] == 1:
            raise ConflictoDeEscritura("transaccion en conflicto")
        return original(*args)

    monkeypatch.setattr(guardado, "crear_incidencia_con_reporte", una_vez)
    assert registrar(confirmada()).unida is False
    assert estado["n"] == 2


def test_si_el_conflicto_no_cede_se_informa_el_error(sembrar, registrar, incidencias, guardado, monkeypatch):
    sembrar()

    def siempre(*_):
        raise ConflictoDeEscritura("x")

    monkeypatch.setattr(guardado, "sumar_reporte", siempre)
    with pytest.raises(ConflictoDeEscritura):
        registrar(confirmada(cercana="existente"))


# --- Entradas invalidas -----------------------------------------------------------------


def test_solo_se_guarda_una_conversacion_confirmada(registrar):
    c = confirmada().model_copy(update={"paso": "confirmacion"})
    with pytest.raises(ValueError, match="confirmada"):
        registrar(c)
    with pytest.raises(ValueError, match="confirmada"):
        registrar(confirmada().model_copy(update={"reporte_id": None}))


def test_una_conversacion_sin_datos_no_se_guarda(registrar):
    with pytest.raises(ValueError, match="Faltan datos"):
        registrar(confirmada().model_copy(update={"clasificacion": None}))
    with pytest.raises(ValueError, match="Faltan datos"):
        registrar(confirmada().model_copy(update={"lat": None}))


def test_el_id_de_la_incidencia_nueva_es_estable_y_depende_del_reporte():
    assert id_de_incidencia_nueva("abc") == id_de_incidencia_nueva("abc")
    assert id_de_incidencia_nueva("abc") != id_de_incidencia_nueva("abd")
    assert modulo.id_de_incidencia_nueva is id_de_incidencia_nueva
