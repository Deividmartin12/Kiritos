"""Servidor WebSocket local (dev_chat): protocolo y conversaciones sobre sockets reales."""
import asyncio
import base64
import json

import pytest

from common.repositorios.conversaciones import RepositorioConversaciones
from dev_chat import (
    CIERRE,
    MAX_CARGA,
    PING,
    PONG,
    TEXTO,
    ClienteWS,
    ErrorDeProtocolo,
    ServidorChat,
    clave_de_aceptacion,
    construir_trama,
    leer_mensaje,
    leer_trama,
    subir_foto,
)
from dev_simulados import foto_de_prueba, preparar_entorno
from functions.chat_ws.fotos import MAX_BYTES as MAX_FOTO

MASCARA = b"\x37\xfa\x21\x3d"


def correr(corutina, limite: float = 30):
    """Ejecuta una corutina con tope de tiempo (no hay pytest-asyncio en el proyecto)."""
    return asyncio.run(asyncio.wait_for(corutina, limite))


class LectorDiferido:
    """Un StreamReader con tramas ya cargadas. Se crea al usarlo: en Python 3.14 un StreamReader
    no puede construirse fuera de un bucle de eventos."""

    def __init__(self, tramas: tuple[bytes, ...]):
        self._tramas = tramas
        self._lector: asyncio.StreamReader | None = None

    async def readexactly(self, n: int) -> bytes:
        if self._lector is None:
            self._lector = asyncio.StreamReader()
            for trama in self._tramas:
                self._lector.feed_data(trama)
            self._lector.feed_eof()
        return await self._lector.readexactly(n)


def lector_con(*tramas: bytes) -> LectorDiferido:
    return LectorDiferido(tramas)


class EscritorFalso:
    """Guarda lo que se escribe, como un StreamWriter."""

    def __init__(self):
        self.escrito = b""

    def write(self, datos):
        self.escrito += datos

    def is_closing(self):
        return False


# --- Protocolo ---------------------------------------------------------------------------


def test_clave_de_aceptacion_del_ejemplo_del_rfc():
    # Ejemplo de la seccion 1.3 del RFC 6455
    assert clave_de_aceptacion("dGhlIHNhbXBsZSBub25jZQ==") == "s3pPLMBiTxaQ9kYGzzhZRbK+xOo="


@pytest.mark.parametrize("largo", [0, 1, 125, 126, 127, 65535, 65536, MAX_CARGA])
def test_una_trama_se_codifica_y_se_lee_de_vuelta(largo):
    carga = bytes(i % 251 for i in range(largo))
    for mascara in (None, MASCARA):
        trama = construir_trama(TEXTO, carga, mascara=mascara)
        opcode, leida, fin = correr(
            leer_trama(lector_con(trama), exigir_mascara=mascara is not None)
        )
        assert (opcode, leida, fin) == (TEXTO, carga, True)


def test_los_tamanos_usan_la_cabecera_correcta():
    assert len(construir_trama(TEXTO, b"x" * 125)) == 2 + 125
    assert len(construir_trama(TEXTO, b"x" * 126)) == 4 + 126
    assert len(construir_trama(TEXTO, b"x" * 65536)) == 10 + 65536
    assert len(construir_trama(TEXTO, b"x" * 10, mascara=MASCARA)) == 2 + 4 + 10


def test_una_trama_enmascarada_no_deja_el_texto_a_la_vista():
    trama = construir_trama(TEXTO, b"hola mundo", mascara=MASCARA)
    assert b"hola mundo" not in trama


def test_el_servidor_exige_que_el_cliente_enmascare():
    with pytest.raises(ErrorDeProtocolo, match="enmascarar"):
        correr(leer_trama(lector_con(construir_trama(TEXTO, b"hola")), exigir_mascara=True))


def test_se_rechazan_los_bits_reservados():
    trama = bytearray(construir_trama(TEXTO, b"hola", mascara=MASCARA))
    trama[0] |= 0x40
    with pytest.raises(ErrorDeProtocolo, match="reservados"):
        correr(leer_trama(lector_con(bytes(trama)), exigir_mascara=True))


def test_se_rechaza_una_trama_mas_grande_que_el_maximo():
    cabecera = bytes([0x81, 0x80 | 127]) + (MAX_CARGA + 1).to_bytes(8, "big") + MASCARA
    with pytest.raises(ErrorDeProtocolo, match="grande"):
        correr(leer_trama(lector_con(cabecera), exigir_mascara=True))


