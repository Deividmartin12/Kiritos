/**
 * useChat — elige la fuente del chat según VITE_WS_URL:
 *  - vacío: conversación simulada en el navegador (este archivo, useChatSimulado).
 *  - con valor: conversación real contra el backend por WebSocket (useChatBackend).
 */
import { useCallback, useRef, useState } from 'react';
import { config } from '../../config';
import { useChatBackend } from './useChatBackend';
import type { Clasificacion, MensajeChat, TipoIncidencia, UbicacionChat } from '../../types';

// ─── Simulación de IA ────────────────────────────────────────────────────────

interface EstadoConversacion {
  paso: number;
  tipoDetectado?: TipoIncidencia;
  lugarMencionado: boolean;
  detalleObtenido: boolean;
  preguntoLugar: boolean;
}

const PALABRAS_INUNDACION = ['inundaci', 'agua', 'lluvia', 'aneg', 'crecid', 'desbord', 'río', 'rio'];
const PALABRAS_ATORO = ['atoro', 'alcantarill', 'tapon', 'tapón', 'bloqueo', 'basura', 'residuo'];

const PALABRAS_LUGAR = [
  'calle', 'avenida', 'av.', 'jr', 'jiron', 'jirón', 'pasaje',
  'sector', 'urbanizacion', 'urbanización', 'urb.', 'asentamiento',
  'barrio', 'cerca', 'esquina', 'cuadra', 'principal', 'frente',
  'universidad', 'colegio', 'hospital', 'mercado', 'plaza', 'parque',
  'puente', 'iglesia', 'estadio', 'comisaria', 'comisaría', 'banco',
  'grifo', 'distrito', 'lima', 'callao', 'miraflores', 'chiclayo',
  'arequipa', 'trujillo', 'cusco',
  // palabras originales que ya estaban
  'colonia',
];

function detectarTipo(texto: string): TipoIncidencia | undefined {
  const t = texto.toLowerCase();
  if (PALABRAS_INUNDACION.some((p) => t.includes(p))) return 'inundacion';
  if (PALABRAS_ATORO.some((p) => t.includes(p))) return 'atoro';
  return undefined;
}

const ETIQUETAS_TIPO: Record<TipoIncidencia, string> = {
  inundacion: 'Inundación',
  atoro: 'Atoro de alcantarilla',
  otro: 'Otra emergencia',
};

const RECOMENDACIONES: Record<TipoIncidencia, string> = {
  inundacion:
    'Aléjate de zonas inundadas y evita cruzar corrientes de agua. Busca terreno elevado y espera indicaciones de las autoridades.',
  atoro:
    'Evita arrojar residuos al alcantarillado. Si hay riesgo de desborde, mantén distancia y señaliza el área.',
  otro:
    'Mantente en un lugar seguro y sigue las indicaciones de los servicios de emergencia.',
};

function generarClasificacion(tipo: TipoIncidencia): Clasificacion {
  const severidad = tipo === 'inundacion' ? 'alta' : tipo === 'atoro' ? 'media' : 'baja';
  return {
    tipo,
    severidad,
    confianza: 0.87,
    resumen: `Reporte clasificado como ${ETIQUETAS_TIPO[tipo]} con severidad ${severidad}.`,
    conflicto: false,
  };
}

function simRespuesta(
  texto: string,
  estado: EstadoConversacion,
  ubicacionCompartida = false,
): { texto: string; clasificacion?: Clasificacion; nuevoEstado: EstadoConversacion } {
  const tipo = detectarTipo(texto) ?? estado.tipoDetectado;
  const t = texto.toLowerCase();

  const mencionaLugar =
    ubicacionCompartida ||
    PALABRAS_LUGAR.some((p) => t.includes(p)) ||
    (estado.preguntoLugar && texto.trim().length >= 3);

  const mencionaDetalle =
    t.includes('ingresando') ||
    t.includes('acumulad') ||
    t.includes('mucho') ||
    t.includes('poco') ||
    t.includes('bastante') ||
    t.includes('nivel') ||
    t.includes('subiendo') ||
    t.includes('si') ||
    t.includes('sí') ||
    t.includes('no ') ||
    estado.detalleObtenido;

  const nuevoEstado: EstadoConversacion = {
    paso: estado.paso + 1,
    tipoDetectado: tipo,
    lugarMencionado: estado.lugarMencionado || mencionaLugar,
    detalleObtenido: estado.detalleObtenido || mencionaDetalle,
    preguntoLugar: estado.preguntoLugar,
  };

  // Paso 0 — primer mensaje: identificar tipo y pedir ubicación
  if (estado.paso === 0) {
    if (!tipo) {
      return {
        texto: '¿Puedes contarme más sobre lo que está ocurriendo? Por ejemplo: ¿hay agua acumulada, un alcantarillado bloqueado u otro problema?',
        nuevoEstado,
      };
    }
    if (!mencionaLugar) {
      return {
        texto: `Entiendo. Quiero ayudarte. ¿Puedes indicarme en qué calle o sector está ocurriendo la ${ETIQUETAS_TIPO[tipo].toLowerCase()}?`,
        nuevoEstado: { ...nuevoEstado, preguntoLugar: true },
      };
    }
  }

  // Paso 1 — tenemos tipo pero falta lugar
  if (!nuevoEstado.lugarMencionado) {
    return {
      texto: '¿En qué calle, avenida o sector está ocurriendo? Eso nos ayuda a enviar ayuda más rápido.',
      nuevoEstado: { ...nuevoEstado, preguntoLugar: true },
    };
  }

  // Tenemos tipo y lugar, pero falta detalle
  if (!nuevoEstado.detalleObtenido) {
    if (tipo === 'inundacion') {
      return {
        texto: 'Gracias. ¿El agua está ingresando a las viviendas o solamente está acumulada en la calle?',
        nuevoEstado,
      };
    }
    if (tipo === 'atoro') {
      return {
        texto: 'Gracias. ¿El atoro está causando desborde de agua hacia la calle o aún está contenido?',
        nuevoEstado,
      };
    }
    return {
      texto: '¿Puedes describir brevemente cuál es el nivel de riesgo visible? ¿Hay personas en peligro inmediato?',
      nuevoEstado,
    };
  }

  // Tenemos suficiente información — clasificar
  const tipoFinal: TipoIncidencia = tipo ?? 'otro';
  const clasificacion = generarClasificacion(tipoFinal);
  return {
    texto: `Gracias por la información. He registrado tu reporte. Recuerda: ${RECOMENDACIONES[tipoFinal]}`,
    clasificacion,
    nuevoEstado: { ...nuevoEstado, paso: 99 },
  };
}

