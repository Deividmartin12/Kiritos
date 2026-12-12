/**
 * Números de emergencia y la recomendación de cuáles llamar según la incidencia.
 *
 * Fuentes: Municipalidad Provincial de Chiclayo, INDECI, Plataforma del Estado Peruano y
 * directorios institucionales. Los números locales cambian: revisarlos con la municipalidad
 * antes de cada temporada de lluvias. Los nacionales (105, 106, 116, 115, 110, 113) son gratuitos.
 */
import type { Severidad, TipoIncidencia } from '../../types';

export type GrupoContacto = 'nacional' | 'regional' | 'salud' | 'serenazgo_distrito';

export interface Contacto {
  id: string;
  nombre: string;
  /** Como se muestra. */
  numero: string;
  /** Para el enlace `tel:` (E.164 o número corto). */
  tel: string;
  /** Si atiende por WhatsApp, el número para `wa.me` (sin `+`). */
  whatsapp?: string;
  descripcion?: string;
  grupo: GrupoContacto;
  /** Solo en `serenazgo_distrito`: centro aproximado del distrito. */
  centro?: { lat: number; lon: number };
}

// Teléfonos fijos de Lambayeque: código de área 74 (en el país se marca 074).
const fijo = (numero: string) => `+5174${numero.replace(/\D/g, '')}`;
const movil = (numero: string) => `+51${numero.replace(/\D/g, '')}`;

export const CONTACTOS: Contacto[] = [
  // ── Nacionales ─────────────────────────────────────────────────────────────
  { id: 'pnp', nombre: 'Policía Nacional', numero: '105', tel: '105', grupo: 'nacional', descripcion: 'Emergencias, rescates y seguridad.' },
  { id: 'samu', nombre: 'SAMU – Ambulancias', numero: '106', tel: '106', grupo: 'nacional', descripcion: 'Urgencias médicas y atención prehospitalaria.' },
  { id: 'bomberos', nombre: 'Bomberos', numero: '116', tel: '116', grupo: 'nacional', descripcion: 'Incendios, inundaciones, rescates y accidentes.' },
  { id: 'defensa_civil', nombre: 'Defensa Civil', numero: '115', tel: '115', grupo: 'nacional', descripcion: 'Emergencias y situaciones de riesgo por desastres.' },
  { id: 'pnp_carreteras', nombre: 'Policía de Carreteras', numero: '110', tel: '110', grupo: 'nacional', descripcion: 'Accidentes y emergencias en carreteras.' },
  { id: 'infosalud', nombre: 'Infosalud', numero: '113', tel: '113', grupo: 'nacional', descripcion: 'Orientación e información sanitaria.' },

  // ── Chiclayo y Lambayeque ──────────────────────────────────────────────────
  { id: 'cecom', nombre: 'Serenazgo Chiclayo – CECOM (24 h)', numero: '978 794 101', tel: movil('978794101'), grupo: 'regional' },
  { id: 'serenazgo_wsp', nombre: 'Serenazgo Chiclayo – WhatsApp (24 h)', numero: '946 409 816', tel: movil('946409816'), whatsapp: '51946409816', grupo: 'regional' },
  { id: 'bomberos_27', nombre: 'Bomberos Cía. N.º 27', numero: '(074) 452 997', tel: fijo('452997'), grupo: 'regional' },
  { id: 'indeci', nombre: 'INDECI Lambayeque', numero: '979 288 185', tel: movil('979288185'), grupo: 'regional' },
  { id: 'indeci_alt', nombre: 'INDECI Lambayeque (alternativo)', numero: '950 086 594', tel: movil('950086594'), grupo: 'regional' },
  { id: 'coer', nombre: 'COER Lambayeque', numero: '(074) 612 707', tel: fijo('612707'), grupo: 'regional' },
  { id: 'cruz_roja', nombre: 'Cruz Roja Chiclayo', numero: '949 011 134', tel: movil('949011134'), grupo: 'regional' },

  // ── Hospitales ─────────────────────────────────────────────────────────────
  { id: 'hosp_mercedes', nombre: 'Hospital Regional Las Mercedes', numero: '(074) 237 021', tel: fijo('237021'), grupo: 'salud' },
  { id: 'essalud_oeste', nombre: 'Policlínico Chiclayo Oeste – EsSalud', numero: '(074) 481 060', tel: fijo('481060'), grupo: 'salud' },
  { id: 'hosp_heysen', nombre: 'Hospital Luis Heysen Incháustegui', numero: '(074) 208 035', tel: fijo('208035'), grupo: 'salud' },

  // ── Serenazgo por distrito (fuera del distrito de Chiclayo) ────────────────
  // `centro`: punto aproximado de la plaza del distrito, solo para elegir el más cercano.
  { id: 'sz_jlo', nombre: 'Serenazgo José Leonardo Ortiz', numero: '974 605 950', tel: movil('974605950'), grupo: 'serenazgo_distrito', centro: { lat: -6.7531, lon: -79.8364 } },
  { id: 'sz_victoria', nombre: 'Serenazgo La Victoria', numero: '993 289 046', tel: movil('993289046'), grupo: 'serenazgo_distrito', centro: { lat: -6.7919, lon: -79.8417 } },
  { id: 'sz_pimentel', nombre: 'Serenazgo Pimentel', numero: '954 925 712', tel: movil('954925712'), grupo: 'serenazgo_distrito', centro: { lat: -6.8367, lon: -79.9342 } },
  { id: 'sz_monsefu', nombre: 'Serenazgo Monsefú', numero: '947 339 265', tel: movil('947339265'), grupo: 'serenazgo_distrito', centro: { lat: -6.8778, lon: -79.8717 } },
  { id: 'sz_reque', nombre: 'Serenazgo Reque', numero: '956 350 692', tel: movil('956350692'), grupo: 'serenazgo_distrito', centro: { lat: -6.8656, lon: -79.8189 } },
  { id: 'sz_pomalca', nombre: 'Serenazgo Pomalca', numero: '968 234 427', tel: movil('968234427'), grupo: 'serenazgo_distrito', centro: { lat: -6.7672, lon: -79.7778 } },
  { id: 'sz_tuman', nombre: 'Serenazgo Tumán', numero: '992 124 774', tel: movil('992124774'), grupo: 'serenazgo_distrito', centro: { lat: -6.7478, lon: -79.7017 } },
  { id: 'sz_cayalti', nombre: 'Serenazgo Cayaltí', numero: '900 068 307', tel: movil('900068307'), grupo: 'serenazgo_distrito', centro: { lat: -6.8925, lon: -79.5625 } },
];

