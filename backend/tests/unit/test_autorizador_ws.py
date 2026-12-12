"""Autorizador del WebSocket: quien puede abrir el canal del panel y el del chat."""

import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from functions.autorizador_ws import handler
from functions.autorizador_ws.handler import procesar

POOL = "us-east-2_AbCdEf123"
CLIENTE = "cliente-web-1"
EMISOR = f"https://cognito-idp.us-east-2.amazonaws.com/{POOL}"
ARN = "arn:aws:execute-api:us-east-2:111122223333:abc123/prod/$connect"
INVITADO = "a1b2c3d4-e5f6-7890-abcd-ef1234567890"

CLAVE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
CLAVE_AJENA = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class _Firmante:
    """Doble de PyJWKClient: siempre devuelve la clave publica de prueba."""

    def get_signing_key_from_jwt(self, _token):
        class _Clave:
            key = CLAVE.public_key()

        return _Clave()


@pytest.fixture(autouse=True)
def entorno(monkeypatch):
    monkeypatch.setenv("USER_POOL_ID", POOL)
    monkeypatch.setenv("CLIENTE_WEB_ID", CLIENTE)
    handler._emisor.cache_clear()
    handler._claves.cache_clear()
    monkeypatch.setattr(handler, "_claves", lambda: _Firmante())


def token(grupos=("municipalidad",), clave=CLAVE, **cambios) -> str:
    ahora = int(time.time())
    claims = {
        "sub": "usuario-1",
        "iss": EMISOR,
        "aud": CLIENTE,
        "token_use": "id",
        "iat": ahora,
        "exp": ahora + 3600,
        "cognito:groups": list(grupos),
    } | cambios
    return jwt.encode({k: v for k, v in claims.items() if v is not None}, clave, algorithm="RS256")


def evento(**consulta):
    return {"methodArn": ARN, "queryStringParameters": consulta or None}


def efecto(respuesta) -> str:
    return respuesta["policyDocument"]["Statement"][0]["Effect"]


# --- Panel ----------------------------------------------------------------------------------


def test_un_trabajador_con_token_valido_abre_el_panel():
    r = procesar(evento(canal="panel", token=token()))
    assert efecto(r) == "Allow"
    assert r["principalId"] == "usuario-1"
    assert r["policyDocument"]["Statement"][0]["Resource"] == ARN
    assert r["context"] == {
        "sub": "usuario-1",
        "tipo_identidad": "cuenta",
        "canal": "panel",
        "grupos": "municipalidad",
    }


@pytest.mark.parametrize(
    "consulta",
    [
        {"canal": "panel"},  # sin token
        {"canal": "panel", "token": "no-es-un-jwt"},
        {"canal": "panel", "invitado": INVITADO},  # un invitado no abre el panel
    ],
)
def test_el_panel_exige_un_token(consulta):
    assert efecto(procesar(evento(**consulta))) == "Deny"


@pytest.mark.parametrize(
    "cambios",
    [
        {"grupos": ()},  # cuenta sin grupo
        {"grupos": ("operador", "gerente")},  # grupos anteriores
        {"exp": int(time.time()) - 10},  # vencido
        {"aud": "otro-cliente"},
        {"iss": "https://cognito-idp.us-east-2.amazonaws.com/us-east-2_Otro"},
        {"token_use": "access"},  # solo se acepta el ID token
        {"token_use": None},
    ],
)
def test_token_que_no_sirve_no_abre_el_panel(cambios):
    assert efecto(procesar(evento(canal="panel", token=token(**cambios)))) == "Deny"


def test_token_firmado_con_otra_clave_no_abre_el_panel():
    assert efecto(procesar(evento(canal="panel", token=token(clave=CLAVE_AJENA)))) == "Deny"


def test_no_se_acepta_un_token_sin_firma():
    sin_firma = jwt.encode({"sub": "x", "iss": EMISOR, "aud": CLIENTE, "token_use": "id",
                            "exp": int(time.time()) + 60, "cognito:groups": ["municipalidad"]},
                           key=None, algorithm="none")
    assert efecto(procesar(evento(canal="panel", token=sin_firma))) == "Deny"


# --- Chat -----------------------------------------------------------------------------------


def test_un_invitado_abre_el_chat_con_su_id():
    r = procesar(evento(canal="chat", invitado=INVITADO))
    assert efecto(r) == "Allow"
    assert r["context"] == {
        "sub": f"invitado-{INVITADO}",
        "tipo_identidad": "invitado",
        "canal": "chat",
    }
    assert "grupos" not in r["context"]


@pytest.mark.parametrize("invitado", ["", "corto", "a" * 65, "id con espacios 123456", "../../etc/passwd-1234"])
def test_un_id_de_invitado_mal_formado_se_rechaza(invitado):
    assert efecto(procesar(evento(canal="chat", invitado=invitado))) == "Deny"


def test_un_ciudadano_con_cuenta_entra_como_cuenta_y_sin_grupos_en_el_contexto():
    r = procesar(evento(canal="chat", token=token(grupos=())))
    assert efecto(r) == "Allow"
    assert r["context"] == {"sub": "usuario-1", "tipo_identidad": "cuenta", "canal": "chat"}


def test_un_token_invalido_en_el_chat_no_cae_a_invitado():
    r = procesar(evento(canal="chat", token="basura", invitado=INVITADO))
    assert efecto(r) == "Deny"


@pytest.mark.parametrize("consulta", [None, {}, {"canal": "otro"}, {"invitado": INVITADO}])
def test_sin_canal_valido_se_rechaza(consulta):
    ev = {"methodArn": ARN, "queryStringParameters": consulta}
    assert efecto(procesar(ev)) == "Deny"


def test_un_staff_en_el_chat_no_obtiene_el_contexto_del_panel():
    """Con `canal=chat` nunca se devuelve `canal=panel`, aunque el token sea de personal."""
    r = procesar(evento(canal="chat", token=token()))
    assert r["context"]["canal"] == "chat"
    assert "grupos" not in r["context"]
