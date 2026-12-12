/**
 * useChatBackend — chat real: el servidor lleva la conversación (WebSocket) y
 * el navegador solo muestra mensajes, envía lo que escribe el ciudadano y sube la foto.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { config } from '../../config';
import {
  ChatSocket,
  urlConIdentidad,
  type EstadoConexion,
  type MensajeCliente,
  type MensajeServidor,
} from '../../services/chatSocket';
import { comprimirFoto, dataUrlABlob, subirAS3, type UrlSubida } from '../../services/subidaFoto';
import type { MensajeChat } from '../../types';
import type { ChatApi, UseChatEntrada } from './useChat';

const CLAVE_IDENTIDAD = 'kiritos_identidad';
const PASOS_CON_FOTO = new Set(['foto', 'clasificando', 'cercanos', 'confirmacion']);
const ESPERA_URL_FOTO_MS = 10000;

/** Identidad estable del navegador; solo la usa el servidor local (en AWS la fija el authorizer). */
function identidadLocal(): string {
  try {
    let id = localStorage.getItem(CLAVE_IDENTIDAD);
    if (!id) {
      id = `web-${crypto.randomUUID()}`;
      localStorage.setItem(CLAVE_IDENTIDAD, id);
    }
    return id;
  } catch {
    return `web-${crypto.randomUUID()}`;
  }
}

function nuevo(remitente: MensajeChat['remitente'], campos: Partial<MensajeChat>): MensajeChat {
  return { id: crypto.randomUUID(), remitente, timestamp: new Date(), ...campos };
}

