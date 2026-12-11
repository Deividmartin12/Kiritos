/**
 * VentanaChat — pantalla principal del chatbot ciudadano Kiritos.
 * Funciona completamente con estado local y respuestas simuladas.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import type { MensajeChat, UbicacionChat } from '../../types';
import SelectorFoto from './SelectorFoto';
import { useChat } from './useChat';
import './ventana-chat.css';

// ─── Encabezado ──────────────────────────────────────────────────────────────

function Encabezado() {
  return (
    <header className="chat-header">
      <div className="chat-header-identidad">
        <div className="chat-avatar" aria-hidden="true">
          <svg width="28" height="28" viewBox="0 0 48 48" fill="none" aria-hidden="true">
            <circle cx="24" cy="24" r="24" fill="#2563EB" />
            {/* Escudo / ícono de emergencia */}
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

// ─── Burbuja de mensaje ───────────────────────────────────────────────────────

function formatearHora(fecha: Date): string {
  return fecha.toLocaleTimeString('es', { hour: '2-digit', minute: '2-digit' });
}

const ETIQUETA_TIPO: Record<string, string> = {
  inundacion: 'Inundación',
  atoro: 'Atoro de alcantarilla',
  otro: 'Otra emergencia',
};

const ETIQUETA_SEVERIDAD: Record<string, string> = {
  alta: 'Alta',
  media: 'Media',
  baja: 'Baja',
};

