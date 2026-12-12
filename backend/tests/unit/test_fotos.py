"""Fotos: URL prefirmada de subida (POST) y verificacion de lo subido, con S3 simulado (moto)."""
import base64
import json
import logging
from urllib.parse import urlparse

import boto3
import pytest
from botocore.exceptions import BotoCoreError, ClientError

from functions.chat_ws.fotos import EXPIRA_EN, MAX_BYTES, FotoInvalida, Fotos

BUCKET = "fotos-prueba"
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


@pytest.fixture
def s3(dynamodb):  # Depende de `dynamodb` para compartir el mismo contexto de moto
    cliente = boto3.client("s3", region_name="us-east-2")
    cliente.create_bucket(
        Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": "us-east-2"}
    )
    return cliente


@pytest.fixture
def fotos(s3):
    return Fotos(BUCKET)  # Cliente por defecto (el de la Lambda), apuntando a moto


def subir(s3, clave, cuerpo=JPEG, content_type="image/jpeg"):
    s3.put_object(Bucket=BUCKET, Key=clave, Body=cuerpo, ContentType=content_type)


def clave_valida(fotos, identidad="id-1", content_type="image/jpeg"):
    return fotos.url_de_subida(identidad, content_type).foto_key


def motivo(fotos, identidad, clave) -> str:
    with pytest.raises(FotoInvalida) as e:
        fotos.verificar(identidad, clave)
    return e.value.motivo


def politica(url_subida) -> dict:
    return json.loads(base64.b64decode(url_subida.campos["policy"]))


# --- URL de subida ----------------------------------------------------------------------


def test_url_de_subida_describe_el_post_de_formulario(fotos):
    u = fotos.url_de_subida("id-1", "image/jpeg")
    assert u.content_type == "image/jpeg"
    assert u.expira_en == EXPIRA_EN == 300
    assert u.max_bytes == MAX_BYTES
    assert u.campos["key"] == u.foto_key
    assert u.campos["Content-Type"] == "image/jpeg"
    assert {"policy", "x-amz-signature", "x-amz-credential"} <= set(u.campos)


def test_la_url_incluye_la_region_para_evitar_redirecciones(fotos):
    host = urlparse(fotos.url_de_subida("id-1", "image/png").url).hostname
    assert host == f"{BUCKET}.s3.us-east-2.amazonaws.com"


def test_la_politica_limita_tamano_tipo_clave_y_vigencia(fotos):
    u = fotos.url_de_subida("id-1", "image/jpeg")
    condiciones = politica(u)["conditions"]
    assert ["content-length-range", 1, MAX_BYTES] in condiciones
    assert {"Content-Type": "image/jpeg"} in condiciones
    assert {"bucket": BUCKET} in condiciones
    assert {"key": u.foto_key} in condiciones  # Clave exacta, no un prefijo
    assert "expiration" in politica(u)


@pytest.mark.parametrize(("tipo", "extension"), [("image/jpeg", ".jpg"), ("image/png", ".png")])
def test_la_extension_sigue_al_tipo(fotos, tipo, extension):
    assert fotos.url_de_subida("id-1", tipo).foto_key.endswith(extension)


def test_cada_peticion_genera_una_clave_nueva_bajo_la_carpeta_de_la_persona(fotos):
    a = fotos.url_de_subida("id-1", "image/jpeg").foto_key
    b = fotos.url_de_subida("id-1", "image/jpeg").foto_key
    otra = fotos.url_de_subida("id-2", "image/jpeg").foto_key
    assert a != b
    assert a.rsplit("/", 1)[0] == b.rsplit("/", 1)[0] != otra.rsplit("/", 1)[0]
    assert a.startswith("fotos/")


def test_la_clave_no_expone_la_identidad(fotos):
    identidad = "us-east-2:11111111-2222-3333-4444-555555555555"
    clave = fotos.url_de_subida(identidad, "image/jpeg").foto_key
    assert identidad not in clave
    assert ":" not in clave


# --- Verificacion -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("tipo", "cuerpo"), [("image/jpeg", JPEG), ("image/png", PNG)]
)
def test_foto_valida(fotos, s3, tipo, cuerpo):
    clave = clave_valida(fotos, content_type=tipo)
    subir(s3, clave, cuerpo, tipo)
    assert fotos.verificar("id-1", clave) is None


def test_el_tamano_maximo_es_inclusivo(fotos, s3):
    clave = clave_valida(fotos)
    subir(s3, clave, JPEG + b"\x00" * (MAX_BYTES - len(JPEG)))
    fotos.verificar("id-1", clave)


@pytest.mark.parametrize(
    "clave",
    [
        "",
        "fotos/otra-carpeta/" + "a" * 32 + ".jpg",
        "../secreto.jpg",
        "fotos/../secreto.jpg",
        "otros/archivo.jpg",
        "fotos/" + "a" * 32 + ".jpg",  # Sin carpeta de la persona
    ],
)
def test_claves_que_el_servidor_no_genero_se_rechazan_sin_consultar_s3(fotos, clave):
    class SinRed:
        def __getattr__(self, nombre):
            raise AssertionError("No debe consultar S3")

    assert motivo(Fotos(BUCKET, SinRed()), "id-1", clave) == "clave"


def test_no_se_puede_usar_la_foto_de_otra_persona(fotos, s3):
    clave = clave_valida(fotos, "id-1")
    subir(s3, clave)
    assert motivo(fotos, "id-2", clave) == "clave"


