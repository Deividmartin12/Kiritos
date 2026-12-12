"""Aviso en vivo al panel: Stream de `Incidencias` -> Lambda Notificar -> WebSocket.

El Stream se dispara con cada cambio de una incidencia (nueva, nuevo reporte o cambio del
personal). Los registros que la Lambda no logra procesar tras los reintentos van a una cola de
mensajes fallidos: un aviso perdido no detiene el Stream, y el panel recarga la lista al
reconectar (`frontend/src/services/avisosPanel.ts`).
"""

from aws_cdk import CfnOutput, Duration, Stack
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_lambda_event_sources as fuentes
from aws_cdk import aws_sqs as sqs
from constructs import Construct

from empaquetado import crear_funcion
from stacks.chat_stack import ChatStack
from stacks.data_stack import DataStack


class EventosStack(Stack):
    def __init__(
        self, scope: Construct, construct_id: str, *, data: DataStack, chat: ChatStack, **kwargs
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        conexiones = data.tablas["Conexiones"]
        incidencias = data.tablas["Incidencias"]

        self.funcion = crear_funcion(
            self,
            "Notificar",
            handler="functions.notificar_stream.handler.manejador",
            paquetes=["functions/notificar_stream"],
            memoria=256,
            timeout=Duration.seconds(30),
            entorno={
                "TABLA_CONEXIONES": conexiones.table_name,
                "WS_ENDPOINT": chat.callback_url,
            },
            descripcion="Avisa a los paneles conectados cuando cambia una incidencia",
        )
        # Lista los paneles conectados (indice por rol) y borra los que ya cerraron.
        conexiones.grant(self.funcion, "dynamodb:Query", "dynamodb:DeleteItem")
        chat.api.grant_manage_connections(self.funcion)

        self.fallidos = sqs.Queue(
            self,
            "AvisosFallidos",
            encryption=sqs.QueueEncryption.SQS_MANAGED,
            enforce_ssl=True,
            retention_period=Duration.days(14),
        )
        self.funcion.add_event_source(
            fuentes.DynamoEventSource(
                incidencias,
                starting_position=lambda_.StartingPosition.LATEST,
                batch_size=10,
                bisect_batch_on_error=True,
                retry_attempts=3,
                # Un aviso de hace mas de una hora ya no sirve.
                max_record_age=Duration.hours(1),
                on_failure=fuentes.SqsDlq(self.fallidos),
                # Los borrados no generan aviso: no se invoca la Lambda para ellos.
                filters=[
                    lambda_.FilterCriteria.filter(
                        {"eventName": lambda_.FilterRule.or_("INSERT", "MODIFY")}
                    )
                ],
            )
        )

        CfnOutput(self, "ColaAvisosFallidos", value=self.fallidos.queue_url,
                  description="Avisos que no se pudieron entregar")
