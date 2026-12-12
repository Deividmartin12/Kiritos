/**
 * VentanaChat — pantalla principal del chatbot ciudadano Kiritos.
 *
 * Props:
 *   embebido        — oculta el <Encabezado> y usa height:100% (dentro de PanelChat)
 *   mensajes        — lista de mensajes externa (si se omite, usa useChat internamente)
 *   esperando       — estado de espera externo
 *   onEnviarMensaje — callback externo de envío
 *   inputRef        — ref que PanelChat pasa para hacer focus al abrir
 *   onActivarMarcadoMapa — callback para activar el modo "marcar en el mapa"
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { config } from '../../config';
import type { MensajeChat, UbicacionChat } from '../../types';
import TarjetaContactos from '../contactos/TarjetaContactos';
import SelectorFoto from './SelectorFoto';
import SelectorUbicacion from './SelectorUbicacion';
import { useChat } from './useChat';
import './ventana-chat.css';

// ─── Props ────────────────────────────────────────────────────────────────────

export interface VentanaChatProps {
  embebido?: boolean;
  mensajes?: MensajeChat[];
  esperando?: boolean;
  onEnviarMensaje?: (p: { texto?: string; fotoUrl?: string; fotoNombre?: string; ubicacion?: UbicacionChat }) => void;
  inputRef?: React.RefObject<HTMLTextAreaElement | null>;
  /** Centro actual del mapa para sesgar la geocodificación */
  sesgoBusqueda?: { lat: number; lng: number };
  /** Activa modo "marcar en el mapa" en el mapa principal */
  onActivarMarcadoMapa?: () => void;
  /** Modo conectado: pulsar una respuesta rápida del asistente */
  onElegirOpcion?: (valor: string, etiqueta: string) => void;
  /** Modo conectado: mientras sea false se pide la ubicación antes de mostrar el chat */
  ubicacionLista?: boolean;
}

// ─── Encabezado ──────────────────────────────────────────────────────────────

function Encabezado() {
  return (
    <header className="chat-header">
      <div className="chat-header-identidad">
        <div className="chat-avatar" aria-hidden="true">
          <svg width="28" height="28" viewBox="0 0 48 48" fill="none" aria-hidden="true">
            <circle cx="24" cy="24" r="24" fill="#2563EB" />
            <path d="M24 10 L36 15 L36 26 C36 33 24 40 24 40 C24 40 12 33 12 26 L12 15 Z" fill="white" fillOpacity="0.15" stroke="white" strokeWidth="1.5" />
            <text x="24" y="31" textAnchor="middle" fontSize="16" fontWeight="bold" fill="white" fontFamily="system-ui, sans-serif">K</text>
          </svg>
        </div>
        <div className="chat-header-texto">
          <span className="chat-nombre">Kiritos</span>
          <span className="chat-subtitulo">Asistente de emergencias</span>
        </div>
      </div>
      <div className="chat-estado-disponible" role="status" aria-label="Asistente disponible">
        <span className="chat-estado-punto" aria-hidden="true" />
        <span className="chat-estado-etiqueta">En línea</span>
      </div>
    </header>
  );
}

// ─── Helpers de hora ─────────────────────────────────────────────────────────

function formatearHora(fecha: Date): string {
  return fecha.toLocaleTimeString('es', { hour: '2-digit', minute: '2-digit' });
}

// ─── Tarjeta de clasificación ─────────────────────────────────────────────────

const ETIQUETA_TIPO_LOCAL: Record<string, string> = {
  inundacion: 'Inundación',
  atoro: 'Atoro de alcantarilla',
  otro: 'Otra emergencia',
};

const ETIQUETA_SEVERIDAD: Record<string, string> = {
  alta: 'Alta', media: 'Media', baja: 'Baja',
};

