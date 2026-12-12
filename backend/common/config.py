"""Configuracion leida de variables de entorno (las define la infraestructura).

Si la variable no existe se usa el nombre logico de la tabla (el de `esquemas.TABLAS`), que es
el que usan las pruebas con moto.
"""
import os


def tabla_incidencias() -> str:
    return os.environ.get("TABLA_INCIDENCIAS", "Incidencias")


def tabla_reportes() -> str:
    return os.environ.get("TABLA_REPORTES", "Reportes")


def user_pool_id() -> str:
    """Pool de Cognito del personal (lo define la infraestructura)."""
    return os.environ["USER_POOL_ID"]


# TODO: bucket de fotos, modelo de clasificacion, etc., cuando los use una Lambda.