def test_la_clave_debe_tener_el_formato_exacto(fotos, s3):
    clave = clave_valida(fotos)
    for mala in (clave + "x", clave.replace(".jpg", ".gif"), clave.upper(), clave + "/"):
        assert motivo(fotos, "id-1", mala) == "clave"


def test_foto_que_no_se_subio(fotos):
    assert motivo(fotos, "id-1", clave_valida(fotos)) == "no_existe"


def test_archivo_vacio(fotos, s3):
    clave = clave_valida(fotos)
    subir(s3, clave, b"")
    assert motivo(fotos, "id-1", clave) == "tamano"


def test_archivo_demasiado_grande(fotos, s3):
    clave = clave_valida(fotos)
    subir(s3, clave, JPEG + b"\x00" * (MAX_BYTES - len(JPEG) + 1))
    assert motivo(fotos, "id-1", clave) == "tamano"


def test_tipo_declarado_distinto_al_de_la_clave(fotos, s3):
    clave = clave_valida(fotos, content_type="image/jpeg")
    subir(s3, clave, JPEG, "image/png")
    assert motivo(fotos, "id-1", clave) == "tipo"


@pytest.mark.parametrize(
    "cuerpo",
    [b"MZ\x90\x00 esto es un ejecutable", b"<html><script>alert(1)</script></html>", PNG],
)
def test_el_contenido_debe_ser_realmente_un_jpeg(fotos, s3, cuerpo):
    clave = clave_valida(fotos, content_type="image/jpeg")
    subir(s3, clave, cuerpo, "image/jpeg")  # Declara jpeg pero el contenido no lo es
    assert motivo(fotos, "id-1", clave) == "tipo"


def test_un_jpeg_con_clave_png_se_rechaza(fotos, s3):
    clave = clave_valida(fotos, content_type="image/png")
    subir(s3, clave, JPEG, "image/png")
    assert motivo(fotos, "id-1", clave) == "tipo"


# --- Fallos de S3 -----------------------------------------------------------------------


class S3Roto:
    def __init__(self, error, falla_en="head_object"):
        self.error, self.falla_en = error, falla_en

    def head_object(self, **_):
        if self.falla_en == "head_object":
            raise self.error
        return {"ContentLength": 10, "ContentType": "image/jpeg"}

    def get_object(self, **_):
        raise self.error


def acceso_denegado():
    return ClientError({"Error": {"Code": "403", "Message": "x"}}, "HeadObject")


@pytest.mark.parametrize(
    ("error", "falla_en"),
    [
        (acceso_denegado(), "head_object"),
        (ClientError({"Error": {"Code": "SlowDown", "Message": "x"}}, "HeadObject"), "head_object"),
        (BotoCoreError(), "head_object"),
        (acceso_denegado(), "get_object"),
        (BotoCoreError(), "get_object"),
    ],
)
def test_errores_de_s3_son_fallo_del_servicio_no_de_la_foto(error, falla_en):
    cliente = Fotos(BUCKET, S3Roto(error, falla_en))
    clave = f"fotos/{_prefijo('id-1')}/{'a' * 32}.jpg"
    assert motivo(cliente, "id-1", clave) == "servicio"


def test_el_log_de_un_fallo_no_incluye_la_clave(caplog):
    cliente = Fotos(BUCKET, S3Roto(acceso_denegado()))
    clave = f"fotos/{_prefijo('id-1')}/{'a' * 32}.jpg"
    with caplog.at_level(logging.INFO):
        motivo(cliente, "id-1", clave)
    assert clave not in caplog.text
    assert "ClientError" in caplog.text


def _prefijo(identidad):
    from functions.chat_ws.fotos import _prefijo as prefijo

    return prefijo(identidad)


# --- Lectura para clasificar ------------------------------------------------------------


def test_leer_devuelve_el_contenido_de_la_foto(fotos, s3):
    clave = clave_valida(fotos)
    subir(s3, clave, JPEG)
    assert fotos.leer("id-1", clave) == JPEG


def test_leer_rechaza_la_foto_de_otra_persona_sin_consultar_s3():
    class SinRed:
        def __getattr__(self, nombre):
            raise AssertionError("No debe consultar S3")

    clave = f"fotos/{_prefijo('id-1')}/{'a' * 32}.jpg"
    with pytest.raises(FotoInvalida) as e:
        Fotos(BUCKET, SinRed()).leer("id-2", clave)
    assert e.value.motivo == "clave"


def test_leer_una_foto_inexistente_es_fallo_del_servicio(fotos):
    with pytest.raises(FotoInvalida) as e:
        fotos.leer("id-1", clave_valida(fotos))
    assert e.value.motivo == "servicio"


def test_leer_no_acepta_mas_del_tamano_maximo(fotos, s3):
    clave = clave_valida(fotos)
    subir(s3, clave, JPEG + b"\x00" * (MAX_BYTES - len(JPEG) + 1))
    with pytest.raises(FotoInvalida) as e:
        fotos.leer("id-1", clave)
    assert e.value.motivo == "tamano"


def test_leer_con_error_de_s3(caplog):
    cliente = Fotos(BUCKET, S3Roto(acceso_denegado(), "get_object"))
    clave = f"fotos/{_prefijo('id-1')}/{'a' * 32}.jpg"
    with caplog.at_level(logging.INFO), pytest.raises(FotoInvalida) as e:
        cliente.leer("id-1", clave)
    assert e.value.motivo == "servicio"
    assert clave not in caplog.text
