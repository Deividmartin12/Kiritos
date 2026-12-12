import boto3
import pytest
from fastapi.testclient import TestClient

from common.auth import Usuario
from common.repositorios.operadores import RepositorioOperadores
from functions.api_rest import dependencias
from functions.api_rest.main import app

GERENTE = Usuario("jefe", frozenset({"gerente"}))
OPERADOR = Usuario("op", frozenset({"operador"}))
CIUDADANO = Usuario("ana", frozenset())


@pytest.fixture
def cognito(monkeypatch):
    from moto import mock_aws

    for variable in ("AWS_PROFILE", "AWS_SESSION_TOKEN"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-2")
    with mock_aws():
        c = boto3.client("cognito-idp", region_name="us-east-2")
        pool = c.create_user_pool(PoolName="t", UsernameAttributes=["email"])["UserPool"]["Id"]
        for g in ("operador", "gerente"):
            c.create_group(UserPoolId=pool, GroupName=g)
        yield c, pool


@pytest.fixture
def cliente(cognito):
    c, pool = cognito
    repo = RepositorioOperadores(c, pool)
    app.dependency_overrides[dependencias.repo_operadores] = lambda: repo
    cl = TestClient(app)

    def usuario():
        if cl.usuario is None:
            from fastapi import HTTPException

            raise HTTPException(status_code=401, detail="Autenticacion requerida")
        return cl.usuario

    app.dependency_overrides[dependencias.usuario_actual] = usuario
    cl.usuario = GERENTE
    cl.cognito, cl.pool = c, pool
    yield cl
    app.dependency_overrides.clear()


def crear(cl, correo="ana@muni.pe", nombre="Ana"):
    return cl.post("/gerente/operadores", json={"correo": correo, "nombre": nombre})


def test_solo_el_gerente_accede(cliente):
    cliente.usuario = None
    assert cliente.get("/gerente/operadores").status_code == 401
    for u in (OPERADOR, CIUDADANO):
        cliente.usuario = u
        assert cliente.get("/gerente/operadores").status_code == 403
        assert crear(cliente).status_code == 403
        assert cliente.delete("/gerente/operadores/ana@muni.pe").status_code == 403


def test_crear_y_listar(cliente):
    r = crear(cliente, "Ana@Muni.pe")
    assert r.status_code == 201
    assert r.json()["correo"] == "ana@muni.pe" and r.json()["nombre"] == "Ana"
    assert r.json()["habilitado"] is True and r.json()["estado"] == "FORCE_CHANGE_PASSWORD"
    crear(cliente, "beto@muni.pe", None)
    lista = cliente.get("/gerente/operadores").json()
    assert [o["correo"] for o in lista] == ["ana@muni.pe", "beto@muni.pe"]
    grupos = cliente.cognito.admin_list_groups_for_user(UserPoolId=cliente.pool, Username="ana@muni.pe")
    assert [g["GroupName"] for g in grupos["Groups"]] == ["operador"]


def test_crear_valida_y_rechaza_duplicados(cliente):
    assert crear(cliente, "no-es-correo").status_code == 422
    assert cliente.post("/gerente/operadores", json={"correo": "a@b.pe", "rol": "gerente"}).status_code == 422
    assert crear(cliente).status_code == 201
    assert crear(cliente).status_code == 409


def test_obtener_y_actualizar_nombre(cliente):
    crear(cliente)
    assert cliente.get("/gerente/operadores/ana@muni.pe").json()["nombre"] == "Ana"
    r = cliente.patch("/gerente/operadores/ana@muni.pe", json={"nombre": "Ana Pérez"})
    assert r.status_code == 200 and r.json()["nombre"] == "Ana Pérez"
    assert cliente.patch("/gerente/operadores/ana@muni.pe", json={}).status_code == 422
    assert cliente.patch("/gerente/operadores/zzz@muni.pe", json={"nombre": "x"}).status_code == 404


def test_deshabilitar_y_habilitar(cliente):
    crear(cliente)
    r = cliente.patch("/gerente/operadores/ana@muni.pe", json={"habilitado": False})
    assert r.status_code == 200 and r.json()["habilitado"] is False
    r = cliente.patch("/gerente/operadores/ana@muni.pe", json={"habilitado": True})
    assert r.json()["habilitado"] is True


def test_eliminar(cliente):
    crear(cliente)
    assert cliente.delete("/gerente/operadores/ana@muni.pe").status_code == 204
    assert cliente.get("/gerente/operadores").json() == []
    assert cliente.delete("/gerente/operadores/ana@muni.pe").status_code == 404


def test_un_gerente_no_se_toca_ni_se_lista(cliente):
    c, pool = cliente.cognito, cliente.pool
    c.admin_create_user(UserPoolId=pool, Username="jefe@muni.pe",
                        UserAttributes=[{"Name": "email", "Value": "jefe@muni.pe"}])
    for g in ("gerente", "operador"):
        c.admin_add_user_to_group(UserPoolId=pool, Username="jefe@muni.pe", GroupName=g)
    assert cliente.get("/gerente/operadores").json() == []
    assert cliente.patch("/gerente/operadores/jefe@muni.pe", json={"habilitado": False}).status_code == 404
    assert cliente.delete("/gerente/operadores/jefe@muni.pe").status_code == 404
    # sigue existiendo
    assert c.admin_get_user(UserPoolId=pool, Username="jefe@muni.pe")["Enabled"] is True


def test_cuenta_sin_grupo_operador_no_se_toca(cliente):
    c, pool = cliente.cognito, cliente.pool
    c.admin_create_user(UserPoolId=pool, Username="otro@x.pe",
                        UserAttributes=[{"Name": "email", "Value": "otro@x.pe"}])
    assert cliente.delete("/gerente/operadores/otro@x.pe").status_code == 404


def test_reenviar_invitacion(cliente):
    crear(cliente)
    assert cliente.post("/gerente/operadores/ana@muni.pe/reenviar-invitacion").status_code == 204
    cliente.cognito.admin_set_user_password(
        UserPoolId=cliente.pool, Username="ana@muni.pe", Password="Clave-Larga-2026!", Permanent=True
    )
    assert cliente.post("/gerente/operadores/ana@muni.pe/reenviar-invitacion").status_code == 409
    assert cliente.post("/gerente/operadores/zzz@muni.pe/reenviar-invitacion").status_code == 404
