// ─── Enumeraciones base ───────────────────────────────────────────────────────

export type TipoIncidencia = 'inundacion' | 'atoro' | 'otro';
export type Severidad      = 'baja' | 'media' | 'alta';
export type PrioridadNivel = 'baja' | 'media' | 'alta';
export type EstadoIncidencia =
  | 'pendiente_validacion'
  | 'validada'
  | 'en_atencion'
  | 'resuelta'
  | 'descartada';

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

// ─── Operador (cuenta del personal, vive en Cognito) ─────────────────────────
export interface Operador {
  correo:     string;
  nombre:     string | null;
  habilitado: boolean;
  /** FORCE_CHANGE_PASSWORD = invitado, aún no ha entrado; CONFIRMED = activo. */
  estado:     string;
  creado:     string;
}