def test_las_tramas_de_control_no_pueden_ser_grandes_ni_fragmentarse():
    grande = construir_trama(PING, b"x" * 126, mascara=MASCARA)
    with pytest.raises(ErrorDeProtocolo, match="control"):
        correr(leer_trama(lector_con(grande), exigir_mascara=True))
    fragmentada = bytearray(construir_trama(PING, b"x", mascara=MASCARA))
    fragmentada[0] &= 0x7F  # FIN = 0
    with pytest.raises(ErrorDeProtocolo, match="control"):
        correr(leer_trama(lector_con(bytes(fragmentada)), exigir_mascara=True))


def test_un_mensaje_fragmentado_se_une():
    primera = bytearray(construir_trama(TEXTO, b"Hola ", mascara=MASCARA))
    primera[0] &= 0x7F  # FIN = 0
    segunda = construir_trama(0x0, "mundo ñ".encode(), mascara=MASCARA)  # Continuacion
    texto = correr(
        leer_mensaje(lector_con(bytes(primera), segunda), EscritorFalso(), exigir_mascara=True)
    )
    assert texto == "Hola mundo ñ"


def test_una_continuacion_sin_inicio_es_un_error():
    with pytest.raises(ErrorDeProtocolo, match="Fragmentacion"):
        correr(
            leer_mensaje(
                lector_con(construir_trama(0x0, b"x", mascara=MASCARA)),
                EscritorFalso(),
                exigir_mascara=True,
            )
        )


def test_un_ping_se_responde_con_pong_y_se_sigue_leyendo():
    escritor = EscritorFalso()
    texto = correr(
        leer_mensaje(
            lector_con(
                construir_trama(PING, b"abc", mascara=MASCARA),
                construir_trama(TEXTO, b"hola", mascara=MASCARA),
            ),
            escritor,
            exigir_mascara=True,
        )
    )
    assert texto == "hola"
    assert escritor.escrito == construir_trama(PONG, b"abc")


def test_un_cierre_termina_la_lectura():
    cierre = construir_trama(CIERRE, (1000).to_bytes(2, "big"), mascara=MASCARA)
    assert correr(leer_mensaje(lector_con(cierre), EscritorFalso(), exigir_mascara=True)) is None


@pytest.mark.parametrize(
    ("trama", "mensaje"),
    [
        (construir_trama(0x2, b"\x00\x01", mascara=MASCARA), "texto"),  # Binario
        (construir_trama(TEXTO, b"\xff\xfe", mascara=MASCARA), "Texto no valido"),
    ],
)
def test_solo_se_admite_texto_utf8(trama, mensaje):
    with pytest.raises(ErrorDeProtocolo, match=mensaje):
        correr(leer_mensaje(lector_con(trama), EscritorFalso(), exigir_mascara=True))


def test_un_mensaje_fragmentado_que_supera_el_maximo_se_rechaza():
    mitad = MAX_CARGA // 2 + 1
    primera = bytearray(construir_trama(TEXTO, b"a" * mitad, mascara=MASCARA))
    primera[0] &= 0x7F
    segunda = construir_trama(0x0, b"a" * mitad, mascara=MASCARA)
    with pytest.raises(ErrorDeProtocolo, match="grande"):
        correr(leer_mensaje(lector_con(bytes(primera), segunda), EscritorFalso(), exigir_mascara=True))


# --- Servidor con sockets reales ---------------------------------------------------------


@pytest.fixture
def servicios(dynamodb, monkeypatch):
    monkeypatch.setenv("BUCKET_FOTOS", "fotos-ws")
    monkeypatch.setenv("MODELO_ID", "modelo-simulado")
    return preparar_entorno()


def con_servidor(servicios, escenario, limite: float = 30):
    """Levanta el servidor, corre `escenario(servidor)` y lo detiene."""

    async def principal():
        servidor = ServidorChat(servicios)
        await servidor.iniciar()
        try:
            return await escenario(servidor)
        finally:
            await servidor.detener()

    return correr(principal(), limite)


