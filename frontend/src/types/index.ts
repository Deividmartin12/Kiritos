// ─── Enumeraciones base ───────────────────────────────────────────────────────

export type TipoIncidencia = 'inundacion' | 'atoro' | 'otro';
export type Severidad      = 'baja' | 'media' | 'alta';
export type PrioridadNivel = 'baja' | 'media' | 'alta';
export type EstadoIncidencia =
  | 'pendiente'   // nadie la atiende todavía
  | 'atendido';   // la atiende la municipalidad o un tercero (ver `atencion`); sigue abierta

/** Quién atiende una incidencia `atendido`. Solo lo ve el personal. */
export interface Atencion {
  responsable: 'municipalidad' | 'tercero';
  /** Solo con `tercero`: la entidad que la atiende. */
  entidad?: string | null;
  nota?: string | null;
  /** Identidad del trabajador que la registró (auditoría). */
  por: string;
  fecha: string;   // ISO date-time
}

// ─── Clasificación (salida de Bedrock) ───────────────────────────────────────

export interface Clasificacion {
  tipo:      TipoIncidencia;
  severidad: Severidad;
  confianza: number;      // 0–1
  resumen?:  string;
  conflicto?: boolean;
}

// ─── Incidencia (caso agrupado — lo que se pinta en el mapa) ─────────────────
// Alineado con /contracts/incidencia.schema.json

export interface Incidencia {
  id:            string;
  tipo:          TipoIncidencia;
  severidad:     Severidad;
  prioridad:     PrioridadNivel;
  num_reportes:  number;   // total de reportes
  num_personas:  number;   // personas distintas que reportaron
  con_foto:      boolean;
  lat:           number;
  lon:           number;
  geohash:       string;
  estado:        EstadoIncidencia;
  creada:        string;         // ISO date-time
  ultimo_reporte: string;        // ISO date-time
  descripcion?:  string;         // resumen textual opcional
  /** Solo en `atendido` y solo en la API del personal. */
  atencion?:     Atencion | null;
}

// ─── Reporte individual ───────────────────────────────────────────────────────

export type TipoIdentidad = 'invitado' | 'cuenta';

export interface Reporte {
  id:           string;
  incidencia_id: string;
  identidad:    string;
  tipo_identidad: TipoIdentidad;
  descripcion?: string;
  foto_key?:    string;
  /** Solo en /admin: URL firmada para ver la foto. Vence en 15 minutos. */
  foto_url?:    string | null;
  lat:          number;
  lon:          number;
  geohash:      string;
  clasificacion: Clasificacion;
  fecha:        string;
}

// ─── Chat ─────────────────────────────────────────────────────────────────────

export type RemitenteChat = 'kiritos' | 'ciudadano';

export interface MensajeChat {
  id:         string;
  remitente:  RemitenteChat;
  texto?:     string;
  fotoUrl?:   string;
  fotoNombre?: string;
  ubicacion?: UbicacionChat;
  clasificacion?: Clasificacion;
  /** Respuestas rápidas que ofrece el asistente (modo conectado). */
  opciones?: { valor: string; etiqueta: string }[];
  /** El asistente espera que el ciudadano comparta su ubicación. */
  pideUbicacion?: boolean;
  /** Con `pideUbicacion`: el servidor admite que se marque el punto en el mapa. */
  permiteMapa?: boolean;
  tono?: 'error' | 'exito' | 'resumen';
  timestamp:  Date;
}

export interface UbicacionChat {
  lat:       number;
  lng:       number;
  etiqueta?: string;
  precision?: number;   // GPS accuracy in metres
  fuente?: 'gps' | 'busqueda' | 'mapa';
}

