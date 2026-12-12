from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from common.auth import Usuario, usuario_desde_evento
from common.models import Atencion, Clasificacion, Incidencia, Reporte
from common.repositorios.incidencias import RepositorioIncidencias
from common.repositorios.reportes import RepositorioReportes
from functions.api_rest import dependencias
from functions.api_rest.fotos import EXPIRA_EN, FirmadorFotos
from functions.api_rest.main import app

AHORA = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
PERSONAL = Usuario("staff", frozenset({"municipalidad"}))
CIUDADANO = Usuario("ana", frozenset())


# Quien atiende una incidencia `atendido` de las pruebas.
ATENCION = Atencion(responsable="tercero", entidad="Bomberos", por="staff", fecha=AHORA)
MUNI = {"responsable": "municipalidad"}
BOMBEROS = {"responsable": "tercero", "entidad": "Bomberos Cía. N.º 27", "nota": "Envían unidad"}


def incidencia(iid, estado="pendiente", minutos=0) -> Incidencia:
    return Incidencia(
        id=iid, tipo="inundacion", severidad="media", prioridad="media", num_reportes=1,
        num_personas=1, con_foto=False, lat=-12.0, lon=-77.0, geohash="6mc7ytz", estado=estado,
        creada=AHORA, ultimo_reporte=AHORA + timedelta(minutes=minutos),
        atencion=ATENCION if estado == "atendido" else None,
    )


def reporte(rid, iid, persona="ana", minutos=0) -> Reporte:
    return Reporte(
        id=rid, incidencia_id=iid, identidad=persona, tipo_identidad="cuenta", lat=-12.0,
        lon=-77.0, geohash="6mc7ytz", fecha=AHORA + timedelta(minutes=minutos),
        clasificacion=Clasificacion(tipo="inundacion", severidad="media", confianza=0.9),
    )


@pytest.fixture
def repos(dynamodb):
    return (
        RepositorioIncidencias(dynamodb.Table("Incidencias")),
        RepositorioReportes(dynamodb.Table("Reportes")),
    )


@pytest.fixture
def cliente(repos):
    """Cliente de prueba. `cliente.usuario` fija quien llama (None = sin token)."""
    incidencias, reportes = repos
    app.dependency_overrides[dependencias.repo_incidencias] = lambda: incidencias
    app.dependency_overrides[dependencias.repo_reportes] = lambda: reportes
    firmador = FirmadorFotos("fotos-prueba")  # El mismo cliente que en Lambda (Region del entorno)
    app.dependency_overrides[dependencias.firmador_fotos] = lambda: firmador

    def usuario():
        if c.usuario is None:
            from fastapi import HTTPException

            raise HTTPException(status_code=401, detail="Autenticacion requerida")
        return c.usuario

    app.dependency_overrides[dependencias.usuario_actual] = usuario
    c = TestClient(app)
    c.usuario = None
    yield c
    app.dependency_overrides.clear()


# --- publico ---------------------------------------------------------------------------------


def test_publico_lista_pendientes_y_atendidas_sin_autenticacion(cliente, repos):
    inc, _ = repos
    inc.crear(incidencia("a", "pendiente", 1))
    inc.crear(incidencia("b", "atendido", 3))
    r = cliente.get("/publico/incidencias")
    assert r.status_code == 200
    assert [i["id"] for i in r.json()] == ["b", "a"]


def test_publico_filtra_por_estado_y_rechaza_los_estados_anteriores(cliente, repos):
    inc, _ = repos
    inc.crear(incidencia("a", "atendido"))
    inc.crear(incidencia("b", "pendiente"))
    assert [i["id"] for i in cliente.get("/publico/incidencias?estado=atendido").json()] == ["a"]
    for anterior in ("validada", "en_atencion", "resuelta", "descartada", "derivado"):
        assert cliente.get(f"/publico/incidencias?estado={anterior}").status_code == 422


def test_publico_no_expone_version_ni_quien_atiende(cliente, repos):
    """`atencion` lleva la identidad del trabajador y notas internas: nunca es publica."""
    inc, _ = repos
    inc.crear(incidencia("a", "atendido"))
    r = cliente.get("/publico/incidencias/a")
    assert r.status_code == 200 and r.json()["estado"] == "atendido"
    assert "version" not in r.json() and "atencion" not in r.json()
    [en_lista] = cliente.get("/publico/incidencias").json()
    assert "atencion" not in en_lista
    assert cliente.get("/publico/incidencias/zzz").status_code == 404


