/** Cálculos del dashboard. Funciones puras: reciben las incidencias y la hora actual. */
import type { Incidencia, PrioridadNivel, TipoIncidencia } from '../../types';

export const TIPOS: TipoIncidencia[] = ['inundacion', 'atoro', 'otro'];
export const PRIORIDADES: PrioridadNivel[] = ['alta', 'media', 'baja'];

const MIN = 60_000;
const ORDEN_PRIORIDAD: Record<PrioridadNivel, number> = { alta: 0, media: 1, baja: 2 };

export function pct(parte: number, total: number): number {
  return total > 0 ? Math.round((parte / total) * 100) : 0;
}

/** "12 min", "3 h 20 min", "2 d" a partir de minutos. */
export function minutosATexto(minutos: number): string {
  const m = Math.max(0, Math.floor(minutos));
  if (m < 1) return 'menos de 1 min';
  if (m < 60) return `${m} min`;
  const h = Math.floor(m / 60);
  if (h < 24) return m % 60 ? `${h} h ${m % 60} min` : `${h} h`;
  return `${Math.floor(h / 24)} d`;
}

/** Tiempo transcurrido desde `desdeIso` hasta `ahora`. */
export function duracion(desdeIso: string, ahora: number): string {
  return minutosATexto((ahora - new Date(desdeIso).getTime()) / MIN);
}

// ─── Serie de tiempo ──────────────────────────────────────────────────────────

export type Rango = '6h' | '24h' | '7d';

export const RANGOS: Record<Rango, { etiqueta: string; horas: number; pasoMin: number }> = {
  '6h': { etiqueta: '6 h', horas: 6, pasoMin: 30 },
  '24h': { etiqueta: '24 h', horas: 24, pasoMin: 120 },
  '7d': { etiqueta: '7 días', horas: 168, pasoMin: 1440 },
};

export interface PuntoSerie {
  inicio: number;
  etiqueta: string;
  valor: number;
}

/** Incidencias nuevas (por fecha de creación) agrupadas en intervalos iguales hasta `ahora`. */
export function serieNuevas(incidencias: Incidencia[], rango: Rango, ahora: number): PuntoSerie[] {
  const { horas, pasoMin } = RANGOS[rango];
  const paso = pasoMin * MIN;
  const n = Math.round((horas * 60) / pasoMin);
  const inicio = ahora - n * paso;
  const puntos: PuntoSerie[] = Array.from({ length: n }, (_, i) => {
    const t = inicio + i * paso;
    const f = new Date(t);
    const etiqueta = rango === '7d'
      ? f.toLocaleDateString('es-PE', { weekday: 'short' })
      : f.toLocaleTimeString('es-PE', { hour: '2-digit', minute: '2-digit', hour12: false });
    return { inicio: t, etiqueta, valor: 0 };
  });
  for (const inc of incidencias) {
    const i = Math.floor((new Date(inc.creada).getTime() - inicio) / paso);
    if (i >= 0 && i < n) puntos[i].valor += 1;
  }
  return puntos;
}

// ─── Indicadores ──────────────────────────────────────────────────────────────

export interface Resumen {
  total: number;
  nuevasUltimaHora: number;
  alta: number;
  pendientes: number;
  atendidas: number;
  porMunicipalidad: number;
  porTerceros: number;
  /** Minutos promedio entre la creación y el registro de la atención (null si no hay datos). */
  minutosAtencion: number | null;
  altaPendientes: Incidencia[];
  pendienteMasAntigua: Incidencia | null;
  personas: number;
  reportes: number;
  confirmadas: number; // reportadas por 2 o más personas distintas
  conFoto: number;
  porTipo: Record<TipoIncidencia, number>;
  porPrioridad: Record<PrioridadNivel, number>;
  matriz: Record<TipoIncidencia, Record<PrioridadNivel, number>>;
}