def test_una_conversacion_completa_por_websocket(servicios, dynamodb):
    async def escenario(servidor):
        cliente = await ClienteWS.conectar(servidor.puerto, "/?identidad=ana&tipo=cuenta")
        await cliente.enviar({"tipo": "reanudar"})
        [saludo] = await cliente.recibir_n(1)
        await cliente.enviar({"tipo": "texto", "texto": "Hay agua acumulada en la calle"})
        [pide_ubicacion] = await cliente.recibir_n(1)
        await cliente.enviar({"tipo": "ubicacion", "lat": -12.0464, "lon": -77.0428, "origen": "gps"})
        [pide_foto] = await cliente.recibir_n(1)
        await cliente.enviar({"tipo": "accion", "valor": "omitir"})
        revisando, resumen = await cliente.recibir_n(2)
        await cliente.enviar({"tipo": "accion", "valor": "confirmar"})
        [guardado] = await cliente.recibir_n(1)
        await cliente.cerrar()
        return saludo, pide_ubicacion, pide_foto, revisando, resumen, guardado

    saludo, pide_ubicacion, pide_foto, revisando, resumen, guardado = con_servidor(
        servicios, escenario
    )
    assert (saludo["tipo"], saludo["paso"]) == ("bot", "inicio")
    assert pide_ubicacion["tipo"] == "pedir_ubicacion"
    assert (pide_foto["paso"], pide_foto["opciones"][0]["valor"]) == ("foto", "omitir")
    assert revisando["paso"] == "clasificando"
    assert resumen["tipo"] == "resumen" and "una inundación" in resumen["texto"]
    assert guardado["tipo"] == "guardado" and guardado["estado"] == "pendiente_validacion"
    # El reporte quedo guardado a nombre de la identidad de la conexion
    reportes = servicios["dynamodb"].Table("Reportes").scan()["Items"]
    assert [r["identidad"] for r in reportes] == ["ana"]
    assert reportes[0]["tipo_identidad"] == "cuenta"


def test_dos_personas_reciben_solo_sus_propios_mensajes(servicios):
    async def escenario(servidor):
        ana = await ClienteWS.conectar(servidor.puerto, "/?identidad=ana")
        beto = await ClienteWS.conectar(servidor.puerto, "/?identidad=beto")
        await ana.enviar({"tipo": "texto", "texto": "Hay agua acumulada en la calle"})
        await beto.enviar({"tipo": "reanudar"})
        de_ana = await ana.recibir_n(1)
        de_beto = await beto.recibir_n(1)
        # Nadie mas recibio nada
        sobrante_ana = await ana.recibir_hasta_silencio(0.3)
        sobrante_beto = await beto.recibir_hasta_silencio(0.3)
        await ana.cerrar()
        await beto.cerrar()
        return de_ana, de_beto, sobrante_ana, sobrante_beto

    de_ana, de_beto, sobrante_ana, sobrante_beto = con_servidor(servicios, escenario)
    assert de_ana[0]["tipo"] == "pedir_ubicacion"
    assert (de_beto[0]["tipo"], de_beto[0]["paso"]) == ("bot", "inicio")
    assert sobrante_ana == [] and sobrante_beto == []


def test_al_reconectar_con_la_misma_identidad_se_retoma(servicios):
    async def escenario(servidor):
        primero = await ClienteWS.conectar(servidor.puerto, "/?identidad=dani")
        await primero.enviar({"tipo": "texto", "texto": "Hay agua acumulada en la calle"})
        await primero.recibir_n(1)
        await primero.cerrar()
        segundo = await ClienteWS.conectar(servidor.puerto, "/?identidad=dani")
        await segundo.enviar({"tipo": "reanudar"})
        respuestas = await segundo.recibir_n(2)
        await segundo.cerrar()
        return respuestas

    aviso, pregunta = con_servidor(servicios, escenario)
    assert aviso["texto"] == "Retomemos donde ibas."
    assert pregunta["tipo"] == "pedir_ubicacion"


def test_un_mensaje_invalido_recibe_un_error_y_la_conexion_sigue(servicios):
    async def escenario(servidor):
        cliente = await ClienteWS.conectar(servidor.puerto, "/?identidad=ana")
        await cliente.enviar("esto no es json")
        [error] = await cliente.recibir_n(1)
        await cliente.enviar({"tipo": "reanudar"})
        [saludo] = await cliente.recibir_n(1)
        await cliente.cerrar()
        return error, saludo

    error, saludo = con_servidor(servicios, escenario)
    assert (error["tipo"], error["codigo"]) == ("error", "mensaje_invalido")
    assert saludo["tipo"] == "bot"