# --- ciudadano -------------------------------------------------------------------------------


def test_ciudadano_requiere_token(cliente):
    assert cliente.get("/ciudadano/reportes").status_code == 401


def test_ciudadano_ve_solo_sus_reportes_recientes_primero(cliente, repos):
    _, rep = repos
    rep.guardar(reporte("r1", "i1", "ana", 0))
    rep.guardar(reporte("r2", "i2", "ana", 10))
    rep.guardar(reporte("r3", "i1", "luis", 5))
    cliente.usuario = CIUDADANO
    r = cliente.get("/ciudadano/reportes")
    assert r.status_code == 200
    assert [x["id"] for x in r.json()] == ["r2", "r1"]


# --- admin -----------------------------------------------------------------------------------


def test_admin_rechaza_sin_token_y_sin_grupo(cliente):
    assert cliente.get("/admin/incidencias").status_code == 401
    cliente.usuario = CIUDADANO
    assert cliente.get("/admin/incidencias").status_code == 403
    assert cliente.patch("/admin/incidencias/a/estado", json={"estado": "pendiente"}).status_code == 403


def test_admin_lista_por_estado(cliente, repos):
    inc, _ = repos
    inc.crear(incidencia("a", "pendiente"))
    inc.crear(incidencia("b", "atendido"))
    cliente.usuario = PERSONAL
    assert [i["id"] for i in cliente.get("/admin/incidencias?estado=pendiente").json()] == ["a"]
    [atendida] = cliente.get("/admin/incidencias?estado=atendido").json()
    assert atendida["id"] == "b"
    assert atendida["atencion"]["entidad"] == "Bomberos"  # El panel si ve quien atiende
    assert cliente.get("/admin/incidencias?estado=xx").status_code == 422


def test_admin_detalle_con_reportes(cliente, repos):
    inc, rep = repos
    inc.crear(incidencia("a"))
    rep.guardar(reporte("r1", "a", "ana"))
    rep.guardar(reporte("r2", "a", "luis", 1))
    cliente.usuario = PERSONAL
    r = cliente.get("/admin/incidencias/a")
    assert r.status_code == 200
    assert r.json()["incidencia"]["id"] == "a"
    assert {x["identidad"] for x in r.json()["reportes"]} == {"ana", "luis"}
    assert len(cliente.get("/admin/incidencias/a/reportes").json()) == 2
    assert cliente.get("/admin/incidencias/zzz").status_code == 404
    assert cliente.get("/admin/incidencias/zzz/reportes").status_code == 404


CLAVE_FOTO = "fotos/" + "a" * 32 + "/" + "b" * 32 + ".jpg"


def test_admin_detalle_trae_la_url_de_la_foto_solo_si_hay_foto(cliente, repos):
    inc, rep = repos
    inc.crear(incidencia("a"))
    rep.guardar(reporte("r1", "a", "ana").model_copy(update={"foto_key": CLAVE_FOTO}))
    rep.guardar(reporte("r2", "a", "luis", 1))
    cliente.usuario = PERSONAL
    por_id = {x["id"]: x for x in cliente.get("/admin/incidencias/a").json()["reportes"]}
    assert por_id["r2"]["foto_url"] is None
    url = urlsplit(por_id["r1"]["foto_url"])
    assert url.hostname == "fotos-prueba.s3.us-east-2.amazonaws.com"  # Bucket privado, URL firmada
    assert url.path == "/" + CLAVE_FOTO
    consulta = parse_qs(url.query)
    assert consulta["X-Amz-Expires"] == [str(EXPIRA_EN)] and "X-Amz-Signature" in consulta
    [con_foto] = [x for x in cliente.get("/admin/incidencias/a/reportes").json() if x["foto_url"]]
    assert con_foto["id"] == "r1"


def test_admin_no_firma_claves_fuera_de_las_fotos(cliente, repos):
    inc, rep = repos
    inc.crear(incidencia("a"))
    rep.guardar(reporte("r1", "a").model_copy(update={"foto_key": "otra-carpeta/secreto.jpg"}))
    cliente.usuario = PERSONAL
    [r] = cliente.get("/admin/incidencias/a").json()["reportes"]
    assert r["foto_key"] == "otra-carpeta/secreto.jpg" and r["foto_url"] is None


