"""Definicion de las tablas DynamoDB (claves e indices).

Fuente unica para las pruebas. La infraestructura (infra/stacks/data_stack.py) debe definir
las mismas claves e indices; si cambia uno, cambiar el otro.
"""

INDICE_GEOHASH = "por_geohash"
INDICE_ESTADO = "por_estado"
INDICE_IDENTIDAD = "por_identidad"
INDICE_ROL = "por_rol"

TABLA_INCIDENCIAS = {
    "KeySchema": [{"AttributeName": "id", "KeyType": "HASH"}],
    "AttributeDefinitions": [
        {"AttributeName": "id", "AttributeType": "S"},
        {"AttributeName": "geohash", "AttributeType": "S"},
        {"AttributeName": "estado", "AttributeType": "S"},
        {"AttributeName": "ultimo_reporte", "AttributeType": "S"},
    ],
    "GlobalSecondaryIndexes": [
        {
            "IndexName": INDICE_GEOHASH,
            "KeySchema": [
                {"AttributeName": "geohash", "KeyType": "HASH"},
                {"AttributeName": "ultimo_reporte", "KeyType": "RANGE"},
            ],
            "Projection": {"ProjectionType": "ALL"},
        },
        {
            "IndexName": INDICE_ESTADO,
            "KeySchema": [
                {"AttributeName": "estado", "KeyType": "HASH"},
                {"AttributeName": "ultimo_reporte", "KeyType": "RANGE"},
            ],
            "Projection": {"ProjectionType": "ALL"},
        },
    ],
    "BillingMode": "PAY_PER_REQUEST",
    "StreamSpecification": {"StreamEnabled": True, "StreamViewType": "NEW_AND_OLD_IMAGES"},
}

TABLA_REPORTES = {
    "KeySchema": [
        {"AttributeName": "incidencia_id", "KeyType": "HASH"},
        {"AttributeName": "id", "KeyType": "RANGE"},
    ],
    "AttributeDefinitions": [
        {"AttributeName": "incidencia_id", "AttributeType": "S"},
        {"AttributeName": "id", "AttributeType": "S"},
        {"AttributeName": "identidad", "AttributeType": "S"},
        {"AttributeName": "fecha", "AttributeType": "S"},
    ],
    "GlobalSecondaryIndexes": [
        {
            "IndexName": INDICE_IDENTIDAD,
            "KeySchema": [
                {"AttributeName": "identidad", "KeyType": "HASH"},
                {"AttributeName": "fecha", "KeyType": "RANGE"},
            ],
            "Projection": {"ProjectionType": "ALL"},
        }
    ],
    "BillingMode": "PAY_PER_REQUEST",
}

TABLA_CONVERSACIONES = {
    "KeySchema": [{"AttributeName": "identidad", "KeyType": "HASH"}],
    "AttributeDefinitions": [{"AttributeName": "identidad", "AttributeType": "S"}],
    "BillingMode": "PAY_PER_REQUEST",
}

TABLA_CONEXIONES = {
    "KeySchema": [{"AttributeName": "connection_id", "KeyType": "HASH"}],
    "AttributeDefinitions": [
        {"AttributeName": "connection_id", "AttributeType": "S"},
        {"AttributeName": "rol", "AttributeType": "S"},
        {"AttributeName": "conectada", "AttributeType": "S"},
    ],
    # Todas las conexiones del panel: consultar por rol="municipalidad".
    "GlobalSecondaryIndexes": [
        {
            "IndexName": INDICE_ROL,
            "KeySchema": [
                {"AttributeName": "rol", "KeyType": "HASH"},
                {"AttributeName": "conectada", "KeyType": "RANGE"},
            ],
            "Projection": {"ProjectionType": "ALL"},
        }
    ],
    "BillingMode": "PAY_PER_REQUEST",
}

# Contadores del limite de tasa por persona. Un registro por persona y ventana de tiempo; el TTL
# los borra solos poco despues de que termina la ventana.
TABLA_LIMITES = {
    "KeySchema": [{"AttributeName": "clave", "KeyType": "HASH"}],
    "AttributeDefinitions": [{"AttributeName": "clave", "AttributeType": "S"}],
    "BillingMode": "PAY_PER_REQUEST",
}

# Nombre logico de cada tabla (el nombre real lo asigna la infraestructura).
TABLAS = {
    "Incidencias": TABLA_INCIDENCIAS,
    "Reportes": TABLA_REPORTES,
    "Conversaciones": TABLA_CONVERSACIONES,
    "Conexiones": TABLA_CONEXIONES,
    "Limites": TABLA_LIMITES,
}

# Atributo TTL (segundos desde epoch) de las tablas que lo usan.
TTL_POR_TABLA = {"Conversaciones": "ttl", "Conexiones": "ttl", "Limites": "ttl"}

# Valores provisionales (por confirmar, ver docs/decisiones.md).
CONVERSACION_TTL_HORAS = 24
# El WebSocket de API Gateway dura como maximo 2 h; se deja margen.
CONEXION_TTL_HORAS = 3
