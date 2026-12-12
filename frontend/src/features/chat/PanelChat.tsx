/**
 * PanelChat — panel deslizante de emergencias con pestaña roja lateral.
 *
 * Incluye:
 *  - Pestaña (tab) fija a la derecha de la pantalla con icono y texto vertical
 *  - Panel que desliza desde la derecha (420px desktop, 100vw móvil)
 *  - Accesos directos a números de emergencia
 *  - <VentanaChat embebido> tomando el espacio restante
 *  - Burbuja de invitación con estado en sessionStorage
 *  - Focus trap, Escape para cerrar, focus management
 *  - Contexto PanelChatCtx para que componentes externos abran el panel
 */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from 'react';
import type { UbicacionChat } from '../../types';
import VentanaChat from './VentanaChat';
import { useChat } from './useChat';
import './panel-chat.css';

// ─── Contexto público ────────────────────────────────────────────────────────

interface PanelChatCtxValor {
  abrir: () => void;
}

const PanelChatCtx = createContext<PanelChatCtxValor | null>(null);

/** Permite a cualquier componente hijo abrir el panel de chat. */
export function usePanelChat(): PanelChatCtxValor {
  const ctx = useContext(PanelChatCtx);
  if (!ctx) throw new Error('usePanelChat debe usarse dentro de <PanelChat>');
  return ctx;
}

// ─── Props ────────────────────────────────────────────────────────────────────

export interface PanelChatProps {
  onUbicacionCompartida?: (u: UbicacionChat) => void;
  /** Control externo del estado open (opcional) */
  abierto?: boolean;
  onAbrir?: () => void;
  onCerrar?: () => void;
  /** Activa en el mapa el modo "marcar punto" (el padre cierra el panel). */
  onActivarMarcadoMapa?: () => void;
  /** Punto elegido en el mapa: se envía al chat y luego se avisa para limpiarlo. */
  ubicacionMarcada?: UbicacionChat | null;
  onUbicacionMarcadaUsada?: () => void;
}

// ─── Helpers ─────────────────────────────────────────────────────────────────

const INVITACION_KEY = 'kiritos_invitacion_vista';

function leerInvitacionVista(): boolean {
  try {
    return sessionStorage.getItem(INVITACION_KEY) === '1';
  } catch {
    return false;
  }
}

function marcarInvitacionVista() {
  try {
    sessionStorage.setItem(INVITACION_KEY, '1');
  } catch {
    // sessionStorage no disponible — continuar sin guardar
  }
}

/** Nodos enfocables dentro de un contenedor. */
function enfocables(container: HTMLElement): HTMLElement[] {
  const selector =
    'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
  return Array.from(container.querySelectorAll<HTMLElement>(selector));
}

// ─── Icono salvavidas (SVG) ───────────────────────────────────────────────────

function IconoEmergencia() {
  return (
    <svg
      width="22"
      height="22"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {/* Sirena / alerta */}
      <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
      <line x1="12" y1="9" x2="12" y2="13" />
      <line x1="12" y1="17" x2="12.01" y2="17" />
    </svg>
  );
}

// ─── Componente principal ─────────────────────────────────────────────────────

