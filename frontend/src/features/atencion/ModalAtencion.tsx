/**
 * Ventana "Atender incidencia": resumen listo para llamar o enviar, entidades sugeridas
 * y registro de quién la atiende (la municipalidad o un tercero).
 * Usa las clases de la página de gestión (gestion.css) para el marco del modal.
 */
import { useEffect, useId, useMemo, useState } from 'react';
import { Building2, Check, Copy, MessageCircle, Phone, Send, X } from 'lucide-react';
import { hayApi } from '../../config';
import { api, type AtencionEntrada } from '../../services/api';
import type { Incidencia, Reporte } from '../../types';
import IconoTipo from '../../components/IconoTipo';
import { COLOR_PRIORIDAD, ETIQUETA_PRIORIDAD, ETIQUETA_TIPO } from '../mapa/pines';
import { CONTACTOS, recomendarContactos, TITULO_GRUPO, type Contacto } from '../contactos/directorio';
import { resumenIncidencia } from './resumen';
import './atencion.css';

const OTRA = '__otra__';
const MAX_NOTA = 500;
const MAX_ENTIDAD = 100;

export interface ModalAtencionProps {
  inc: Incidencia;
  onCerrar: () => void;
  /** Guarda la atención. Debe lanzar un error si el servidor la rechaza. */
  onConfirmar: (atencion: AtencionEntrada) => Promise<void>;
}

function FilaEntidad({ c, resumen, elegida, onElegir }: {
  c: Contacto; resumen: string; elegida: boolean; onElegir: () => void;
}) {
  return (
    <li className={`at-entidad${elegida ? ' at-entidad-on' : ''}`}>
      <div className="at-entidad-datos">
        <span className="at-entidad-nombre">{c.nombre}</span>
        <span className="at-entidad-numero">{c.numero}</span>
      </div>
      <div className="at-entidad-acciones">
        <a className="at-btn at-btn-llamar" href={`tel:${c.tel}`} aria-label={`Llamar a ${c.nombre}`}>
          <Phone size={14} aria-hidden="true" /> Llamar
        </a>
        {c.whatsapp && (
          <a className="at-btn at-btn-wsp" href={`https://wa.me/${c.whatsapp}?text=${encodeURIComponent(resumen)}`}
            target="_blank" rel="noopener noreferrer" aria-label={`Enviar el resumen por WhatsApp a ${c.nombre}`}>
            <MessageCircle size={14} aria-hidden="true" />
          </a>
        )}
        <button type="button" className={`at-btn ${elegida ? 'at-btn-elegida' : ''}`} onClick={onElegir} aria-pressed={elegida}>
          {elegida ? <><Check size={14} aria-hidden="true" /> Asignada</> : 'Asignar'}
        </button>
      </div>
    </li>
  );
}

