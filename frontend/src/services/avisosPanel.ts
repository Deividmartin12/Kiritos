/**
 * Avisos en vivo al panel (contracts/mensajes-chat.md, "Avisos al panel").
 * Usa el mismo WebSocket del chat (VITE_WS_URL) abierto con `?canal=panel`.
 * Reconecta solo: API Gateway cierra el socket tras 10 min sin tráfico o 2 h en total.
 */
import { config, hayCognito } from '../config';
import type { Incidencia } from '../types';
import { leerToken } from './cognito';

export type MotivoAviso = 'nueva' | 'reporte' | 'cambio';

export interface AvisoIncidencia {
  tipo: 'incidencia';
  motivo: MotivoAviso;
  incidencia: Incidencia;
}

export type EstadoAvisos = 'conectando' | 'en_vivo' | 'reconectando';

export const hayAvisos = Boolean(config.wsUrl);

interface Opciones {
  onAviso: (aviso: AvisoIncidencia) => void;
  /** `reconexion` es true desde la segunda conexión: conviene recargar la lista. */
  onConectado?: (reconexion: boolean) => void;
  onEstado?: (estado: EstadoAvisos) => void;
}

const ESPERA_MIN_MS = 1_000;
const ESPERA_MAX_MS = 30_000;

function esAviso(dato: unknown): dato is AvisoIncidencia {
  const d = dato as Partial<AvisoIncidencia> | null;
  return !!d && d.tipo === 'incidencia' && typeof d.motivo === 'string'
    && !!d.incidencia && typeof d.incidencia.id === 'string';
}

async function urlPanel(): Promise<string> {
  const url = new URL(config.wsUrl);
  url.searchParams.set('canal', 'panel');
  // El navegador no permite cabeceras en un WebSocket: el authorizer lee el token de la URL.
  if (hayCognito) {
    const token = await leerToken();
    if (!token) throw new Error('Sin sesión');
    url.searchParams.set('token', token);
  }
  return url.toString();
}

/** Abre el canal del panel y devuelve una función para cerrarlo. */
export function conectarAvisosPanel({ onAviso, onConectado, onEstado }: Opciones): () => void {
  let socket: WebSocket | null = null;
  let temporizador: ReturnType<typeof setTimeout> | undefined;
  let espera = ESPERA_MIN_MS;
  let conexiones = 0;
  let cerrado = false;

  function programar() {
    if (cerrado) return;
    onEstado?.('reconectando');
    temporizador = setTimeout(() => void abrir(), espera);
    espera = Math.min(espera * 2, ESPERA_MAX_MS);
  }

  async function abrir() {
    if (cerrado) return;
    let url: string;
    try {
      url = await urlPanel(); // Token fresco en cada intento (Amplify lo renueva)
    } catch {
      programar();
      return;
    }
    if (cerrado) return;
    const ws = new WebSocket(url);
    socket = ws;
    ws.onopen = () => {
      espera = ESPERA_MIN_MS;
      onEstado?.('en_vivo');
      onConectado?.(conexiones++ > 0);
    };
    ws.onmessage = (e) => {
      try {
        const dato: unknown = JSON.parse(String(e.data));
        if (esAviso(dato)) onAviso(dato);
      } catch {
        /* mensaje que no es JSON: se ignora */
      }
    };
    ws.onclose = () => {
      if (socket === ws) socket = null;
      programar();
    };
  }

  onEstado?.('conectando');
  void abrir();

  return () => {
    cerrado = true;
    clearTimeout(temporizador);
    socket?.close();
    socket = null;
  };
}