def test_una_conexion_sin_identidad_recibe_una_generada(servicios):
    async def escenario(servidor):
        cliente = await ClienteWS.conectar(servidor.puerto, "/")
        await cliente.enviar({"tipo": "reanudar"})
        await cliente.recibir_n(1)
        await cliente.cerrar()

    con_servidor(servicios, escenario)
    [conversacion] = servicios["dynamodb"].Table("Conversaciones").scan()["Items"]
    assert conversacion["identidad"].startswith("local-")
    assert conversacion["tipo_identidad"] == "invitado"


def test_el_limite_de_tasa_tambien_rige_por_websocket(servicios):
    async def escenario(servidor):
        cliente = await ClienteWS.conectar(servidor.puerto, "/?identidad=spam")
        respuestas = []
        for _ in range(22):
            await cliente.enviar({"tipo": "reanudar"})
            respuestas += await cliente.recibir_n(1)
        await cliente.cerrar()
        return respuestas

    respuestas = con_servidor(servicios, escenario, limite=60)
    assert [r["tipo"] for r in respuestas[:20]] == ["bot"] * 20
    assert [r.get("codigo") for r in respuestas[20:]] == ["demasiados_mensajes"] * 2


@pytest.mark.parametrize(
    ("ruta", "origen", "estado"),
    [
        ("/?identidad=ana", "https://sitio-ajeno.example", "403"),
        ("/?identidad=ana", "http://localhost.evil.com", "403"),
        ("/?identidad=no%20valida!", None, "400"),
        ("/?identidad=" + "a" * 65, None, "400"),
        ("/?identidad=ana&tipo=admin", None, "400"),
    ],
)
def test_se_rechazan_los_origenes_ajenos_y_las_identidades_invalidas(
    servicios, ruta, origen, estado
):
    async def escenario(servidor):
        with pytest.raises(ConnectionError, match=estado):
            await ClienteWS.conectar(servidor.puerto, ruta, origen=origen)

    con_servidor(servicios, escenario)


@pytest.mark.parametrize("origen", ["http://localhost:5173", "http://127.0.0.1:5173", "https://localhost"])
def test_se_aceptan_los_origenes_locales(servicios, origen):
    async def escenario(servidor):
        cliente = await ClienteWS.conectar(servidor.puerto, "/?identidad=ana", origen=origen)
        await cliente.cerrar()

    con_servidor(servicios, escenario)


@pytest.mark.parametrize(
    "peticion",
    [
        b"POST / HTTP/1.1\r\nUpgrade: websocket\r\n\r\n",
        b"GET / HTTP/1.1\r\nHost: x\r\n\r\n",  # Sin upgrade
        b"GET / HTTP/1.1\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 8\r\nSec-WebSocket-Key: abc\r\n\r\n",
        b"GET / HTTP/1.1\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\n\r\n",  # Sin clave
        b"basura\r\n\r\n",
    ],
)
def test_una_peticion_que_no_es_un_handshake_valido_recibe_400(servicios, peticion):
    async def escenario(servidor):
        lector, escritor = await asyncio.open_connection("127.0.0.1", servidor.puerto)
        escritor.write(peticion)
        respuesta = await asyncio.wait_for(lector.read(200), 5)
        escritor.close()
        return respuesta

    assert con_servidor(servicios, escenario).startswith(b"HTTP/1.1 400")


def test_un_cliente_sin_mascara_se_desconecta_con_error_de_protocolo(servicios):
    async def escenario(servidor):
        cliente = await ClienteWS.conectar(servidor.puerto, "/?identidad=ana")
        cliente._escritor.write(construir_trama(TEXTO, b'{"tipo": "reanudar"}'))  # Sin mascara
        await cliente._escritor.drain()
        cierre = await asyncio.wait_for(cliente._lector.read(4), 5)
        await cliente.cerrar()
        return cierre

    cierre = con_servidor(servicios, escenario)
    assert cierre[0] == 0x88 and int.from_bytes(cierre[2:4], "big") == 1002


def test_al_cerrar_el_cliente_el_servidor_libera_la_conexion(servicios):
    async def escenario(servidor):
        cliente = await ClienteWS.conectar(servidor.puerto, "/?identidad=ana")
        await cliente.recibir_hasta_silencio(0.2)
        await cliente.cerrar()
        await asyncio.sleep(0.3)
        return dict(servidor._escritores)

    assert con_servidor(servicios, escenario) == {}


