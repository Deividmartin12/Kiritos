/** Cliente HTTP de la API REST. Rutas: /publico (abierta), /admin (grupo municipalidad). */
import { config, hayCognito } from '../config';
import type { Atencion, EstadoIncidencia, Incidencia, PrioridadNivel, Reporte } from '../types';
import { leerToken } from './cognito';

export class ErrorApi extends Error {
  estado: number;
  constructor(estado: number, mensaje: string) {
    super(mensaje);
    this.estado = estado;
  }
}

async function pedir<T>(metodo: string, ruta: string, cuerpo?: unknown, conToken = false): Promise<T> {
  const cabeceras: Record<string, string> = {};
  if (cuerpo !== undefined) cabeceras['Content-Type'] = 'application/json';
  // Sin Cognito (servidor local de desarrollo) no hay token: la API local no lo exige.
  if (conToken && hayCognito) {
    const token = await leerToken();
    if (!token) throw new ErrorApi(401, 'Inicia sesion para continuar.');
    cabeceras.Authorization = `Bearer ${token}`;
  }
  const r = await fetch(`${config.apiUrl}${ruta}`, {
    method: metodo,
    headers: cabeceras,
    body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo),
  });
  if (!r.ok) {
    let detalle = `Error ${r.status}`;
    try {
      const j = await r.json();
      if (typeof j.detail === 'string') detalle = j.detail;
      else if (Array.isArray(j.detail)) detalle = 'Revisa los datos ingresados.';
    } catch {
      /* respuesta sin JSON */
    }
    throw new ErrorApi(r.status, detalle);
  }
  if (r.status === 204) return undefined as T;
  return (await r.json()) as T;
}

export interface LugarEncontrado {
  lat: number;
  lon: number;
  etiqueta: string;
  tipo: string;
}

/** `por` y `fecha` de la atención los pone el servidor. */
export type AtencionEntrada = Pick<Atencion, 'responsable' | 'entidad' | 'nota'>;

export interface CambiosIncidencia {
  estado?: EstadoIncidencia;
  prioridad?: PrioridadNivel;
  atencion?: AtencionEntrada;
}

export interface DetalleIncidencia {
  incidencia: Incidencia;
  reportes: Reporte[];
}

/** Sesgo de la búsqueda hacia la ubicación de la persona (la API espera `lat` y `lon` juntos). */
const sesgo = (s?: { lat: number; lng: number }) => (s ? `&lat=${s.lat}&lon=${s.lng}` : '');

export const api = {
  // ── Lugares (Amazon Location Service, a través del backend) ──
  buscarLugares: (texto: string, cerca?: { lat: number; lng: number }) =>
    pedir<LugarEncontrado[]>('GET', `/publico/lugares/buscar?q=${encodeURIComponent(texto)}${sesgo(cerca)}`),
  lugarInverso: (lat: number, lng: number) =>
    pedir<LugarEncontrado>('GET', `/publico/lugares/inversa?lat=${lat}&lon=${lng}`),
  /** Mapa publico: incidencias abiertas. */
  listarPublicas: () => pedir<Incidencia[]>('GET', '/publico/incidencias'),
  /** Panel del personal: todos los estados. */
  listarAdmin: () => pedir<Incidencia[]>('GET', '/admin/incidencias?limite=200', undefined, true),
  detalleAdmin: (id: string) =>
    pedir<DetalleIncidencia>('GET', `/admin/incidencias/${encodeURIComponent(id)}`, undefined, true),
  /** Marcarla `atendido` exige `atencion`; volver a `pendiente` la borra. */
  actualizarIncidencia: (id: string, cambios: CambiosIncidencia) =>
    pedir<Incidencia>('PATCH', `/admin/incidencias/${encodeURIComponent(id)}`, cambios, true),
};
