"""Propiedades del infra que no deben romperse. Sintetiza los stacks; no despliega nada."""

import json

import pytest

from common import config
from common.repositorios.esquemas import TABLAS, TTL_POR_TABLA

STACKS = ("HostingStack", "AuthStack", "DataStack", "ApiStack", "ChatStack", "EventosStack")


def recursos(plantillas, stack: str, tipo: str) -> dict[str, dict]:
    return plantillas[stack].find_resources(tipo)


def unico(plantillas, stack: str, tipo: str) -> dict:
    encontrados = list(recursos(plantillas, stack, tipo).values())
    assert len(encontrados) == 1, f"{stack} tiene {len(encontrados)} {tipo}"
    return encontrados[0]


def funcion_por_handler(plantillas, handler: str) -> dict:
    for stack in plantillas.values():
        for f in stack.find_resources("AWS::Lambda::Function").values():
            if f["Properties"].get("Handler") == handler:
                return f
    raise AssertionError(f"No hay una Lambda con handler {handler}")


def sentencias(plantillas, stack: str) -> list[dict]:
    """Todas las sentencias de las politicas IAM del stack."""
    salida = []
    for tipo in ("AWS::IAM::Policy", "AWS::IAM::ManagedPolicy"):
        for p in recursos(plantillas, stack, tipo).values():
            salida += p["Properties"]["PolicyDocument"]["Statement"]
    return salida


def como_lista(valor) -> list:
    return valor if isinstance(valor, list) else [valor]


# --- Todo el infra -------------------------------------------------------------------------


def test_los_seis_stacks_sintetizan(plantillas):
    assert set(plantillas) == set(STACKS)


def test_todas_las_lambdas_son_python_314_arm64_con_logs_a_un_mes(plantillas):
    total = 0
    for nombre, plantilla in plantillas.items():
        for f in plantilla.find_resources("AWS::Lambda::Function").values():
            p = f["Properties"]
            if p.get("Handler", "").startswith("index."):  # Funciones de apoyo de CDK
                continue
            total += 1
            assert (p["Runtime"], p["Architectures"]) == ("python3.14", ["arm64"]), nombre
            assert "LoggingConfig" in p, f"{nombre}: la Lambda debe tener un grupo de logs propio"
        for g in plantilla.find_resources("AWS::Logs::LogGroup").values():
            assert g["Properties"]["RetentionInDays"] == 30
    assert total == 4  # api, autorizador, chat y notificar


def test_ninguna_politica_usa_comodines_de_accion_ni_recurso_total(plantillas):
    for stack in plantillas:
        for s in sentencias(plantillas, stack):
            for accion in como_lista(s["Action"]):
                assert accion != "*" and not accion.endswith(":*"), (stack, accion)
            # `ListStreams` no admite recurso especifico en IAM: es lo unico que puede ir sobre `*`.
            if s["Resource"] == "*":
                assert como_lista(s["Action"]) == ["dynamodb:ListStreams"], (stack, s["Action"])


# --- Datos ---------------------------------------------------------------------------------


def _tabla_por_claves(plantillas, nombre: str) -> dict:
    claves = TABLAS[nombre]["KeySchema"]
    coinciden = [
        t["Properties"]
        for t in recursos(plantillas, "DataStack", "AWS::DynamoDB::Table").values()
        if t["Properties"]["KeySchema"] == claves
        and t["Properties"].get("StreamSpecification") == (
            {"StreamViewType": "NEW_AND_OLD_IMAGES"} if nombre == "Incidencias" else None
        )
        and {i["IndexName"] for i in t["Properties"].get("GlobalSecondaryIndexes", [])}
        == {i["IndexName"] for i in TABLAS[nombre].get("GlobalSecondaryIndexes", [])}
    ]
    assert len(coinciden) == 1, f"{nombre}: {len(coinciden)} tablas coinciden"
    return coinciden[0]


