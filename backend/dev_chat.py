"""Servidor LOCAL del chat por WebSocket, para desarrollo. No se despliega.

Ejecuta el chat REAL (`handler.procesar`, el mismo cableado de la Lambda) con DynamoDB y S3
simulados por moto, y con un modelo y un servicio de lugares simulados (`dev_simulados`). En el
mismo proceso levanta la API REST de `dev_server`, asi que lo que se reporta por el chat aparece
en el mapa.

    uv run python dev_chat.py                 # chat en ws://127.0.0.1:8765 y API en :8000
    uv run python dev_chat.py --demo          # conversaciones de ejemplo y sale
    uv run python dev_chat.py --sin-api       # solo el chat (si ya corre `uvicorn dev_server:app`)

SOLO PARA DESARROLLO:
- Escucha solo en 127.0.0.1 y rechaza orígenes que no sean locales.
- La identidad la elige quien conecta (`?identidad=ana&tipo=cuenta`). En AWS la fija el authorizer.
- El panel se conecta con `?canal=panel` y se le trata como trabajador de la municipalidad (igual que `dev_server`). Un
  hilo lee el Stream simulado de `Incidencias` y le envia los avisos con la logica de la Lambda
  Notificar (`functions/notificar_stream`).
- La subida de la foto no pasa por HTTP: moto no es un servidor. El cliente de demostracion la
  hace directamente contra el S3 simulado.
- El WebSocket esta escrito con la libreria estandar (RFC 6455, solo texto): no sirve para
  produccion.
"""
import argparse
import asyncio
import base64
import hashlib
import json
import os
import re
import secrets
import threading
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from email import message_from_bytes, policy
from typing import Any
from urllib.parse import parse_qs, urlsplit

