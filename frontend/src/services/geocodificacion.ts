/**
 * geocodificacion.ts — Geocodificación con Nominatim (OpenStreetMap).
 *
 * Solo para modo simulado/demo. En producción la geocodificación la hace la
 * Lambda con Amazon Location Service.
 *
 * Respeta el límite de Nominatim (~1 consulta por segundo) con una cola simple.
 * Nunca lanza: ante cualquier error devuelve undefined.
 */

// ─── Cola de 1 req/s ─────────────────────────────────────────────────────────

const INTERVALO_MS = 1100; // margen holgado sobre el límite de 1 req/s
let ultimaConsulta = 0;

function esperarCola(): Promise<void> {
  const ahora = Date.now();
  const espera = Math.max(0, ultimaConsulta + INTERVALO_MS - ahora);
  ultimaConsulta = ahora + espera;
  if (espera === 0) return Promise.resolve();
  return new Promise(r => setTimeout(r, espera));
}

// ─── Helper de fetch con timeout ─────────────────────────────────────────────

async function fetchConTimeout(url: string, tiempoMaxMs: number): Promise<Response> {
  const ctrl = new AbortController();
  const id   = setTimeout(() => ctrl.abort(), tiempoMaxMs);
  try {
    return await fetch(url, { signal: ctrl.signal, headers: { 'Accept-Language': 'es' } });
  } finally {
    clearTimeout(id);
  }
}

// ─── Tipos de respuesta Nominatim ─────────────────────────────────────────────

interface NominatimReverseResult {
  display_name?: string;
  name?: string;
  address?: {
    road?: string;
    pedestrian?: string;
    house_number?: string;
    neighbourhood?: string;
    suburb?: string;
    city_district?: string;
    town?: string;
    city?: string;
    state?: string;
  };
}

interface NominatimSearchResult {
  lat: string;
  lon: string;
  display_name?: string;
}

// ─── Armar etiqueta desde la respuesta reverse ───────────────────────────────

function armarEtiqueta(res: NominatimReverseResult): string | undefined {
  const addr = res.address;
  if (!addr) return res.display_name?.split(',').slice(0, 3).join(',').trim();

  const partes: string[] = [];

  // Nombre del lugar (p.ej. nombre de un hospital o parque)
  if (res.name) partes.push(res.name);

  // Calle (y número si existe)
  const calle = addr.road ?? addr.pedestrian;
  if (calle) {
    const conNum = addr.house_number ? `${calle} ${addr.house_number}` : calle;
    if (!partes.includes(conNum)) partes.push(conNum);
  }

  // Barrio / urbanización
  const barrio = addr.neighbourhood ?? addr.suburb ?? addr.city_district;
  if (barrio && !partes.includes(barrio)) partes.push(barrio);

  // Ciudad / distrito
  const ciudad = addr.town ?? addr.city;
  if (ciudad && !partes.includes(ciudad)) partes.push(ciudad);

  if (partes.length > 0) return partes.join(', ');

  // Fallback al display_name abreviado
  return res.display_name?.split(',').slice(0, 3).join(',').trim();
}

// ─── Geocodificación inversa (coordenadas → dirección) ───────────────────────

export async function direccionDesdeCoordenadas(
  lat: number,
  lng: number,
  tiempoMaxMs = 4000,
): Promise<string | undefined> {
  try {
    await esperarCola();
    const url =
      `https://nominatim.openstreetmap.org/reverse` +
      `?format=jsonv2&zoom=18&addressdetails=1&accept-language=es` +
      `&lat=${lat}&lon=${lng}`;
    const resp = await fetchConTimeout(url, tiempoMaxMs);
    if (!resp.ok) return undefined;
    const data: NominatimReverseResult = await resp.json() as NominatimReverseResult;
    return armarEtiqueta(data);
  } catch {
    return undefined;
  }
}

// ─── Geocodificación directa (texto → coordenadas) ───────────────────────────

export async function coordenadasDesdeDireccion(
  texto: string,
  sesgo?: { lat: number; lng: number },
  tiempoMaxMs = 4000,
): Promise<{ lat: number; lng: number; etiqueta?: string } | undefined> {
  try {
    await esperarCola();
    const params = new URLSearchParams({
      q:            texto,
      format:       'jsonv2',
      countrycodes: 'pe',
      limit:        '1',
      addressdetails: '1',
      'accept-language': 'es',
    });
    // Sesgo de posición (el parámetro viewbox aproxima, no filtra estrictamente)
    if (sesgo) {
      const delta = 0.5; // ≈ 55 km
      params.set('viewbox', `${sesgo.lng - delta},${sesgo.lat + delta},${sesgo.lng + delta},${sesgo.lat - delta}`);
      params.set('bounded', '0');
    }
    const url = `https://nominatim.openstreetmap.org/search?${params.toString()}`;
    const resp = await fetchConTimeout(url, tiempoMaxMs);
    if (!resp.ok) return undefined;
    const resultados: NominatimSearchResult[] = await resp.json() as NominatimSearchResult[];
    if (!resultados.length) return undefined;
    const r = resultados[0];
    return {
      lat:     parseFloat(r.lat),
      lng:     parseFloat(r.lon),
      etiqueta: r.display_name?.split(',').slice(0, 3).join(',').trim(),
    };
  } catch {
    return undefined;
  }
}

// ─── Varias coincidencias (para elegir en una lista) ─────────────────────────
export async function buscarDirecciones(
  texto: string,
  sesgo?: { lat: number; lng: number },
  limite = 5,
  tiempoMaxMs = 4000,
): Promise<{ lat: number; lng: number; etiqueta: string }[]> {
  try {
    await esperarCola();
    const params = new URLSearchParams({
      q: texto, format: 'jsonv2', countrycodes: 'pe', limit: String(limite),
      addressdetails: '1', 'accept-language': 'es',
    });
    if (sesgo) {
      const delta = 0.3;
      params.set('viewbox', `${sesgo.lng - delta},${sesgo.lat + delta},${sesgo.lng + delta},${sesgo.lat - delta}`);
      params.set('bounded', '0');
    }
    const resp = await fetchConTimeout(`https://nominatim.openstreetmap.org/search?${params.toString()}`, tiempoMaxMs);
    if (!resp.ok) return [];
    const datos = await resp.json() as NominatimSearchResult[];
    return datos.map((r) => ({
      lat: parseFloat(r.lat),
      lng: parseFloat(r.lon),
      etiqueta: r.display_name?.split(',').slice(0, 3).join(',').trim() ?? texto,
    }));
  } catch {
    return [];
  }
}