function TarjetaClasificacion({ msg }: { msg: MensajeChat }) {
  const c = msg.clasificacion!;
  return (
    <div className="clasificacion-tarjeta" role="region" aria-label="Clasificación de emergencia simulada">
      <div className="clasificacion-simulada-aviso">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <circle cx="12" cy="12" r="10" /><line x1="12" y1="8" x2="12" y2="12" /><line x1="12" y1="16" x2="12.01" y2="16" />
        </svg>
        Clasificación simulada — no representa una evaluación real de emergencia
      </div>
      <div className="clasificacion-fila">
        <span className="clasificacion-etiqueta">Tipo</span>
        <span className="clasificacion-valor">{ETIQUETA_TIPO_LOCAL[c.tipo] ?? c.tipo}</span>
      </div>
      <div className="clasificacion-fila">
        <span className="clasificacion-etiqueta">Prioridad</span>
        <span className={`clasificacion-severidad clasificacion-severidad--${c.severidad}`}>
          {ETIQUETA_SEVERIDAD[c.severidad] ?? c.severidad}
        </span>
      </div>
      <div className="clasificacion-fila clasificacion-recomendacion-fila">
        <span className="clasificacion-etiqueta">Recomendación</span>
        <span className="clasificacion-valor">{c.resumen}</span>
      </div>
    </div>
  );
}

// ─── Tarjeta de confirmación de ubicación ────────────────────────────────────

interface TarjetaUbicacionProps {
  ubicacion: UbicacionChat;
  deshabilitada: boolean;
  onConfirmar: () => void;
  onCorregir: () => void;
}

function TarjetaUbicacion({ ubicacion, deshabilitada, onConfirmar, onCorregir }: TarjetaUbicacionProps) {
  const sinDireccion = !ubicacion.etiqueta && ubicacion.lat === 0 && ubicacion.lng === 0;
  const soloCoords = !ubicacion.etiqueta && (ubicacion.lat !== 0 || ubicacion.lng !== 0);

  return (
    <div className="ubic-tarjeta" role="region" aria-label="Confirmación de ubicación">
      <div className="ubic-tarjeta-cabeza">
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#2563EB" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z" /><circle cx="12" cy="10" r="3" />
        </svg>
        <span className="ubic-tarjeta-titulo">Ubicación recibida</span>
      </div>

      {sinDireccion ? (
        <p className="ubic-tarjeta-nota">No pude obtener la dirección, pero tengo tu ubicación por referencia.</p>
      ) : soloCoords ? (
        <>
          <p className="ubic-tarjeta-nota">No pude obtener la dirección, pero tengo tu ubicación.</p>
          <span className="ubic-tarjeta-coords">
            {ubicacion.lat.toFixed(5)}, {ubicacion.lng.toFixed(5)}
          </span>
        </>
      ) : (
        <>
          <p className="ubic-tarjeta-etiqueta">{ubicacion.etiqueta}</p>
          {(ubicacion.lat !== 0 || ubicacion.lng !== 0) && (
            <span className="ubic-tarjeta-coords">
              {ubicacion.lat.toFixed(5)}, {ubicacion.lng.toFixed(5)}
            </span>
          )}
        </>
      )}

      {ubicacion.precision !== undefined && (
        <span className={`ubic-tarjeta-precision${ubicacion.precision > 100 ? ' ubic-tarjeta-precision-baja' : ''}`}>
          ±{ubicacion.precision} m{ubicacion.precision > 100 ? ' (precisión baja)' : ''}
        </span>
      )}

      {ubicacion.fuente && (
        <span className="ubic-tarjeta-fuente">
          {ubicacion.fuente === 'gps' ? '📍 GPS' : ubicacion.fuente === 'busqueda' ? '🔍 Búsqueda' : '🗺️ Mapa'}
        </span>
      )}

      {!deshabilitada && (
        <div className="ubic-tarjeta-acciones">
          <button type="button" className="ubic-btn-confirmar" onClick={onConfirmar} aria-label="Confirmar ubicación">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <polyline points="20 6 9 17 4 12" />
            </svg>
            Sí, es aquí
          </button>
          <button type="button" className="ubic-btn-corregir" onClick={onCorregir} aria-label="Corregir ubicación">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7" />
              <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z" />
            </svg>
            Corregir
          </button>
        </div>
      )}
      {deshabilitada && (
        <span className="ubic-tarjeta-confirmada" aria-live="polite">✓ Confirmada</span>
      )}
    </div>
  );
}