function TarjetaClasificacion({ msg }: { msg: MensajeChat }) {
  const c = msg.clasificacion!;
  return (
    <div className="clasificacion-tarjeta" role="region" aria-label="Clasificación de emergencia simulada">
      <div className="clasificacion-simulada-aviso">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <circle cx="12" cy="12" r="10" />
          <line x1="12" y1="8" x2="12" y2="12" />
          <line x1="12" y1="16" x2="12.01" y2="16" />
        </svg>
        Clasificación simulada — no representa una evaluación real de emergencia
      </div>
      <div className="clasificacion-fila">
        <span className="clasificacion-etiqueta">Tipo</span>
        <span className="clasificacion-valor">{ETIQUETA_TIPO[c.tipo] ?? c.tipo}</span>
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

function BurbujaMensaje({ msg }: { msg: MensajeChat }) {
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
        <div className={`burbuja ${esKiritos ? 'burbuja-asistente' : 'burbuja-ciudadano'}`}>
          {msg.fotoUrl && (
            <div className="burbuja-foto">
              <img
                src={msg.fotoUrl}
                alt={msg.fotoNombre ?? 'Fotografía adjunta'}
                className="burbuja-foto-img"
              />
              {msg.fotoNombre && (
                <span className="burbuja-foto-nombre">{msg.fotoNombre}</span>
              )}
            </div>
          )}
          {msg.ubicacion && (
            <div className="burbuja-ubicacion">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z" />
                <circle cx="12" cy="10" r="3" />
              </svg>
              {msg.ubicacion.etiqueta
                ? msg.ubicacion.etiqueta
                : `${msg.ubicacion.lat.toFixed(5)}, ${msg.ubicacion.lng.toFixed(5)}`}
            </div>
          )}
          {msg.texto && <p className="burbuja-texto">{msg.texto}</p>}
        </div>
        {msg.clasificacion && <TarjetaClasificacion msg={msg} />}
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
        <span className="punto-escribiendo" />
        <span className="punto-escribiendo" />
        <span className="punto-escribiendo" />
      </div>
    </div>
  );
}

// ─── Modal de ubicación manual ────────────────────────────────────────────────

interface ModalUbicacionProps {
  onConfirmar: (ubicacion: UbicacionChat) => void;
  onCancelar: () => void;
}

function ModalUbicacionManual({ onConfirmar, onCancelar }: ModalUbicacionProps) {
  const [direccion, setDireccion] = useState('');

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!direccion.trim()) return;
    onConfirmar({ lat: 0, lng: 0, etiqueta: direccion.trim() });
  }

  return (
    <div className="modal-overlay" role="dialog" aria-modal="true" aria-labelledby="modal-titulo">
      <div className="modal-contenido">
        <h2 id="modal-titulo" className="modal-titulo">Indicar ubicación manualmente</h2>
        <p className="modal-descripcion">
          No fue posible obtener tu ubicación automática. Escribe la dirección o referencia del lugar donde ocurre la emergencia.
        </p>
        <form onSubmit={handleSubmit} className="modal-form">
          <input
            type="text"
            className="modal-input"
            placeholder="Ej: Av. Principal 123, sector norte"
            value={direccion}
            onChange={(e) => setDireccion(e.target.value)}
            autoFocus
            aria-label="Dirección o referencia de la ubicación"
          />
          <div className="modal-botones">
            <button type="button" className="modal-btn-cancelar" onClick={onCancelar}>
              Cancelar
            </button>
            <button type="submit" className="modal-btn-confirmar" disabled={!direccion.trim()}>
              Enviar ubicación
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ─── Campo de escritura ───────────────────────────────────────────────────────

interface CampoEscrituraProps {
  onEnviar: (params: { texto?: string; fotoUrl?: string; fotoNombre?: string; ubicacion?: UbicacionChat }) => void;
  deshabilitado: boolean;
}

function CampoEscritura({ onEnviar, deshabilitado }: CampoEscrituraProps) {
  const [texto, setTexto] = useState('');
  const [fotoPrevia, setFotoPrevia] = useState<string | null>(null);
  const [fotoNombre, setFotoNombre] = useState<string | null>(null);
  const [obteniendoUbicacion, setObteniendoUbicacion] = useState(false);
  const [mostrarModalUbicacion, setMostrarModalUbicacion] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  // Auto-resize del textarea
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
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      enviar();
    }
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

  function solicitarUbicacion() {
    if (!navigator.geolocation) {
      setMostrarModalUbicacion(true);
      return;
    }
    setObteniendoUbicacion(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setObteniendoUbicacion(false);
        onEnviar({
          ubicacion: {
            lat: pos.coords.latitude,
            lng: pos.coords.longitude,
          },
        });
      },
      () => {
        setObteniendoUbicacion(false);
        setMostrarModalUbicacion(true);
      },
      { timeout: 10000 },
    );
  }

  const puedeEnviar = !deshabilitado && (texto.trim().length > 0 || fotoPrevia !== null);

  return (
    <>
      {mostrarModalUbicacion && (
        <ModalUbicacionManual
          onConfirmar={(ubicacion) => {
            setMostrarModalUbicacion(false);
            onEnviar({ ubicacion });
          }}
          onCancelar={() => setMostrarModalUbicacion(false)}
        />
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
              onQuitar={() => {}}
            />
          )}

          <button
            type="button"
            className={`btn-accion-chat ${obteniendoUbicacion ? 'btn-accion-cargando' : ''}`}
            onClick={solicitarUbicacion}
            disabled={deshabilitado || obteniendoUbicacion}
            aria-label="Compartir ubicación"
            title="Compartir ubicación"
          >
            {obteniendoUbicacion ? (
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="icono-girando">
                <path d="M21 12a9 9 0 1 1-6.219-8.56" />
              </svg>
            ) : (
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z" />
                <circle cx="12" cy="10" r="3" />
              </svg>
            )}
          </button>

          <textarea
            ref={textareaRef}
            className="campo-textarea"
            placeholder="Escribe tu mensaje… (Enter para enviar, Shift+Enter para nueva línea)"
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
              <line x1="22" y1="2" x2="11" y2="13" />
              <polygon points="22 2 15 22 11 13 2 9 22 2" />
            </svg>
          </button>
        </div>
      </div>
    </>
  );
}

// ─── Ventana principal ────────────────────────────────────────────────────────

export default function VentanaChat() {
  const { mensajes, esperando, enviarMensaje } = useChat();
  const finRef = useRef<HTMLDivElement>(null);

  // Desplazamiento automático al último mensaje
  const scrollAlFinal = useCallback(() => {
    finRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, []);

  useEffect(() => {
    scrollAlFinal();
  }, [mensajes, esperando, scrollAlFinal]);

  return (
    <div className="ventana-chat">
      <Encabezado />

      <main className="chat-mensajes" aria-label="Conversación" aria-live="polite">
        {mensajes.map((msg) => (
          <BurbujaMensaje key={msg.id} msg={msg} />
        ))}
        {esperando && <IndicadorEscribiendo />}
        <div ref={finRef} aria-hidden="true" />
      </main>

      <CampoEscritura onEnviar={enviarMensaje} deshabilitado={esperando} />
    </div>
  );
}
