"""Guardado atomico de un reporte y su incidencia (transaccion de DynamoDB, con moto)."""
from datetime import UTC, datetime

import pytest
from botocore.exceptions import ClientError

from common.agrupacion import DatosReporte, Parametros, crear_incidencia
from common.models import Clasificacion, Reporte
from common.repositorios._dynamo import ConflictoDeEscritura
from common.repositorios.guardado import GuardadoDeReportes, ReporteYaGuardado
from common.repositorios.incidencias import RepositorioIncidencias
from common.repositorios.reportes import RepositorioReportes

AHORA = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
CLASIF = Clasificacion(tipo="atoro", severidad="media", confianza=0.9, resumen="rejilla")


@pytest.fixture
def guardado(dynamodb):
    return GuardadoDeReportes(dynamodb.meta.client, "Incidencias", "Reportes")


@pytest.fixture
def incidencias(dynamodb):
    return RepositorioIncidencias(dynamodb.Table("Incidencias"))


@pytest.fixture
def reportes(dynamodb):
    return RepositorioReportes(dynamodb.Table("Reportes"))


def incidencia(id="i1"):
    datos = DatosReporte("a", "invitado", -12.0464, -77.0428, CLASIF, True, AHORA)
    return crear_incidencia(datos, Parametros(), incidencia_id=id)


def reporte(id="r1", incidencia_id="i1", persona="a"):
    return Reporte(
        id=id,
        incidencia_id=incidencia_id,
        identidad=persona,
        tipo_identidad="invitado",
        descripcion="rejilla tapada",
        lat=-12.0464,
        lon=-77.0428,
        geohash="6mc5qz5",
        clasificacion=CLASIF,
        fecha=AHORA,
    )


# --- Crear ------------------------------------------------------------------------------


def test_crear_guarda_la_incidencia_con_version_1_y_su_reporte(guardado, incidencias, reportes):
    guardado.crear_incidencia_con_reporte(incidencia(), reporte())
    registro = incidencias.obtener("i1")
    assert (registro.incidencia, registro.version) == (incidencia(), 1)
    assert reportes.obtener("i1", "r1") == reporte()


def test_crear_dos_veces_no_duplica_nada(guardado, incidencias, reportes):
    guardado.crear_incidencia_con_reporte(incidencia(), reporte())
    with pytest.raises(ReporteYaGuardado):
        guardado.crear_incidencia_con_reporte(incidencia(), reporte())
    assert len(reportes.listar_de_incidencia("i1")) == 1
    assert incidencias.obtener("i1").version == 1


def test_crear_con_un_reporte_ya_guardado_no_deja_una_incidencia_huerfana(
    guardado, incidencias, reportes
):
    guardado.crear_incidencia_con_reporte(incidencia("i1"), reporte("r1", "i1"))
    # El mismo reporte bajo otra incidencia: la transaccion entera se cancela.
    with pytest.raises(ReporteYaGuardado):
        guardado.crear_incidencia_con_reporte(incidencia("i2"), reporte("r1", "i1"))
    assert incidencias.obtener("i2") is None


# --- Sumar ------------------------------------------------------------------------------


def test_sumar_guarda_el_reporte_y_reemplaza_la_incidencia(guardado, incidencias, reportes):
    guardado.crear_incidencia_con_reporte(incidencia(), reporte("r1"))
    actualizada = incidencia().model_copy(update={"num_reportes": 2, "num_personas": 2})
    assert guardado.sumar_reporte(actualizada, 1, reporte("r2", persona="b")) == 2
    registro = incidencias.obtener("i1")
    assert (registro.incidencia.num_reportes, registro.version) == (2, 2)
    assert {r.id for r in reportes.listar_de_incidencia("i1")} == {"r1", "r2"}


def test_sumar_con_una_version_vieja_falla_y_no_guarda_el_reporte(guardado, incidencias, reportes):
    guardado.crear_incidencia_con_reporte(incidencia(), reporte("r1"))
    with pytest.raises(ConflictoDeEscritura):
        guardado.sumar_reporte(incidencia(), 7, reporte("r2"))
    assert [r.id for r in reportes.listar_de_incidencia("i1")] == ["r1"]  # Nada a medias
    assert incidencias.obtener("i1").version == 1


def test_sumar_un_reporte_que_ya_estaba_guardado(guardado, incidencias, reportes):
    guardado.crear_incidencia_con_reporte(incidencia(), reporte("r1"))
    with pytest.raises(ReporteYaGuardado):
        guardado.sumar_reporte(incidencia(), 1, reporte("r1"))
    assert incidencias.obtener("i1").version == 1  # La incidencia no se toco


def test_sumar_a_una_incidencia_que_no_existe_es_un_conflicto(guardado, reportes):
    with pytest.raises(ConflictoDeEscritura):
        guardado.sumar_reporte(incidencia(), 1, reporte("r1"))
    assert reportes.obtener("i1", "r1") is None


# --- Interpretacion de los motivos de cancelacion ---------------------------------------


class ClienteFalso:
    def __init__(self, error):
        self.error = error

    def transact_write_items(self, **_):
        raise self.error


def cancelada(*motivos):
    return ClientError(
        {
            "Error": {"Code": "TransactionCanceledException", "Message": "x"},
            "CancellationReasons": [{"Code": m} for m in motivos],
        },
        "TransactWriteItems",
    )


@pytest.mark.parametrize(
    "motivos", [("TransactionConflict", "None"), ("None", "TransactionConflict"), ("ThrottlingError", "None")]
)
def test_conflictos_entre_transacciones_se_pueden_reintentar(motivos):
    g = GuardadoDeReportes(ClienteFalso(cancelada(*motivos)), "I", "R")
    with pytest.raises(ConflictoDeEscritura):
        g.sumar_reporte(incidencia(), 1, reporte())
    with pytest.raises(ConflictoDeEscritura):
        g.crear_incidencia_con_reporte(incidencia(), reporte())


def test_una_cancelacion_sin_motivos_tambien_es_un_conflicto():
    g = GuardadoDeReportes(ClienteFalso(cancelada()), "I", "R")
    with pytest.raises(ConflictoDeEscritura):
        g.sumar_reporte(incidencia(), 1, reporte())


def test_otros_errores_de_dynamodb_no_se_ocultan():
    error = ClientError({"Error": {"Code": "AccessDeniedException", "Message": "x"}}, "Transact")
    g = GuardadoDeReportes(ClienteFalso(error), "I", "R")
    with pytest.raises(ClientError):
        g.sumar_reporte(incidencia(), 1, reporte())