// ─── Burbuja de mensaje ───────────────────────────────────────────────────────

interface BurbujaProps {
  msg: MensajeChat;
  onConfirmarUbicacion?: (msgId: string) => void;
  onCorregirUbicacion?: (msgId: string) => void;
  ubicacionesConfirmadas: Set<string>;
  /** Solo la última burbuja del asistente ofrece botones activos */
  esUltima?: boolean;
  deshabilitado?: boolean;
  onElegirOpcion?: (valor: string, etiqueta: string) => void;
  onUsarGps?: () => void;
  onMarcarEnMapa?: () => void;
  errorGps?: string | null;
}

function BurbujaMensaje({
  msg, onConfirmarUbicacion, onCorregirUbicacion, ubicacionesConfirmadas,
  esUltima, deshabilitado, onElegirOpcion, onUsarGps, onMarcarEnMapa, errorGps,
}: BurbujaProps) {
  const esKiritos = msg.remitente === 'kiritos';

  return (
    <div className={`burbuja-contenedor ${esKiritos ? 'burbuja-izquierda' : 'burbuja-derecha'}`}>
      {esKiritos && (
        <div className="burbuja-avatar" aria-hidden="true">
          <svg width="18" height="18" viewBox="0 0 48 48" fill="none">
            <circle cx="24" cy="24" r="24" fill="#2563EB" />
            <text x="24" y="31" textAnchor="middle" fontSize="18" fontWeight="bold" fill="white" fontFamily="system-ui, sans-serif">K</text>
          </svg>
        </div>
      )}
      <div className="burbuja-grupo">
        {/* Burbuja de texto / foto / ubicación */}
        <div className={`burbuja ${esKiritos ? 'burbuja-asistente' : 'burbuja-ciudadano'}${msg.tono ? ` burbuja-${msg.tono}` : ''}`}>
          {msg.fotoUrl && (
            <div className="burbuja-foto">
              <img src={msg.fotoUrl} alt={msg.fotoNombre ?? 'Fotografía adjunta'} className="burbuja-foto-img" />
              {msg.fotoNombre && <span className="burbuja-foto-nombre">{msg.fotoNombre}</span>}
            </div>
          )}
          {msg.ubicacion && !esKiritos && (
            <div className="burbuja-ubicacion">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z" /><circle cx="12" cy="10" r="3" />
              </svg>
              {msg.ubicacion.etiqueta
                ? msg.ubicacion.etiqueta
                : `${msg.ubicacion.lat.toFixed(5)}, ${msg.ubicacion.lng.toFixed(5)}`}
            </div>
          )}
          {msg.texto && <p className="burbuja-texto">{msg.texto}</p>}
        </div>

        {/* Tarjeta de confirmación de ubicación (ciudadano) */}
        {msg.ubicacion && !esKiritos && onConfirmarUbicacion && onCorregirUbicacion && (
          <TarjetaUbicacion
            ubicacion={msg.ubicacion}
            deshabilitada={ubicacionesConfirmadas.has(msg.id)}
            onConfirmar={() => onConfirmarUbicacion(msg.id)}
            onCorregir={() => onCorregirUbicacion(msg.id)}
          />
        )}

        {msg.clasificacion && <TarjetaClasificacion msg={msg} />}
        {msg.contactos && (
          <TarjetaContactos
            tipo={msg.contactos.tipo}
            severidad={msg.contactos.severidad}
            ubicacion={msg.contactos.ubicacion}
            titulo="¿Necesitas ayuda ahora? Llama a:"
          />
        )}
        {esKiritos && esUltima && !deshabilitado && (msg.opciones?.length || msg.pideUbicacion) && (
          <div className="chat-opciones" role="group" aria-label="Respuestas rápidas">
            {msg.pideUbicacion && onUsarGps && (
              <button type="button" className="chat-opcion chat-opcion-principal" onClick={onUsarGps}>
                📍 Usar mi ubicación actual
              </button>
            )}
            {msg.pideUbicacion && msg.permiteMapa && onMarcarEnMapa && (
              <button type="button" className="chat-opcion chat-opcion-secundaria" onClick={onMarcarEnMapa}>
                Marcar en el mapa
              </button>
            )}
            {onElegirOpcion && msg.opciones?.map((o) => (
              <button key={o.valor} type="button" className="chat-opcion" onClick={() => onElegirOpcion(o.valor, o.etiqueta)}>
                {o.etiqueta}
              </button>
            ))}
          </div>
        )}
        {esKiritos && esUltima && msg.pideUbicacion && errorGps && (
          <p className="chat-opciones-error" role="alert">{errorGps}</p>
        )}
        <time className={`burbuja-hora ${esKiritos ? 'hora-izquierda' : 'hora-derecha'}`} dateTime={msg.timestamp.toISOString()}>
          {formatearHora(msg.timestamp)}
        </time>
      </div>
    </div>
  );
}