@pytest.mark.parametrize("nombre", list(TABLAS))
def test_cada_tabla_coincide_con_el_esquema_del_backend(plantillas, nombre):
    esquema = TABLAS[nombre]
    tabla = _tabla_por_claves(plantillas, nombre)
    assert tabla["BillingMode"] == "PAY_PER_REQUEST"
    definidas = {a["AttributeName"]: a["AttributeType"] for a in tabla["AttributeDefinitions"]}
    assert definidas == {a["AttributeName"]: a["AttributeType"] for a in esquema["AttributeDefinitions"]}
    for indice in esquema.get("GlobalSecondaryIndexes", []):
        creado = next(i for i in tabla["GlobalSecondaryIndexes"] if i["IndexName"] == indice["IndexName"])
        assert creado["KeySchema"] == indice["KeySchema"]
        assert creado["Projection"] == indice["Projection"]
    ttl = TTL_POR_TABLA.get(nombre)
    assert tabla.get("TimeToLiveSpecification") == (
        {"AttributeName": ttl, "Enabled": True} if ttl else None
    )


@pytest.mark.parametrize("nombre", ["Incidencias", "Reportes"])
def test_las_tablas_con_datos_se_recuperan_y_no_se_borran(plantillas, nombre):
    claves = TABLAS[nombre]["KeySchema"]
    for logico, t in recursos(plantillas, "DataStack", "AWS::DynamoDB::Table").items():
        if t["Properties"]["KeySchema"] == claves and (
            t["Properties"].get("StreamSpecification") is not None
        ) == (nombre == "Incidencias"):
            assert t["Properties"]["PointInTimeRecoverySpecification"] == {"PointInTimeRecoveryEnabled": True}
            assert t["Properties"]["DeletionProtectionEnabled"] is True
            assert t["DeletionPolicy"] == "Retain", logico
            return
    raise AssertionError(nombre)


def test_el_stack_de_datos_tiene_proteccion_contra_eliminacion(app):
    assert app.node.find_child("DataStack").termination_protection is True


def test_el_bucket_de_fotos_es_privado_cifrado_y_solo_https(plantillas):
    bucket = unico(plantillas, "DataStack", "AWS::S3::Bucket")
    p = bucket["Properties"]
    assert p["PublicAccessBlockConfiguration"] == {
        "BlockPublicAcls": True, "BlockPublicPolicy": True,
        "IgnorePublicAcls": True, "RestrictPublicBuckets": True,
    }
    assert p["BucketEncryption"]["ServerSideEncryptionConfiguration"][0][
        "ServerSideEncryptionByDefault"]["SSEAlgorithm"] == "AES256"
    assert bucket["DeletionPolicy"] == "Retain"
    politica = unico(plantillas, "DataStack", "AWS::S3::BucketPolicy")
    assert any(
        s["Effect"] == "Deny" and s["Condition"] == {"Bool": {"aws:SecureTransport": "false"}}
        for s in politica["Properties"]["PolicyDocument"]["Statement"]
    )


def test_el_cors_del_bucket_solo_permite_post_desde_la_web(plantillas):
    [regla] = unico(plantillas, "DataStack", "AWS::S3::Bucket")["Properties"]["CorsConfiguration"]["CorsRules"]
    assert regla["AllowedMethods"] == ["POST"]
    assert "*" not in regla["AllowedOrigins"]
    assert "http://localhost:5173" in regla["AllowedOrigins"]  # el fixture lo activa


# --- API REST ------------------------------------------------------------------------------


def _rutas_http(plantillas) -> dict[str, dict]:
    return {
        r["Properties"]["RouteKey"]: r["Properties"]
        for r in recursos(plantillas, "ApiStack", "AWS::ApiGatewayV2::Route").values()
    }


def test_solo_lo_publico_es_abierto(plantillas):
    rutas = _rutas_http(plantillas)
    assert "$default" not in rutas
    abiertas = {k for k, v in rutas.items() if v["AuthorizationType"] == "NONE"}
    assert abiertas == {"GET /publico/{proxy+}", "GET /publico/lugares/{proxy+}"}
    for clave, ruta in rutas.items():
        if clave not in abiertas:
            assert ruta["AuthorizationType"] == "JWT", clave
            assert ruta["AuthorizerId"]


