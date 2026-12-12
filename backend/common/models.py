"""Modelos compartidos. Deben coincidir con /contracts (lo verifica tests/unit/test_contratos.py)."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Tipo = Literal["inundacion", "atoro", "otro"]
Severidad = Literal["baja", "media", "alta"]
Prioridad = Literal["baja", "media", "alta"]
# pendiente: nadie la atiende todavia. atendido: la atiende la municipalidad o un tercero
# (Bomberos, Defensa Civil, serenazgo...), ver `Atencion`. Los dos siguen abiertos.
EstadoIncidencia = Literal["pendiente", "atendido"]
# Quien atiende una incidencia: la propia municipalidad o una entidad externa.
ResponsableAtencion = Literal["municipalidad", "tercero"]
TipoIdentidad = Literal["invitado", "cuenta"]
Paso = Literal[
    "inicio", "ubicacion", "foto", "clasificando", "cercanos", "confirmacion", "guardado"
]
RolConexion = Literal["municipalidad"]
# pendiente: falta geocodificarla. resuelta: afino el punto. descartada: no se pudo usar.
EstadoDireccion = Literal["pendiente", "resuelta", "descartada"]
# sin_cercanas: se busco y no hay. preguntada: se espera el si o no. misma / distinta: respondida.
EstadoCercanas = Literal["sin_cercanas", "preguntada", "misma", "distinta"]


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


class Atencion(BaseModel):
    """Quien atiende una incidencia. Lo registra el personal al marcarla `atendido`."""

    model_config = ConfigDict(extra="forbid")

    responsable: ResponsableAtencion
    # Solo con `tercero`: la entidad que la atiende (por ejemplo "Bomberos Cía. N.º 27").
    entidad: str | None = Field(default=None, min_length=1, max_length=100)
    nota: str | None = Field(default=None, max_length=500)
    # Identidad del trabajador que la registro (auditoria). No se publica.
    por: str
    fecha: datetime

    @model_validator(mode="after")
    def _entidad_solo_con_tercero(self):
        if (self.responsable == "tercero") != (self.entidad is not None):
            raise ValueError("Un tercero exige `entidad`; la municipalidad no la lleva")
        return self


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
    # Solo en `atendido`: quien la atiende. Interno: la API publica no lo devuelve.
    atencion: Atencion | None = None

    @model_validator(mode="after")
    def _atencion_solo_si_atendida(self):
        if (self.estado == "atendido") != (self.atencion is not None):
            raise ValueError("Una incidencia `atendido` exige `atencion`, y solo ella la lleva")
        return self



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
    # Punto del incidente. Es la ubicacion de la persona, o la direccion que la afino.
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    # Ubicacion de la persona (GPS o mapa): ancla para validar la direccion escrita.
    lat_usuario: float | None = Field(default=None, ge=-90, le=90)
    lon_usuario: float | None = Field(default=None, ge=-180, le=180)
    # Direccion escrita por la persona (opcional, afina el punto).
    direccion: str | None = Field(default=None, max_length=200)
    direccion_estado: EstadoDireccion | None = None
    foto_key: str | None = None
    # La persona decidio no enviar foto. Distingue "no se pregunto" de "se omitio".
    foto_omitida: bool = False
    clasificacion: Clasificacion | None = None
    incidencia_cercana_id: str | None = None
    # None = aun no se busco. `cercana_reportes` es el N de "Hay N reportes cercanos".
    cercanas_estado: EstadoCercanas | None = None
    cercana_reportes: int | None = Field(default=None, ge=1)
    # La persona ya dijo si la foto o su texto es lo correcto cuando se contradicen.
    conflicto_resuelto: bool = False
    # Se fija al confirmar (paso `guardado`). Identifica el reporte aunque el guardado se repita.
    reporte_id: str | None = None
    connection_id: str | None = None
    # Mensajes recibidos en esta conversacion. Acota el uso del modelo (ver MAX_MENSAJES).
    mensajes: int = Field(default=0, ge=0)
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


class Limite(BaseModel):
    """Contador del limite de tasa de una persona en una ventana de tiempo (solo uso interno)."""

    model_config = ConfigDict(extra="forbid")

    clave: str
    cuenta: int = Field(ge=0)
    ttl: int = Field(ge=0)