def test_el_chat_por_websocket_usa_el_mismo_repositorio_que_la_lambda(servicios):
    async def escenario(servidor):
        cliente = await ClienteWS.conectar(servidor.puerto, "/?identidad=ana")
        await cliente.enviar({"tipo": "texto", "texto": "Hay agua acumulada en la calle"})
        await cliente.recibir_n(1)
        await cliente.cerrar()

    con_servidor(servicios, escenario)
    repo = RepositorioConversaciones(servicios["dynamodb"].Table("Conversaciones"))
    from datetime import UTC, datetime

    registro = repo.obtener("ana", datetime.now(UTC))
    assert registro.conversacion.descripcion == "Hay agua acumulada en la calle"
    assert json.dumps(registro.conversacion.paso) == '"ubicacion"'


# --- Subida local de fotos (imita el POST prefirmado a S3) --------------------------------------

ORIGEN_WEB = "http://localhost:5173"


async def _hasta_la_url_de_subida(servidor, identidad="ana") -> tuple[ClienteWS, dict]:
    """Descripcion y ubicacion enviadas; devuelve el cliente y el mensaje `url_subida`."""
    cliente = await ClienteWS.conectar(servidor.puerto, f"/?identidad={identidad}")
    await cliente.enviar({"tipo": "texto", "texto": "Hay agua acumulada en la calle"})
    await cliente.recibir_n(1)
    await cliente.enviar({"tipo": "ubicacion", "lat": -12.0464, "lon": -77.0428, "origen": "gps"})
    await cliente.recibir_n(1)
    await cliente.enviar({"tipo": "pedir_url_foto", "content_type": "image/jpeg"})
    [url] = await cliente.recibir_n(1)
    return cliente, url


def existe(servicios, clave: str) -> bool:
    try:
        servicios["s3"].head_object(Bucket="fotos-ws", Key=clave)
        return True
    except Exception:  # noqa: BLE001 - moto responde 404 como ClientError
        return False


def test_la_url_de_subida_apunta_al_servidor_local(servicios):
    async def escenario(servidor):
        cliente, url = await _hasta_la_url_de_subida(servidor)
        await cliente.cerrar()
        return url

    url = con_servidor(servicios, escenario)
    assert url["tipo"] == "url_subida"
    assert url["url"].startswith("http://127.0.0.1:") and url["url"].endswith("/subir")
    assert {"key", "Content-Type", "policy"} <= set(url["campos"])  # Mismos campos que S3


def test_subir_la_foto_por_http_la_guarda_y_el_chat_la_acepta(servicios):
    async def escenario(servidor):
        cliente, url = await _hasta_la_url_de_subida(servidor)
        estado, cabeceras = await subir_foto(
            url["url"], url["campos"], foto_de_prueba("inundacion"), origen=ORIGEN_WEB
        )
        await cliente.enviar({"tipo": "foto_subida", "foto_key": url["foto_key"]})
        respuestas = await cliente.recibir_n(2)
        await cliente.cerrar()
        return url, estado, cabeceras, respuestas

    url, estado, cabeceras, respuestas = con_servidor(servicios, escenario)
    assert estado == 204
    assert cabeceras["access-control-allow-origin"] == ORIGEN_WEB  # Sin esto el navegador no la acepta
    objeto = servicios["s3"].get_object(Bucket="fotos-ws", Key=url["foto_key"])
    assert objeto["ContentType"] == "image/jpeg"
    assert objeto["Body"].read() == foto_de_prueba("inundacion")
    revisando, resumen = respuestas
    assert revisando["paso"] == "clasificando"
    assert resumen["tipo"] == "resumen" and "Foto: sí" in resumen["texto"]


def test_la_foto_conserva_exactamente_sus_bytes(servicios):
    contenido = b"\xff\xd8\xff" + bytes(range(256)) * 20 + b"\r\n--limite\r\n\r\n" + b"\x00\r\n" * 50

    async def escenario(servidor):
        cliente, url = await _hasta_la_url_de_subida(servidor)
        estado, _ = await subir_foto(url["url"], url["campos"], contenido)
        await cliente.cerrar()
        return url, estado

    url, estado = con_servidor(servicios, escenario)
    assert estado == 204
    assert servicios["s3"].get_object(Bucket="fotos-ws", Key=url["foto_key"])["Body"].read() == contenido


