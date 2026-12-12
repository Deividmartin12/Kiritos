/**
 * PanelFiltros.tsx — Panel lateral de filtros (se desliza desde la derecha).
 * Las páginas editan un borrador dentro del panel; «Aplicar» lo confirma y
 * «Restablecer» vuelve el borrador a los valores por defecto.
 */
import { useEffect, useId, useRef, type ReactNode } from 'react';
import { SlidersHorizontal, X } from 'lucide-react';
import './panel-filtros.css';

// ─── Botón que abre el panel ──────────────────────────────────────────────────

export function BotonFiltros({ activos, onClick }: { activos: number; onClick: () => void }) {
  return (
    <button type="button" className={`pf-abrir ${activos > 0 ? 'pf-abrir-on' : ''}`} onClick={onClick} aria-haspopup="dialog">
      <SlidersHorizontal size={14} /> Filtros
      {activos > 0 && <span className="pf-abrir-n" aria-label={`${activos} activos`}>{activos}</span>}
    </button>
  );
}

// ─── Panel ────────────────────────────────────────────────────────────────────

interface PropsPanel {
  abierto: boolean;
  titulo?: string;
  onCerrar: () => void;
  onRestablecer: () => void;
  onAplicar: () => void;
  children: ReactNode;
}

export default function PanelFiltros({ abierto, titulo = 'Filtros', onCerrar, onRestablecer, onAplicar, children }: PropsPanel) {
  const idTitulo = useId();
  const panelRef = useRef<HTMLDivElement>(null);
  // En una ref para que el efecto no se repita (y robe el foco) en cada render de la página.
  const cerrarRef = useRef(onCerrar);
  useEffect(() => { cerrarRef.current = onCerrar; });

  // Escape cierra; el foco entra al panel al abrir y vuelve al botón que lo abrió al cerrar.
  useEffect(() => {
    if (!abierto) return;
    const previo = document.activeElement as HTMLElement | null;
    panelRef.current?.focus();
    const alTeclear = (e: KeyboardEvent) => { if (e.key === 'Escape') cerrarRef.current(); };
    document.addEventListener('keydown', alTeclear);
    return () => { document.removeEventListener('keydown', alTeclear); previo?.focus(); };
  }, [abierto]);

  if (!abierto) return null;
  return (
    <div className="pf-fondo" onClick={onCerrar}>
      <div ref={panelRef} className="pf-panel" role="dialog" aria-modal="true" aria-labelledby={idTitulo} tabIndex={-1}
        onClick={e => e.stopPropagation()}>
        <div className="pf-cabecera">
          <button type="button" className="pf-cerrar" onClick={onCerrar} aria-label="Cerrar filtros"><X size={18} /></button>
          <h2 id={idTitulo} className="pf-titulo">{titulo}</h2>
          <span className="pf-cabecera-hueco" />
        </div>
        <div className="pf-cuerpo">{children}</div>
        <div className="pf-pie">
          <button type="button" className="pf-btn pf-btn-sec" onClick={onRestablecer}>Restablecer</button>
          <button type="button" className="pf-btn pf-btn-pri" onClick={onAplicar}>Aplicar</button>
        </div>
      </div>
    </div>
  );
}

// ─── Piezas para armar el contenido ───────────────────────────────────────────

export function SeccionFiltro({ titulo, children }: { titulo?: string; children: ReactNode }) {
  return (
    <section className="pf-seccion">
      {titulo && <h3 className="pf-seccion-titulo">{titulo}</h3>}
      {children}
    </section>
  );
}

export interface Opcion<T extends string> { valor: T; etiqueta: string; color?: string; icono?: ReactNode }

/** Control segmentado (una sola opción activa), como «Delivery / Pickup». */
export function Segmentado<T extends string>({ opciones, valor, onCambio, etiqueta }: {
  opciones: Opcion<T>[]; valor: T; onCambio: (v: T) => void; etiqueta: string;
}) {
  return (
    <div className="pf-segmentado" role="radiogroup" aria-label={etiqueta}>
      {opciones.map(o => (
        <button key={o.valor} type="button" role="radio" aria-checked={valor === o.valor}
          className={`pf-seg ${valor === o.valor ? 'pf-seg-on' : ''}`}
          style={valor === o.valor && o.color ? { background: o.color, borderColor: o.color } : undefined}
          onClick={() => onCambio(o.valor)}>
          {o.icono}{o.etiqueta}
        </button>
      ))}
    </div>
  );
}

/** Lista de opciones tipo radio, como «Ordenar por». */
export function ListaRadio<T extends string>({ opciones, valor, onCambio, nombre }: {
  opciones: Opcion<T>[]; valor: T; onCambio: (v: T) => void; nombre: string;
}) {
  return (
    <div className="pf-radios" role="radiogroup">
      {opciones.map(o => (
        <label key={o.valor} className="pf-radio">
          <input type="radio" name={nombre} value={o.valor} checked={valor === o.valor} onChange={() => onCambio(o.valor)} />
          {o.icono && <span className="pf-radio-icono" style={o.color ? { color: o.color } : undefined}>{o.icono}</span>}
          {o.etiqueta}
        </label>
      ))}
    </div>
  );
}

/** Interruptor de encendido/apagado con texto. */
export function Interruptor({ etiqueta, icono, activo, onCambio }: {
  etiqueta: string; icono?: ReactNode; activo: boolean; onCambio: (v: boolean) => void;
}) {
  return (
    <label className="pf-switch">
      <span className="pf-switch-texto">{icono}{etiqueta}</span>
      <input type="checkbox" role="switch" checked={activo} onChange={e => onCambio(e.target.checked)} />
      <span className="pf-switch-pista" aria-hidden="true" />
    </label>
  );
}
