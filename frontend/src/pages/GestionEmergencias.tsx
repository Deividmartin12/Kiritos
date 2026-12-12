/**
 * GestionEmergencias.tsx — Pantalla 3 (ruta /municipalidad/gestion)
 * RF08: visualizar reportes · RF09: detalles, foto, ubicación, clasificación
 * RF10: modificar prioridad · RF11: actualizar estado
 * Vista de lista y vista de mapa sobre las mismas incidencias (GET /admin/incidencias).
 */
import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { Toaster, toast } from 'sonner';
import { ArrowUpDown, Building2, Camera, Check, ChevronDown, ChevronUp, Clock, Eye, FileText, FilterX, Flame, Info, Layers, List, ListTree, Map as MapaIcono, MapPin, Phone, Radio, RefreshCw, RotateCcw, Users, WifiOff, X } from 'lucide-react';
import { RUTA_DASHBOARD, useAuth } from '../features/auth/contextoAuth';
import { useIncidencias } from '../features/incidencias/useIncidencias';
import { useAvisosPanel } from '../features/incidencias/useAvisosPanel';
import type { AvisoIncidencia } from '../services/avisosPanel';
import MapaIncidencias from '../features/mapa/MapaIncidencias';
import IconoTipo from '../components/IconoTipo';
import PanelFiltros, { BotonFiltros, Interruptor, ListaRadio, Segmentado, SeccionFiltro } from '../components/filtros/PanelFiltros';
import MiniMapa from '../features/mapa/MiniMapa';
import { hayApi, hayCognito } from '../config';
import { api, type AtencionEntrada, type CambiosIncidencia } from '../services/api';
import ModalAtencion from '../features/atencion/ModalAtencion';
import { COLOR_ESTADO, COLOR_PRIORIDAD, ETIQUETA_PRIORIDAD, ETIQUETA_TIPO } from '../features/mapa/pines';
import type { Atencion, EstadoIncidencia, Incidencia, PrioridadNivel, Reporte, TipoIncidencia } from '../types';
import './gestion.css';

// ─── Helpers ──────────────────────────────────────────────────────────────────

function tiempoRelativo(iso: string): string {
  const m = Math.floor((Date.now() - new Date(iso).getTime()) / 60_000);
  if (m < 1) return 'ahora';
  if (m < 60) return `hace ${m} min`;
  const h = Math.floor(m / 60);
  if (h < 24) return `hace ${h}h`;
  return `hace ${Math.floor(h / 24)}d`;
}

const ESTADOS_POSIBLES: { valor: EstadoIncidencia; label: string }[] = [
  { valor: 'pendiente', label: 'Pendiente' },
  { valor: 'atendido',  label: 'Atendido'  },
];

const PRIORIDADES_POSIBLES: { valor: PrioridadNivel; label: string }[] = [
  { valor: 'alta', label: 'Alta' },
  { valor: 'media', label: 'Media' },
  { valor: 'baja', label: 'Baja' },
];

// ─── Detalle / edición de una incidencia ──────────────────────────────────────
// Mismo contenido en dos presentaciones: panel a la derecha del mapa, o modal en la vista de lista.
function Contenedor({ variante, children }: { variante: 'modal' | 'lateral'; children: ReactNode }) {
  if (variante === 'lateral') {
    return <aside className="ge-detalle-lateral" aria-label="Detalle de la incidencia">{children}</aside>;
  }
  return (
    <div className="ge-overlay" role="dialog" aria-modal="true">
      <div className="ge-modal">{children}</div>
    </div>
  );
}

function FotosReportes({ reportes, cargando, onVencida }: { reportes: Reporte[]; cargando: boolean; onVencida: () => void }) {
  const conFoto = reportes.filter(r => r.foto_url);
  // Una URL vencida o rota no debe pedir el detalle en bucle: se reintenta una sola vez.
  const [reintentada, setReintentada] = useState(false);
  const [fallidas, setFallidas] = useState<Set<string>>(new Set());
  function alFallar(id: string) {
    if (!reintentada) { setReintentada(true); onVencida(); return; }
    setFallidas(prev => new Set(prev).add(id));
  }
  return (
    <div className="ge-bloque">
      <p className="ge-bloque-label">{conFoto.length > 1 ? `Fotografías adjuntas (${conFoto.length})` : 'Fotografía adjunta'}</p>
      {cargando && conFoto.length === 0 && <div className="ge-foto-placeholder">Cargando foto…</div>}
      {!cargando && conFoto.length === 0 && (
        <div className="ge-foto-placeholder"><Camera size={16} className="ge-ico-inline" /> {hayApi ? 'No se pudo obtener la foto.' : 'Modo demostración: sin foto real.'}</div>
      )}
      <div className="ge-fotos">
        {conFoto.map(r => fallidas.has(r.id) ? (
          <div key={r.id} className="ge-foto-placeholder">No se pudo cargar la foto. Cierra y vuelve a abrir el detalle.</div>
        ) : (
          <a key={r.id} href={r.foto_url!} target="_blank" rel="noopener noreferrer" className="ge-foto-enlace" title="Abrir la foto en tamaño completo">
            <img src={r.foto_url!} alt={r.descripcion ? `Foto del reporte: ${r.descripcion}` : 'Foto del reporte'} className="ge-foto-img" loading="lazy" onError={() => alFallar(r.id)} />
          </a>
        ))}
      </div>
    </div>
  );
}

/** "Municipalidad" o el nombre de la entidad que la atiende. */
function quienAtiende(a: Atencion): string {
  return a.responsable === 'municipalidad' ? 'Municipalidad' : (a.entidad ?? 'Tercero');
}

function QuienAtiende({ a }: { a: Atencion }) {
  const Icono = a.responsable === 'municipalidad' ? Building2 : Phone;
  return (
    <span className="ge-quien" title={`Atendida por ${quienAtiende(a)}${a.nota ? ` · ${a.nota}` : ''}`}>
      <Icono size={12} aria-hidden="true" /><span>{quienAtiende(a)}</span>
    </span>
  );
}