def test_el_authorizer_jwt_valida_emisor_y_cliente(plantillas):
    p = unico(plantillas, "ApiStack", "AWS::ApiGatewayV2::Authorizer")["Properties"]
    assert p["AuthorizerType"] == "JWT"
    assert p["IdentitySource"] == ["$request.header.Authorization"]
    assert p["JwtConfiguration"]["Audience"] and p["JwtConfiguration"]["Issuer"]


def test_la_api_limita_peticiones_y_registra_accesos(plantillas):
    etapa = unico(plantillas, "ApiStack", "AWS::ApiGatewayV2::Stage")["Properties"]
    assert etapa["DefaultRouteSettings"]["ThrottlingRateLimit"] > 0
    assert etapa["DefaultRouteSettings"]["ThrottlingBurstLimit"] > 0
    assert "requestId" in etapa["AccessLogSettings"]["Format"]
    assert "$context.path" not in etapa["AccessLogSettings"]["Format"]


def test_la_busqueda_de_lugares_tiene_un_limite_propio_mas_bajo(plantillas):
    etapa = unico(plantillas, "ApiStack", "AWS::ApiGatewayV2::Stage")
    general = etapa["Properties"]["DefaultRouteSettings"]
    lugares = etapa["Properties"]["RouteSettings"]["GET /publico/lugares/{proxy+}"]
    assert 0 < lugares["ThrottlingRateLimit"] < general["ThrottlingRateLimit"]
    assert 0 < lugares["ThrottlingBurstLimit"] < general["ThrottlingBurstLimit"]
    # Sin la ruta creada antes, CloudFormation rechaza la configuracion por ruta.
    ruta = next(
        k for k, r in recursos(plantillas, "ApiStack", "AWS::ApiGatewayV2::Route").items()
        if r["Properties"]["RouteKey"] == "GET /publico/lugares/{proxy+}"
    )
    assert ruta in como_lista(etapa.get("DependsOn", []))


def test_la_api_solo_lee_las_fotos_para_firmar_su_url(plantillas):
    entorno = funcion_por_handler(plantillas, "functions.api_rest.main.handler")["Properties"]["Environment"]["Variables"]
    assert "BUCKET_FOTOS" in entorno
    s3 = [
        s for s in sentencias(plantillas, "ApiStack")
        if any(a.startswith("s3:") for a in como_lista(s["Action"]))
    ]
    assert len(s3) == 1
    assert como_lista(s3[0]["Action"]) == ["s3:GetObject"]  # Ni escribir ni listar
    assert json.dumps(s3[0]["Resource"]).endswith('/fotos/*"]]}')


def test_la_api_solo_consulta_lugares_en_location_service(plantillas):
    geo = [
        s for s in sentencias(plantillas, "ApiStack")
        if any(a.startswith("geo") for a in como_lista(s["Action"]))
    ]
    assert len(geo) == 1
    assert set(como_lista(geo[0]["Action"])) == {"geo-places:Geocode", "geo-places:ReverseGeocode"}
    recurso = json.dumps(geo[0]["Resource"])
    assert "provider/default" in recurso and "geo-places" in recurso


def test_el_cors_de_la_api_no_acepta_cualquier_origen(plantillas):
    cors = unico(plantillas, "ApiStack", "AWS::ApiGatewayV2::Api")["Properties"]["CorsConfiguration"]
    assert "*" not in cors["AllowOrigins"]
    assert {"authorization", "content-type"} == set(cors["AllowHeaders"])


def test_la_api_solo_lee_y_escribe_lo_que_usa(plantillas):
    acciones = {
        a for s in sentencias(plantillas, "ApiStack") if s["Action"] != "sts:AssumeRole"
        for a in como_lista(s["Action"]) if a.startswith("dynamodb:")
    }
    assert acciones == {"dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:Query"}


# --- Chat y avisos -------------------------------------------------------------------------