def test_las_fotos_no_salen_por_lo_publico_ni_sin_ser_personal(cliente, repos):
    inc, rep = repos
    inc.crear(incidencia("a"))
    rep.guardar(reporte("r1", "a").model_copy(update={"foto_key": CLAVE_FOTO}))
    assert "foto_url" not in cliente.get("/publico/incidencias/a").text
    assert "foto_key" not in cliente.get("/publico/incidencias/a").text
    cliente.usuario = CIUDADANO
    assert cliente.get("/admin/incidencias/a").status_code == 403


def test_admin_vuelve_a_pendiente_borra_la_atencion_y_sube_la_version(cliente, repos):
    inc, _ = repos
    inc.crear(incidencia("a", "atendido"))
    cliente.usuario = PERSONAL
    r = cliente.patch("/admin/incidencias/a/estado", json={"estado": "pendiente"})
    assert r.status_code == 200 and r.json()["estado"] == "pendiente"
    registro = inc.obtener("a")
    assert registro.incidencia.atencion is None and registro.version == 2


def test_la_ruta_de_estado_no_marca_atendido_sin_decir_quien(cliente, repos):
    inc, _ = repos
    inc.crear(incidencia("a"))
    cliente.usuario = PERSONAL
    assert cliente.patch("/admin/incidencias/a/estado", json={"estado": "atendido"}).status_code == 422
    assert inc.obtener("a").incidencia.estado == "pendiente"


def test_admin_estado_invalido_o_inexistente(cliente, repos):
    cliente.usuario = PERSONAL
    assert cliente.patch("/admin/incidencias/a/estado", json={"estado": "xx"}).status_code == 422
    assert cliente.patch("/admin/incidencias/a/estado", json={"estado": "pendiente"}).status_code == 404


def test_admin_reintenta_ante_conflicto_y_da_409_si_persiste(cliente, repos, monkeypatch):
    from common.repositorios._dynamo import ConflictoDeEscritura

    inc, _ = repos
    inc.crear(incidencia("a"))
    cliente.usuario = PERSONAL
    llamadas = []
    original = inc.actualizar

    def una_vez_falla(i, v):
        llamadas.append(v)
        if len(llamadas) == 1:
            raise ConflictoDeEscritura("x")
        return original(i, v)

    monkeypatch.setattr(inc, "actualizar", una_vez_falla)
    assert cliente.patch("/admin/incidencias/a/estado", json={"estado": "pendiente"}).status_code == 200

    def siempre_falla(i, v):
        raise ConflictoDeEscritura("x")

    monkeypatch.setattr(inc, "actualizar", siempre_falla)
    assert cliente.patch("/admin/incidencias/a/estado", json={"estado": "pendiente"}).status_code == 409


# --- identidad desde el evento de API Gateway ------------------------------------------------


def test_usuario_desde_evento_http_api_y_rest_api():
    http = {"requestContext": {"authorizer": {"jwt": {"claims": {
        "sub": "u1", "cognito:groups": "[municipalidad otro]"}}}}}
    rest = {"requestContext": {"authorizer": {"claims": {
        "sub": "u2", "cognito:groups": "municipalidad,otro"}}}}
    assert usuario_desde_evento(http).es_personal
    assert usuario_desde_evento(rest).es_personal
    sin_grupo = {"requestContext": {"authorizer": {"claims": {"sub": "u3"}}}}
    assert not usuario_desde_evento(sin_grupo).es_personal
    assert usuario_desde_evento({}) is None
    assert usuario_desde_evento(None) is None


def test_admin_lista_todos_los_estados_sin_filtro(cliente, repos):
    inc, _ = repos
    inc.crear(incidencia("a", "pendiente", 1))
    inc.crear(incidencia("b", "atendido", 3))
    inc.crear(incidencia("c", "pendiente", 2))
    cliente.usuario = PERSONAL
    assert [i["id"] for i in cliente.get("/admin/incidencias").json()] == ["b", "c", "a"]


def test_admin_rechaza_los_estados_anteriores(cliente, repos):
    inc, _ = repos
    inc.crear(incidencia("a"))
    cliente.usuario = PERSONAL
    for anterior in ("validada", "en_atencion", "resuelta", "descartada"):
        assert cliente.patch("/admin/incidencias/a", json={"estado": anterior}).status_code == 422
    assert inc.obtener("a").incidencia.estado == "pendiente"