export function resumir(incidencias: Incidencia[], ahora: number): Resumen {
  const vacio = () => ({ alta: 0, media: 0, baja: 0 });
  const r: Resumen = {
    total: incidencias.length,
    nuevasUltimaHora: 0,
    alta: 0,
    pendientes: 0,
    atendidas: 0,
    porMunicipalidad: 0,
    porTerceros: 0,
    minutosAtencion: null,
    altaPendientes: [],
    pendienteMasAntigua: null,
    personas: 0,
    reportes: 0,
    confirmadas: 0,
    conFoto: 0,
    porTipo: { inundacion: 0, atoro: 0, otro: 0 },
    porPrioridad: vacio(),
    matriz: { inundacion: vacio(), atoro: vacio(), otro: vacio() },
  };
  let sumaMin = 0;
  let conTiempo = 0;
  for (const i of incidencias) {
    if (ahora - new Date(i.creada).getTime() <= 60 * MIN) r.nuevasUltimaHora += 1;
    if (i.prioridad === 'alta') r.alta += 1;
    if (i.estado === 'pendiente') {
      r.pendientes += 1;
      if (i.prioridad === 'alta') r.altaPendientes.push(i);
      if (!r.pendienteMasAntigua || i.creada < r.pendienteMasAntigua.creada) r.pendienteMasAntigua = i;
    } else {
      r.atendidas += 1;
      if (i.atencion?.responsable === 'tercero') r.porTerceros += 1;
      else if (i.atencion) r.porMunicipalidad += 1;
      if (i.atencion?.fecha) {
        const min = (new Date(i.atencion.fecha).getTime() - new Date(i.creada).getTime()) / MIN;
        if (min >= 0) { sumaMin += min; conTiempo += 1; }
      }
    }
    r.personas += i.num_personas;
    r.reportes += i.num_reportes;
    if (i.num_personas >= 2) r.confirmadas += 1;
    if (i.con_foto) r.conFoto += 1;
    r.porTipo[i.tipo] += 1;
    r.porPrioridad[i.prioridad] += 1;
    r.matriz[i.tipo][i.prioridad] += 1;
  }
  r.minutosAtencion = conTiempo ? Math.round(sumaMin / conTiempo) : null;
  r.altaPendientes.sort((a, b) => a.creada.localeCompare(b.creada));
  return r;
}

/** Pendientes primero por prioridad y luego por antigüedad (la que más espera, arriba). */
export function requierenAtencion(incidencias: Incidencia[], limite = 6): Incidencia[] {
  return incidencias
    .filter((i) => i.estado === 'pendiente')
    .sort((a, b) => ORDEN_PRIORIDAD[a.prioridad] - ORDEN_PRIORIDAD[b.prioridad] || a.creada.localeCompare(b.creada))
    .slice(0, limite);
}

// ─── Zonas ────────────────────────────────────────────────────────────────────

export interface Zona {
  sector: string;
  incidencias: number;
  personas: number;
  prioridad: PrioridadNivel;
}

/**
 * Agrupa por los 5 primeros caracteres del geohash (celdas de ~5 km x 5 km) y ordena por
 * personas que reportaron. Con la precisión completa (7) casi cada incidencia sería su propia zona.
 */
export function zonasPrincipales(incidencias: Incidencia[], limite = 5): Zona[] {
  const zonas = new Map<string, Zona>();
  for (const i of incidencias) {
    const sector = i.geohash.slice(0, 5);
    const z = zonas.get(sector) ?? { sector, incidencias: 0, personas: 0, prioridad: 'baja' as PrioridadNivel };
    z.incidencias += 1;
    z.personas += i.num_personas;
    if (ORDEN_PRIORIDAD[i.prioridad] < ORDEN_PRIORIDAD[z.prioridad]) z.prioridad = i.prioridad;
    zonas.set(sector, z);
  }
  return [...zonas.values()].sort((a, b) => b.personas - a.personas).slice(0, limite);
}