// ─── Hook ────────────────────────────────────────────────────────────────────

const BIENVENIDA: MensajeChat = {
  id: 'bienvenida',
  remitente: 'kiritos',
  texto: '¡Hola! Soy Kiritos, tu asistente de emergencias. Estoy aquí para ayudarte. Cuéntame qué está sucediendo y dónde ocurre.',
  timestamp: new Date(),
};

export interface UseChatOpciones {
  onUbicacionCompartida?: (u: UbicacionChat) => void;
}

export interface ChatApi {
  mensajes: MensajeChat[];
  esperando: boolean;
  enviarMensaje: (p: { texto?: string; fotoUrl?: string; fotoNombre?: string; ubicacion?: UbicacionChat }) => void;
  /** Solo modo conectado */
  conexion?: 'conectando' | 'conectado' | 'reconectando' | 'cerrado';
  elegirOpcion?: (valor: string, etiqueta: string) => void;
  /** Solo modo conectado: false hasta que se fija la ubicación (la pantalla la pide primero). */
  ubicacionLista?: boolean;
}
export interface UseChatEntrada extends UseChatOpciones {
  /** Abre la conexión (modo conectado) solo cuando el chat se muestra. */
  activo?: boolean;
}
function useChatSimulado(opciones?: UseChatOpciones): ChatApi {
  const [mensajes, setMensajes] = useState<MensajeChat[]>([BIENVENIDA]);
  const [esperando, setEsperando] = useState(false);
  const puntoRef = useRef<{ lat: number; lon: number } | null>(null);
  const estadoRef = useRef<EstadoConversacion>({
    paso: 0,
    lugarMencionado: false,
    detalleObtenido: false,
    preguntoLugar: false,
  });

  const agregarMensaje = useCallback((msg: MensajeChat) => {
    setMensajes((prev) => [...prev, msg]);
  }, []);

  const enviarMensaje = useCallback(
    async (params: { texto?: string; fotoUrl?: string; fotoNombre?: string; ubicacion?: UbicacionChat }) => {
      if (!params.texto?.trim() && !params.fotoUrl && !params.ubicacion) return;

      // Mark lugarMencionado true when a location is shared
      if (params.ubicacion) {
        estadoRef.current = { ...estadoRef.current, lugarMencionado: true };
      }

      const msgCiudadano: MensajeChat = {
        id: crypto.randomUUID(),
        remitente: 'ciudadano',
        texto: params.texto?.trim(),
        fotoUrl: params.fotoUrl,
        fotoNombre: params.fotoNombre,
        ubicacion: params.ubicacion,
        timestamp: new Date(),
      };
      agregarMensaje(msgCiudadano);
      setEsperando(true);

      // Notify external listener when real GPS coords are shared
      if (params.ubicacion && (params.ubicacion.lat !== 0 || params.ubicacion.lng !== 0)) {
        opciones?.onUbicacionCompartida?.(params.ubicacion);
      }

      // Simular latencia de red
      await new Promise((r) => setTimeout(r, 900 + Math.random() * 600));

      const textoParaAnalisis =
        params.texto ??
        (params.ubicacion ? `Ubicación compartida: ${params.ubicacion.etiqueta ?? `${params.ubicacion.lat}, ${params.ubicacion.lng}`}` : '');

      const ubicacionCompartida = !!params.ubicacion;
      if (params.ubicacion && (params.ubicacion.lat !== 0 || params.ubicacion.lng !== 0)) {
        puntoRef.current = { lat: params.ubicacion.lat, lon: params.ubicacion.lng };
      }
      const { texto, clasificacion, nuevoEstado } = simRespuesta(
        textoParaAnalisis,
        estadoRef.current,
        ubicacionCompartida,
      );
      estadoRef.current = nuevoEstado;

      const msgKiritos: MensajeChat = {
        id: crypto.randomUUID(),
        remitente: 'kiritos',
        texto,
        clasificacion,
        contactos: clasificacion
          ? { tipo: clasificacion.tipo, severidad: clasificacion.severidad, ubicacion: puntoRef.current ?? undefined }
          : undefined,
        timestamp: new Date(),
      };
      agregarMensaje(msgKiritos);
      setEsperando(false);
    },
    [agregarMensaje, opciones],
  );

  return { mensajes, esperando, enviarMensaje };
}

/** La elección es fija durante toda la sesión de la página, así que no rompe las reglas de hooks. */
export const useChat: (e?: UseChatEntrada) => ChatApi = config.wsUrl
  ? (e) => useChatBackend(e ?? {})
  : (e) => useChatSimulado(e);
