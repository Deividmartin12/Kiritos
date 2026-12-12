"""Configuracion leida de variables de entorno (las define la infraestructura).

Si la variable no existe se usa el nombre logico de la tabla (el de `esquemas.TABLAS`), que es
el que usan las pruebas con moto.
"""
import os


def tabla_incidencias() -> str:
    return os.environ.get("TABLA_INCIDENCIAS", "Incidencias")


def tabla_reportes() -> str:
    return os.environ.get("TABLA_REPORTES", "Reportes")


def tabla_conversaciones() -> str:
    return os.environ.get("TABLA_CONVERSACIONES", "Conversaciones")


def tabla_limites() -> str:
    return os.environ.get("TABLA_LIMITES", "Limites")


RADIO_DIRECCION_KM_POR_DEFECTO = 5.0


def radio_direccion_km() -> float:
    """Distancia maxima entre la ubicacion de la persona y la direccion que escribe."""
    valor = float(os.environ.get("RADIO_DIRECCION_KM", RADIO_DIRECCION_KM_POR_DEFECTO))
    if not 0 < valor <= 100:
        raise ValueError("RADIO_DIRECCION_KM debe ser mayor que 0 y no superar 100")
    return valor


def bucket_fotos() -> str:
    """Bucket de las fotos. Sin valor por defecto: no se adivina un nombre de bucket."""
    return os.environ["BUCKET_FOTOS"]


# TODO: modelo de clasificacion, etc., cuando los use una Lambda.


class ConfiguracionInvalida(RuntimeError):
    """Falta una variable de entorno obligatoria o tiene un valor invalido."""


# Sin estas la Lambda no puede funcionar. Los nombres de las tablas tienen valor por defecto.
VARIABLES_OBLIGATORIAS = ("BUCKET_FOTOS", "MODELO_ID")


def validar_entorno() -> None:
    """Comprueba la configuracion al arrancar y nombra TODOS los problemas de una vez.

    Sin esto, una variable que falta (por ejemplo MODELO_ID) solo se descubre cuando alguien llega
    a clasificar su primer reporte.
    """
    problemas = [
        f"falta la variable {nombre}"
        for nombre in VARIABLES_OBLIGATORIAS
        if not os.environ.get(nombre, "").strip()
    ]
    try:
        radio_direccion_km()
    except ValueError:
        problemas.append("RADIO_DIRECCION_KM debe ser un numero mayor que 0 y no superar 100")
    if problemas:
        raise ConfiguracionInvalida("Configuracion invalida: " + "; ".join(problemas))