function IndicadorEscribiendo() {
  return (
    <div className="burbuja-contenedor burbuja-izquierda" role="status" aria-label="Kiritos está escribiendo">
      <div className="burbuja-avatar" aria-hidden="true">
        <svg width="18" height="18" viewBox="0 0 48 48" fill="none">
          <circle cx="24" cy="24" r="24" fill="#2563EB" />
          <text x="24" y="31" textAnchor="middle" fontSize="18" fontWeight="bold" fill="white" fontFamily="system-ui, sans-serif">K</text>
        </svg>
      </div>
      <div className="burbuja burbuja-asistente burbuja-escribiendo">
        <span className="punto-escribiendo" /><span className="punto-escribiendo" /><span className="punto-escribiendo" />
      </div>
    </div>
  );
}

// ─── Campo de escritura ───────────────────────────────────────────────────────

interface CampoEscrituraProps {
  onEnviar: (params: { texto?: string; fotoUrl?: string; fotoNombre?: string; ubicacion?: UbicacionChat }) => void;
  deshabilitado: boolean;
  inputRef?: React.RefObject<HTMLTextAreaElement | null>;
  sesgoBusqueda?: { lat: number; lng: number };
  onActivarMarcadoMapa?: () => void;
  onUbicacionPendiente?: (u: UbicacionChat) => void;
}

