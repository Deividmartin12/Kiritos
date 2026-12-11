/**
 * pines.ts — íconos SVG, colores y helpers para MapLibre.
 *
 * Sistema visual de priorización:
 *  COLOR  → prioridad (rojo=alta, naranja=media, verde=baja)
 *  TAMAÑO → escala con num_personas (más personas = pin más grande)
 *  ZONA   → círculo translúcido cuando num_personas >= 2
 *           radio crece con la cantidad; destaca áreas a atender primero
 */
import type { TipoIncidencia, PrioridadNivel } from '../../types';

// ─── Paleta ───────────────────────────────────────────────────────────────────

export const COLOR_PRIORIDAD: Record<PrioridadNivel, string> = {
  alta:  '#ef4444',
  media: '#f97316',
  baja:  '#22c55e',
};

/** RGBA string para usar directamente en MapLibre data-driven styling */
export const COLOR_PRIORIDAD_ZONA_RGBA: Record<PrioridadNivel, string> = {
  alta:  'rgba(239,68,68,0.20)',
  media: 'rgba(249,115,22,0.17)',
  baja:  'rgba(34,197,94,0.14)',
};

export const COLOR_PRIORIDAD_BORDE_RGBA: Record<PrioridadNivel, string> = {
  alta:  'rgba(239,68,68,0.60)',
  media: 'rgba(249,115,22,0.50)',
  baja:  'rgba(34,197,94,0.45)',
};

// Versiones hex para usar en CSS/inline styles (sin transparencia)
export const COLOR_PRIORIDAD_ZONA: Record<PrioridadNivel, string> = {
  alta:  'rgba(239,68,68,0.18)',
  media: 'rgba(249,115,22,0.15)',
  baja:  'rgba(34,197,94,0.12)',
};

export const COLOR_PRIORIDAD_ZONA_BORDE: Record<PrioridadNivel, string> = {
  alta:  'rgba(239,68,68,0.55)',
  media: 'rgba(249,115,22,0.45)',
  baja:  'rgba(34,197,94,0.40)',
};

// ─── Etiquetas ────────────────────────────────────────────────────────────────

export const ETIQUETA_TIPO: Record<TipoIncidencia, string> = {
  inundacion: 'Inundación',
  atoro:      'Atoro',
  otro:       'Emergencia',
};

export const ICONO_TIPO: Record<TipoIncidencia, string> = {
  inundacion: '🌊',
  atoro:      '🚧',
  otro:       '⚠️',
};

export const ETIQUETA_PRIORIDAD: Record<PrioridadNivel, string> = {
  alta:  'Prioridad alta',
  media: 'Prioridad media',
  baja:  'Prioridad baja',
};

export const ETIQUETA_ESTADO: Record<string, string> = {
  pendiente_validacion: 'Pendiente',
  validada:             'Validada',
  en_atencion:          'En atención',
  resuelta:             'Resuelta',
  descartada:           'Descartada',
};

export const COLOR_ESTADO: Record<string, string> = {
  pendiente_validacion: '#f97316',
  validada:             '#16a34a',
  en_atencion:          '#2563EB',
  resuelta:             '#6b7280',
  descartada:           '#9ca3af',
};

// ─── SVG de pines ─────────────────────────────────────────────────────────────

function svgToDataUrl(svg: string): string {
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
}