def _vencida(campos: dict) -> dict:
    politica = json.loads(base64.b64decode(campos["policy"]))
    politica["expiration"] = "2020-01-01T00:00:00Z"
    return campos | {"policy": base64.b64encode(json.dumps(politica).encode()).decode()}


@pytest.mark.parametrize(
    ("manipulacion", "contenido"),
    [
        ("tipo distinto al firmado", None),
        ("otra clave", None),
        ("clave fuera de fotos/", None),
        ("sin politica", None),
        ("politica vencida", None),
        ("foto demasiado grande", b"\xff\xd8\xff" + b"0" * (MAX_FOTO + 1)),
    ],
)
def test_un_formulario_manipulado_se_rechaza_como_lo_haria_s3(servicios, manipulacion, contenido):
    async def escenario(servidor):
        cliente, url = await _hasta_la_url_de_subida(servidor)
        campos = dict(url["campos"])
        if manipulacion == "tipo distinto al firmado":
            campos["Content-Type"] = "image/png"
        elif manipulacion == "otra clave":
            campos["key"] = "fotos/" + "0" * 32 + "/" + "1" * 32 + ".jpg"
        elif manipulacion == "clave fuera de fotos/":
            campos["key"] = "secretos/otra-cosa.jpg"
        elif manipulacion == "sin politica":
            del campos["policy"]
        elif manipulacion == "politica vencida":
            campos = _vencida(campos)
        estado, _ = await subir_foto(url["url"], campos, contenido or foto_de_prueba("atoro"))
        await cliente.cerrar()
        return url, campos, estado

    url, campos, estado = con_servidor(servicios, escenario)
    assert estado == 403
    assert not existe(servicios, campos.get("key", "")) and not existe(servicios, url["foto_key"])


def test_una_subida_desde_un_origen_ajeno_se_rechaza(servicios):
    async def escenario(servidor):
        cliente, url = await _hasta_la_url_de_subida(servidor)
        resultado = await subir_foto(
            url["url"], url["campos"], foto_de_prueba(), origen="https://sitio-ajeno.example"
        )
        await cliente.cerrar()
        return url, resultado

    url, (estado, cabeceras) = con_servidor(servicios, escenario)
    assert estado == 403 and "access-control-allow-origin" not in cabeceras
    assert not existe(servicios, url["foto_key"])


def test_el_preflight_de_cors_se_responde(servicios):
    async def escenario(servidor):
        lector, escritor = await asyncio.open_connection("127.0.0.1", servidor.puerto)
        escritor.write(
            f"OPTIONS /subir HTTP/1.1\r\nHost: x\r\nOrigin: {ORIGEN_WEB}\r\n"
            "Access-Control-Request-Method: POST\r\n\r\n".encode()
        )
        respuesta = await asyncio.wait_for(lector.read(500), 5)
        escritor.close()
        return respuesta.decode().lower()

    respuesta = con_servidor(servicios, escenario)
    assert respuesta.startswith("http/1.1 204")
    assert f"access-control-allow-origin: {ORIGEN_WEB}".lower() in respuesta


@pytest.mark.parametrize("cabecera", ["", "Content-Length: 0\r\n", "Content-Length: abc\r\n"])
def test_una_subida_sin_largo_valido_recibe_400(servicios, cabecera):
    async def escenario(servidor):
        lector, escritor = await asyncio.open_connection("127.0.0.1", servidor.puerto)
        escritor.write(
            f"POST /subir HTTP/1.1\r\nHost: x\r\nContent-Type: multipart/form-data; boundary=x\r\n{cabecera}\r\n".encode()
        )
        respuesta = await asyncio.wait_for(lector.read(200), 5)
        escritor.close()
        return respuesta

    assert con_servidor(servicios, escenario).startswith(b"HTTP/1.1 400")


def test_un_cuerpo_que_no_es_multipart_se_rechaza(servicios):
    async def escenario(servidor):
        lector, escritor = await asyncio.open_connection("127.0.0.1", servidor.puerto)
        cuerpo = b'{"key": "fotos/x"}'
        escritor.write(
            b"POST /subir HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n"
            + f"Content-Length: {len(cuerpo)}\r\n\r\n".encode()
            + cuerpo
        )
        respuesta = await asyncio.wait_for(lector.read(300), 5)
        escritor.close()
        return respuesta

    assert con_servidor(servicios, escenario).startswith(b"HTTP/1.1 403")
