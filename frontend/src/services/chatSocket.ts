/**
 * Cliente WebSocket del chat. Implementa el contrato de contracts/mensajes-chat.md.
 * No importa config ni import.meta.env para poder ejecutarse también en Node (pruebas).
 */

// ─── Mensajes cliente → servidor ─────────────────────────────────────────────
export type MensajeCliente =
  | { tipo: 'texto'; texto: string }
  | { tipo: 'ubicacion'; lat: number; lon: number; origen: 'gps' | 'mapa' }
  | { tipo: 'accion'; valor: string }
  | { tipo: 'pedir_url_foto'; content_type: 'image/jpeg' | 'image/png' }
  | { tipo: 'foto_subida'; foto_key: string }
  | { tipo: 'reanudar' };

// ─── Mensajes servidor → cliente ─────────────────────────────────────────────
export interface OpcionServidor { valor: string; etiqueta: string }

export type MensajeServidor =
  | { tipo: 'bot'; texto: string; paso?: string; opciones?: OpcionServidor[] }
  | { tipo: 'pedir_ubicacion'; texto: string; permite_mapa?: boolean }
  | { tipo: 'url_subida'; url: string; campos: Record<string, string>; foto_key: string; content_type: string; expira_en?: number; max_bytes?: number }
  | { tipo: 'resumen'; texto: string; opciones?: OpcionServidor[] }
  | {
      tipo: 'guardado'; texto: string; incidencia_id?: string; estado?: string;
      tipo_incidencia?: 'inundacion' | 'atoro' | 'otro'; severidad?: 'baja' | 'media' | 'alta';
    }
  | { tipo: 'error'; codigo: string; texto: string };

export type EstadoConexion = 'conectando' | 'conectado' | 'reconectando' | 'cerrado';

export interface OpcionesSocket {
  url: string;
  onMensaje: (m: MensajeServidor) => void;
  onEstado?: (e: EstadoConexion) => void;
  /** Se envía al abrir cada conexión (por defecto `reanudar`). */
  alAbrir?: MensajeCliente | null;
  /** Para pruebas: implementación de WebSocket y temporizador de espera. */
  crearSocket?: (url: string) => WebSocket;
  esperaMaxMs?: number;
}

const TIPOS_SERVIDOR = new Set(['bot', 'pedir_ubicacion', 'url_subida', 'resumen', 'guardado', 'error']);

/** Interpreta una trama; devuelve null si no cumple el contrato. */
export function interpretarMensaje(datos: unknown): MensajeServidor | null {
  if (typeof datos !== 'string') return null;
  try {
    const m: unknown = JSON.parse(datos);
    if (m && typeof m === 'object' && TIPOS_SERVIDOR.has((m as { tipo?: string }).tipo ?? '')) {
      return m as MensajeServidor;
    }
  } catch {
    // trama no JSON: se ignora
  }
  return null;
}

/**
 * URL del chat ciudadano. En AWS el autorizador exige `canal=chat` y, para un invitado, su id
 * (`invitado`, 16 a 64 caracteres: letras, números, `-` y `_`; ver backend/functions/autorizador_ws).
 * Contra el servidor local (dev_chat.py) se añade además `identidad` y `tipo`.
 */
export function urlConIdentidad(base: string, identidad: string, tipo: 'cuenta' | 'invitado' = 'invitado'): string {
  const u = new URL(base);
  u.searchParams.set('canal', 'chat');
  u.searchParams.set('invitado', identidad);
  if (u.hostname === 'localhost' || u.hostname === '127.0.0.1') {
    u.searchParams.set('identidad', identidad);
    u.searchParams.set('tipo', tipo);
  } else {
    u.searchParams.set('invitado', identidad);
  }
  return u.toString();
}

export class ChatSocket {
  private ws: WebSocket | null = null;
  private intentos = 0;
  private temporizador: ReturnType<typeof setTimeout> | null = null;
  private detenido = true;
  private readonly opc: OpcionesSocket;

  constructor(opc: OpcionesSocket) {
    this.opc = opc;
  }

  conectar(): void {
    if (!this.detenido) return;
    this.detenido = false;
    this.abrir();
  }

  cerrar(): void {
    this.detenido = true;
    if (this.temporizador) clearTimeout(this.temporizador);
    this.temporizador = null;
    const ws = this.ws;
    this.ws = null;
    ws?.close();
    this.opc.onEstado?.('cerrado');
  }

  /** Devuelve false si no hay conexión abierta (el mensaje no se envió). */
  enviar(m: MensajeCliente): boolean {
    if (!this.ws || this.ws.readyState !== 1) return false;
    this.ws.send(JSON.stringify(m));
    return true;
  }

  get abierto(): boolean {
    return this.ws?.readyState === 1;
  }

  private abrir(): void {
    this.opc.onEstado?.(this.intentos === 0 ? 'conectando' : 'reconectando');
    const ws = (this.opc.crearSocket ?? ((u) => new WebSocket(u)))(this.opc.url);
    this.ws = ws;
    ws.onopen = () => {
      if (this.ws !== ws) return;
      this.intentos = 0;
      this.opc.onEstado?.('conectado');
      const inicial = this.opc.alAbrir === undefined ? { tipo: 'reanudar' as const } : this.opc.alAbrir;
      if (inicial) this.enviar(inicial);
    };
    ws.onmessage = (ev) => {
      if (this.ws !== ws) return;
      const m = interpretarMensaje(ev.data);
      if (m) this.opc.onMensaje(m);
    };
    ws.onclose = () => {
      if (this.ws !== ws || this.detenido) return;
      this.ws = null;
      this.reintentar();
    };
    ws.onerror = () => {
      // el navegador dispara onclose a continuación; allí se reintenta
    };
  }

  private reintentar(): void {
    this.intentos += 1;
    this.opc.onEstado?.('reconectando');
    const tope = this.opc.esperaMaxMs ?? 15000;
    const espera = Math.min(tope, 500 * 2 ** (this.intentos - 1)) * (0.75 + Math.random() * 0.5);
    this.temporizador = setTimeout(() => {
      this.temporizador = null;
      if (!this.detenido) this.abrir();
    }, espera);
  }
}
