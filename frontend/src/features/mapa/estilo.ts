import { setWorkerUrl } from 'maplibre-gl';

// El worker se sirve desde public/maplibre/ (ver scripts/copiar-worker-maplibre.mjs).
setWorkerUrl(`${import.meta.env.BASE_URL}maplibre/maplibre-gl-worker.mjs`);

/**
 * Estilo del mapa (MapLibre). Por defecto usa OpenFreeMap: teselas vectoriales gratuitas, sin
 * clave y sin los servidores de teselas de OpenStreetMap. Para usar otro proveedor (por ejemplo
 * Amazon Location Service) pon la URL de su estilo en VITE_MAP_STYLE_URL y, si sus mapas usan
 * otra tipografía, el nombre de la fuente en VITE_MAP_FONT.
 */
export const ESTILO_MAPA: string =
  (import.meta.env.VITE_MAP_STYLE_URL as string | undefined) || 'https://tiles.openfreemap.org/styles/liberty';

/** Fuente de las etiquetas que se dibujan encima del mapa (debe existir en el estilo elegido). */
export const FUENTE_ETIQUETAS: string =
  (import.meta.env.VITE_MAP_FONT as string | undefined) || 'Noto Sans Bold';