/** Pin SVG con sombra, cuerpo en color de prioridad y símbolo interior por tipo. */
export function generarSvgPin(tipo: TipoIncidencia, color: string, escala = 1): string {
  const W  = Math.round(36 * escala);
  const H  = Math.round(48 * escala);
  const cx = W / 2;
  const cy = Math.round(H * 0.36);
  const r  = Math.round(W * 0.42);

  // Símbolo interior SVG por tipo
  const simbolo: string = (() => {
    switch (tipo) {
      case 'inundacion':
        // Tres ondas de agua centradas
        return [
          `<path d="M${cx-9} ${cy-1} Q${cx-5} ${cy-6} ${cx} ${cy-1} Q${cx+5} ${cy+4} ${cx+9} ${cy-1}" stroke="white" stroke-width="2" fill="none" stroke-linecap="round"/>`,
          `<path d="M${cx-7} ${cy+5} Q${cx-3} ${cy+0} ${cx+1} ${cy+5} Q${cx+5} ${cy+10} ${cx+8} ${cy+5}" stroke="white" stroke-width="1.6" fill="none" stroke-linecap="round" opacity="0.7"/>`,
        ].join('');
      case 'atoro':
        // Triángulo de advertencia con «!»
        return [
          `<polygon points="${cx},${cy-9} ${cx-9},${cy+7} ${cx+9},${cy+7}" fill="none" stroke="white" stroke-width="2" stroke-linejoin="round"/>`,
          `<text x="${cx}" y="${cy+6}" text-anchor="middle" font-size="${Math.round(9*escala)}" font-weight="900" fill="white" font-family="system-ui">!</text>`,
        ].join('');
      default:
        // Cruz sanitaria
        return [
          `<rect x="${cx-7}" y="${cy-2}" width="14" height="4" rx="2" fill="white"/>`,
          `<rect x="${cx-2}" y="${cy-7}" width="4" height="14" rx="2" fill="white"/>`,
        ].join('');
    }
  })();

  return `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">
  <defs>
    <filter id="sh" x="-30%" y="-20%" width="160%" height="150%">
      <feDropShadow dx="0" dy="2" stdDeviation="2.5" flood-color="rgba(0,0,0,0.35)"/>
    </filter>
    <radialGradient id="gl" cx="40%" cy="35%" r="55%">
      <stop offset="0%" stop-color="rgba(255,255,255,0.35)"/>
      <stop offset="100%" stop-color="rgba(255,255,255,0)"/>
    </radialGradient>
  </defs>
  <!-- Punta inferior del pin -->
  <path d="M${cx} ${H-2} L${cx-r*0.4} ${cy+r*0.85} A${r} ${r} 0 1 1 ${cx+r*0.4} ${cy+r*0.85} Z"
        fill="${color}" filter="url(#sh)"/>
  <!-- Círculo del pin -->
  <circle cx="${cx}" cy="${cy}" r="${r}" fill="${color}" filter="url(#sh)"/>
  <!-- Brillo -->
  <circle cx="${cx}" cy="${cy}" r="${r}" fill="url(#gl)"/>
  <!-- Símbolo -->
  ${simbolo}
</svg>`;
}

// ─── Buckets de tamaño ────────────────────────────────────────────────────────

export type BucketTamaño = 'pequeño' | 'mediano' | 'grande' | 'critico';

export function bucketPersonas(n: number): BucketTamaño {
  if (n >= 10) return 'critico';
  if (n >= 5)  return 'grande';
  if (n >= 2)  return 'mediano';
  return 'pequeño';
}

const ESCALA_BUCKET: Record<BucketTamaño, number> = {
  pequeño: 0.85,
  mediano: 1.00,
  grande:  1.20,
  critico: 1.45,
};

const N_BUCKET: Record<BucketTamaño, number> = {
  pequeño: 1, mediano: 3, grande: 7, critico: 12,
};

export function dataUrlPin(tipo: TipoIncidencia, prioridad: PrioridadNivel, numPersonas = 1): string {
  const bucket = bucketPersonas(numPersonas);
  const escala = ESCALA_BUCKET[bucket];
  return svgToDataUrl(generarSvgPin(tipo, COLOR_PRIORIDAD[prioridad], escala));
}

export function claveImagenPin(tipo: TipoIncidencia, prioridad: PrioridadNivel, bucket: BucketTamaño): string {
  return `pin-${tipo}-${prioridad}-${bucket}`;
}

/** Todos los pines a pre-cargar al iniciar el mapa */
export function todasLasClavesPines(): Array<{ clave: string; tipo: TipoIncidencia; prioridad: PrioridadNivel; bucket: BucketTamaño }> {
  const tipos:      TipoIncidencia[] = ['inundacion', 'atoro', 'otro'];
  const prioridades: PrioridadNivel[] = ['alta', 'media', 'baja'];
  const buckets:    BucketTamaño[]   = ['pequeño', 'mediano', 'grande', 'critico'];
  const result = [];
  for (const tipo of tipos)
    for (const prioridad of prioridades)
      for (const bucket of buckets)
        result.push({ clave: claveImagenPin(tipo, prioridad, bucket), tipo, prioridad, bucket });
  return result;
}

/** Radio de zona de impacto en metros según bucket */
export const RADIO_ZONA_M: Record<BucketTamaño, number> = {
  pequeño: 0,      // sin zona para reportes únicos
  mediano: 120,
  grande:  200,
  critico: 320,
};

export { N_BUCKET };