export function useChatBackend({ activo = true, onUbicacionCompartida }: UseChatEntrada): ChatApi {
  const [mensajes, setMensajes] = useState<MensajeChat[]>([]);
  const [esperando, setEsperando] = useState(false);
  const [conexion, setConexion] = useState<EstadoConexion>('cerrado');
  // El chat necesita la ubicación antes de la primera palabra: hasta entonces no se muestra lo
  // que diga el servidor (su saludo y su pregunta de ubicación) y la pantalla pide el punto.
  const [ubicacionLista, setUbicacionLista] = useState(false);
  const listaRef = useRef(false);
  const ubicacionPendiente = useRef<{ lat: number; lon: number; origen: 'gps' | 'mapa' } | null>(null);
  // Última ubicación que dio la persona. Si el servidor empieza una conversación nueva (cancelar,
  // reporte guardado, conversación vencida) y la vuelve a pedir, se le reenvía sin preguntar otra vez.
  const ultimaUbicacion = useRef<{ lat: number; lon: number; origen: 'gps' | 'mapa' } | null>(null);
  const reenviada = useRef(false);
  const reinicioEnviado = useRef(false);
  const socketRef = useRef<ChatSocket | null>(null);
  const pasoRef = useRef('inicio');
  const urlFotoRef = useRef<{ ok: (u: UrlSubida & { foto_key: string }) => void; fallo: (e: Error) => void } | null>(null);
  // Último punto enviado: elige el serenazgo del distrito al sugerir números de emergencia.
  const puntoRef = useRef<{ lat: number; lon: number } | null>(null);
  const cbUbicacion = useRef(onUbicacionCompartida);
  useEffect(() => { cbUbicacion.current = onUbicacionCompartida; });

  const agregar = useCallback((m: MensajeChat) => setMensajes((prev) => [...prev, m]), []);

  const alRecibir = useCallback((m: MensajeServidor) => {
    if (m.tipo === 'url_subida') {
      urlFotoRef.current?.ok(m);
      urlFotoRef.current = null;
      return;
    }
    if (m.tipo === 'error' && urlFotoRef.current) {
      // El servidor rechazó la petición de subida: se informa una sola vez, en subirFoto.
      urlFotoRef.current.fallo(new Error(m.texto));
      urlFotoRef.current = null;
      setEsperando(false);
      return;
    }
    if (!listaRef.current && m.tipo !== 'error') return;
    if (m.tipo === 'error' && m.codigo === 'ubicacion_invalida') ultimaUbicacion.current = null;
    if (m.tipo === 'pedir_ubicacion' && ultimaUbicacion.current && !reenviada.current) {
      // La ubicación ya se pidió antes del chat: se reenvía en silencio (una vez por pedido) y la
      // persona puede seguir con su descripción o con la calle donde ocurre el problema.
      reenviada.current = true;
      if (socketRef.current?.enviar({ tipo: 'ubicacion', ...ultimaUbicacion.current })) return;
    }
    if (m.tipo !== 'pedir_ubicacion' && m.tipo !== 'error') reenviada.current = false;
    setEsperando(false);
    let msg: MensajeChat;
    switch (m.tipo) {
      case 'bot':
        pasoRef.current = m.paso ?? pasoRef.current;
        msg = nuevo('kiritos', { texto: m.texto, opciones: m.opciones?.length ? m.opciones : undefined });
        break;
      case 'pedir_ubicacion':
        pasoRef.current = 'ubicacion';
        msg = nuevo('kiritos', { texto: m.texto, pideUbicacion: true, permiteMapa: m.permite_mapa });
        break;
      case 'resumen':
        pasoRef.current = 'confirmacion';
        msg = nuevo('kiritos', { texto: m.texto, opciones: m.opciones, tono: 'resumen' });
        break;
      case 'guardado':
        pasoRef.current = 'inicio';
        msg = nuevo('kiritos', {
          texto: m.texto,
          tono: 'exito',
          // Un servidor anterior no manda la clasificación: se sugieren los números generales.
          contactos: {
            tipo: m.tipo_incidencia ?? 'otro',
            severidad: m.severidad ?? 'media',
            ubicacion: puntoRef.current ?? undefined,
          },
        });
        break;
      case 'error':
        msg = nuevo('kiritos', { texto: m.texto, tono: 'error' });
        break;
    }
    // Tras reconectar el servidor repite su última pregunta: no se muestra dos veces seguidas.
    setMensajes((prev) => {
      const ultimo = prev[prev.length - 1];
      return ultimo && ultimo.remitente === 'kiritos' && ultimo.texto === msg.texto ? prev : [...prev, msg];
    });
  }, []);

  useEffect(() => {
    if (!activo || socketRef.current) return;
    const socket = new ChatSocket({
      url: urlConIdentidad(config.wsUrl, identidadLocal(), 'invitado'),
      onMensaje: alRecibir,
      onEstado: setConexion,
    });
    socketRef.current = socket;
    socket.conectar();
  }, [activo, alRecibir]);

  useEffect(() => () => {
    socketRef.current?.cerrar();
    socketRef.current = null;
  }, []);

  useEffect(() => {
    if (conexion !== 'conectado') return;
    // Al abrir la página el chat está vacío, pero el servidor guarda la conversación 24 h. Sin este
    // reinicio, un reporte a medias de antes salta pasos (pide la foto justo después de la ubicación).
    // Las reconexiones dentro de la misma página sí retoman la conversación.
    if (!reinicioEnviado.current) {
      reinicioEnviado.current = true;
      socketRef.current?.enviar({ tipo: 'accion', valor: 'cancelar' });
    }
    if (!ubicacionPendiente.current) return;
    const punto = ubicacionPendiente.current;
    ubicacionPendiente.current = null;
    socketRef.current?.enviar({ tipo: 'ubicacion', ...punto });
  }, [conexion]);

  const enviarAlServidor = useCallback((m: MensajeCliente): boolean => {
    const ok = socketRef.current?.enviar(m) ?? false;
    if (!ok) {
      setEsperando(false);
      setMensajes((prev) => [...prev, nuevo('kiritos', { texto: 'No hay conexión con el asistente. Reintentando…', tono: 'error' })]);
    }
    return ok;
  }, []);

  const subirFoto = useCallback(async (fotoUrl: string) => {
    const socket = socketRef.current;
    if (!socket?.abierto) throw new Error('Sin conexión con el asistente.');
    const original = dataUrlABlob(fotoUrl);
    const archivo = await comprimirFoto(original);
    const tipo = archivo.type === 'image/png' ? 'image/png' : 'image/jpeg';
    const destino = await new Promise<UrlSubida & { foto_key: string }>((ok, fallo) => {
      const t = setTimeout(() => { urlFotoRef.current = null; fallo(new Error('El servidor no respondió a tiempo.')); }, ESPERA_URL_FOTO_MS);
      urlFotoRef.current = {
        ok: (u) => { clearTimeout(t); ok(u); },
        fallo: (e) => { clearTimeout(t); fallo(e); },
      };
      if (!socket.enviar({ tipo: 'pedir_url_foto', content_type: tipo })) {
        clearTimeout(t);
        fallo(new Error('Sin conexión con el asistente.'));
      }
    });
    await subirAS3(destino, archivo);
    if (!socket.enviar({ tipo: 'foto_subida', foto_key: destino.foto_key })) throw new Error('Sin conexión con el asistente.');
  }, []);

  const enviarMensaje = useCallback<ChatApi['enviarMensaje']>((p) => {
    const texto = p.texto?.trim();
    const ubic = p.ubicacion && (p.ubicacion.lat !== 0 || p.ubicacion.lng !== 0) ? p.ubicacion : undefined;
    if (!texto && !p.fotoUrl && !ubic) return;
    agregar(nuevo('ciudadano', { texto, fotoUrl: p.fotoUrl, fotoNombre: p.fotoNombre, ubicacion: ubic }));
    setEsperando(true);
    void (async () => {
      if (ubic) {
        const punto = { lat: ubic.lat, lon: ubic.lng, origen: ubic.fuente === 'gps' ? 'gps' as const : 'mapa' as const };
        puntoRef.current = { lat: ubic.lat, lon: ubic.lng };
        listaRef.current = true;
        ultimaUbicacion.current = punto;
        reenviada.current = false;
        setUbicacionLista(true);
        cbUbicacion.current?.(ubic);
        if (socketRef.current?.abierto) {
          enviarAlServidor({ tipo: 'ubicacion', ...punto });
        } else {
          ubicacionPendiente.current = punto; // se envía en cuanto la conexión abra
        }
      }
      if (texto && !enviarAlServidor({ tipo: 'texto', texto })) return;
      if (p.fotoUrl) {
        if (!PASOS_CON_FOTO.has(pasoRef.current) && !texto && !ubic) {
          setEsperando(false);
          agregar(nuevo('kiritos', { texto: 'Primero cuéntame qué ocurre y dónde; después podrás enviar la foto.', tono: 'error' }));
          return;
        }
        try {
          await subirFoto(p.fotoUrl);
        } catch (e) {
          setEsperando(false);
          agregar(nuevo('kiritos', { texto: e instanceof Error ? e.message : 'No pude subir la foto.', tono: 'error' }));
        }
      }
    })();
  }, [agregar, enviarAlServidor, subirFoto]);

  const elegirOpcion = useCallback((valor: string, etiqueta: string) => {
    agregar(nuevo('ciudadano', { texto: etiqueta }));
    setEsperando(true);
    enviarAlServidor({ tipo: 'accion', valor });
  }, [agregar, enviarAlServidor]);

  return { mensajes, esperando, enviarMensaje, conexion, elegirOpcion, ubicacionLista };
}