def test_solo_connect_tiene_autorizador_y_no_se_usa_cache(plantillas):
    rutas = {
        r["Properties"]["RouteKey"]: r["Properties"]
        for r in recursos(plantillas, "ChatStack", "AWS::ApiGatewayV2::Route").values()
    }
    assert set(rutas) == {"$connect", "$disconnect", "$default"}
    assert rutas["$connect"]["AuthorizationType"] == "CUSTOM"
    assert rutas["$disconnect"]["AuthorizationType"] == "NONE"
    assert rutas["$default"]["AuthorizationType"] == "NONE"
    aut = unico(plantillas, "ChatStack", "AWS::ApiGatewayV2::Authorizer")["Properties"]
    assert aut["AuthorizerType"] == "REQUEST"
    # `canal` siempre viaja y no es una credencial: guardar en cache por ella mezclaria personas.
    assert aut["IdentitySource"] == ["route.request.querystring.canal"]
    assert "AuthorizerResultTtlInSeconds" not in aut


def test_la_etapa_websocket_espera_el_rol_de_logs_de_la_cuenta(plantillas):
    """Sin el rol de CloudWatch en la cuenta, API Gateway rechaza los logs de una etapa WebSocket."""
    cuenta = unico(plantillas, "ChatStack", "AWS::ApiGateway::Account")
    assert cuenta["Properties"]["CloudWatchRoleArn"]
    [clave_cuenta] = recursos(plantillas, "ChatStack", "AWS::ApiGateway::Account")
    etapa = unico(plantillas, "ChatStack", "AWS::ApiGatewayV2::Stage")
    assert clave_cuenta in como_lista(etapa.get("DependsOn", []))


def test_el_websocket_limita_mensajes_y_no_registra_la_url(plantillas):
    etapa = unico(plantillas, "ChatStack", "AWS::ApiGatewayV2::Stage")["Properties"]
    assert etapa["StageName"] == "prod"
    assert etapa["DefaultRouteSettings"]["ThrottlingRateLimit"] > 0
    formato = etapa["AccessLogSettings"]["Format"]
    # El token del panel viaja en la URL: los logs de acceso no deben guardarla.
    for prohibido in ("$context.requestOverride", "$context.queryString", "$context.path", "$context.connectionId"):
        assert prohibido not in formato


def test_el_chat_tiene_las_variables_que_el_backend_exige(plantillas):
    entorno = funcion_por_handler(plantillas, "functions.chat_ws.handler.manejador")["Properties"]["Environment"]["Variables"]
    assert set(config.VARIABLES_OBLIGATORIAS) <= set(entorno)
    assert {"TABLA_INCIDENCIAS", "TABLA_REPORTES", "TABLA_CONVERSACIONES", "TABLA_CONEXIONES", "TABLA_LIMITES"} <= set(entorno)
    assert entorno["MODELO_ID"] == "amazon.nova-lite-v1:0"


def test_el_chat_tiene_el_tiempo_maximo_que_admite_el_websocket(plantillas):
    p = funcion_por_handler(plantillas, "functions.chat_ws.handler.manejador")["Properties"]
    assert p["Timeout"] <= 29  # API Gateway WebSocket no espera mas
    assert p["Timeout"] > 10  # Bedrock puede tardar


def test_el_chat_solo_usa_las_acciones_que_el_codigo_llama(plantillas):
    acciones = {
        a for s in sentencias(plantillas, "ChatStack")
        for a in como_lista(s["Action"])
    }
    permitidas = {
        "dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:Query", "dynamodb:DeleteItem",
        "dynamodb:UpdateItem", "s3:PutObject", "s3:GetObject", "s3:ListBucket",
        "bedrock:InvokeModel", "geo-places:Geocode", "execute-api:ManageConnections",
        "lambda:InvokeFunction", "sts:AssumeRole",
    }
    assert acciones <= permitidas, acciones - permitidas


