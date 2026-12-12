"""Avisos en vivo al panel: tabla Conexiones, Lambda Notificar y canal del panel en el chat."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from boto3.dynamodb.types import TypeSerializer

from common.models import Atencion, Incidencia
from common.repositorios._dynamo import a_dynamo
from common.repositorios.conexiones import RepositorioConexiones
from functions.chat_ws.handler import Dependencias as DepsChat
from functions.chat_ws.handler import procesar as procesar_chat
from functions.notificar_stream.avisos import aviso_desde_registro
from functions.notificar_stream.handler import Dependencias, procesar
from functions.notificar_stream.panel import Panel

AHORA = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
_SER = TypeSerializer()


def incidencia(**cambios) -> Incidencia:
    base = {
        "id": "inc-1", "tipo": "inundacion", "severidad": "alta", "prioridad": "alta",
        "num_reportes": 1, "num_personas": 1, "con_foto": False, "lat": -12.05, "lon": -77.04,
        "geohash": "6mc5", "estado": "pendiente", "creada": AHORA,
        "ultimo_reporte": AHORA,
    }
    datos = base | cambios
    if datos["estado"] == "atendido" and "atencion" not in datos:
        datos["atencion"] = Atencion(responsable="municipalidad", por="staff", fecha=AHORA)
    return Incidencia(**datos)


def imagen(inc: Incidencia, version: int = 1) -> dict:
    item = a_dynamo(inc.model_dump()) | {"version": version}
    return {k: _SER.serialize(v) for k, v in item.items()}


def registro(evento: str, nueva: Incidencia | None, anterior: Incidencia | None = None, **v) -> dict:
    datos = {}
    if nueva:
        datos["NewImage"] = imagen(nueva, v.get("version_nueva", 2))
    if anterior:
        datos["OldImage"] = imagen(anterior, v.get("version_anterior", 1))
    return {"eventName": evento, "dynamodb": datos}


@pytest.fixture
def conexiones(dynamodb):
    return RepositorioConexiones(dynamodb.Table("Conexiones"))


# --- Repositorio de Conexiones ------------------------------------------------------------


def test_guarda_lista_y_borra_conexiones_del_panel(conexiones):
    conexiones.guardar("c1", "ana", AHORA)
    conexiones.guardar("c2", "beto", AHORA)
    assert {c.connection_id for c in conexiones.listar_panel(AHORA)} == {"c1", "c2"}
    conexiones.eliminar("c1")
    conexiones.eliminar("no-existe")  # No falla
    assert [c.connection_id for c in conexiones.listar_panel(AHORA)] == ["c2"]


def test_las_conexiones_vencidas_no_se_listan(conexiones):
    conexiones.guardar("vieja", "ana", AHORA - timedelta(hours=4))
    conexiones.guardar("nueva", "beto", AHORA)
    assert [c.connection_id for c in conexiones.listar_panel(AHORA)] == ["nueva"]


# --- Traduccion de registros del Stream ---------------------------------------------------


def test_insert_es_una_incidencia_nueva():
    aviso = aviso_desde_registro(registro("INSERT", incidencia()))
    assert (aviso.tipo, aviso.motivo, aviso.incidencia.id) == ("incidencia", "nueva", "inc-1")


def test_mas_reportes_es_motivo_reporte():
    aviso = aviso_desde_registro(
        registro("MODIFY", incidencia(num_reportes=2), incidencia(num_reportes=1))
    )
    assert aviso.motivo == "reporte" and aviso.incidencia.num_reportes == 2


def test_un_cambio_del_personal_es_motivo_cambio():
    aviso = aviso_desde_registro(
        registro("MODIFY", incidencia(estado="atendido"), incidencia())
    )
    assert aviso.motivo == "cambio" and aviso.incidencia.estado == "atendido"
    # El panel recibe quien la atiende para mostrarlo sin recargar.
    assert aviso.incidencia.atencion.responsable == "municipalidad"


def test_no_se_avisa_si_solo_cambia_la_version_ni_de_borrados():
    assert aviso_desde_registro(registro("MODIFY", incidencia(), incidencia())) is None
    assert aviso_desde_registro(registro("REMOVE", None, incidencia())) is None


# --- Lambda Notificar ---------------------------------------------------------------------


class Canal:
    def __init__(self, cerradas=()):
        self.enviados: list[tuple[str, dict]] = []
        self.cerradas = set(cerradas)

    def enviar(self, connection_id: str, texto: str) -> bool:
        if connection_id in self.cerradas:
            return False
        self.enviados.append((connection_id, json.loads(texto)))
        return True


def test_avisa_a_cada_panel_y_borra_los_que_ya_no_existen(conexiones):
    conexiones.guardar("viva", "ana", AHORA)
    conexiones.guardar("cerrada", "beto", AHORA)
    canal = Canal(cerradas={"cerrada"})
    deps = Dependencias(conexiones=conexiones, enviar=canal.enviar, ahora=lambda: AHORA)

    resultado = procesar({"Records": [registro("INSERT", incidencia())]}, deps)

    assert resultado == {"avisos": 1, "enviados": 1}
    [(destino, aviso)] = canal.enviados
    assert destino == "viva"
    assert aviso["tipo"] == "incidencia" and aviso["motivo"] == "nueva"
    assert aviso["incidencia"]["id"] == "inc-1"
    assert [c.connection_id for c in conexiones.listar_panel(AHORA)] == ["viva"]


def test_sin_cambios_relevantes_no_lee_las_conexiones(conexiones):
    class SinLectura:
        def listar_panel(self, ahora):
            raise AssertionError("no deberia listar")

    deps = Dependencias(conexiones=SinLectura(), enviar=Canal().enviar)
    assert procesar({"Records": [registro("REMOVE", None, incidencia())]}, deps)["avisos"] == 0


# --- Canal del panel en el WebSocket del chat ----------------------------------------------


def evento_ws(ruta, conexion="p1", grupos="municipalidad", canal=True, cuerpo=None):
    autorizador = {"sub": "op-1", **({"grupos": grupos} if grupos else {})}
    ev = {
        "requestContext": {"routeKey": ruta, "connectionId": conexion, "authorizer": autorizador},
        "body": cuerpo,
    }
    if canal and ruta == "$connect":
        ev["queryStringParameters"] = {"canal": "panel"}
    elif canal:
        autorizador["canal"] = "panel"
    return ev


@pytest.fixture
def deps_chat(conexiones):
    class Falla:
        def __getattr__(self, nombre):
            raise AssertionError(f"Un panel no debe usar {nombre}")

    falla = Falla()
    return DepsChat(
        conversaciones=falla, enviar=lambda *a: (_ for _ in ()).throw(AssertionError("envio")),
        interpretar=falla, geocodificar=falla, fotos=falla, clasificar=falla,
        incidencias=falla, reportes=falla, guardado=falla, limite=falla,
        ahora=lambda: AHORA, panel=Panel(conexiones, ahora=lambda: AHORA),
    )


def test_el_personal_registra_su_panel_al_conectar(deps_chat, conexiones):
    assert procesar_chat(evento_ws("$connect"), deps_chat)["statusCode"] == 200
    [conexion] = conexiones.listar_panel(AHORA)
    assert (conexion.connection_id, conexion.identidad, conexion.rol) == ("p1", "op-1", "municipalidad")


def test_un_ciudadano_no_puede_abrir_el_canal_del_panel(deps_chat, conexiones):
    assert procesar_chat(evento_ws("$connect", grupos=None), deps_chat)["statusCode"] == 403
    # Los grupos anteriores (operador, gerente) ya no dan acceso.
    assert procesar_chat(evento_ws("$connect", grupos="operador,gerente"), deps_chat)["statusCode"] == 403
    assert conexiones.listar_panel(AHORA) == []


def test_los_mensajes_del_panel_no_llegan_al_bot(deps_chat):
    ev = evento_ws("$default", cuerpo=json.dumps({"tipo": "reanudar"}))
    assert procesar_chat(ev, deps_chat)["statusCode"] == 200


def test_desconectar_borra_la_conexion_del_panel(deps_chat, conexiones):
    procesar_chat(evento_ws("$connect"), deps_chat)
    procesar_chat(evento_ws("$disconnect", canal=False), deps_chat)
    assert conexiones.listar_panel(AHORA) == []


# --- Servidor local: del Stream simulado al panel por WebSocket ------------------------------


def test_el_panel_local_recibe_la_incidencia_nueva(dynamodb, monkeypatch):
    import asyncio

    from common.repositorios.incidencias import RepositorioIncidencias
    from dev_chat import ClienteWS, ServidorChat
    from dev_simulados import preparar_entorno

    monkeypatch.setenv("BUCKET_FOTOS", "fotos-ws")
    monkeypatch.setenv("MODELO_ID", "modelo-simulado")
    servicios = preparar_entorno()

    async def principal():
        servidor = ServidorChat(servicios)
        await servidor.iniciar()
        servidor.iniciar_avisos(intervalo=0.05)
        try:
            panel = await ClienteWS.conectar(servidor.puerto, "/?identidad=ana&canal=panel")
            await asyncio.sleep(0.1)  # Que el $connect termine de registrar el panel
            nueva = incidencia(id="inc-vivo", creada=datetime.now(UTC), ultimo_reporte=datetime.now(UTC))
            RepositorioIncidencias(dynamodb.Table("Incidencias")).crear(nueva)
            aviso = await panel.recibir(5)
            await panel.cerrar()
            return aviso
        finally:
            await servidor.detener()

    aviso = asyncio.run(asyncio.wait_for(principal(), 30))
    assert aviso["tipo"] == "incidencia" and aviso["motivo"] == "nueva"
    assert aviso["incidencia"]["id"] == "inc-vivo"
