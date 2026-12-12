/**
 * Preparación y subida de la foto. El servidor entrega una URL de subida con campos
 * (POST multipart, S3 en AWS o /subir en local). El archivo va al final del formulario.
 * Sin importar config para poder probarse en Node.
 */

export const LADO_MAX = 1600;
export const CALIDAD_JPEG = 0.82;

export function dataUrlABlob(dataUrl: string): Blob {
  const coma = dataUrl.indexOf(',');
  const cabecera = dataUrl.slice(0, coma);
  const tipo = /^data:([^;,]+)/.exec(cabecera)?.[1] ?? 'application/octet-stream';
  const binario = atob(dataUrl.slice(coma + 1));
  const bytes = new Uint8Array(binario.length);
  for (let i = 0; i < binario.length; i++) bytes[i] = binario.charCodeAt(i);
  return new Blob([bytes], { type: tipo });
}

/** Reduce y recodifica a JPEG. Si el navegador no puede, devuelve el original. */
export async function comprimirFoto(blob: Blob): Promise<Blob> {
  try {
    const bmp = await createImageBitmap(blob);
    const escala = Math.min(1, LADO_MAX / Math.max(bmp.width, bmp.height));
    const lienzo = document.createElement('canvas');
    lienzo.width = Math.max(1, Math.round(bmp.width * escala));
    lienzo.height = Math.max(1, Math.round(bmp.height * escala));
    const ctx = lienzo.getContext('2d');
    if (!ctx) return blob;
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, lienzo.width, lienzo.height);
    ctx.drawImage(bmp, 0, 0, lienzo.width, lienzo.height);
    bmp.close();
    const salida = await new Promise<Blob | null>((ok) => lienzo.toBlob(ok, 'image/jpeg', CALIDAD_JPEG));
    return salida ?? blob;
  } catch {
    return blob;
  }
}

export interface UrlSubida {
  url: string;
  campos: Record<string, string>;
  max_bytes?: number;
}

/** Sube el archivo; lanza Error si el destino lo rechaza. */
export async function subirAS3(destino: UrlSubida, archivo: Blob): Promise<void> {
  if (destino.max_bytes !== undefined && archivo.size > destino.max_bytes) {
    throw new Error('La foto supera el tamaño permitido.');
  }
  const form = new FormData();
  for (const [k, v] of Object.entries(destino.campos)) form.append(k, v);
  form.append('file', archivo, 'foto');
  const r = await fetch(destino.url, { method: 'POST', body: form });
  if (!r.ok) throw new Error(`La subida de la foto fue rechazada (${r.status}).`);
}