function CampoEscritura({
  onEnviar, deshabilitado, inputRef, sesgoBusqueda, onActivarMarcadoMapa, onUbicacionPendiente,
}: CampoEscrituraProps) {
  const [texto, setTexto] = useState('');
  const [fotoPrevia, setFotoPrevia] = useState<string | null>(null);
  const [fotoNombre, setFotoNombre] = useState<string | null>(null);
  const [mostrarSelector, setMostrarSelector] = useState(false);
  const internalRef = useRef<HTMLTextAreaElement>(null);
  const textareaRef = inputRef ?? internalRef;

  function ajustarAltura() {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }

  function handleTextoChange(e: React.ChangeEvent<HTMLTextAreaElement>) {
    setTexto(e.target.value);
    ajustarAltura();
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); enviar(); }
  }

  function enviar() {
    if (deshabilitado) return;
    if (!texto.trim() && !fotoPrevia) return;
    onEnviar({ texto: texto.trim() || undefined, fotoUrl: fotoPrevia ?? undefined, fotoNombre: fotoNombre ?? undefined });
    setTexto('');
    setFotoPrevia(null);
    setFotoNombre(null);
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
      textareaRef.current.focus();
    }
  }

  function handleUbicacionConfirmada(u: UbicacionChat) {
    setMostrarSelector(false);
    // Notificar para tarjeta de confirmación antes de enviar
    onUbicacionPendiente?.(u);
    onEnviar({ ubicacion: u });
  }

  const puedeEnviar = !deshabilitado && (texto.trim().length > 0 || fotoPrevia !== null);

  return (
    <>
      {mostrarSelector && (
        <div className="selector-ubicacion-overlay">
          <SelectorUbicacion
            sesgoBusqueda={sesgoBusqueda}
            onConfirmar={handleUbicacionConfirmada}
            onCancelar={() => setMostrarSelector(false)}
            onActivarMarcadoMapa={onActivarMarcadoMapa}
          />
        </div>
      )}

      <div className="campo-escritura">
        {fotoPrevia && (
          <div className="campo-foto-previa-barra">
            <SelectorFoto
              fotoPrevia={fotoPrevia}
              fotoNombre={fotoNombre}
              onSeleccionar={(url, nombre) => { setFotoPrevia(url); setFotoNombre(nombre); }}
              onQuitar={() => { setFotoPrevia(null); setFotoNombre(null); }}
            />
          </div>
        )}

        <div className="campo-escritura-fila">
          {!fotoPrevia && (
            <SelectorFoto
              fotoPrevia={null}
              fotoNombre={null}
              onSeleccionar={(url, nombre) => { setFotoPrevia(url); setFotoNombre(nombre); }}
              onQuitar={() => { }}
            />
          )}

          {/* Botón de ubicación — abre el selector */}
          <button
            type="button"
            className="btn-accion-chat"
            onClick={() => setMostrarSelector(true)}
            disabled={deshabilitado}
            aria-label="Indicar ubicación"
            title="Indicar dónde ocurre la emergencia"
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z" /><circle cx="12" cy="10" r="3" />
            </svg>
          </button>

          <textarea
            ref={textareaRef}
            className="campo-textarea"
            placeholder="Escribe tu mensaje"
            value={texto}
            onChange={handleTextoChange}
            onKeyDown={handleKeyDown}
            disabled={deshabilitado}
            rows={1}
            aria-label="Escribe tu mensaje"
          />

          <button
            type="button"
            className={`btn-enviar ${puedeEnviar ? 'btn-enviar-activo' : ''}`}
            onClick={enviar}
            disabled={!puedeEnviar}
            aria-label="Enviar mensaje"
            title="Enviar"
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <line x1="22" y1="2" x2="11" y2="13" /><polygon points="22 2 15 22 11 13 2 9 22 2" />
            </svg>
          </button>
        </div>
      </div>
    </>
  );
}

// ─── Ventana principal ────────────────────────────────────────────────────────

/** Con props externas (PanelChat) solo dibuja; sin ellas (página Reportar) crea su propio chat. */
export default function VentanaChat(props: VentanaChatProps = {}) {
  if (props.mensajes && props.onEnviarMensaje) return <VistaChat {...props} />;
  return <VentanaChatPropia {...props} />;
}

function VentanaChatPropia(props: VentanaChatProps) {
  const chat = useChat();
  return (
    <VistaChat
      {...props}
      mensajes={chat.mensajes}
      esperando={chat.esperando}
      onEnviarMensaje={chat.enviarMensaje}
      onElegirOpcion={chat.elegirOpcion}
      ubicacionLista={chat.ubicacionLista}
    />
  );
}

