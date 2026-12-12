import type { Incidencia } from '../../types';

/**
 * Texto de una incidencia para tarjetas y popups del mapa publico.
 *
 * La API publica (`GET /publico/incidencias`) no incluye una descripcion: lo que escriben los
 * ciudadanos puede traer direcciones o nombres, y esa ruta no publica datos de quien reporta. Por eso
 * el texto se arma solo con campos que no son texto libre (tipo y gravedad).
 */
const SITUACION: Record<Incidencia['tipo'], string> = {
  inundacion: 'Agua acumulada o desbordada en la zona.',
  atoro: 'Alcantarilla, desagüe o rejilla obstruida.',
  otro: 'Situación reportada que requiere revisión.',
};

export function describirIncidencia(inc: Pick<Incidencia, 'descripcion' | 'tipo' | 'severidad'>): string {
  // Si algun dia la API (o los datos de demostracion) traen una descripcion, esa manda.
  const propia = inc.descripcion?.trim();
  if (propia) return propia;
  return `${SITUACION[inc.tipo]} Gravedad ${inc.severidad}.`;
}

const ESCAPES: Record<string, string> = {
  '&': '&amp;',
  '<': '&lt;',
  '>': '&gt;',
  '"': '&quot;',
  "'": '&#39;',
};

/** Para insertar texto dentro de HTML armado a mano (por ejemplo `maplibregl.Popup.setHTML`). */
export function escaparHtml(texto: string): string {
  return texto.replace(/[&<>"']/g, (c) => ESCAPES[c]);
}
