/**
 * useChat — estado local del chat con respuestas simuladas.
 * No conecta WebSocket todavía; ese paso queda pendiente para
 * la integración con el backend.
 */
import { useCallback, useRef, useState } from 'react';
import type { Clasificacion, MensajeChat, TipoIncidencia, UbicacionChat } from '../../types';

// ─── Simulación de IA ────────────────────────────────────────────────────────

interface EstadoConversacion {
  paso: number;
  tipoDetectado?: TipoIncidencia;
  lugarMencionado: boolean;
  detalleObtenido: boolean;
}

const PALABRAS_INUNDACION = ['inundaci', 'agua', 'lluvia', 'aneg', 'crecid', 'desbord', 'río', 'rio'];
const PALABRAS_ATORO = ['atoro', 'alcantarill', 'tapon', 'tapón', 'bloqueo', 'basura', 'residuo'];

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

function respuestaSimulada(
  texto: string,
  estado: EstadoConversacion,
): { texto: string; clasificacion?: Clasificacion; nuevoEstado: EstadoConversacion } {
  const tipo = detectarTipo(texto) ?? estado.tipoDetectado;
  const t = texto.toLowerCase();

  const mencionaLugar =
    t.includes('calle') ||
    t.includes('avenida') ||
    t.includes('sector') ||
    t.includes('colonia') ||
    t.includes('barrio') ||
    t.includes('cerca') ||
    t.includes('esquina') ||
    t.includes('cuadra') ||
    t.includes('principal') ||
    t.includes('frente');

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
        nuevoEstado,
      };
    }
  }

  // Paso 1 — tenemos tipo pero falta lugar
  if (!nuevoEstado.lugarMencionado) {
    return {
      texto: '¿En qué calle, avenida o sector está ocurriendo? Eso nos ayuda a enviar ayuda más rápido.',
      nuevoEstado,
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

export function useChat() {
  const [mensajes, setMensajes] = useState<MensajeChat[]>([BIENVENIDA]);
  const [esperando, setEsperando] = useState(false);
  const estadoRef = useRef<EstadoConversacion>({
    paso: 0,
    lugarMencionado: false,
    detalleObtenido: false,
  });

  const agregarMensaje = useCallback((msg: MensajeChat) => {
    setMensajes((prev) => [...prev, msg]);
  }, []);

  const enviarMensaje = useCallback(
    async (params: { texto?: string; fotoUrl?: string; fotoNombre?: string; ubicacion?: UbicacionChat }) => {
      if (!params.texto?.trim() && !params.fotoUrl && !params.ubicacion) return;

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

      // Simular latencia de red
      await new Promise((r) => setTimeout(r, 900 + Math.random() * 600));

      const textoParaAnalisis =
        params.texto ??
        (params.ubicacion ? `Ubicación compartida: ${params.ubicacion.etiqueta ?? `${params.ubicacion.lat}, ${params.ubicacion.lng}`}` : '');

      const { texto, clasificacion, nuevoEstado } = respuestaSimulada(
        textoParaAnalisis,
        estadoRef.current,
      );
      estadoRef.current = nuevoEstado;

      const msgKiritos: MensajeChat = {
        id: crypto.randomUUID(),
        remitente: 'kiritos',
        texto,
        clasificacion,
        timestamp: new Date(),
      };
      agregarMensaje(msgKiritos);
      setEsperando(false);
    },
    [agregarMensaje],
  );

  return { mensajes, esperando, enviarMensaje };
}
