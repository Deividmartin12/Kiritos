"""Datos: las cinco tablas de DynamoDB y el bucket de fotos.

Las claves, los indices y el stream salen de `backend/common/repositorios/esquemas.py`, la misma
fuente que usan las pruebas del backend: no se pueden desalinear. Los nombres de las tablas los
asigna CloudFormation; las Lambdas los reciben por variables de entorno (`TABLA_*`).

Recursos con datos: el stack tiene proteccion contra eliminacion y las tablas y el bucket se
conservan si se borra el stack (docs/modelo-datos.md, "Protecciones a definir en la
infraestructura").
"""

from aws_cdk import Duration, RemovalPolicy, Stack
from aws_cdk import aws_dynamodb as dynamodb
from aws_cdk import aws_s3 as s3
from constructs import Construct

from empaquetado import preparar_rutas

preparar_rutas()
from common.repositorios.esquemas import TABLAS, TTL_POR_TABLA  # noqa: E402

# Con datos que no se pueden reconstruir: recuperacion a un punto en el tiempo y proteccion.
TABLAS_PERSISTENTES = ("Incidencias", "Reportes")

_TIPOS = {
    "S": dynamodb.AttributeType.STRING,
    "N": dynamodb.AttributeType.NUMBER,
    "B": dynamodb.AttributeType.BINARY,
}


def _claves(esquema_claves: list[dict], tipos: dict[str, dynamodb.AttributeType]):
    """(clave de particion, clave de orden o None) de una lista `KeySchema`."""
    por_tipo = {k["KeyType"]: dynamodb.Attribute(name=k["AttributeName"], type=tipos[k["AttributeName"]])
                for k in esquema_claves}
    return por_tipo["HASH"], por_tipo.get("RANGE")


def _tabla(scope: Construct, nombre: str, esquema: dict) -> dynamodb.Table:
    tipos = {a["AttributeName"]: _TIPOS[a["AttributeType"]] for a in esquema["AttributeDefinitions"]}
    persistente = nombre in TABLAS_PERSISTENTES
    particion, orden = _claves(esquema["KeySchema"], tipos)
    if esquema["BillingMode"] != "PAY_PER_REQUEST":
        raise ValueError(f"{nombre}: solo se admite PAY_PER_REQUEST")
    flujo = esquema.get("StreamSpecification")
    tabla = dynamodb.Table(
        scope,
        nombre,
        partition_key=particion,
        sort_key=orden,
        billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
        time_to_live_attribute=TTL_POR_TABLA.get(nombre),
        stream=dynamodb.StreamViewType(flujo["StreamViewType"]) if flujo else None,
        point_in_time_recovery_specification=dynamodb.PointInTimeRecoverySpecification(
            point_in_time_recovery_enabled=persistente
        ),
        deletion_protection=persistente,
        removal_policy=RemovalPolicy.RETAIN if persistente else RemovalPolicy.DESTROY,
    )
    for indice in esquema.get("GlobalSecondaryIndexes", []):
        if indice["Projection"]["ProjectionType"] != "ALL":
            raise ValueError(f"{nombre}.{indice['IndexName']}: solo se admite proyeccion ALL")
        pk, sk = _claves(indice["KeySchema"], tipos)
        tabla.add_global_secondary_index(
            index_name=indice["IndexName"],
            partition_key=pk,
            sort_key=sk,
            projection_type=dynamodb.ProjectionType.ALL,
        )
    return tabla


class DataStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, *, origenes_web: list[str], **kwargs) -> None:
        super().__init__(scope, construct_id, termination_protection=True, **kwargs)

        self.tablas: dict[str, dynamodb.Table] = {
            nombre: _tabla(self, nombre, esquema) for nombre, esquema in TABLAS.items()
        }

        # Fotos del reporte (docs/decisiones.md #23): subida con URL prefirmada POST desde el
        # navegador, de ahi el CORS. Nada es publico: la lectura la hace solo la Lambda del chat.
        self.bucket_fotos = s3.Bucket(
            self,
            "Fotos",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            enforce_ssl=True,
            object_ownership=s3.ObjectOwnership.BUCKET_OWNER_ENFORCED,
            removal_policy=RemovalPolicy.RETAIN,
            cors=[
                s3.CorsRule(
                    allowed_methods=[s3.HttpMethods.POST],
                    allowed_origins=origenes_web,
                    allowed_headers=["*"],
                    max_age=3000,
                )
            ],
            lifecycle_rules=[
                # Una subida que se corta deja partes que se cobran: se limpian al dia.
                s3.LifecycleRule(abort_incomplete_multipart_upload_after=Duration.days(1)),
            ],
        )
        # Pendiente (docs/decisiones.md #18): retencion de las fotos y de las que nunca se usaron.