function VistaChat({
  embebido,
  mensajes = [],
  esperando = false,
  onEnviarMensaje: enviarMensaje = () => { },
  inputRef,
  sesgoBusqueda,
  onActivarMarcadoMapa,
  onElegirOpcion,
  ubicacionLista,
}: VentanaChatProps) {

  // Set de IDs de burbujas de ubicación ya confirmadas (deshabilita botones)
  const [ubicacionesConfirmadas, setUbicacionesConfirmadas] = useState<Set<string>>(new Set());
  // Cuando el usuario pulsa "Corregir", reabrimos el selector en CampoEscritura
  const [reabrirSelector, setReabrirSelector] = useState(false);

  const finRef = useRef<HTMLDivElement>(null);
  const scrollAlFinal = useCallback(() => {
    finRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, []);
  useEffect(() => { scrollAlFinal(); }, [mensajes, esperando, scrollAlFinal]);

  // GPS en un toque: sin pasar por el selector ni el mapa.
  const [errorGps, setErrorGps] = useState<string | null>(null);
  function usarGps() {
    setErrorGps(null);
    if (!navigator.geolocation) { setErrorGps('Tu navegador no permite obtener la ubicación.'); return; }
    navigator.geolocation.getCurrentPosition(
      (pos) => enviarMensaje({
        ubicacion: {
          lat: pos.coords.latitude,
          lng: pos.coords.longitude,
          precision: Math.round(pos.coords.accuracy),
          etiqueta: 'Mi ubicación actual',
          fuente: 'gps',
        },
      }),
      () => setErrorGps('No pude obtener tu ubicación. Revisa el permiso del navegador o márcala en el mapa.'),
      { enableHighAccuracy: true, timeout: 10_000 },
    );
  }
  function confirmarUbicacion(msgId: string) {
    setUbicacionesConfirmadas(prev => new Set([...prev, msgId]));
  }

  function corregirUbicacion(_msgId: string) {
    // Reabrir el selector — el CampoEscritura lo gestiona
    setReabrirSelector(true);
  }

  return (
    <div className={`ventana-chat${embebido ? ' ventana-chat-embebida' : ''}`}>
      {!embebido && <Encabezado />}

      {ubicacionLista === false ? (
        <SelectorUbicacion
          obligatorio
          sesgoBusqueda={sesgoBusqueda}
          onConfirmar={(u) => enviarMensaje({ ubicacion: u })}
          onCancelar={() => {}}
          onActivarMarcadoMapa={onActivarMarcadoMapa}
        />
      ) : (
        <>
      <main className="chat-mensajes" aria-label="Conversación" aria-live="polite">
        {mensajes.map((msg, i) => (
          <BurbujaMensaje
            key={msg.id}
            msg={msg}
            esUltima={i === mensajes.length - 1}
            deshabilitado={esperando}
            onElegirOpcion={onElegirOpcion}
            onUsarGps={usarGps}
            onMarcarEnMapa={onActivarMarcadoMapa}
            errorGps={errorGps}
            onConfirmarUbicacion={config.wsUrl ? undefined : confirmarUbicacion}
            onCorregirUbicacion={config.wsUrl ? undefined : corregirUbicacion}
            ubicacionesConfirmadas={ubicacionesConfirmadas}
          />
        ))}
        {esperando && <IndicadorEscribiendo />}
        <div ref={finRef} aria-hidden="true" />
      </main>

      <CampoEscritura
        onEnviar={enviarMensaje}
        deshabilitado={esperando}
        inputRef={inputRef}
        sesgoBusqueda={sesgoBusqueda}
        onActivarMarcadoMapa={onActivarMarcadoMapa}
        onUbicacionPendiente={() => {
          // Reset reabrirSelector cuando viene una ubicación nueva
          setReabrirSelector(false);
        }}
      />
        </>
      )}

      {/* Reabrir selector cuando el usuario pide corregir */}
      {reabrirSelector && (
        <div className="selector-ubicacion-overlay">
          <SelectorUbicacion
            sesgoBusqueda={sesgoBusqueda}
            onConfirmar={(u) => {
              setReabrirSelector(false);
              enviarMensaje({ ubicacion: u });
            }}
            onCancelar={() => setReabrirSelector(false)}
            onActivarMarcadoMapa={onActivarMarcadoMapa}
          />
        </div>
      )}
    </div>
  );
}
