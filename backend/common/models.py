"""Modelos compartidos. Deben coincidir con /contracts (lo verifica tests/unit/test_contratos.py)."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Tipo = Literal["inundacion", "atoro", "otro"]
Severidad = Literal["baja", "media", "alta"]
Prioridad = Literal["baja", "media", "alta"]
EstadoIncidencia = Literal[
    "pendiente_validacion", "validada", "en_atencion", "resuelta", "descartada"
]
TipoIdentidad = Literal["invitado", "cuenta"]
Paso = Literal[
    "inicio", "ubicacion", "foto", "clasificando", "cercanos", "confirmacion", "guardado"
]
RolConexion = Literal["municipalidad"]


class Clasificacion(BaseModel):
    """Salida del modelo para un reporte (contracts/clasificacion.schema.json)."""

    model_config = ConfigDict(extra="forbid")

    tipo: Tipo
    severidad: Severidad
    confianza: float = Field(ge=0, le=1)
    resumen: str = Field(default="", max_length=300)
    conflicto: bool = False


class Reporte(BaseModel):
    """Lo que envia una persona (contracts/reporte.schema.json). La foto es opcional."""

    model_config = ConfigDict(extra="forbid")

    id: str
    incidencia_id: str
    identidad: str
    tipo_identidad: TipoIdentidad
    descripcion: str | None = Field(default=None, max_length=1000)
    foto_key: str | None = None
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    geohash: str
    clasificacion: Clasificacion
    fecha: datetime


class Incidencia(BaseModel):
    """Caso agrupado que se dibuja en el mapa (contracts/incidencia.schema.json)."""

    model_config = ConfigDict(extra="forbid")

    id: str
    tipo: Tipo
    severidad: Severidad
    prioridad: Prioridad
    num_reportes: int = Field(ge=1)
    num_personas: int = Field(ge=1)
    con_foto: bool
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    geohash: str
    estado: EstadoIncidencia
    creada: datetime
    ultimo_reporte: datetime



class Conversacion(BaseModel):
    """Estado del chat de una persona (solo uso interno; no esta en /contracts).

    Un registro por identidad. `ttl` (segundos desde epoch) hace que DynamoDB borre las
    conversaciones abandonadas.
    """

    model_config = ConfigDict(extra="forbid")

    identidad: str
    tipo_identidad: TipoIdentidad
    paso: Paso
    descripcion: str | None = Field(default=None, max_length=1000)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    foto_key: str | None = None
    clasificacion: Clasificacion | None = None
    incidencia_cercana_id: str | None = None
    connection_id: str | None = None
    actualizada: datetime
    ttl: int = Field(ge=0)


class Conexion(BaseModel):
    """Conexion WebSocket de un panel de la municipalidad (solo uso interno)."""

    model_config = ConfigDict(extra="forbid")

    connection_id: str
    identidad: str
    rol: RolConexion
    conectada: datetime
    ttl: int = Field(ge=0)
