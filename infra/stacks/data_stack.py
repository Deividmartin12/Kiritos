from aws_cdk import Stack
from constructs import Construct


class DataStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)
        # Recursos con datos (tablas DynamoDB, bucket de fotos):
        # proteger con terminationProtection=True y politica de retencion.
        # TODO: definir recursos de data