export const TITULO_GRUPO: Record<GrupoContacto, string> = {
  nacional: 'Números nacionales (gratuitos)',
  regional: 'Chiclayo y Lambayeque',
  salud: 'Hospitales',
  serenazgo_distrito: 'Serenazgo por distrito',
};

const POR_ID = new Map(CONTACTOS.map((c) => [c.id, c]));
const c = (id: string): Contacto => {
  const contacto = POR_ID.get(id);
  if (!contacto) throw new Error(`Contacto desconocido: ${id}`);
  return contacto;
};

/** Plaza de Armas de Chiclayo. */
const CENTRO_CHICLAYO = { lat: -6.7714, lon: -79.8409 };
/** Más allá de esto, los números locales no sirven: solo se recomiendan los nacionales. */
const RADIO_ZONA_KM = 40;
/** Un distrito se asigna solo si su centro está más cerca que el de Chiclayo y a menos de esto. */
const RADIO_DISTRITO_KM = 8;

function distanciaKm(a: { lat: number; lon: number }, b: { lat: number; lon: number }): number {
  const rad = Math.PI / 180;
  const dLat = (b.lat - a.lat) * rad;
  const dLon = (b.lon - a.lon) * rad;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(dLon / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.sqrt(h));
}

/** Serenazgo del distrito probable. `null` si el punto está en Chiclayo (usa CECOM). */
function serenazgoDistrito(punto: { lat: number; lon: number }): Contacto | null {
  const aChiclayo = distanciaKm(punto, CENTRO_CHICLAYO);
  let mejor: Contacto | null = null;
  let mejorKm = Infinity;
  for (const contacto of CONTACTOS) {
    if (!contacto.centro) continue;
    const km = distanciaKm(punto, contacto.centro);
    if (km < mejorKm) { mejor = contacto; mejorKm = km; }
  }
  return mejor && mejorKm < aChiclayo && mejorKm <= RADIO_DISTRITO_KM ? mejor : null;
}

export interface Recomendacion {
  /** Los números para llamar ahora, del más al menos indicado. */
  principales: Contacto[];
  /** El punto está cerca de Chiclayo: aplican los números locales. */
  enZona: boolean;
  /** Serenazgo elegido por la ubicación (aproximada), si no es el de Chiclayo. */
  distrito: Contacto | null;
}

const MAX_PRINCIPALES = 5;

/**
 * Los números más útiles para una incidencia.
 *  - inundación: Bomberos y Defensa Civil primero; con riesgo alto, también ambulancia.
 *  - atoro: Serenazgo primero (la municipalidad atiende la vía), Bomberos si hay desborde.
 *  - otro: Policía, ambulancia y Bomberos.
 * Sin ubicación se asume que es en Chiclayo (la cobertura de la municipalidad).
 */
export function recomendarContactos(
  tipo: TipoIncidencia,
  severidad: Severidad = 'media',
  ubicacion?: { lat: number; lon: number } | null,
): Recomendacion {
  const enZona = !ubicacion || distanciaKm(ubicacion, CENTRO_CHICLAYO) <= RADIO_ZONA_KM;
  const distrito = enZona && ubicacion ? serenazgoDistrito(ubicacion) : null;
  const serenazgo = distrito ?? c('cecom');
  const alta = severidad === 'alta';

  let ids: Array<Contacto | string>;
  if (!enZona) {
    ids = {
      inundacion: ['bomberos', 'defensa_civil', ...(alta ? ['samu'] : []), 'pnp'],
      atoro: ['defensa_civil', 'bomberos', 'pnp'],
      otro: ['pnp', 'samu', 'bomberos', 'defensa_civil'],
    }[tipo];
  } else if (tipo === 'inundacion') {
    ids = ['bomberos', 'defensa_civil', ...(alta ? ['samu'] : []), serenazgo, 'indeci', 'coer'];
  } else if (tipo === 'atoro') {
    ids = [serenazgo, ...(distrito ? [] : ['serenazgo_wsp']), 'bomberos', ...(alta ? ['defensa_civil'] : [])];
  } else {
    ids = ['pnp', 'samu', 'bomberos', serenazgo, ...(alta ? ['hosp_mercedes'] : [])];
  }

  const principales = ids.map((x) => (typeof x === 'string' ? c(x) : x)).slice(0, MAX_PRINCIPALES);
  return { principales, enZona, distrito };
}

/** Todo el directorio por grupos, para "Ver todos los números". */
export function directorioPorGrupo(): Array<{ grupo: GrupoContacto; titulo: string; contactos: Contacto[] }> {
  return (Object.keys(TITULO_GRUPO) as GrupoContacto[]).map((grupo) => ({
    grupo,
    titulo: TITULO_GRUPO[grupo],
    contactos: CONTACTOS.filter((x) => x.grupo === grupo),
  }));
}
