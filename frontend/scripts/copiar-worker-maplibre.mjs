// MapLibre GL 6 carga su worker desde archivos propios. Se copian a public/maplibre/ para que
// Vite los sirva tal cual (en desarrollo y en el build). Los archivos copiados no se versionan.
import { copyFileSync, mkdirSync } from 'node:fs';

const origen = new URL('../node_modules/maplibre-gl/dist/', import.meta.url);
const destino = new URL('../public/maplibre/', import.meta.url);
mkdirSync(destino, { recursive: true });
for (const archivo of ['maplibre-gl-worker.mjs', 'maplibre-gl-shared.mjs']) {
  copyFileSync(new URL(archivo, origen), new URL(archivo, destino));
}
