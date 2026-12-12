"""API REST (FastAPI en Lambda) detras de un HTTP API de API Gateway.

Rutas:
- `/publico/*`: abiertas (mapa del ciudadano, solo incidencias abiertas).
- `/publico/lugares/*`: abierta tambien (el invitado no tiene token), pero con su propio limite
  de peticiones, mas bajo: cada llamada consulta Amazon Location Service y tiene costo.
- `/ciudadano/*` y `/admin/*`: exigen un ID token del User Pool. API Gateway valida firma,
  emisor, cliente y vigencia; la aplicacion verifica ademas el grupo `municipalidad` en `/admin`.
Cualquier otra ruta responde 404 en API Gateway sin invocar la Lambda (no se expone `/docs`).
"""

import json

from aws_cdk import CfnOutput, Duration, RemovalPolicy, Stack
from aws_cdk import aws_apigatewayv2 as apigwv2
from aws_cdk import aws_apigatewayv2_authorizers as authorizers
from aws_cdk import aws_apigatewayv2_integrations as integrations
from aws_cdk import aws_iam as iam
from aws_cdk import aws_logs as logs
from constructs import Construct

from empaquetado import crear_funcion
from stacks.auth_stack import AuthStack
from stacks.data_stack import DataStack

# Limitacion de la etapa (peticiones por segundo). Cifras de partida, por calibrar
# (docs/decisiones.md #26).
LIMITE_RPS = 50
LIMITE_RAFAGA = 100
# Busqueda de calles (Amazon Location, con costo por llamada). El frontend espera 700 ms entre
# teclas, asi que una persona hace ~1 peticion por segundo. Cifras de partida, por calibrar.
RUTA_LUGARES = "GET /publico/lugares/{proxy+}"
LIMITE_LUGARES_RPS = 10
LIMITE_LUGARES_RAFAGA = 20

_METODOS_ESCRITURA = [
    apigwv2.HttpMethod.GET,
    apigwv2.HttpMethod.POST,
    apigwv2.HttpMethod.PATCH,
    apigwv2.HttpMethod.DELETE,
]

_FORMATO_LOG = json.dumps(
    {
        "requestId": "$context.requestId",
        "routeKey": "$context.routeKey",
        "status": "$context.status",
        "responseLatency": "$context.responseLatency",
        "integrationError": "$context.integrationErrorMessage",
    }
)


class ApiStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        data: DataStack,
        auth: AuthStack,
        origenes_web: list[str],
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        incidencias = data.tablas["Incidencias"]
        reportes = data.tablas["Reportes"]

        self.funcion = crear_funcion(
            self,
            "Api",
            handler="functions.api_rest.main.handler",
            paquetes=["functions/api_rest"],
            extras=["api"],
            memoria=512,
            timeout=Duration.seconds(15),
            entorno={
                "TABLA_INCIDENCIAS": incidencias.table_name,
                "TABLA_REPORTES": reportes.table_name,
                "BUCKET_FOTOS": data.bucket_fotos.bucket_name,
            },
            descripcion="API REST de incidencias (FastAPI + Mangum)",
        )
        # Solo las operaciones que usan los repositorios (incluye los indices de cada tabla).
        incidencias.grant(self.funcion, "dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:Query")
        reportes.grant(self.funcion, "dynamodb:GetItem", "dynamodb:Query")
        # Panel: URL prefirmada para ver la foto de un reporte (`functions/api_rest/fotos.py`). La URL
        # solo sirve si quien la firma puede leer el objeto. Solo lectura y solo `fotos/*`.
        self.funcion.add_to_role_policy(iam.PolicyStatement(
            actions=["s3:GetObject"], resources=[data.bucket_fotos.arn_for_objects("fotos/*")]
        ))
        # Pantalla de ubicacion: buscar una calle y numero, y la direccion del GPS
        # (`backend/common/lugares.py`). Places v2 solo admite este recurso.
        self.funcion.add_to_role_policy(iam.PolicyStatement(
            actions=["geo-places:Geocode", "geo-places:ReverseGeocode"],
            resources=[f"arn:aws:geo-places:{self.region}::provider/default"],
        ))

        self.api = apigwv2.HttpApi(
            self,
            "HttpApi",
            api_name="kiritos-api",
            description="API REST de Kiritos",
            create_default_stage=False,
            cors_preflight=apigwv2.CorsPreflightOptions(
                allow_origins=origenes_web,
                allow_methods=[
                    apigwv2.CorsHttpMethod.GET,
                    apigwv2.CorsHttpMethod.POST,
                    apigwv2.CorsHttpMethod.PATCH,
                    apigwv2.CorsHttpMethod.DELETE,
                    apigwv2.CorsHttpMethod.OPTIONS,
                ],
                allow_headers=["authorization", "content-type"],
                max_age=Duration.hours(1),
            ),
        )

        integracion = integrations.HttpLambdaIntegration("Lambda", self.funcion)
        cognito = authorizers.HttpUserPoolAuthorizer(
            "Cognito", auth.user_pool, user_pool_clients=[auth.cliente_web]
        )
        self.api.add_routes(
            path="/publico/{proxy+}", methods=[apigwv2.HttpMethod.GET], integration=integracion
        )
        # Ruta aparte (gana a `/publico/{proxy+}` por ser mas especifica) para darle su limite.
        rutas_lugares = self.api.add_routes(
            path="/publico/lugares/{proxy+}", methods=[apigwv2.HttpMethod.GET], integration=integracion
        )
        for prefijo in ("/admin", "/ciudadano"):
            self.api.add_routes(
                path=f"{prefijo}/{{proxy+}}",
                methods=_METODOS_ESCRITURA,
                integration=integracion,
                authorizer=cognito,
            )

        logs_acceso = logs.LogGroup(
            self, "LogsAcceso", retention=logs.RetentionDays.ONE_MONTH, removal_policy=RemovalPolicy.DESTROY
        )
        self.etapa = apigwv2.HttpStage(
            self,
            "Etapa",
            http_api=self.api,
            auto_deploy=True,
            throttle=apigwv2.ThrottleSettings(rate_limit=LIMITE_RPS, burst_limit=LIMITE_RAFAGA),
        )
        etapa_cfn = self.etapa.node.default_child
        etapa_cfn.access_log_settings = apigwv2.CfnStage.AccessLogSettingsProperty(
            destination_arn=logs_acceso.log_group_arn, format=_FORMATO_LOG
        )
        etapa_cfn.route_settings = {
            RUTA_LUGARES: {
                "ThrottlingRateLimit": LIMITE_LUGARES_RPS,
                "ThrottlingBurstLimit": LIMITE_LUGARES_RAFAGA,
            }
        }
        # La configuracion por ruta falla si la ruta aun no existe.
        for ruta in rutas_lugares:
            self.etapa.node.add_dependency(ruta)

        self.url = self.etapa.url
        CfnOutput(self, "ApiUrl", value=self.url, description="VITE_API_URL")
