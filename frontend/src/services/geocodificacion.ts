/**
 * geocodificacion.ts — Búsqueda de direcciones con Amazon Location Service.
 *
 * El navegador no llama a AWS: pide al backend (`/ciudadano/lugares/*`), que consulta Location
 * Service. Sin API configurada (modo demo) no hay búsqueda. Nunca lanza: ante cualquier error
 * devuelve vacío para que la pantalla ofrezca las otras opciones.
 */
import { hayApi } from '../config';
import { api } from './api';

/** Coincidencias para una calle y número (o referencia), las más cercanas a `sesgo` primero. */
export async function buscarDirecciones(
  texto: string,
  sesgo?: { lat: number; lng: number },
): Promise<{ lat: number; lng: number; etiqueta: string }[]> {
  if (!hayApi) return [];
  try {
    const lugares = await api.buscarLugares(texto, sesgo);
    return lugares.map((l) => ({ lat: l.lat, lng: l.lon, etiqueta: l.etiqueta }));
  } catch {
    return [];
  }
}

/** Dirección legible de unas coordenadas, o undefined si no se pudo. */
export async function direccionDesdeCoordenadas(lat: number, lng: number): Promise<string | undefined> {
  if (!hayApi) return undefined;
  try {
    return (await api.lugarInverso(lat, lng)).etiqueta;
  } catch {
    return undefined;
  }
}