export default function PanelChat({
  onUbicacionCompartida,
  abierto: abiertoExt,
  onAbrir,
  onCerrar,
  onActivarMarcadoMapa,
  ubicacionMarcada,
  onUbicacionMarcadaUsada,
}: PanelChatProps) {
  // Estado interno (sincronizado con props externas cuando se proveen)
  const [abiertoInt, setAbiertoInt] = useState(false);

  // Decide cuál fuente de estado usar
  const controlado = abiertoExt !== undefined;
  const abierto = controlado ? abiertoExt : abiertoInt;

  const abrir = useCallback(() => {
    if (controlado) onAbrir?.();
    else setAbiertoInt(true);
    marcarInvitacionVista();
    setMostrarInvitacion(false);
  }, [controlado, onAbrir]);

  const cerrar = useCallback(() => {
    if (controlado) onCerrar?.();
    else setAbiertoInt(false);
  }, [controlado, onCerrar]);

  // Sincronizar si props externas cambian
  useEffect(() => {
    if (controlado) setAbiertoInt(abiertoExt!);
  }, [controlado, abiertoExt]);

  // ── Chat state ────────────────────────────────────────────────
  const { mensajes, esperando, enviarMensaje, conexion, elegirOpcion, ubicacionLista } = useChat({ onUbicacionCompartida, activo: abierto });

  const etiquetaEstado =
    conexion === 'conectando' ? 'Conectando…'
    : conexion === 'reconectando' ? 'Reconectando…'
    : conexion === 'cerrado' ? 'Sin conexión'
    : 'En línea';
  // Punto marcado en el mapa: se manda al chat una sola vez.
  const marcadaEnviada = useRef<UbicacionChat | null>(null);
  useEffect(() => {
    if (!ubicacionMarcada || marcadaEnviada.current === ubicacionMarcada) return;
    marcadaEnviada.current = ubicacionMarcada;
    enviarMensaje({ ubicacion: ubicacionMarcada });
    onUbicacionMarcadaUsada?.();
  }, [ubicacionMarcada, enviarMensaje, onUbicacionMarcadaUsada]);
  // Badge: conversación iniciada (más de 1 mensaje = usuario escribió algo)
  const hayActividad = mensajes.some((m) => m.remitente === 'ciudadano');

  // ── Refs ──────────────────────────────────────────────────────
  const panelRef   = useRef<HTMLDivElement>(null);
  const tabBtnRef  = useRef<HTMLButtonElement>(null);
  const inputRef   = useRef<HTMLTextAreaElement>(null);

  // ── Invitación ────────────────────────────────────────────────
  const [mostrarInvitacion, setMostrarInvitacion] = useState(false);

  useEffect(() => {
    if (leerInvitacionVista()) return;
    const id = setTimeout(() => setMostrarInvitacion(true), 2000);
    return () => clearTimeout(id);
  }, []);

  function cerrarInvitacion() {
    marcarInvitacionVista();
    setMostrarInvitacion(false);
  }

  // ── Focus management ─────────────────────────────────────────
  useEffect(() => {
    if (abierto) {
      // Foco al textarea después de la transición
      const id = setTimeout(() => {
        inputRef.current?.focus();
      }, 290);
      return () => clearTimeout(id);
    }
  }, [abierto]);

  // Devolver foco a la pestaña al cerrar
  const prevAbierto = useRef(false);
  useEffect(() => {
    if (prevAbierto.current && !abierto) {
      tabBtnRef.current?.focus();
    }
    prevAbierto.current = abierto;
  }, [abierto]);

  // ── Focus trap ────────────────────────────────────────────────
  function handleKeyDown(e: React.KeyboardEvent<HTMLDivElement>) {
    if (e.key === 'Escape') {
      cerrar();
      return;
    }
    if (e.key !== 'Tab') return;
    const container = panelRef.current;
    if (!container) return;
    const nodos = enfocables(container);
    if (nodos.length === 0) return;
    const primero = nodos[0];
    const ultimo  = nodos[nodos.length - 1];
    if (e.shiftKey) {
      if (document.activeElement === primero) {
        e.preventDefault();
        ultimo.focus();
      }
    } else {
      if (document.activeElement === ultimo) {
        e.preventDefault();
        primero.focus();
      }
    }
  }

  // ── Contexto ──────────────────────────────────────────────────
  const ctxValor: PanelChatCtxValor = { abrir };

  return (
    <PanelChatCtx.Provider value={ctxValor}>
      <div className={`pc-wrap${abierto ? ' pc-wrap-open' : ''}`}>

        {/* Pestaña (tab) */}
        <div className="pc-tab">
          <button
            ref={tabBtnRef}
            type="button"
            className="pc-tab-btn"
            onClick={abrir}
            aria-label="Reportar emergencia — abrir asistente"
            aria-expanded={abierto}
            aria-controls="pc-panel"
          >
            {hayActividad && <span className="pc-badge" aria-hidden="true" />}
            <IconoEmergencia />
            <span className="pc-tab-texto">Reportar{'\n'}emergencia</span>
          </button>
        </div>

        {/* Backdrop (solo móvil) */}
        {abierto && (
          <div
            className="pc-backdrop"
            onClick={cerrar}
            aria-hidden="true"
          />
        )}

        {/* Panel */}
        <div
          id="pc-panel"
          ref={panelRef}
          role="dialog"
          aria-modal="true"
          aria-label="Asistente de emergencias Kiritos"
          className={`pc-panel${abierto ? ' pc-panel-open' : ''}`}
          onKeyDown={handleKeyDown}
          tabIndex={-1}
        >
          {/* Cabecera del panel */}
          <div className="pc-panel-header">
            <div className="pc-panel-identidad">
              <div className="pc-panel-logo" aria-hidden="true">
                <svg width="22" height="22" viewBox="0 0 48 48" fill="none" aria-hidden="true">
                  <circle cx="24" cy="24" r="24" fill="#2563EB" />
                  <text x="24" y="31" textAnchor="middle" fontSize="20" fontWeight="bold" fill="white" fontFamily="system-ui, sans-serif">K</text>
                </svg>
              </div>
              <div className="pc-panel-info">
                <span className="pc-panel-nombre">Kiritos</span>
                <span className="pc-panel-subtitulo">Asistente de emergencias</span>
              </div>
              <div className="pc-panel-estado" role="status" aria-label={`Asistente: ${etiquetaEstado}`}>
                <span className="pc-panel-estado-punto" aria-hidden="true" style={conexion && conexion !== 'conectado' ? { background: '#f59e0b' } : undefined} />
                <span className="pc-panel-estado-etiqueta">{etiquetaEstado}</span>
              </div>
            </div>
            <div className="pc-panel-controles">
              <button
                type="button"
                className="pc-btn-ctrl"
                onClick={cerrar}
                aria-label="Cerrar asistente"
                title="Cerrar"
              >
                ✕
              </button>
            </div>
          </div>

          {/* Atajos de emergencia */}
          <div className="pc-atajos" role="list" aria-label="Números de emergencia">
            <a
              href="tel:105"
              className="pc-atajo-btn"
              style={{ background: '#2563EB' }}
              aria-label="Llamar al 105 - Policía Nacional"
              role="listitem"
            >
              <span className="pc-atajo-numero">105</span>
              <span className="pc-atajo-etiqueta">Policía</span>
            </a>
            <a
              href="tel:116"
              className="pc-atajo-btn"
              style={{ background: '#DC2626' }}
              aria-label="Llamar al 116 - Bomberos"
              role="listitem"
            >
              <span className="pc-atajo-numero">116</span>
              <span className="pc-atajo-etiqueta">Bomberos</span>
            </a>
            <a
              href="tel:106"
              className="pc-atajo-btn"
              style={{ background: '#16a34a' }}
              aria-label="Llamar al 106 - SAMU"
              role="listitem"
            >
              <span className="pc-atajo-numero">106</span>
              <span className="pc-atajo-etiqueta">SAMU</span>
            </a>
            <a
              href="tel:115"
              className="pc-atajo-btn"
              style={{ background: '#ea580c' }}
              aria-label="Llamar al 115 - Defensa Civil"
              role="listitem"
            >
              <span className="pc-atajo-numero">115</span>
              <span className="pc-atajo-etiqueta">Def. Civil</span>
            </a>
          </div>

          {/* Chat embebido */}
          <div className="pc-chat-body">
            <VentanaChat
              embebido
              mensajes={mensajes}
              esperando={esperando}
              onEnviarMensaje={enviarMensaje}
              onElegirOpcion={elegirOpcion}
              ubicacionLista={ubicacionLista}
              onActivarMarcadoMapa={onActivarMarcadoMapa}
              inputRef={inputRef}
            />
          </div>
        </div>

        {/* Burbuja de invitación */}
        {mostrarInvitacion && !abierto && (
          <div className="pc-invitacion" role="complementary" aria-label="Invitación a reportar emergencia">
            <p className="pc-invitacion-texto">
              ¿Estás en una emergencia? Cuéntale a Kiritos qué pasa y dónde.
            </p>
            <div className="pc-invitacion-acciones">
              <button
                type="button"
                className="pc-invitacion-btn-reportar"
                onClick={abrir}
              >
                Reportar ahora
              </button>
              <button
                type="button"
                className="pc-invitacion-btn-cerrar"
                onClick={cerrarInvitacion}
                aria-label="Cerrar invitación"
                title="Cerrar"
              >
                ✕
              </button>
            </div>
          </div>
        )}
      </div>
    </PanelChatCtx.Provider>
  );
}
