"""Chat ciudadano y avisos al panel: API Gateway WebSocket + Lambda del chat + autorizador.

Un solo WebSocket con dos canales (se elige con `?canal=` al conectar, ver
`backend/functions/autorizador_ws/handler.py`):
- `chat`: el ciudadano conversa con el bot (invitado o con cuenta).
- `panel`: el trabajador de la municipalidad recibe avisos en vivo. Se guarda en `Conexiones`.

Permisos: cada accion de DynamoDB, S3, Bedrock y Location es la que el codigo usa
(`backend/common/repositorios/*`, `functions/chat_ws/*`). Nada con `*` salvo el modelo de
Bedrock, que lo exige el perfil de inferencia entre Regiones (ver `_permisos_bedrock`).
"""

import json

from aws_cdk import CfnOutput, Duration, RemovalPolicy, Stack
from aws_cdk import aws_apigateway as apigw
from aws_cdk import aws_apigatewayv2 as apigwv2
from aws_cdk import aws_apigatewayv2_authorizers as authorizers
from aws_cdk import aws_apigatewayv2_integrations as integrations
from aws_cdk import aws_iam as iam
from aws_cdk import aws_logs as logs
from constructs import Construct

from empaquetado import crear_funcion
from stacks.auth_stack import AuthStack
from stacks.data_stack import DataStack

# Limitacion de la etapa (mensajes por segundo). Cifras de partida, por calibrar. API Gateway
# WebSocket no admite WAF: esta es la defensa contra quien inventa identidades de invitado
# (docs/decisiones.md #26).
LIMITE_RPS = 100
LIMITE_RAFAGA = 200

# Segundos: API Gateway WebSocket espera la respuesta de la integracion como maximo 29 s.
TIMEOUT_CHAT = Duration.seconds(28)

_FORMATO_LOG = json.dumps(
    {
        "requestId": "$context.requestId",
        "routeKey": "$context.routeKey",
        "eventType": "$context.eventType",
        "status": "$context.status",
        "integrationError": "$context.integrationErrorMessage",
        "authorizeError": "$context.authorizer.error",
    }
)


def _permisos_bedrock(stack: Stack, modelo_id: str) -> list[iam.PolicyStatement]:
    """`bedrock:InvokeModel` (lo que usa Converse) sobre el modelo y su perfil de inferencia.

    Un perfil (`us.*`, `eu.*`, `global.*`) puede enrutar a otras Regiones, asi que el modelo base
    se permite en cualquier Region, pero solo cuando la llamada viene por ese perfil.
    Pendiente (docs/decisiones.md #15): choca con la regla de no usar acciones entre Regiones.
    """
    prefijo, _, base = modelo_id.partition(".")
    if prefijo not in ("us", "eu", "jp", "apac", "global") or not base:
        return [iam.PolicyStatement(
            actions=["bedrock:InvokeModel"],
            resources=[f"arn:aws:bedrock:{stack.region}::foundation-model/{modelo_id}"],
        )]
    perfil = f"arn:aws:bedrock:{stack.region}:{stack.account}:inference-profile/{modelo_id}"
    return [
        iam.PolicyStatement(actions=["bedrock:InvokeModel"], resources=[perfil]),
        iam.PolicyStatement(
            actions=["bedrock:InvokeModel"],
            resources=[f"arn:aws:bedrock:*::foundation-model/{base}"],
            conditions={"StringLike": {"bedrock:InferenceProfileArn": perfil}},
        ),
    ]


class ChatStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        data: DataStack,
        auth: AuthStack,
        modelo_id: str,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        t = data.tablas
        bucket = data.bucket_fotos

        # --- Autorizador ($connect) ----------------------------------------------------------
        autorizador = crear_funcion(
            self,
            "Autorizador",
            handler="functions.autorizador_ws.handler.manejador",
            paquetes=["functions/autorizador_ws"],
            extras=["autorizador"],
            memoria=256,
            timeout=Duration.seconds(10),
            entorno={
                "USER_POOL_ID": auth.user_pool.user_pool_id,
                "CLIENTE_WEB_ID": auth.cliente_web.user_pool_client_id,
            },
            descripcion="Autoriza la conexion al WebSocket (token de Cognito o id de invitado)",
        )

        # --- Lambda del chat ---------------------------------------------------------------
        self.funcion = crear_funcion(
            self,
            "Chat",
            handler="functions.chat_ws.handler.manejador",
            # `notificar_stream` porque el chat registra las conexiones del panel (panel.py).
            paquetes=["functions/chat_ws", "functions/notificar_stream"],
            memoria=1024,
            timeout=TIMEOUT_CHAT,
            entorno={
                "TABLA_INCIDENCIAS": t["Incidencias"].table_name,
                "TABLA_REPORTES": t["Reportes"].table_name,
                "TABLA_CONVERSACIONES": t["Conversaciones"].table_name,
                "TABLA_CONEXIONES": t["Conexiones"].table_name,
                "TABLA_LIMITES": t["Limites"].table_name,
                "BUCKET_FOTOS": bucket.bucket_name,
                "MODELO_ID": modelo_id,
            },
            descripcion="Chat ciudadano: conversacion, clasificacion y agrupacion de reportes",
        )

        t["Conversaciones"].grant(
            self.funcion, "dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:DeleteItem"
        )
        t["Incidencias"].grant(
            self.funcion, "dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:Query"
        )
        t["Reportes"].grant(
            self.funcion, "dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:Query"
        )
        t["Limites"].grant(self.funcion, "dynamodb:UpdateItem")
        t["Conexiones"].grant(self.funcion, "dynamodb:PutItem", "dynamodb:DeleteItem")

        # Fotos: PutObject firma la URL prefirmada; GetObject verifica y lee; ListBucket hace que
        # un objeto inexistente responda 404 y no 403.
        self.funcion.add_to_role_policy(iam.PolicyStatement(
            actions=["s3:PutObject", "s3:GetObject"], resources=[bucket.arn_for_objects("fotos/*")]
        ))
        self.funcion.add_to_role_policy(iam.PolicyStatement(
            actions=["s3:ListBucket"], resources=[bucket.bucket_arn]
        ))
        for permiso in _permisos_bedrock(self, modelo_id):
            self.funcion.add_to_role_policy(permiso)
        self.funcion.add_to_role_policy(iam.PolicyStatement(
            actions=["geo-places:Geocode"],
            resources=[f"arn:aws:geo-places:{self.region}::provider/default"],
        ))

        # --- WebSocket ---------------------------------------------------------------------
        autorizador_ws = authorizers.WebSocketLambdaAuthorizer(
            "Autorizador",
            autorizador,
            # `canal` va siempre; si falta, API Gateway rechaza la conexion sin invocar la Lambda.
            identity_source=["route.request.querystring.canal"],
        )
        integracion = integrations.WebSocketLambdaIntegration("Chat", self.funcion)
        self.api = apigwv2.WebSocketApi(
            self,
            "WebSocket",
            api_name="kiritos-chat",
            description="Chat ciudadano y avisos en vivo al panel",
            connect_route_options=apigwv2.WebSocketRouteOptions(
                integration=integracion, authorizer=autorizador_ws
            ),
            disconnect_route_options=apigwv2.WebSocketRouteOptions(integration=integracion),
            default_route_options=apigwv2.WebSocketRouteOptions(integration=integracion),
        )

        logs_acceso = logs.LogGroup(
            self, "LogsAcceso", retention=logs.RetentionDays.ONE_MONTH, removal_policy=RemovalPolicy.DESTROY
        )
        # Una etapa WebSocket solo escribe logs de acceso si la cuenta tiene configurado el rol de
        # API Gateway para CloudWatch (el HTTP API no lo necesita). Es un ajuste unico por cuenta y
        # Region: borrar este stack no lo quita.
        rol_logs = iam.Role(
            self,
            "RolLogsApiGateway",
            assumed_by=iam.ServicePrincipal("apigateway.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name(
                    "service-role/AmazonAPIGatewayPushToCloudWatchLogs"
                )
            ],
            description="API Gateway escribe los logs de acceso del WebSocket",
        )
        cuenta_apigw = apigw.CfnAccount(self, "CuentaApiGateway", cloud_watch_role_arn=rol_logs.role_arn)
        self.etapa = apigwv2.WebSocketStage(
            self,
            "Etapa",
            web_socket_api=self.api,
            stage_name="prod",
            auto_deploy=True,
            throttle=apigwv2.ThrottleSettings(rate_limit=LIMITE_RPS, burst_limit=LIMITE_RAFAGA),
        )
        self.etapa.node.default_child.access_log_settings = apigwv2.CfnStage.AccessLogSettingsProperty(
            destination_arn=logs_acceso.log_group_arn, format=_FORMATO_LOG
        )
        self.etapa.node.add_dependency(cuenta_apigw)

        # Responder a la conexion (`post_to_connection`).
        self.api.grant_manage_connections(self.funcion)

        # Para la Lambda Notificar (EventosStack) y para el frontend.
        self.callback_url = self.etapa.callback_url
        CfnOutput(self, "WsUrl", value=self.etapa.url, description="VITE_WS_URL")