def test_bedrock_solo_invoca_el_modelo_en_la_region_del_proyecto(plantillas):
    """Sin perfil entre Regiones: el proyecto no admite acciones entre Regiones (#15)."""
    bedrock = [s for s in sentencias(plantillas, "ChatStack") if "bedrock:InvokeModel" in como_lista(s["Action"])]
    assert len(bedrock) == 1
    recurso = json.dumps(bedrock[0]["Resource"])
    assert "foundation-model/amazon.nova-lite-v1:0" in recurso
    assert "us-east-2" in recurso and "bedrock:*" not in recurso


def test_un_perfil_entre_regiones_solo_permite_el_modelo_por_ese_perfil():
    """Si alguien elige un perfil (`-c modelo_id=us....`), el modelo base solo se usa a traves de el."""
    import aws_cdk as cdk

    from stacks.chat_stack import _permisos_bedrock

    stack = cdk.Stack(cdk.App(), "Prueba", env=cdk.Environment(account="111111111111", region="us-east-2"))
    sentencias_ = [s.to_statement_json() for s in _permisos_bedrock(stack, "us.amazon.nova-2-lite-v1:0")]
    assert len(sentencias_) == 2
    [modelo] = [s for s in sentencias_ if "Condition" in s]
    assert "bedrock:InferenceProfileArn" in modelo["Condition"]["StringLike"]


def test_el_autorizador_recibe_el_pool_y_el_cliente(plantillas):
    entorno = funcion_por_handler(plantillas, "functions.autorizador_ws.handler.manejador")["Properties"]["Environment"]["Variables"]
    assert {"USER_POOL_ID", "CLIENTE_WEB_ID"} <= set(entorno)


def test_el_autorizador_no_tiene_permisos_de_datos(plantillas):
    politicas = recursos(plantillas, "ChatStack", "AWS::IAM::Policy")
    roles_autorizador = [
        k for k in recursos(plantillas, "ChatStack", "AWS::IAM::Role") if k.startswith("AutorizadorServiceRole")
    ]
    assert roles_autorizador
    for nombre, pol in politicas.items():
        if nombre.startswith("Autorizador"):
            pytest.fail(f"El autorizador no debe tener politicas propias: {nombre}")


def test_el_stream_dispara_notificar_con_filtro_dlq_y_reintentos(plantillas):
    m = unico(plantillas, "EventosStack", "AWS::Lambda::EventSourceMapping")["Properties"]
    assert m["StartingPosition"] == "LATEST"
    assert m["BisectBatchOnFunctionError"] is True
    assert m["MaximumRetryAttempts"] == 3
    assert "DestinationConfig" in m
    [filtro] = m["FilterCriteria"]["Filters"]
    assert json.loads(filtro["Pattern"]) == {"eventName": ["INSERT", "MODIFY"]}


def test_notificar_solo_consulta_y_borra_conexiones_y_envia_por_el_websocket(plantillas):
    acciones = {
        a for s in sentencias(plantillas, "EventosStack")
        for a in como_lista(s["Action"])
    }
    assert {"dynamodb:Query", "dynamodb:DeleteItem", "execute-api:ManageConnections"} <= acciones
    assert not {a for a in acciones if a in ("dynamodb:PutItem", "dynamodb:Scan", "s3:GetObject")}
    entorno = funcion_por_handler(plantillas, "functions.notificar_stream.handler.manejador")["Properties"]["Environment"]["Variables"]
    assert {"WS_ENDPOINT", "TABLA_CONEXIONES"} <= set(entorno)


# --- Web -----------------------------------------------------------------------------------


def test_la_web_es_una_spa_con_cabeceras_de_seguridad(plantillas):
    app = unico(plantillas, "HostingStack", "AWS::Amplify::App")["Properties"]
    assert app["Platform"] == "WEB"
    assert "Repository" not in app and "AccessToken" not in app and "OauthToken" not in app
    assert any(r["Target"] == "/index.html" and r["Status"] == "200" for r in app["CustomRules"])
    for cabecera in ("Strict-Transport-Security", "X-Content-Type-Options", "X-Frame-Options"):
        assert cabecera in app["CustomHeaders"]
    assert unico(plantillas, "HostingStack", "AWS::Amplify::Branch")["Properties"]["EnableAutoBuild"] is False