def test_admin_cambia_prioridad_y_estado_juntos(cliente, repos):
    inc, _ = repos
    inc.crear(incidencia("a"))
    cliente.usuario = PERSONAL
    r = cliente.patch(
        "/admin/incidencias/a", json={"prioridad": "alta", "estado": "atendido", "atencion": MUNI}
    )
    assert r.status_code == 200
    guardada = inc.obtener("a").incidencia
    assert (guardada.prioridad, guardada.estado) == ("alta", "atendido")
    solo = cliente.patch("/admin/incidencias/a", json={"prioridad": "baja"})
    assert solo.json()["prioridad"] == "baja" and solo.json()["estado"] == "atendido"
    assert solo.json()["atencion"]["responsable"] == "municipalidad"  # Se conserva


def test_atender_un_tercero_registra_entidad_nota_quien_y_cuando(cliente, repos):
    inc, _ = repos
    inc.crear(incidencia("a"))
    cliente.usuario = PERSONAL
    r = cliente.patch("/admin/incidencias/a", json={"estado": "atendido", "atencion": BOMBEROS})
    assert r.status_code == 200
    atencion = inc.obtener("a").incidencia.atencion
    assert (atencion.responsable, atencion.entidad, atencion.nota) == (
        "tercero", "Bomberos Cía. N.º 27", "Envían unidad"
    )
    # Quien y cuando los pone el servidor, no el cliente.
    assert atencion.por == PERSONAL.identidad and atencion.fecha.tzinfo is not None


def test_la_municipalidad_atiende_sin_entidad(cliente, repos):
    inc, _ = repos
    inc.crear(incidencia("a"))
    cliente.usuario = PERSONAL
    r = cliente.patch("/admin/incidencias/a", json={"estado": "atendido", "atencion": MUNI})
    assert r.status_code == 200
    assert r.json()["atencion"]["responsable"] == "municipalidad"
    assert "entidad" not in r.json()["atencion"] or r.json()["atencion"]["entidad"] is None


@pytest.mark.parametrize(
    "cuerpo",
    [
        {"estado": "atendido"},  # Sin decir quien
        {"estado": "atendido", "atencion": {"responsable": "tercero"}},  # Tercero sin entidad
        {"estado": "atendido", "atencion": {"responsable": "tercero", "entidad": "   "}},
        {"estado": "atendido", "atencion": {"responsable": "municipalidad", "entidad": "X"}},
        {"estado": "atendido", "atencion": {"responsable": "otro"}},
        {"estado": "atendido", "atencion": MUNI | {"por": "alguien"}},  # `por` lo pone el servidor
        {"estado": "atendido", "atencion": MUNI | {"nota": "x" * 501}},
        {"estado": "pendiente", "atencion": MUNI},  # `atencion` solo al atender
        {"prioridad": "alta", "atencion": MUNI},
    ],
)
def test_atencion_incoherente_se_rechaza(cliente, repos, cuerpo):
    inc, _ = repos
    inc.crear(incidencia("a"))
    cliente.usuario = PERSONAL
    assert cliente.patch("/admin/incidencias/a", json=cuerpo).status_code == 422
    assert inc.obtener("a").incidencia.estado == "pendiente"


def test_volver_a_pendiente_por_patch_borra_la_atencion(cliente, repos):
    inc, _ = repos
    inc.crear(incidencia("a", "atendido"))
    cliente.usuario = PERSONAL
    r = cliente.patch("/admin/incidencias/a", json={"estado": "pendiente"})
    assert r.status_code == 200 and r.json()["estado"] == "pendiente"
    assert inc.obtener("a").incidencia.atencion is None


def test_admin_patch_incidencia_valida_cuerpo_y_permisos(cliente, repos):
    cliente.usuario = PERSONAL
    assert cliente.patch("/admin/incidencias/a", json={}).status_code == 422
    assert cliente.patch("/admin/incidencias/a", json={"prioridad": "xx"}).status_code == 422
    assert cliente.patch("/admin/incidencias/a", json={"prioridad": "alta"}).status_code == 404
    cliente.usuario = CIUDADANO
    assert cliente.patch("/admin/incidencias/a", json={"prioridad": "alta"}).status_code == 403


def test_grupo_ajeno_no_es_personal(cliente):
    # Los grupos anteriores (operador, gerente) ya no dan acceso.
    cliente.usuario = Usuario("x", frozenset({"operador", "gerente", "otro"}))
    assert cliente.get("/admin/incidencias").status_code == 403
