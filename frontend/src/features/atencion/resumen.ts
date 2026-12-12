/** Texto del resumen que el personal lee por teléfono o envía por WhatsApp a quien atiende. */
import { ETIQUETA_PRIORIDAD, ETIQUETA_TIPO } from '../mapa/pines';
import type { Incidencia, Reporte } from '../../types';

const MAX_DESCRIPCIONES = 3;
const MAX_LARGO_DESCRIPCION = 200;

function haceCuanto(iso: string, ahora = Date.now()): string {
  const m = Math.max(0, Math.floor((ahora - new Date(iso).getTime()) / 60_000));
  if (m < 1) return 'hace menos de 1 min';
  if (m < 60) return `hace ${m} min`;
  const h = Math.floor(m / 60);
  return h < 24 ? `hace ${h} h` : `hace ${Math.floor(h / 24)} d`;
}

export function enlaceMapa(inc: Pick<Incidencia, 'lat' | 'lon'>): string {
  return `https://www.google.com/maps?q=${inc.lat.toFixed(6)},${inc.lon.toFixed(6)}`;
}

/** Descripciones distintas de los reportes, sin datos de quién reportó. */
function descripciones(inc: Incidencia, reportes: Reporte[]): string[] {
  const textos = reportes.map((r) => r.descripcion?.trim()).filter((t): t is string => !!t);
  if (textos.length === 0 && inc.descripcion) textos.push(inc.descripcion);
  return [...new Set(textos)]
    .slice(0, MAX_DESCRIPCIONES)
    .map((t) => (t.length > MAX_LARGO_DESCRIPCION ? `${t.slice(0, MAX_LARGO_DESCRIPCION - 1)}…` : t));
}

/**
 * Resumen en texto plano. No incluye quién reportó (identidad, tipo de cuenta) ni la foto:
 * se comparte fuera de la municipalidad.
 */
export function resumenIncidencia(inc: Incidencia, reportes: Reporte[] = [], ahora = Date.now()): string {
  const personas = inc.num_personas === 1 ? '1 persona' : `${inc.num_personas} personas`;
  const lineas = [
    `EMERGENCIA: ${ETIQUETA_TIPO[inc.tipo]} – ${ETIQUETA_PRIORIDAD[inc.prioridad]} (severidad ${inc.severidad})`,
    `Ubicación: ${inc.lat.toFixed(5)}, ${inc.lon.toFixed(5)}`,
    `Mapa: ${enlaceMapa(inc)}`,
    `Reportada por ${personas} (${inc.num_reportes} reporte${inc.num_reportes === 1 ? '' : 's'}). Último reporte ${haceCuanto(inc.ultimo_reporte, ahora)}.${inc.con_foto ? ' Hay fotos.' : ''}`,
  ];
  const textos = descripciones(inc, reportes);
  if (textos.length) {
    lineas.push('Lo que reportan:');
    for (const t of textos) lineas.push(`- ${t}`);
  }
  lineas.push(`Ref. Kiritos: ${inc.id.slice(0, 8)}`);
  return lineas.join('\n');
}