export default function ModalAtencion({ inc, onCerrar, onConfirmar }: ModalAtencionProps) {
  const idTitulo = useId();
  const [reportes, setReportes] = useState<Reporte[]>([]);
  const [responsable, setResponsable] = useState<'municipalidad' | 'tercero' | null>(null);
  const [entidadId, setEntidadId] = useState<string>('');
  const [otraEntidad, setOtraEntidad] = useState('');
  const [nota, setNota] = useState('');
  const [copiado, setCopiado] = useState(false);
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Las descripciones de los reportes enriquecen el resumen. Si fallan, se usa lo que hay.
  useEffect(() => {
    if (!hayApi) return;
    let activo = true;
    api.detalleAdmin(inc.id).then((d) => { if (activo) setReportes(d.reportes); }).catch(() => {});
    return () => { activo = false; };
  }, [inc.id]);

  // Escape cierra (salvo mientras se guarda).
  useEffect(() => {
    const tecla = (e: KeyboardEvent) => { if (e.key === 'Escape' && !guardando) onCerrar(); };
    document.addEventListener('keydown', tecla);
    return () => document.removeEventListener('keydown', tecla);
  }, [guardando, onCerrar]);

  const resumen = useMemo(() => resumenIncidencia(inc, reportes), [inc, reportes]);
  const { principales } = useMemo(() => recomendarContactos(inc.tipo, inc.severidad, inc), [inc]);
  const otrasEntidades = useMemo(
    () => CONTACTOS.filter((c) => !principales.some((p) => p.id === c.id)),
    [principales],
  );

  const entidad = entidadId === OTRA
    ? otraEntidad.trim()
    : CONTACTOS.find((c) => c.id === entidadId)?.nombre ?? '';
  const valido = responsable === 'municipalidad' || (responsable === 'tercero' && entidad.length > 0);

  function elegirEntidad(id: string) {
    setResponsable('tercero');
    setEntidadId(id);
  }

  async function copiar() {
    try {
      await navigator.clipboard.writeText(resumen);
      setCopiado(true);
      setTimeout(() => setCopiado(false), 1800);
    } catch {
      setError('No se pudo copiar. Selecciona el texto y cópialo a mano.');
    }
  }

  async function confirmar() {
    if (!valido || !responsable) return;
    setGuardando(true);
    setError(null);
    try {
      await onConfirmar({
        responsable,
        entidad: responsable === 'tercero' ? entidad.slice(0, MAX_ENTIDAD) : null,
        nota: nota.trim() ? nota.trim().slice(0, MAX_NOTA) : null,
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : 'No se pudo guardar.');
      setGuardando(false);
    }
  }

  const colorP = COLOR_PRIORIDAD[inc.prioridad];
  return (
    <div className="ge-overlay at-overlay" role="dialog" aria-modal="true" aria-labelledby={idTitulo}>
      <div className="ge-modal at-modal">
        <div className="ge-modal-head" style={{ borderTop: `3px solid ${colorP}` }}>
          <div className="ge-modal-title">
            <span className="ge-modal-icono" style={{ color: colorP }}><IconoTipo tipo={inc.tipo} size={26} /></span>
            <div>
              <h2 id={idTitulo} className="ge-modal-h2">Atender: {ETIQUETA_TIPO[inc.tipo]}</h2>
              <span className="ge-modal-id" style={{ color: colorP }}>{ETIQUETA_PRIORIDAD[inc.prioridad]}</span>
            </div>
          </div>
          <button className="ge-cerrar" onClick={onCerrar} disabled={guardando} aria-label="Cerrar"><X size={18} /></button>
        </div>

        <div className="ge-modal-body">
          {/* 1. Resumen */}
          <section className="ge-bloque">
            <p className="ge-bloque-label">Resumen para la llamada</p>
            <pre className="at-resumen" tabIndex={0}>{resumen}</pre>
            <div className="at-resumen-acciones">
              <button type="button" className="at-btn" onClick={() => void copiar()}>
                {copiado ? <><Check size={14} aria-hidden="true" /> Copiado</> : <><Copy size={14} aria-hidden="true" /> Copiar resumen</>}
              </button>
              <a className="at-btn at-btn-wsp-texto" href={`https://wa.me/?text=${encodeURIComponent(resumen)}`}
                target="_blank" rel="noopener noreferrer">
                <Send size={14} aria-hidden="true" /> Compartir por WhatsApp
              </a>
            </div>
          </section>

          {/* 2. Entidades sugeridas */}
          <section className="ge-bloque">
            <p className="ge-bloque-label">Entidades sugeridas para esta emergencia</p>
            <ul className="at-entidades">
              {principales.map((c) => (
                <FilaEntidad key={c.id} c={c} resumen={resumen}
                  elegida={responsable === 'tercero' && entidadId === c.id} onElegir={() => elegirEntidad(c.id)} />
              ))}
            </ul>
          </section>

          {/* 3. Quién la atiende */}
          <fieldset className="ge-bloque at-quien">
            <legend className="ge-bloque-label">¿Quién la atiende?</legend>
            <label className={`at-opcion${responsable === 'municipalidad' ? ' at-opcion-on' : ''}`}>
              <input type="radio" name="responsable" checked={responsable === 'municipalidad'}
                onChange={() => setResponsable('municipalidad')} />
              <Building2 size={15} aria-hidden="true" /> La propia municipalidad
            </label>
            <label className={`at-opcion${responsable === 'tercero' ? ' at-opcion-on' : ''}`}>
              <input type="radio" name="responsable" checked={responsable === 'tercero'}
                onChange={() => setResponsable('tercero')} />
              <Phone size={15} aria-hidden="true" /> Un tercero (otra entidad)
            </label>
            {responsable === 'tercero' && (
              <div className="at-tercero">
                <select className="ge-select" value={entidadId} onChange={(e) => setEntidadId(e.target.value)}
                  aria-label="Entidad que la atiende">
                  <option value="" disabled>Elige la entidad…</option>
                  <optgroup label="Sugeridas">
                    {principales.map((c) => <option key={c.id} value={c.id}>{c.nombre}</option>)}
                  </optgroup>
                  {(Object.keys(TITULO_GRUPO) as Array<keyof typeof TITULO_GRUPO>).map((g) => {
                    const del = otrasEntidades.filter((c) => c.grupo === g);
                    return del.length ? (
                      <optgroup key={g} label={TITULO_GRUPO[g]}>
                        {del.map((c) => <option key={c.id} value={c.id}>{c.nombre}</option>)}
                      </optgroup>
                    ) : null;
                  })}
                  <option value={OTRA}>Otra entidad…</option>
                </select>
                {entidadId === OTRA && (
                  <input className="ge-select" type="text" maxLength={MAX_ENTIDAD} placeholder="Nombre de la entidad"
                    value={otraEntidad} onChange={(e) => setOtraEntidad(e.target.value)} aria-label="Nombre de la otra entidad" autoFocus />
                )}
              </div>
            )}
          </fieldset>

          <label className="ge-bloque">
            <span className="ge-bloque-label">Nota (opcional)</span>
            <textarea className="ge-select at-nota" rows={2} maxLength={MAX_NOTA} value={nota}
              placeholder="Ej.: Bomberos envía una unidad, contacto: Sgto. Pérez"
              onChange={(e) => setNota(e.target.value)} />
          </label>
        </div>

        <div className="ge-modal-pie">
          {error && <span role="alert" className="at-error">{error}</span>}
          <button className="ge-btn-cancelar" onClick={onCerrar} disabled={guardando}>Cancelar</button>
          <button className="ge-btn-guardar" onClick={() => void confirmar()} disabled={!valido || guardando}>
            {guardando ? 'Guardando…' : 'Marcar como atendida'}
          </button>
        </div>
      </div>
    </div>
  );
}