function PanelDetalle({
  inc, variante, onCerrar, onGuardar, onAtender, onVolverPendiente,
}: {
  inc: Incidencia; variante: 'modal' | 'lateral'; onCerrar: () => void;
  onGuardar: (id: string, cambios: CambiosIncidencia) => Promise<void>;
  onAtender: () => void; onVolverPendiente: () => void;
}) {
  const [prioridad, setPrioridad] = useState<PrioridadNivel>(inc.prioridad);
  const [guardado, setGuardado] = useState(false);
  const [guardando, setGuardando] = useState(false);
  const [errorGuardar, setErrorGuardar] = useState<string | null>(null);
  const [reportes, setReportes] = useState<Reporte[]>([]);
  const [cargandoReportes, setCargandoReportes] = useState(hayApi);
  // Sube para volver a pedir el detalle (las URL de las fotos vencen a los 15 minutos).
  const [recarga, setRecarga] = useState(0);

  // Reportes individuales de la incidencia (descripción y resumen de la IA).
  useEffect(() => {
    if (!hayApi) return;
    let activo = true;
    api.detalleAdmin(inc.id)
      .then(d => { if (activo) setReportes(d.reportes); })
      .catch(() => { })
      .finally(() => { if (activo) setCargandoReportes(false); });
    return () => { activo = false; };
  }, [inc.id, recarga]);

  async function handleGuardar() {
    setGuardando(true);
    setErrorGuardar(null);
    try {
      await onGuardar(inc.id, { prioridad });
      setGuardado(true);
      setTimeout(() => setGuardado(false), 1800);
    } catch (e) {
      setErrorGuardar(e instanceof Error ? e.message : 'No se pudo guardar.');
    } finally {
      setGuardando(false);
    }
  }

  const colorP = COLOR_PRIORIDAD[prioridad];

  return (
    <Contenedor variante={variante}>
      {/* Cabecera */}
      <div className="ge-modal-head" style={{ borderTop: `3px solid ${colorP}` }}>
        <div className="ge-modal-title">
          <span className="ge-modal-icono" style={{ color: colorP }}><IconoTipo tipo={inc.tipo} size={28} /></span>
          <div>
            <h2 className="ge-modal-h2" style={{ color: colorP }}>{ETIQUETA_TIPO[inc.tipo]}</h2>
            <span className="ge-modal-id">ID: {inc.id}</span>
          </div>
        </div>
        <button className="ge-cerrar" onClick={onCerrar} aria-label="Cerrar"><X size={18} /></button>
      </div>

      <div className="ge-modal-body">
        {/* Descripción */}
        {inc.descripcion && (
          <div className="ge-bloque">
            <p className="ge-bloque-label">Descripción</p>
            <p className="ge-bloque-texto">{inc.descripcion}</p>
          </div>
        )}

        {/* Reportes individuales (de la API) */}
        {reportes.length > 0 && (
          <div className="ge-bloque">
            <p className="ge-bloque-label">Reportes ({reportes.length})</p>
            {reportes.map(r => (
              <p key={r.id} className="ge-bloque-texto">
                {r.descripcion || r.clasificacion.resumen || 'Sin descripción'}
                {r.foto_key && <Camera size={13} className="ge-ico-inline" aria-label="Con foto" />}
              </p>
            ))}
          </div>
        )}

        {/* Clasificación de la IA */}
        <div className="ge-bloque ge-bloque-ia">
          <p className="ge-bloque-label">Clasificación IA</p>
          <div className="ge-ia-fila">
            <span>Tipo:</span>
            <strong>{ETIQUETA_TIPO[inc.tipo]}</strong>
          </div>
          <div className="ge-ia-fila">
            <span>Severidad:</span>
            <strong>{inc.severidad.charAt(0).toUpperCase() + inc.severidad.slice(1)}</strong>
          </div>
          <div className="ge-ia-fila">
            <span>Prioridad asignada:</span>
            <span className="ge-badge" style={{ background: `${COLOR_PRIORIDAD[inc.prioridad]}18`, color: COLOR_PRIORIDAD[inc.prioridad], border: `1px solid ${COLOR_PRIORIDAD[inc.prioridad]}45` }}>
              {ETIQUETA_PRIORIDAD[inc.prioridad]}
            </span>
          </div>
          <p className="ge-ia-nota"><Info size={12} className="ge-ico-inline" /> Clasificación generada automáticamente. Puede ser modificada.</p>
        </div>

        {/* Estadísticas */}
        <div className="ge-bloque ge-stats">
          <div className="ge-stat-item">
            <span className="ge-stat-n">{inc.num_personas}</span>
            <span className="ge-stat-l">Personas</span>
          </div>
          <div className="ge-stat-item">
            <span className="ge-stat-n">{inc.num_reportes}</span>
            <span className="ge-stat-l">Reportes</span>
          </div>
          <div className="ge-stat-item">
            <span className="ge-stat-n">{inc.con_foto ? <Check size={18} /> : '—'}</span>
            <span className="ge-stat-l">Con foto</span>
          </div>
          <div className="ge-stat-item">
            <span className="ge-stat-n">{tiempoRelativo(inc.ultimo_reporte)}</span>
            <span className="ge-stat-l">Último rep.</span>
          </div>
        </div>

        {/* Ubicación */}
        <div className="ge-bloque">
          <p className="ge-bloque-label">Ubicación</p>
          <div className="ge-ubicacion">
            <MapPin size={13} />
            <span>Lat {inc.lat.toFixed(5)}, Lon {inc.lon.toFixed(5)}</span>

          </div>
          <MiniMapa lat={inc.lat} lon={inc.lon} color={colorP} />
        </div>

        {/* Fotos de los reportes (URL firmada por la API, solo personal) */}
        {inc.con_foto && (
          <FotosReportes
            reportes={reportes}
            cargando={cargandoReportes}
            onVencida={() => setRecarga(n => n + 1)}
          />
        )}

        {/* RF10: Modificar prioridad */}
        <div className="ge-bloque">
          <p className="ge-bloque-label">Modificar prioridad</p>
          <div className="ge-select-grupo">
            {PRIORIDADES_POSIBLES.map(({ valor, label }) => (
              <button key={valor}
                className={`ge-sel-btn ${prioridad === valor ? 'ge-sel-btn-on' : ''}`}
                style={prioridad === valor ? { background: `${COLOR_PRIORIDAD[valor]}18`, color: COLOR_PRIORIDAD[valor], borderColor: COLOR_PRIORIDAD[valor] } : {}}
                onClick={() => setPrioridad(valor)}>
                {label}
              </button>
            ))}
          </div>
        </div>

        {/* Estado: quién la atiende */}
        <div className={`ge-bloque${inc.atencion ? ' ge-bloque-atencion' : ''}`}>
          <p className="ge-bloque-label">Estado</p>
          {inc.atencion ? (
            <>
              <p className="ge-bloque-texto">
                <strong>Atendida por {quienAtiende(inc.atencion)}</strong> · {tiempoRelativo(inc.atencion.fecha)}
              </p>
              {inc.atencion.nota && <p className="ge-bloque-texto">{inc.atencion.nota}</p>}
              <div className="ge-select-grupo">
                <button type="button" className="ge-sel-btn ge-btn-ico" onClick={onVolverPendiente}>
                  <RotateCcw size={14} /> Volver a pendiente
                </button>
              </div>
            </>
          ) : (
            <div className="ge-select-grupo">
              <span className="ge-bloque-texto">Pendiente: nadie la atiende todavía.</span>
              <button type="button" className="ge-sel-btn ge-btn-ico ge-sel-btn-on" onClick={onAtender}>
                <Phone size={14} /> Atender…
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Pie del modal */}
      <div className="ge-modal-pie">
        <button className="ge-btn-cancelar" onClick={onCerrar}>{variante === 'lateral' ? 'Cerrar' : 'Cancelar'}</button>
        {errorGuardar && <span role="alert" style={{ color: '#dc2626', marginRight: 'auto' }}>{errorGuardar}</span>}
        <button className="ge-btn-guardar" onClick={handleGuardar} disabled={guardando}
          style={{ background: guardado ? '#16a34a' : undefined }}>
          {guardado ? <><Check size={14} className="ge-ico-inline" /> Guardado</> : guardando ? 'Guardando…' : 'Guardar prioridad'}
        </button>
      </div>
    </Contenedor>
  );
}

// ─── Orden y filtros rápidos ──────────────────────────────────────────────────

type ColumnaOrden = 'prioridad' | 'actualizacion' | 'personas';
type DirOrden = 'asc' | 'desc';
type CambioRapido = { prioridad?: PrioridadNivel; estado?: 'pendiente' };

const PESO_PRIORIDAD: Record<PrioridadNivel, number> = { alta: 3, media: 2, baja: 1 };
const esPendiente = (i: Incidencia) => i.estado === 'pendiente';
// Crítica: prioridad alta y todavía sin atender.
const esCritica = (i: Incidencia) => i.prioridad === 'alta' && esPendiente(i);

function comparar(a: Incidencia, b: Incidencia, col: ColumnaOrden, dir: DirOrden): number {
  const f = dir === 'asc' ? 1 : -1;
  const porFecha = b.ultimo_reporte.localeCompare(a.ultimo_reporte); // más reciente primero
  if (col === 'actualizacion') return f * -porFecha || 0;
  if (col === 'personas') return f * (a.num_personas - b.num_personas) || porFecha;
  return f * (PESO_PRIORIDAD[a.prioridad] - PESO_PRIORIDAD[b.prioridad]) || porFecha;
}

// ─── Panel de filtros ─────────────────────────────────────────────────────────

interface FiltrosOperador {
  estado: EstadoIncidencia | 'todos';
  prioridad: PrioridadNivel | 'todas';
  tipo: TipoIncidencia | 'todos';
  orden: ColumnaOrden;
  criticas: boolean;
  sinAtender: boolean;
  conFoto: boolean;
  quien: FiltroQuien;
}

type FiltroQuien = 'todos' | 'municipalidad' | 'tercero';
const FILTROS_INICIALES: FiltrosOperador = {
  estado: 'todos', prioridad: 'todas', tipo: 'todos', orden: 'prioridad',
  criticas: false, sinAtender: false, conFoto: false, quien: 'todos',
};

function ContenidoFiltros({ f, set }: { f: FiltrosOperador; set: (c: Partial<FiltrosOperador>) => void }) {
  return (
    <>
      <SeccionFiltro>
        <Segmentado etiqueta="Estado" valor={f.estado} onCambio={estado => set({ estado })}
          opciones={[{ valor: 'todos', etiqueta: 'Todos' }, ...ESTADOS_POSIBLES.map(e => ({ valor: e.valor, etiqueta: e.label }))]} />
      </SeccionFiltro>
      <SeccionFiltro titulo="Atendida por">
        <Segmentado etiqueta="Atendida por" valor={f.quien} onCambio={quien => set({ quien })} opciones={[
          { valor: 'todos', etiqueta: 'Todos' },
          { valor: 'municipalidad', etiqueta: 'Municipalidad' },
          { valor: 'tercero', etiqueta: 'Terceros' },
        ]} />
      </SeccionFiltro>
      <SeccionFiltro titulo="Ordenar por">
        <ListaRadio nombre="ge-orden" valor={f.orden} onCambio={orden => set({ orden })} opciones={[
          { valor: 'prioridad', etiqueta: 'Prioridad' },
          { valor: 'actualizacion', etiqueta: 'Más recientes' },
          { valor: 'personas', etiqueta: 'Más personas afectadas' },
        ]} />
      </SeccionFiltro>
      <SeccionFiltro titulo="Prioridad">
        <Segmentado etiqueta="Prioridad" valor={f.prioridad} onCambio={prioridad => set({ prioridad })}
          opciones={[{ valor: 'todas', etiqueta: 'Todas' }, ...PRIORIDADES_POSIBLES.map(p => ({ valor: p.valor, etiqueta: p.label, color: COLOR_PRIORIDAD[p.valor] }))]} />
      </SeccionFiltro>
      <SeccionFiltro titulo="Tipo de emergencia">
        <ListaRadio nombre="ge-tipo" valor={f.tipo} onCambio={tipo => set({ tipo })} opciones={[
          { valor: 'todos', etiqueta: 'Todos los tipos' },
          ...(['inundacion', 'atoro', 'otro'] as TipoIncidencia[]).map(t => ({ valor: t, etiqueta: ETIQUETA_TIPO[t], icono: <IconoTipo tipo={t} size={14} /> })),
        ]} />
      </SeccionFiltro>
      <SeccionFiltro titulo="Mostrar solo">
        <Interruptor etiqueta="Críticas" icono={<Flame size={14} />} activo={f.criticas} onCambio={criticas => set({ criticas })} />
        <Interruptor etiqueta="Sin atender" icono={<Clock size={14} />} activo={f.sinAtender} onCambio={sinAtender => set({ sinAtender })} />
        <Interruptor etiqueta="Con foto" icono={<Camera size={14} />} activo={f.conFoto} onCambio={conFoto => set({ conFoto })} />
      </SeccionFiltro>
    </>
  );
}

// ─── Panel lateral de resumen ─────────────────────────────────────────────────

interface PropsResumen {
  datos: Incidencia[];
  filPrio: PrioridadNivel | 'todas';
  filEst: string;
  filTipo: string;
  soloCriticas: boolean;
  filQuien: FiltroQuien;
  onQuien: (q: 'municipalidad' | 'tercero') => void;
  onPrio: (p: PrioridadNivel) => void;
  onEstado: (e: EstadoIncidencia) => void;
  onTipo: (t: TipoIncidencia) => void;
  onCriticas: () => void;
}

function KpiFila({ activo, onClick, color, etiqueta, valor, total, icono }: {
  activo: boolean; onClick: () => void; color: string; etiqueta: string; valor: number; total: number; icono?: React.ReactNode;
}) {
  const pct = total > 0 ? Math.round((valor / total) * 100) : 0;
  return (
    <button type="button" className={`ge-kpi ${activo ? 'ge-kpi-on' : ''}`} onClick={onClick} aria-pressed={activo}
      style={{ ['--kpi' as string]: color }}>
      <span className="ge-kpi-top">
        <span className="ge-kpi-label">{icono ?? <span className="ge-kpi-punto" />}{etiqueta}</span>
        <span className="ge-kpi-valor">{valor}</span>
      </span>
      <span className="ge-kpi-barra"><span style={{ width: `${pct}%` }} /></span>
    </button>
  );
}

function PanelResumen({ datos, filPrio, filEst, filTipo, soloCriticas, filQuien, onQuien, onPrio, onEstado, onTipo, onCriticas }: PropsResumen) {
  const total = datos.length;
  const pendientes = datos.filter(esPendiente).length;
  const criticas = datos.filter(esCritica).length;
  const cuenta = (fn: (i: Incidencia) => boolean) => datos.filter(fn).length;
  return (
    <aside className="ge-lateral" aria-label="Resumen de incidencias">
      <div className="ge-resumen-total">
        <div><span className="ge-resumen-n">{pendientes}</span><span className="ge-resumen-l">pendientes de {total}</span></div>
        <button type="button" className={`ge-critica ${soloCriticas ? 'ge-critica-on' : ''}`} onClick={onCriticas} aria-pressed={soloCriticas}>
          <Flame size={14} /> {criticas} críticas
        </button>
      </div>

      <section className="ge-lat-sec">
        <h3 className="ge-lat-h">Prioridad</h3>
        {PRIORIDADES_POSIBLES.map(({ valor, label }) => (
          <KpiFila key={valor} activo={filPrio === valor} onClick={() => onPrio(valor)} color={COLOR_PRIORIDAD[valor]}
            etiqueta={label} valor={cuenta(i => i.prioridad === valor)} total={total} />
        ))}
      </section>

      <section className="ge-lat-sec">
        <h3 className="ge-lat-h">Estado</h3>
        {ESTADOS_POSIBLES.map(({ valor, label }) => (
          <KpiFila key={valor} activo={filEst === valor} onClick={() => onEstado(valor)} color={COLOR_ESTADO[valor]}
            etiqueta={label} valor={cuenta(i => i.estado === valor)} total={total} />
        ))}
      </section>

      <section className="ge-lat-sec">
        <h3 className="ge-lat-h">Atendida por</h3>
        <KpiFila activo={filQuien === 'municipalidad'} onClick={() => onQuien('municipalidad')} color={COLOR_ESTADO.atendido}
          etiqueta="Municipalidad" valor={cuenta(i => i.atencion?.responsable === 'municipalidad')} total={total}
          icono={<Building2 size={13} />} />
        <KpiFila activo={filQuien === 'tercero'} onClick={() => onQuien('tercero')} color={COLOR_ESTADO.atendido}
          etiqueta="Terceros" valor={cuenta(i => i.atencion?.responsable === 'tercero')} total={total}
          icono={<Phone size={13} />} />
      </section>
      <section className="ge-lat-sec">
        <h3 className="ge-lat-h">Tipo</h3>
        {(['inundacion', 'atoro', 'otro'] as TipoIncidencia[]).map(t => (
          <KpiFila key={t} activo={filTipo === t} onClick={() => onTipo(t)} color="#475569"
            etiqueta={ETIQUETA_TIPO[t]} valor={cuenta(i => i.tipo === t)} total={total}
            icono={<IconoTipo tipo={t} size={13} />} />
        ))}
      </section>
    </aside>
  );
}

// ─── Fila de tabla ────────────────────────────────────────────────────────────

function Chips({ personas, reportes, foto }: { personas?: number; reportes?: number; foto: boolean }) {
  return (
    <span className="ge-chips">
      {personas !== undefined && <span className="ge-chip" title="Personas distintas"><Users size={12} /> {personas}</span>}
      {reportes !== undefined && <span className="ge-chip" title="Reportes"><FileText size={12} /> {reportes}</span>}
      {foto && <span className="ge-chip" title="Con foto"><Camera size={12} /> Foto</span>}
    </span>
  );
}

function FilaIncidencia({ inc, ocupada, nueva, onDetalle, onCambio, onAtender }: {
  inc: Incidencia; ocupada: boolean; nueva: boolean; onDetalle: () => void; onCambio: (c: CambioRapido) => void;
  onAtender: () => void;
}) {
  const color = COLOR_PRIORIDAD[inc.prioridad];
  const alto = (e: React.SyntheticEvent) => e.stopPropagation();
  return (
    <tr className={`ge-fila ge-fila-click ${ocupada ? 'ge-fila-ocupada' : ''} ${nueva ? 'ge-fila-nueva' : ''}`}
      style={{ ['--prio' as string]: color }} onClick={onDetalle}>
      <td className="ge-td ge-td-tipo">
        <span className="ge-tipo-icono" style={{ color }}><IconoTipo tipo={inc.tipo} size={16} /></span>
        <span style={{ color, fontWeight: 600 }}>{ETIQUETA_TIPO[inc.tipo]}</span>
      </td>
      <td className="ge-td ge-td-desc">
        <span className="ge-desc-texto">{inc.descripcion ?? '—'}</span>
        <Chips personas={inc.num_personas} reportes={inc.num_reportes} foto={inc.con_foto} />
      </td>
      <td className="ge-td" onClick={alto}>
        <select className="ge-pill-select" value={inc.prioridad} disabled={ocupada} aria-label="Cambiar prioridad"
          style={{ background: `${color}18`, color, borderColor: `${color}55` }}
          onChange={e => onCambio({ prioridad: e.target.value as PrioridadNivel })}>
          {PRIORIDADES_POSIBLES.map(({ valor, label }) => <option key={valor} value={valor}>{label}</option>)}
        </select>
      </td>
      <td className="ge-td" onClick={alto}>
        <select className="ge-pill-select" value={inc.estado} disabled={ocupada} aria-label="Cambiar estado"
          style={{ color: COLOR_ESTADO[inc.estado], borderColor: `${COLOR_ESTADO[inc.estado]}55` }}
          onChange={e => {
            // Atender necesita saber quién la atiende: abre la ventana en lugar de guardar.
            if (e.target.value === 'atendido') onAtender();
            else if (window.confirm(`¿Volver a pendiente? Se borrará que la atiende ${inc.atencion ? quienAtiende(inc.atencion) : 'alguien'}.`)) onCambio({ estado: 'pendiente' });
          }}>
          {ESTADOS_POSIBLES.map(({ valor, label }) => <option key={valor} value={valor}>{label}</option>)}
        </select>
        {inc.atencion && <QuienAtiende a={inc.atencion} />}
      </td>
      <td className="ge-td ge-td-t">{tiempoRelativo(inc.ultimo_reporte)}</td>
      <td className="ge-td" onClick={alto}>
        <span className="ge-acciones">
          {esPendiente(inc) && (
            <button className="ge-btn-accion ge-btn-atender" disabled={ocupada} onClick={onAtender}
              title="Ver el resumen para llamar y registrar quién la atiende">
              <Phone size={12} /> Atender
            </button>
          )}
          <button className="ge-btn-accion" onClick={onDetalle} aria-label="Ver detalle" title="Ver detalle"><Eye size={14} /></button>
        </span>
      </td>
    </tr>
  );
}

// ─── Fila de reporte individual ───────────────────────────────────────────────
interface ReporteFila { reporte: Reporte; inc: Incidencia }

function FilaReporte({ reporte, inc, onDetalle }: ReporteFila & { onDetalle: () => void }) {
  const color = COLOR_PRIORIDAD[inc.prioridad];
  return (
    <tr className="ge-fila ge-fila-click" style={{ ['--prio' as string]: color }} onClick={onDetalle}>
      <td className="ge-td ge-td-tipo">
        <span className="ge-tipo-icono" style={{ color }}><IconoTipo tipo={inc.tipo} size={16} /></span>
        <span style={{ color, fontWeight: 600 }}>{ETIQUETA_TIPO[inc.tipo]}</span>
      </td>
      <td className="ge-td ge-td-desc">
        <span className="ge-desc-texto">{reporte.descripcion || reporte.clasificacion.resumen || '—'}</span>
        <Chips foto={!!reporte.foto_key} />
      </td>
      <td className="ge-td ge-td-usuario" title={reporte.identidad}>
        <span className="ge-badge ge-badge-neutro">{reporte.tipo_identidad === 'cuenta' ? 'Cuenta' : 'Invitado'}</span>
        <span className="ge-usuario-id">{reporte.identidad.slice(0, 8)}</span>
      </td>
      <td className="ge-td ge-td-t">{tiempoRelativo(reporte.fecha)}</td>
      <td className="ge-td" onClick={e => e.stopPropagation()}>
        <button className="ge-btn-accion" onClick={onDetalle}><Eye size={14} /> Incidencia</button>
      </td>
    </tr>
  );
}

/** Reportes sintéticos para el modo demostración (sin API). */
function reportesMock(inc: Incidencia): Reporte[] {
  const n = Math.max(1, inc.num_reportes);
  return Array.from({ length: n }, (_, k) => ({
    id: `${inc.id}-r${k + 1}`,
    incidencia_id: inc.id,
    identidad: `demo${(k % Math.max(1, inc.num_personas)) + 1}-${inc.id}`,
    tipo_identidad: k % 3 === 0 ? 'cuenta' : 'invitado',
    descripcion: inc.descripcion,
    foto_key: inc.con_foto && k === 0 ? 'demo' : undefined,
    lat: inc.lat, lon: inc.lon, geohash: inc.geohash,
    clasificacion: { tipo: inc.tipo, severidad: inc.severidad, confianza: 1 },
    fecha: new Date(new Date(inc.ultimo_reporte).getTime() - k * 4 * 60_000).toISOString(),
  }));
}

function ThOrden({ col, etiqueta, orden, onOrden }: {
  col: ColumnaOrden; etiqueta: string; orden: { col: ColumnaOrden; dir: DirOrden }; onOrden: (c: ColumnaOrden) => void;
}) {
  const activo = orden.col === col;
  const Icono = !activo ? ArrowUpDown : orden.dir === 'asc' ? ChevronUp : ChevronDown;
  return (
    <th className="ge-th" aria-sort={activo ? (orden.dir === 'asc' ? 'ascending' : 'descending') : 'none'}>
      <button type="button" className={`ge-th-btn ${activo ? 'ge-th-btn-on' : ''}`} onClick={() => onOrden(col)}>
        {etiqueta} <Icono size={12} />
      </button>
    </th>
  );
}

// ─── Página ───────────────────────────────────────────────────────────────────

export default function GestionEmergencias() {
  const { todas: datos, setTodas: setDatos, cargando, error, recargar } = useIncidencias('admin');
  const { sesion, cerrarSesion } = useAuth();
  const [vista, setVista] = useState<'lista' | 'mapa'>('lista');
  const [detalle, setDetalle] = useState<Incidencia | null>(null);
  // Pin tocado en el mapa (su popup está abierto). Distinto de `detalle`, que es lo que muestra el panel.
  const [seleccionada, setSeleccionada] = useState<Incidencia | null>(null);
  const [busqueda, setBusqueda] = useState('');
  const [filTipo,  setFilTipo]  = useState<string>('todos');
  const [filEst,   setFilEst]   = useState<string>('todos');
  const [filPrio,  setFilPrio]  = useState<PrioridadNivel | 'todas'>('todas');
  const [soloCriticas, setSoloCriticas] = useState(false);
  const [soloSinAtender, setSoloSinAtender] = useState(false);
  const [filQuien, setFilQuien] = useState<FiltroQuien>('todos');
  // Incidencia cuya ventana "Atender" está abierta.
  const [atendiendo, setAtendiendo] = useState<Incidencia | null>(null);
  const [soloFoto, setSoloFoto] = useState(false);
  const [orden, setOrden] = useState<{ col: ColumnaOrden; dir: DirOrden }>({ col: 'prioridad', dir: 'desc' });
  const [agrupar, setAgrupar] = useState<'incidencias' | 'reportes'>('incidencias');
  const [reportesPor, setReportesPor] = useState<Record<string, Reporte[]>>({});
  const [cargandoRep, setCargandoRep] = useState(false);
  const [ocupadas, setOcupadas] = useState<Set<string>>(new Set());
  const [errorRapido, setErrorRapido] = useState<string | null>(null);
  const [recientes, setRecientes] = useState<Set<string>>(new Set());

  // ── Avisos en vivo (WebSocket del chat, canal panel) ──
  function marcarReciente(id: string) {
    setRecientes(s => new Set(s).add(id));
    setTimeout(() => setRecientes(s => { const n = new Set(s); n.delete(id); return n; }), 10_000);
  }
  function verDesdeAviso(inc: Incidencia) {
    setDetalle(inc);
    if (vista === 'mapa') setSeleccionada(inc);
  }
  function alAviso({ motivo, incidencia: inc }: AvisoIncidencia) {
    setDatos(prev => prev.some(i => i.id === inc.id)
      ? prev.map(i => i.id === inc.id ? inc : i)
      : [inc, ...prev]);
    setDetalle(d => d && d.id === inc.id ? inc : d);
    if (motivo === 'cambio') return; // Lo hizo el personal: se actualiza sin avisar
    // Hay un reporte más: la vista «Por reporte» debe volver a pedirlos.
    setReportesPor(prev => { if (!(inc.id in prev)) return prev; const n = { ...prev }; delete n[inc.id]; return n; });
    marcarReciente(inc.id);
    const titulo = motivo === 'nueva'
      ? `Nueva incidencia: ${ETIQUETA_TIPO[inc.tipo]}`
      : `Nuevo reporte en ${ETIQUETA_TIPO[inc.tipo].toLowerCase()} (${inc.num_reportes} reportes)`;
    const opciones = {
      description: `${ETIQUETA_PRIORIDAD[inc.prioridad]} · ${inc.descripcion ?? 'Sin descripción'}`,
      icon: <IconoTipo tipo={inc.tipo} size={18} color={COLOR_PRIORIDAD[inc.prioridad]} />,
      action: { label: 'Ver', onClick: () => verDesdeAviso(inc) },
      duration: inc.prioridad === 'alta' ? 12_000 : 6_000,
    };
    if (motivo === 'nueva' && inc.prioridad === 'alta') toast.error(titulo, opciones);
    else if (motivo === 'nueva') toast.warning(titulo, opciones);
    else toast.info(titulo, opciones);
  }
  // Al reconectar se pudo perder algún aviso: se recarga la lista.
  const estadoVivo = useAvisosPanel(alAviso, () => void recargar());

  function cambiarVista(v: 'lista' | 'mapa') {
    setVista(v);
    setDetalle(null);
    setSeleccionada(null);
  }

  /** Envía solo lo que cambia: mandar `estado` sin `atencion` haría que el servidor lo rechace. */
  async function guardar(id: string, cambios: CambiosIncidencia) {
    // Con API, el servidor es la fuente de verdad: se muestra lo que devolvió.
    const nueva: Partial<Incidencia> = hayApi ? await api.actualizarIncidencia(id, cambios) : simularCambio(cambios);
    setDatos(prev => prev.map(i => i.id === id ? { ...i, ...nueva } : i));
    setDetalle(d => d && d.id === id ? { ...d, ...nueva } : d);
  }

  /** Modo demostración: lo que devolvería el servidor. */
  function simularCambio(c: CambiosIncidencia): Partial<Incidencia> {
    const r: Partial<Incidencia> = c.prioridad ? { prioridad: c.prioridad } : {};
    if (c.estado === 'pendiente') return { ...r, estado: 'pendiente', atencion: null };
    if (c.estado === 'atendido' && c.atencion) {
      return { ...r, estado: 'atendido', atencion: { ...c.atencion, por: 'demo', fecha: new Date().toISOString() } };
    }
    return r;
  }

  async function confirmarAtencion(inc: Incidencia, atencion: AtencionEntrada) {
    await guardar(inc.id, { estado: 'atendido', atencion });
    setAtendiendo(null);
    toast.success(`Atendida por ${atencion.responsable === 'municipalidad' ? 'la municipalidad' : atencion.entidad}`);
  }

  async function volverPendiente(inc: Incidencia) {
    if (!window.confirm(`¿Volver a pendiente? Se borrará que la atiende ${inc.atencion ? quienAtiende(inc.atencion) : 'alguien'}.`)) return;
    await cambioRapido(inc, { estado: 'pendiente' });
  }

  /** Cambio desde la fila: se refleja al instante y se revierte si el servidor lo rechaza. */
  async function cambioRapido(inc: Incidencia, cambios: CambioRapido) {
    const previo = { prioridad: inc.prioridad, estado: inc.estado, atencion: inc.atencion };
    const optimista: Partial<Incidencia> = cambios.estado === 'pendiente' ? { ...cambios, atencion: null } : cambios;
    setErrorRapido(null);
    setOcupadas(s => new Set(s).add(inc.id));
    setDatos(prev => prev.map(i => i.id === inc.id ? { ...i, ...optimista } : i));
    try {
      await guardar(inc.id, cambios);
    } catch (e) {
      setDatos(prev => prev.map(i => i.id === inc.id ? { ...i, ...previo } : i));
      setErrorRapido(e instanceof Error ? e.message : 'No se pudo guardar el cambio.');
    } finally {
      setOcupadas(s => { const n = new Set(s); n.delete(inc.id); return n; });
    }
  }

  const hayFiltros = busqueda !== '' || filTipo !== 'todos' || filEst !== 'todos' || filPrio !== 'todas'
    || soloCriticas || soloSinAtender || soloFoto || filQuien !== 'todos';
  function limpiarFiltros() {
    setBusqueda(''); setFilTipo('todos'); setFilEst('todos'); setFilPrio('todas');
    setSoloCriticas(false); setSoloSinAtender(false); setSoloFoto(false); setFilQuien('todos');
  }
  const filtrosActivos = [filTipo !== 'todos', filEst !== 'todos', filPrio !== 'todas', soloCriticas, soloSinAtender, soloFoto, filQuien !== 'todos']
    .filter(Boolean).length;
  // El panel edita un borrador; los filtros reales cambian solo al pulsar «Aplicar».
  const [borrador, setBorrador] = useState<FiltrosOperador | null>(null);
  function abrirFiltros() {
    setBorrador({
      estado: filEst as FiltrosOperador['estado'], prioridad: filPrio, tipo: filTipo as FiltrosOperador['tipo'],
      orden: orden.col, criticas: soloCriticas, sinAtender: soloSinAtender, conFoto: soloFoto, quien: filQuien,
    });
  }
  function aplicarFiltros() {
    if (!borrador) return;
    setFilEst(borrador.estado); setFilPrio(borrador.prioridad); setFilTipo(borrador.tipo);
    setSoloCriticas(borrador.criticas); setSoloSinAtender(borrador.sinAtender); setSoloFoto(borrador.conFoto);
    setFilQuien(borrador.quien);
    setOrden(o => o.col === borrador.orden ? o : { col: borrador.orden, dir: 'desc' });
    setBorrador(null);
  }
  function alternarOrden(col: ColumnaOrden) {
    setOrden(o => o.col === col ? { col, dir: o.dir === 'asc' ? 'desc' : 'asc' } : { col, dir: 'desc' });
  }

  const filtradas = useMemo(() => datos.filter(i => {
    if (filTipo !== 'todos' && i.tipo !== filTipo) return false;
    if (filPrio !== 'todas' && i.prioridad !== filPrio) return false;
    if (filEst !== 'todos' && i.estado !== filEst) return false;
    if (soloCriticas && !esCritica(i)) return false;
    if (soloSinAtender && !esPendiente(i)) return false;
    if (soloFoto && !i.con_foto) return false;
    if (filQuien !== 'todos' && i.atencion?.responsable !== filQuien) return false;
    if (busqueda) {
      const q = busqueda.toLowerCase();
      if (!i.descripcion?.toLowerCase().includes(q) && !i.tipo.includes(q) && !i.id.includes(q)) return false;
    }
    return true;
  }).sort((a, b) => comparar(a, b, orden.col, orden.dir)),
    [datos, filTipo, filPrio, filEst, soloCriticas, soloSinAtender, soloFoto, filQuien, busqueda, orden]);

  // Vista «por reporte»: carga los reportes de cada incidencia visible (una sola vez por incidencia).
  const idsVisibles = filtradas.map(i => i.id).join('|');
  useEffect(() => {
    if (vista !== 'lista' || agrupar !== 'reportes') return;
    const faltan = filtradas.filter(i => !(i.id in reportesPor));
    if (faltan.length === 0) return;
    if (!hayApi) {
      setReportesPor(prev => ({ ...prev, ...Object.fromEntries(faltan.map(i => [i.id, reportesMock(i)])) }));
      return;
    }
    let activo = true;
    setCargandoRep(true);
    Promise.all(faltan.map(i =>
      api.detalleAdmin(i.id).then(d => [i.id, d.reportes] as const).catch(() => [i.id, [] as Reporte[]] as const),
    )).then(pares => {
      if (activo) setReportesPor(prev => ({ ...prev, ...Object.fromEntries(pares) }));
    }).finally(() => { if (activo) setCargandoRep(false); });
    return () => { activo = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [vista, agrupar, idsVisibles]);

  const filasReporte = useMemo<ReporteFila[]>(() => {
    if (agrupar !== 'reportes') return [];
    const q = busqueda.toLowerCase();
    return filtradas
      .flatMap(inc => (reportesPor[inc.id] ?? []).map(reporte => ({ reporte, inc })))
      .filter(({ reporte }) => (!q || (reporte.descripcion ?? '').toLowerCase().includes(q)) && (!soloFoto || !!reporte.foto_key))
      .sort((a, b) => b.reporte.fecha.localeCompare(a.reporte.fecha));
  }, [agrupar, filtradas, reportesPor, busqueda, soloFoto]);

  const porReporte = vista === 'lista' && agrupar === 'reportes';
  const total = porReporte ? filasReporte.length : filtradas.length;
  const unidad = porReporte ? 'reporte' : 'incidencia';

  return (
    <div className="ge-pagina">
      {/* Header */}
      <header className="ge-header">
        <div className="ge-header-id">
          <div className="ge-logo">
            <svg width="22" height="22" viewBox="0 0 48 48" fill="none">
              <circle cx="24" cy="24" r="24" fill="#2563EB" />
              <text x="24" y="31" textAnchor="middle" fontSize="20" fontWeight="bold" fill="white" fontFamily="system-ui">K</text>
            </svg>
          </div>
          <div>
            <span className="ge-titulo">Gestión de Emergencias</span>
            <span className="ge-sub">Panel de la municipalidad · Kiritos</span>
          </div>
        </div>
        <div className="ge-header-nav">
          <a href={RUTA_DASHBOARD} className="ge-nav-link">Dashboard</a>
          {hayCognito && sesion && (
            <button className="ge-nav-link" onClick={() => void cerrarSesion()} style={{ background: 'none', border: 'none', cursor: 'pointer' }}>
              Salir
            </button>
          )}
        </div>
      </header>

      <div className="ge-cuerpo">
        <PanelResumen datos={datos} filPrio={filPrio} filEst={filEst} filTipo={filTipo} soloCriticas={soloCriticas}
          filQuien={filQuien} onQuien={q => setFilQuien(f => f === q ? 'todos' : q)}
          onPrio={p => setFilPrio(f => f === p ? 'todas' : p)}
          onEstado={e => setFilEst(f => f === e ? 'todos' : e)}
          onTipo={t => setFilTipo(f => f === t ? 'todos' : t)}
          onCriticas={() => setSoloCriticas(v => !v)} />

        <div className="ge-contenido">
          {/* Barra de herramientas */}
          <div className="ge-toolbar">
            <input className="ge-search" type="search" placeholder="Buscar por descripción o tipo…" aria-label="Buscar"
              value={busqueda} onChange={e => setBusqueda(e.target.value)} />
            <BotonFiltros activos={filtrosActivos} onClick={abrirFiltros} />
            {hayFiltros && (
              <button type="button" className="ge-select-sm ge-btn-ico" onClick={limpiarFiltros} title="Quitar filtros y búsqueda">
                <FilterX size={14} /> Limpiar
              </button>
            )}
            <div className="ge-select-grupo" role="group" aria-label="Vista">
              <button className={`ge-sel-btn ge-btn-ico ${vista === 'lista' ? 'ge-sel-btn-on' : ''}`} onClick={() => cambiarVista('lista')}><List size={14} /> Lista</button>
              <button className={`ge-sel-btn ge-btn-ico ${vista === 'mapa' ? 'ge-sel-btn-on' : ''}`} onClick={() => cambiarVista('mapa')}><MapaIcono size={14} /> Mapa</button>
            </div>
            {vista === 'lista' && (
              <div className="ge-select-grupo" role="group" aria-label="Agrupación">
                <button className={`ge-sel-btn ge-btn-ico ${agrupar === 'incidencias' ? 'ge-sel-btn-on' : ''}`} onClick={() => setAgrupar('incidencias')}
                  title="Vista en conjunto: una fila por incidencia"><Layers size={14} /> En conjunto</button>
                <button className={`ge-sel-btn ge-btn-ico ${agrupar === 'reportes' ? 'ge-sel-btn-on' : ''}`} onClick={() => setAgrupar('reportes')}
                  title="Una fila por cada reporte de un usuario"><ListTree size={14} /> Por reporte</button>
              </div>
            )}
            <button className="ge-select-sm ge-btn-ico" onClick={() => void recargar()} disabled={cargando}><RefreshCw size={14} /> Actualizar</button>
            {estadoVivo && (
              <span className={`ge-vivo ge-vivo-${estadoVivo}`} role="status"
                title={estadoVivo === 'en_vivo' ? 'Las incidencias nuevas aparecen sin recargar' : 'Sin conexión en vivo; reintentando'}>
                {estadoVivo === 'en_vivo' ? <Radio size={13} /> : <WifiOff size={13} />}
                {estadoVivo === 'en_vivo' ? 'En vivo' : estadoVivo === 'conectando' ? 'Conectando…' : 'Reconectando…'}
              </span>
            )}
            <span className="ge-conteo">{total} {unidad}{total !== 1 ? 's' : ''}</span>
          </div>

          {error && <p role="alert" className="ge-empty" style={{ color: '#dc2626' }}>{error}</p>}
          {errorRapido && <p role="alert" className="ge-aviso-error">{errorRapido}</p>}
          {cargando && !error && <p className="ge-empty">Cargando incidencias…</p>}
          {vista === 'mapa' ? (
            <div className="ge-mapa-area">
              <div className="ge-mapa-mapa">
                <MapaIncidencias incidencias={filtradas} cargando={cargando} seleccionada={seleccionada}
                  onSeleccionar={setSeleccionada} onVerDetalle={setDetalle} />
              </div>
              {detalle && <PanelDetalle key={detalle.id} variante="lateral" inc={detalle} onCerrar={() => setDetalle(null)} onGuardar={guardar}
                onAtender={() => setAtendiendo(detalle)} onVolverPendiente={() => void volverPendiente(detalle)} />}
            </div>
          ) : agrupar === 'reportes' ? (
            <div className="ge-tabla-wrapper">
              <table className="ge-tabla">
                <thead>
                  <tr>
                    <th className="ge-th">Tipo</th>
                    <th className="ge-th ge-th-desc">Reporte</th>
                    <th className="ge-th">Usuario</th>
                    <th className="ge-th">Enviado</th>
                    <th className="ge-th">Acción</th>
                  </tr>
                </thead>
                <tbody>
                  {filasReporte.map(f => (
                    <FilaReporte key={f.reporte.id} {...f} onDetalle={() => setDetalle(f.inc)} />
                  ))}
                </tbody>
              </table>
              {cargandoRep && <p className="ge-empty">Cargando reportes…</p>}
              {!cargando && !cargandoRep && filasReporte.length === 0 && <p className="ge-empty">Sin reportes para los filtros actuales.</p>}
            </div>
          ) : (
            <div className="ge-tabla-wrapper">
              <table className="ge-tabla">
                <thead>
                  <tr>
                    <th className="ge-th">Tipo</th>
                    <th className="ge-th ge-th-desc">Descripción</th>
                    <ThOrden col="prioridad" etiqueta="Prioridad" orden={orden} onOrden={alternarOrden} />
                    <th className="ge-th">Estado</th>
                    <ThOrden col="actualizacion" etiqueta="Actualización" orden={orden} onOrden={alternarOrden} />
                    <th className="ge-th">Acciones</th>
                  </tr>
                </thead>
                <tbody>
                  {filtradas.map(i => (
                    <FilaIncidencia key={i.id} inc={i} ocupada={ocupadas.has(i.id)} nueva={recientes.has(i.id)}
                      onDetalle={() => setDetalle(i)} onCambio={c => void cambioRapido(i, c)} onAtender={() => setAtendiendo(i)} />
                  ))}
                </tbody>
              </table>
              {!cargando && filtradas.length === 0 && <p className="ge-empty">Sin resultados para los filtros actuales.</p>}
            </div>
          )}
        </div>
      </div>

      <Toaster position="top-right" richColors closeButton visibleToasts={4} />

      {atendiendo && (
        <ModalAtencion key={atendiendo.id} inc={atendiendo} onCerrar={() => setAtendiendo(null)}
          onConfirmar={a => confirmarAtencion(atendiendo, a)} />
      )}

      <PanelFiltros abierto={borrador !== null} onCerrar={() => setBorrador(null)}
        onRestablecer={() => setBorrador(FILTROS_INICIALES)} onAplicar={aplicarFiltros}>
        {borrador && <ContenidoFiltros f={borrador} set={c => setBorrador(b => b && { ...b, ...c })} />}
      </PanelFiltros>

      {/* Modal (vista de lista). En la vista de mapa el detalle va en el panel lateral. */}
      {detalle && vista === 'lista' && <PanelDetalle key={detalle.id} variante="modal" inc={detalle} onCerrar={() => setDetalle(null)} onGuardar={guardar}
                onAtender={() => setAtendiendo(detalle)} onVolverPendiente={() => void volverPendiente(detalle)} />}
    </div>
  );
}
