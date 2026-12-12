"""Mensajes del chat: validacion y coincidencia con contracts/mensajes-chat.md."""
import json
import re
from pathlib import Path

import pytest

from functions.chat_ws.mensajes import (
    MAX_BYTES_MENSAJE,
    MAX_TEXTO,
    TIPOS_CLIENTE,
    TIPOS_SERVIDOR,
    AccionCliente,
    Bot,
    ErrorServidor,
    FotoSubida,
    Guardado,
    MensajeInvalido,
    Opcion,
    PedirUbicacion,
    PedirUrlFoto,
    Reanudar,
    Resumen,
    TextoCliente,
    UbicacionCliente,
    UrlSubida,
    parsear_mensaje_cliente,
    serializar,
)

CONTRATO = Path(__file__).resolve().parents[3] / "contracts" / "mensajes-chat.md"


def _json(**campos) -> str:
    return json.dumps(campos)


@pytest.mark.parametrize(
    ("crudo", "clase"),
    [
        (_json(tipo="texto", texto="Alcantarilla tapada"), TextoCliente),
        (_json(tipo="ubicacion", lat=-12.04, lon=-77.04, origen="gps"), UbicacionCliente),
        (_json(tipo="ubicacion", lat=-12.04, lon=-77.04, origen="mapa"), UbicacionCliente),
        (_json(tipo="accion", valor="omitir"), AccionCliente),
        (_json(tipo="pedir_url_foto", content_type="image/png"), PedirUrlFoto),
        (_json(tipo="foto_subida", foto_key="fotos/abc/1.jpg"), FotoSubida),
        (_json(tipo="reanudar"), Reanudar),
    ],
)
def test_mensajes_validos(crudo, clase):
    assert isinstance(parsear_mensaje_cliente(crudo), clase)


def test_acepta_bytes():
    assert isinstance(parsear_mensaje_cliente(b'{"tipo": "reanudar"}'), Reanudar)


@pytest.mark.parametrize(
    "crudo",
    [
        "no es json",
        "[1, 2]",
        "null",
        _json(),  # sin tipo
        _json(tipo="desconocido"),
        _json(tipo="texto"),  # falta texto
        _json(tipo="texto", texto=""),
        _json(tipo="texto", texto="x" * (MAX_TEXTO + 1)),
        _json(tipo="texto", texto="hola", extra="no permitido"),
        _json(tipo="reanudar", severidad="alta"),
        _json(tipo="ubicacion", lat=95, lon=0, origen="gps"),
        _json(tipo="ubicacion", lat=0, lon=181, origen="gps"),
        _json(tipo="ubicacion", lat=0, lon=0, origen="ip"),
        _json(tipo="accion", valor="borrar_todo"),
        _json(tipo="pedir_url_foto", content_type="application/pdf"),
        _json(tipo="foto_subida", foto_key=""),
        _json(tipo="foto_subida", foto_key="k" * 301),
    ],
)
def test_mensajes_invalidos(crudo):
    with pytest.raises(MensajeInvalido):
        parsear_mensaje_cliente(crudo)


def test_texto_en_limite_es_valido():
    mensaje = parsear_mensaje_cliente(_json(tipo="texto", texto="x" * MAX_TEXTO))
    assert len(mensaje.texto) == MAX_TEXTO


def test_rechaza_mensaje_demasiado_grande():
    with pytest.raises(MensajeInvalido, match="grande"):
        parsear_mensaje_cliente("x" * (MAX_BYTES_MENSAJE + 1))


def test_bytes_no_utf8():
    with pytest.raises(MensajeInvalido):
        parsear_mensaje_cliente(b"\xff\xfe")


def test_serializar_mensajes_servidor():
    bot = Bot(texto="Hola", paso="inicio", opciones=[Opcion(valor="omitir", etiqueta="Omitir")])
    datos = json.loads(serializar(bot))
    assert datos == {
        "tipo": "bot",
        "texto": "Hola",
        "paso": "inicio",
        "opciones": [{"valor": "omitir", "etiqueta": "Omitir"}],
    }
    assert json.loads(serializar(ErrorServidor(codigo="mensaje_invalido", texto="x")))["tipo"] == (
        "error"
    )


def test_modelos_servidor_validan_campos():
    with pytest.raises(ValueError):
        Bot(texto="Hola", paso="inventado")
    with pytest.raises(ValueError):
        ErrorServidor(codigo="inventado", texto="x")
    with pytest.raises(ValueError):
        Guardado(
            texto="ok", incidencia_id="i1", estado="inventado", tipo_incidencia="atoro",
            severidad="baja",
        )
    with pytest.raises(ValueError):
        UrlSubida(
            url="u", campos={}, foto_key="k", content_type="image/gif", expira_en=60, max_bytes=1
        )


def test_tipos_por_defecto_de_servidor():
    modelos = {
        "pedir_ubicacion": PedirUbicacion(texto="x"),
        "resumen": Resumen(texto="x"),
        "guardado": Guardado(
            texto="x", incidencia_id="i", estado="atendido", tipo_incidencia="otro",
            severidad="media",
        ),
        "url_subida": UrlSubida(
            url="u",
            campos={"key": "k"},
            foto_key="k",
            content_type="image/jpeg",
            expira_en=300,
            max_bytes=5,
        ),
    }
    for tipo, modelo in modelos.items():
        assert modelo.tipo == tipo


def _tipos_en_tabla(seccion: str) -> set[str]:
    """Tipos listados en la tabla de una seccion `## ...` del contrato."""
    texto = CONTRATO.read_text()
    cuerpo = texto.split(f"## {seccion}", 1)[1].split("\n## ", 1)[0]
    filas = set(re.findall(r"^\| `(\w+)` \|", cuerpo, flags=re.MULTILINE))
    return filas - {"tipo"}  # La cabecera de la tabla tambien se escribe `tipo`.


def test_contrato_documenta_los_tipos_del_cliente():
    assert _tipos_en_tabla("Cliente → servidor") == set(TIPOS_CLIENTE)


def test_contrato_documenta_los_tipos_del_servidor():
    assert _tipos_en_tabla("Servidor → cliente") == set(TIPOS_SERVIDOR)