from common import config
from functions.chat_ws.fotos import MAX_BYTES as MAX_FOTO
from functions.chat_ws.handler import construir_dependencias, procesar
from functions.chat_ws.mensajes import MensajeServidor, serializar
from functions.notificar_stream import handler as notificar
from functions.notificar_stream.panel import CANAL_PANEL

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"  # Constante del protocolo WebSocket (RFC 6455)
MAX_CARGA = 64 * 1024
MAX_CABECERA = 8 * 1024
_ORIGEN_LOCAL = re.compile(r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$")
_IDENTIDAD = re.compile(r"^[\w:.\-]{1,64}$")
_CLAVE_DE_FOTO = re.compile(r"fotos/[0-9a-f]{32}/[0-9a-f]{32}\.(jpg|png)")
MAX_SUBIDA = MAX_FOTO + 64 * 1024  # La foto mas la envoltura multipart

TEXTO, CIERRE, PING, PONG, CONTINUACION = 0x1, 0x8, 0x9, 0xA, 0x0


# --- Protocolo WebSocket (solo lo necesario) --------------------------------------------


class ErrorDeProtocolo(Exception):
    pass


def clave_de_aceptacion(clave: str) -> str:
    return base64.b64encode(hashlib.sha1((clave + GUID).encode()).digest()).decode()


def _aplicar_mascara(carga: bytes, mascara: bytes) -> bytes:
    return bytes(b ^ mascara[i % 4] for i, b in enumerate(carga))


def construir_trama(opcode: int, carga: bytes = b"", *, mascara: bytes | None = None) -> bytes:
    """Una trama completa (FIN=1). El servidor no enmascara; el cliente si (`mascara`)."""
    bit = 0x80 if mascara else 0
    n = len(carga)
    cabecera = bytearray([0x80 | opcode])
    if n < 126:
        cabecera.append(bit | n)
    elif n < 65536:
        cabecera += bytes([bit | 126]) + n.to_bytes(2, "big")
    else:
        cabecera += bytes([bit | 127]) + n.to_bytes(8, "big")
    if mascara:
        cabecera += mascara
        carga = _aplicar_mascara(carga, mascara)
    return bytes(cabecera) + carga


async def leer_trama(
    lector: asyncio.StreamReader, *, exigir_mascara: bool
) -> tuple[int, bytes, bool]:
    """(opcode, carga, fin) de la siguiente trama."""
    b0, b1 = await lector.readexactly(2)
    if b0 & 0x70:
        raise ErrorDeProtocolo("Bits reservados activos")
    fin, opcode = bool(b0 & 0x80), b0 & 0x0F
    enmascarada, n = bool(b1 & 0x80), b1 & 0x7F
    if exigir_mascara and not enmascarada:
        raise ErrorDeProtocolo("El cliente debe enmascarar sus tramas")
    if n == 126:
        n = int.from_bytes(await lector.readexactly(2), "big")
    elif n == 127:
        n = int.from_bytes(await lector.readexactly(8), "big")
    if n > MAX_CARGA:
        raise ErrorDeProtocolo("Trama demasiado grande")
    if opcode >= 0x8 and (n > 125 or not fin):
        raise ErrorDeProtocolo("Trama de control invalida")
    mascara = await lector.readexactly(4) if enmascarada else None
    carga = await lector.readexactly(n)
    return opcode, _aplicar_mascara(carga, mascara) if mascara else carga, fin


async def leer_mensaje(
    lector: asyncio.StreamReader, escritor: asyncio.StreamWriter, *, exigir_mascara: bool
) -> str | None:
    """Siguiente mensaje de texto completo, o None si el otro lado cerro. Responde a los ping."""
    partes: list[bytes] = []
    while True:
        opcode, carga, fin = await leer_trama(lector, exigir_mascara=exigir_mascara)
        if opcode == CIERRE:
            return None
        if opcode == PING:
            escritor.write(construir_trama(PONG, carga, mascara=_mascara() if not exigir_mascara else None))
            continue
        if opcode == PONG:
            continue
        if opcode not in (TEXTO, CONTINUACION):
            raise ErrorDeProtocolo("Solo se admiten mensajes de texto")
        if (opcode == TEXTO) == bool(partes):
            raise ErrorDeProtocolo("Fragmentacion invalida")
        partes.append(carga)
        if sum(map(len, partes)) > MAX_CARGA:
            raise ErrorDeProtocolo("Mensaje demasiado grande")
        if fin:
            try:
                return b"".join(partes).decode()
            except UnicodeDecodeError as e:
                raise ErrorDeProtocolo("Texto no valido") from e


def _mascara() -> bytes:
    return secrets.token_bytes(4)


async def _leer_cabecera(lector: asyncio.StreamReader) -> tuple[str, dict[str, str]]:
    datos = await asyncio.wait_for(lector.readuntil(b"\r\n\r\n"), timeout=5)
    if len(datos) > MAX_CABECERA:
        raise ErrorDeProtocolo("Cabecera demasiado grande")
    lineas = datos.decode("latin-1").split("\r\n")
    cabeceras = {}
    for linea in lineas[1:]:
        if ":" in linea:
            nombre, _, valor = linea.partition(":")
            cabeceras[nombre.strip().lower()] = valor.strip()
    return lineas[0], cabeceras


class _FotosLocales:
    """Las fotos de siempre, pero la URL de subida apunta al `POST /subir` de este servidor.

    En AWS la URL es la del bucket de S3. En local moto no es un servidor HTTP, asi que el navegador
    no podria subir a ella.
    """

    def __init__(self, fotos, url_de_subida: Callable[[], str]):
        self._fotos = fotos
        self._url = url_de_subida

    def url_de_subida(self, identidad, content_type):
        return self._fotos.url_de_subida(identidad, content_type).model_copy(update={"url": self._url()})

    def verificar(self, identidad, foto_key):
        return self._fotos.verificar(identidad, foto_key)

    def leer(self, identidad, foto_key):
        return self._fotos.leer(identidad, foto_key)


# --- Servidor -----------------------------------------------------------------------------


class ServidorChat:
    """Un servidor WebSocket que traduce cada conexion y mensaje a eventos de API Gateway."""

    def __init__(self, servicios: dict[str, Any], host: str = "127.0.0.1", puerto: int = 0):
        self._servicios = servicios
        self._host = host
        self.puerto = puerto
        self._servidor: asyncio.Server | None = None
        self._bucle: asyncio.AbstractEventLoop | None = None
        self._escritores: dict[str, asyncio.StreamWriter] = {}
        self._cerrojo = threading.Lock()  # Moto no esta pensado para uso concurrente
        self._avisos_activos = threading.Event()

    async def iniciar(self) -> None:
        self._bucle = asyncio.get_running_loop()
        self._servidor = await asyncio.start_server(self._atender, self._host, self.puerto)
        self.puerto = self._servidor.sockets[0].getsockname()[1]
        self._servicios = {
            **self._servicios,
            "fotos": _FotosLocales(self._servicios["fotos"], lambda: f"http://127.0.0.1:{self.puerto}/subir"),
        }

    async def detener(self) -> None:
        self._avisos_activos.clear()
        if self._servidor:
            self._servidor.close()
        for escritor in list(self._escritores.values()):
            escritor.close()
        if self._servidor:
            await self._servidor.wait_closed()

    # -- hacia el cliente (se llama desde el hilo que ejecuta el chat) ---------------------

    def _enviar(self, conexion_id: str, mensaje: MensajeServidor) -> None:
        texto = serializar(mensaje).encode()
        assert self._bucle is not None
        self._bucle.call_soon_threadsafe(self._escribir, conexion_id, texto)

    def _enviar_texto(self, conexion_id: str, texto: str) -> bool:
        """Como `post_to_connection`: False si la conexion ya no existe."""
        if conexion_id not in self._escritores:
            return False
        assert self._bucle is not None
        self._bucle.call_soon_threadsafe(self._escribir, conexion_id, texto.encode())
        return True

    def _escribir(self, conexion_id: str, texto: bytes) -> None:
        escritor = self._escritores.get(conexion_id)
        if escritor and not escritor.is_closing():
            escritor.write(construir_trama(TEXTO, texto))

    # -- eventos hacia el chat --------------------------------------------------------------

    def _ejecutar(self, evento: dict[str, Any]) -> dict[str, Any]:
        with self._cerrojo:
            return procesar(evento, construir_dependencias(self._servicios, self._enviar))

    # -- avisos al panel (Stream simulado de Incidencias) -------------------------------------
    def iniciar_avisos(self, intervalo: float = 1.0) -> threading.Thread:
        """Lee el Stream de `Incidencias` en un hilo y avisa a los paneles conectados."""
        dynamodb = self._servicios["dynamodb"]
        arn = dynamodb.Table(config.tabla_incidencias()).latest_stream_arn
        import boto3

        cliente = boto3.client("dynamodbstreams", region_name=dynamodb.meta.client.meta.region_name)
        deps = notificar.Dependencias(
            conexiones=construir_dependencias(self._servicios, self._enviar).panel.conexiones,
            enviar=self._enviar_texto,
        )
        with self._cerrojo:
            iteradores = [
                cliente.get_shard_iterator(
                    StreamArn=arn, ShardId=fragmento["ShardId"], ShardIteratorType="LATEST"
                )["ShardIterator"]
                for fragmento in cliente.describe_stream(StreamArn=arn)["StreamDescription"]["Shards"]
            ]
        self._avisos_activos.set()

        def leer() -> None:
            while self._avisos_activos.is_set():
                for i, iterador in enumerate(iteradores):
                    with self._cerrojo:
                        respuesta = cliente.get_records(ShardIterator=iterador)
                        iteradores[i] = respuesta["NextShardIterator"]
                        if respuesta["Records"]:
                            notificar.procesar({"Records": respuesta["Records"]}, deps)
                time.sleep(intervalo)

        hilo = threading.Thread(target=leer, name="avisos-panel", daemon=True)
        hilo.start()
        return hilo

    async def _evento(
        self,
        ruta: str,
        conexion_id: str,
        contexto: dict,
        cuerpo: str | None = None,
        consulta: dict[str, str] | None = None,
    ):
        evento = {
            "requestContext": {
                "routeKey": ruta,
                "connectionId": conexion_id,
                "domainName": "local",
                "stage": "dev",
                "authorizer": contexto,
            },
            "body": cuerpo,
        }
        if consulta:
            evento["queryStringParameters"] = consulta
        assert self._bucle is not None
        return await self._bucle.run_in_executor(None, self._ejecutar, evento)

    # -- una conexion -----------------------------------------------------------------------

    async def _atender(self, lector: asyncio.StreamReader, escritor: asyncio.StreamWriter) -> None:
        conexion_id = uuid.uuid4().hex[:12]
        try:

            aceptada = await self._abrir(lector, escritor)
            if aceptada is None:
                return
            contexto, consulta = aceptada
            self._escritores[conexion_id] = escritor
            if (await self._evento("$connect", conexion_id, contexto, consulta=consulta))["statusCode"] != 200:
                escritor.write(construir_trama(CIERRE, (1008).to_bytes(2, "big")))
                return
            while (texto := await leer_mensaje(lector, escritor, exigir_mascara=True)) is not None:
                await self._evento("$default", conexion_id, contexto, texto)
            escritor.write(construir_trama(CIERRE, (1000).to_bytes(2, "big")))
        except (TimeoutError, asyncio.IncompleteReadError, ConnectionError):
            pass
        except ErrorDeProtocolo:
            if not escritor.is_closing():
                escritor.write(construir_trama(CIERRE, (1002).to_bytes(2, "big")))
        finally:
            if conexion_id in self._escritores:
                del self._escritores[conexion_id]
                await self._evento("$disconnect", conexion_id, {})
            escritor.close()

    async def _abrir(
        self, lector: asyncio.StreamReader, escritor: asyncio.StreamWriter
    ) -> tuple[dict[str, str], dict[str, str]] | None:
        """Atiende la peticion inicial: la subida de una foto (HTTP) o el handshake del WebSocket."""
        linea, cab = await _leer_cabecera(lector)
        partes = linea.split(" ")
        if len(partes) == 3 and partes[0] in ("POST", "OPTIONS") and urlsplit(partes[1]).path == "/subir":
            await self._subida(lector, escritor, partes[0], cab)
            return None
        return await self._handshake(escritor, partes, cab)

    async def _handshake(
        self, escritor: asyncio.StreamWriter, partes: list[str], cab: dict[str, str]
    ) -> tuple[dict[str, str], dict[str, str]] | None:
        """Valida la peticion de upgrade. Devuelve (contexto del authorizer, parametros de la URL),
        o None si se rechazo."""

        async def rechazar(codigo: str) -> None:
            escritor.write(f"HTTP/1.1 {codigo}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode())
            await escritor.drain()

        if len(partes) != 3 or partes[0] != "GET":
            await rechazar("400 Bad Request")
            return None
        if (
            cab.get("upgrade", "").lower() != "websocket"
            or "upgrade" not in cab.get("connection", "").lower()
            or cab.get("sec-websocket-version") != "13"
            or not cab.get("sec-websocket-key")
        ):
            await rechazar("400 Bad Request")
            return None
        origen = cab.get("origin")
        if origen is not None and not _ORIGEN_LOCAL.match(origen):
            await rechazar("403 Forbidden")  # Una web ajena no debe poder usar este servidor
            return None
        consulta = parse_qs(urlsplit(partes[1]).query)
        identidad = consulta.get("identidad", [f"local-{uuid.uuid4().hex[:8]}"])[0]
        tipo = consulta.get("tipo", ["invitado"])[0]
        canal = consulta.get("canal", [""])[0]
        if not _IDENTIDAD.match(identidad) or tipo not in ("invitado", "cuenta") or canal not in ("", "chat", CANAL_PANEL):
            await rechazar("400 Bad Request")
            return None
        escritor.write(
            (
                "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                f"Sec-WebSocket-Accept: {clave_de_aceptacion(cab['sec-websocket-key'])}\r\n\r\n"
            ).encode()
        )
        await escritor.drain()
        contexto = {"sub": identidad, "tipo_identidad": tipo}
        if canal == CANAL_PANEL:  # En local todos son de la municipalidad (como en dev_server)
            contexto |= {"canal": CANAL_PANEL, "grupos": "municipalidad"}
        return contexto, ({"canal": canal} if canal else {})

    # -- subida de fotos (imita el POST prefirmado a S3) -----------------------------------------

    async def _subida(
        self,
        lector: asyncio.StreamReader,
        escritor: asyncio.StreamWriter,
        metodo: str,
        cab: dict[str, str],
    ) -> None:
        """`POST /subir`: recibe el formulario multipart que el navegador mandaria a S3."""
        origen = cab.get("origin")
        permitido = origen is not None and bool(_ORIGEN_LOCAL.match(origen))
        cors = f"Access-Control-Allow-Origin: {origen}\r\n" if permitido else ""

        async def responder(codigo: str, cuerpo: str = "") -> None:
            datos = cuerpo.encode()
            escritor.write(
                f"HTTP/1.1 {codigo}\r\n{cors}Content-Length: {len(datos)}\r\nConnection: close\r\n\r\n".encode()
                + datos
            )
            await escritor.drain()

        if origen is not None and not permitido:
            return await responder("403 Forbidden")
        if metodo == "OPTIONS":  # Preflight de CORS
            cors += "Access-Control-Allow-Methods: POST, OPTIONS\r\nAccess-Control-Allow-Headers: *\r\n"
            return await responder("204 No Content")
        try:
            largo = int(cab.get("content-length", "-1"))
        except ValueError:
            largo = -1
        if not 0 < largo <= MAX_SUBIDA + MAX_FOTO:  # Margen para la envoltura multipart
            return await responder("400 Bad Request", "Content-Length invalido")
        cuerpo = await asyncio.wait_for(lector.readexactly(largo), timeout=30)
        assert self._bucle is not None
        error = await self._bucle.run_in_executor(
            None, self._guardar_foto, cab.get("content-type", ""), cuerpo
        )
        if error:
            return await responder("403 Forbidden", error)
        await responder("204 No Content")

    def _guardar_foto(self, content_type: str, cuerpo: bytes) -> str | None:
        """Valida el formulario como lo haria S3 con la politica firmada y guarda la foto.

        Devuelve el motivo del rechazo, o None si se guardo. No verifica la firma (en local no hay
        credenciales reales); si comprueba lo que la politica exige: clave exacta, tipo, tamano y
        vigencia.
        """
        mensaje = message_from_bytes(
            b"MIME-Version: 1.0\r\nContent-Type: " + content_type.encode("latin-1") + b"\r\n\r\n" + cuerpo,
            policy=policy.HTTP,
        )
        if mensaje.get_content_type() != "multipart/form-data":
            return "Se esperaba multipart/form-data"
        campos: dict[str, str] = {}
        archivo: bytes | None = None
        for i, parte in enumerate(mensaje.iter_parts()):
            nombre = parte.get_param("name", header="content-disposition")
            datos = parte.get_payload(decode=True) or b""
            if nombre == "file":
                archivo = datos
                if i != len(list(mensaje.iter_parts())) - 1:
                    return "El campo 'file' debe ir al final"
            elif nombre:
                campos[nombre] = datos.decode("utf-8", errors="replace")
        if archivo is None:
            return "Falta el campo 'file'"
        clave = campos.get("key", "")
        if not _CLAVE_DE_FOTO.fullmatch(clave):
            return "Clave no permitida"
        try:
            politica = json.loads(base64.b64decode(campos["policy"]))
            vence = datetime.fromisoformat(politica["expiration"])
        except (KeyError, ValueError, TypeError):
            return "Politica invalida"
        if datetime.now(UTC) > vence:
            return "La politica vencio"
        for condicion in politica.get("conditions", []):
            if isinstance(condicion, dict):
                for campo, esperado in condicion.items():
                    if campo != "bucket" and campos.get(campo) != esperado:
                        return f"Condicion incumplida: {campo}"
            elif (
                isinstance(condicion, list)
                and condicion[:1] == ["content-length-range"]
                and not condicion[1] <= len(archivo) <= condicion[2]
            ):
                return "El archivo no cumple el tamano permitido"
        with self._cerrojo:
            self._servicios["s3"].put_object(
                Bucket=config.bucket_fotos(), Key=clave, Body=archivo, ContentType=campos["Content-Type"]
            )
        return None


# --- Cliente (para las demostraciones y las pruebas) -----------------------------------------


class ClienteWS:
    def __init__(self, lector: asyncio.StreamReader, escritor: asyncio.StreamWriter):
        self._lector, self._escritor = lector, escritor

    @classmethod
    async def conectar(cls, puerto: int, ruta: str = "/", origen: str | None = None) -> ClienteWS:
        lector, escritor = await asyncio.open_connection("127.0.0.1", puerto)
        clave = base64.b64encode(secrets.token_bytes(16)).decode()
        peticion = (
            f"GET {ruta} HTTP/1.1\r\nHost: 127.0.0.1:{puerto}\r\nUpgrade: websocket\r\n"
            f"Connection: Upgrade\r\nSec-WebSocket-Key: {clave}\r\nSec-WebSocket-Version: 13\r\n"
            + (f"Origin: {origen}\r\n" if origen else "")
            + "\r\n"
        )
        escritor.write(peticion.encode())
        linea, cab = await _leer_cabecera(lector)
        if not linea.startswith("HTTP/1.1 101") or cab.get("sec-websocket-accept") != clave_de_aceptacion(clave):
            escritor.close()
            raise ConnectionError(f"El servidor rechazo la conexion: {linea}")
        return cls(lector, escritor)

    async def enviar(self, dato: dict | str) -> None:
        texto = dato if isinstance(dato, str) else json.dumps(dato)
        self._escritor.write(construir_trama(TEXTO, texto.encode(), mascara=_mascara()))
        await self._escritor.drain()

    async def recibir(self, espera: float = 5.0) -> dict | None:
        """El siguiente mensaje (JSON), o None si el servidor cerro la conexion."""
        texto = await asyncio.wait_for(
            leer_mensaje(self._lector, self._escritor, exigir_mascara=False), espera
        )
        return None if texto is None else json.loads(texto)

    async def recibir_n(self, n: int, espera: float = 5.0) -> list[dict]:
        return [m for _ in range(n) if (m := await self.recibir(espera)) is not None]

    async def recibir_hasta_silencio(self, silencio: float = 0.5, maximo: float = 10.0) -> list[dict]:
        """Todo lo que llegue hasta que pasen `silencio` segundos sin mensajes."""
        mensajes: list[dict] = []
        limite = asyncio.get_running_loop().time() + maximo
        while asyncio.get_running_loop().time() < limite:
            try:
                mensaje = await self.recibir(silencio)
            except TimeoutError:
                break
            if mensaje is None:
                break
            mensajes.append(mensaje)
        return mensajes

    async def cerrar(self) -> None:
        if not self._escritor.is_closing():
            self._escritor.write(construir_trama(CIERRE, (1000).to_bytes(2, "big"), mascara=_mascara()))
            self._escritor.close()
            try:
                await self._escritor.wait_closed()
            except ConnectionError:
                pass


async def subir_foto(
    url: str,
    campos: dict[str, str],
    contenido: bytes,
    *,
    origen: str | None = None,
    nombre: str = "foto.jpg",
) -> tuple[int, dict[str, str]]:
    """POST multipart como el del navegador: primero los campos, el archivo al final.

    Devuelve (estado HTTP, cabeceras de la respuesta).
    """
    destino = urlsplit(url)
    frontera = "----kiritos" + secrets.token_hex(8)
    cuerpo = b""
    for campo, valor in campos.items():
        cuerpo += f'--{frontera}\r\nContent-Disposition: form-data; name="{campo}"\r\n\r\n{valor}\r\n'.encode()
    cuerpo += (
        f'--{frontera}\r\nContent-Disposition: form-data; name="file"; filename="{nombre}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode() + contenido + f"\r\n--{frontera}--\r\n".encode()
    lector, escritor = await asyncio.open_connection(destino.hostname, destino.port)
    cabecera = (
        f"POST {destino.path} HTTP/1.1\r\nHost: {destino.netloc}\r\n"
        f"Content-Type: multipart/form-data; boundary={frontera}\r\nContent-Length: {len(cuerpo)}\r\n"
        + (f"Origin: {origen}\r\n" if origen else "")
        + "\r\n"
    )
    escritor.write(cabecera.encode() + cuerpo)
    await escritor.drain()
    linea, respuesta = await _leer_cabecera(lector)
    escritor.close()
    return int(linea.split(" ")[1]), respuesta


# --- Arranque ------------------------------------------------------------------------------


def iniciar_api_en_hilo(puerto: int) -> threading.Thread:
    """La API REST de dev_server (mismos datos simulados) en un hilo del mismo proceso."""
    import uvicorn

    import dev_server

    servidor = uvicorn.Server(
        uvicorn.Config(dev_server.app, host="127.0.0.1", port=puerto, log_level="warning")
    )
    hilo = threading.Thread(target=servidor.run, name="api-rest", daemon=True)
    hilo.start()
    return hilo


def puerto_libre(puerto: int) -> bool:
    import socket

    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", puerto)) != 0


REGION_BEDROCK = "us-east-2"
MODELO_REAL_POR_DEFECTO = "amazon.nova-lite-v1:0"  # El mismo que usa el despliegue


def cliente_aws_real(
    servicio: str, perfil: str | None, credenciales: dict[str, str] | None
) -> Any:
    """Cliente de AWS de verdad (`bedrock-runtime`, `geo-places`).

    Usa credenciales reales (las claves que ya estaban en el entorno o, si no habia, un perfil
    de AWS, que ademas las renueva solas), no las falsas de moto.
    """
    import boto3
    from botocore.config import Config
    from moto.core.models import botocore_stubber

    cfg = Config(read_timeout=10, retries={"max_attempts": 3, "mode": "adaptive"})
    if credenciales:
        cliente = boto3.client(servicio, region_name=REGION_BEDROCK, config=cfg, **credenciales)
    else:
        sesion = boto3.Session(profile_name=perfil or "default", region_name=REGION_BEDROCK)
        cliente = sesion.client(servicio, config=cfg)
    # Moto intercepta todos los clientes y no implementa `converse`; este deja de pasar por el.
    cliente.meta.events.unregister("before-send", botocore_stubber)
    return cliente


def verificar_bedrock(cliente: Any, modelo_id: str) -> None:
    """Una llamada minima para fallar al arrancar (y no en la primera conversacion)."""
    cliente.converse(
        modelId=modelo_id,
        messages=[{"role": "user", "content": [{"text": "Responde solo: ok"}]}],
        inferenceConfig={"maxTokens": 5, "temperature": 0},
    )


def preparar_servicios(modelo_real: str | None = None, lugares_real: bool = False) -> dict[str, Any]:
    """Moto (con los datos de ejemplo de dev_server) y los simuladores de Bedrock y Location.

    Con `modelo_real` (id de modelo o perfil de inferencia) el interpretador y el clasificador
    llaman a Bedrock en AWS, con costo. DynamoDB, S3 y Location siguen simulados.
    """
    # Credenciales reales, antes de que se sustituyan por las falsas de moto.
    perfil = os.environ.get("AWS_PROFILE")
    reales = None
    if (modelo_real or lugares_real) and os.environ.get("AWS_ACCESS_KEY_ID") and not perfil:
        reales = {
            "aws_access_key_id": os.environ["AWS_ACCESS_KEY_ID"],
            "aws_secret_access_key": os.environ["AWS_SECRET_ACCESS_KEY"],
        }
        if os.environ.get("AWS_SESSION_TOKEN"):
            reales["aws_session_token"] = os.environ["AWS_SESSION_TOKEN"]
    # Credenciales falsas: moto nunca toca AWS, pero boto3 exige que existan.
    os.environ.update(
        AWS_ACCESS_KEY_ID="local", AWS_SECRET_ACCESS_KEY="local", AWS_DEFAULT_REGION="us-east-2"
    )
    os.environ.pop("AWS_SESSION_TOKEN", None)
    os.environ.pop("AWS_PROFILE", None)
    if modelo_real:
        os.environ["MODELO_ID"] = modelo_real
    import dev_server
    from dev_simulados import preparar_entorno

    servicios = preparar_entorno()
    if modelo_real:
        cliente = cliente_aws_real("bedrock-runtime", perfil, reales)
        verificar_bedrock(cliente, modelo_real)
        servicios["bedrock"] = cliente
    if lugares_real:
        from functions.api_rest import dependencias

        lugares = cliente_aws_real("geo-places", perfil, reales)
        servicios["lugares"] = lugares
        # La API (busqueda de la pantalla de ubicacion) usa el mismo cliente real.
        dev_server.app.dependency_overrides[dependencias.cliente_lugares] = lambda: lugares
    config.validar_entorno()
    return servicios


async def _servir(args: argparse.Namespace) -> None:
    servicios = preparar_servicios(args.bedrock_real, args.lugares_real)
    servidor = ServidorChat(servicios, puerto=args.puerto_ws)
    await servidor.iniciar()
    servidor.iniciar_avisos()
    print(f"Chat:  ws://127.0.0.1:{servidor.puerto}/?identidad=ana&tipo=invitado")
    print("Lugares: Amazon Location REAL (con costo)." if args.lugares_real else "Lugares: simulados.")
    if args.bedrock_real:
        print(f"Modelo: Bedrock REAL ({args.bedrock_real}, {REGION_BEDROCK}). Cada mensaje tiene costo y sale a AWS.")
    else:
        print("Modelo: simulado (sin costo, no sale de tu equipo).")
    if not args.sin_api:
        if not puerto_libre(args.puerto_api):
            print(f"API:   el puerto {args.puerto_api} esta ocupado (¿ya corre `uvicorn dev_server:app`?). "
                  "Usa --puerto-api o --sin-api. Los reportes del chat NO se veran en ese servidor.")
        else:
            iniciar_api_en_hilo(args.puerto_api)
            print(f"API:   http://127.0.0.1:{args.puerto_api}/publico/incidencias (mismos datos que el chat)")
    print("Ctrl+C para detener. Los datos se pierden al detenerlo.")
    await asyncio.Event().wait()


def main() -> None:
    ap = argparse.ArgumentParser(description="Servidor local del chat (desarrollo)")
    ap.add_argument("--puerto-ws", type=int, default=8765)
    ap.add_argument("--puerto-api", type=int, default=8000)
    ap.add_argument("--sin-api", action="store_true", help="No levantar la API REST")
    ap.add_argument(
        "--bedrock-real", nargs="?", const=MODELO_REAL_POR_DEFECTO, metavar="MODELO_ID",
        help=f"Llamar a Bedrock de verdad (con costo). Sin valor usa {MODELO_REAL_POR_DEFECTO}",
    )
    ap.add_argument(
        "--lugares-real", action="store_true",
        help="Usar Amazon Location Service de verdad (con costo) para buscar calles y direcciones",
    )
    ap.add_argument("--demo", action="store_true", help="Ejecutar conversaciones de ejemplo y salir")
    args = ap.parse_args()
    if args.demo:
        from dev_chat_demo import ejecutar_demo

        asyncio.run(ejecutar_demo())
        return
    try:
        asyncio.run(_servir(args))
    except KeyboardInterrupt:
        print("\nDetenido.")


if __name__ == "__main__":
    main()
