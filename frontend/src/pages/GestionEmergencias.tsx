/**
 * GestionEmergencias.tsx — Pantalla 3 (ruta /operador)
 * RF08: visualizar reportes · RF09: detalles, foto, ubicación, clasificación
 * RF10: modificar prioridad · RF11: actualizar estado
 * Vista de lista y vista de mapa sobre las mismas incidencias (GET /admin/incidencias).
 */
import { useEffect, useState } from 'react';
import { useAuth } from '../features/auth/contextoAuth';
import { useIncidencias } from '../features/incidencias/useIncidencias';
import MapaIncidencias from '../features/mapa/MapaIncidencias';
import MiniMapa from '../features/mapa/MiniMapa';
import { hayApi, hayCognito } from '../config';
import { api } from '../services/api';
import { COLOR_ESTADO, COLOR_PRIORIDAD, ETIQUETA_ESTADO, ETIQUETA_PRIORIDAD, ETIQUETA_TIPO, ICONO_TIPO } from '../features/mapa/pines';
import type { EstadoIncidencia, Incidencia, PrioridadNivel, Reporte, TipoIncidencia } from '../types';
import './gestion.css';

// ─── Helpers ──────────────────────────────────────────────────────────────────

function tiempoRelativo(iso: string): string {
  const m = Math.floor((Date.now() - new Date(iso).getTime()) / 60_000);
  if (m < 1) return 'ahora';
  if (m < 60) return `hace ${m} min`;
  const h = Math.floor(m / 60);
  if (h < 24) return `hace ${h}h`;
  return `hace ${Math.floor(h/24)}d`;
}

const ESTADOS_POSIBLES: { valor: EstadoIncidencia; label: string }[] = [
  { valor: 'pendiente_validacion', label: 'Pendiente' },
  { valor: 'validada',             label: 'Validada'  },
  { valor: 'en_atencion',          label: 'En atención' },
  { valor: 'resuelta',             label: 'Resuelta'  },
  { valor: 'descartada',           label: 'Descartada' },
];

const PRIORIDADES_POSIBLES: { valor: PrioridadNivel; label: string }[] = [
  { valor: 'alta',  label: 'Alta'  },
  { valor: 'media', label: 'Media' },
  { valor: 'baja',  label: 'Baja'  },
];

// ─── Modal de detalle / edición ───────────────────────────────────────────────

function ModalDetalle({
  inc, onCerrar, onGuardar,
}: { inc: Incidencia; onCerrar: () => void; onGuardar: (id: string, prioridad: PrioridadNivel, estado: EstadoIncidencia) => Promise<void> }) {
  const [prioridad, setPrioridad] = useState<PrioridadNivel>(inc.prioridad);
  const [estado,    setEstado]    = useState<EstadoIncidencia>(inc.estado);
  const [guardado,  setGuardado]  = useState(false);
  const [guardando, setGuardando] = useState(false);
  const [errorGuardar, setErrorGuardar] = useState<string | null>(null);
  const [reportes,  setReportes]  = useState<Reporte[]>([]);

  // Reportes individuales de la incidencia (descripción y resumen de la IA).
  useEffect(() => {
    if (!hayApi) return;
    let activo = true;
    api.detalleAdmin(inc.id).then(d => { if (activo) setReportes(d.reportes); }).catch(() => {});
    return () => { activo = false; };
  }, [inc.id]);

  async function handleGuardar() {
    setGuardando(true);
    setErrorGuardar(null);
    try {
      await onGuardar(inc.id, prioridad, estado);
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
    <div className="ge-overlay" role="dialog" aria-modal="true">
      <div className="ge-modal">
        {/* Cabecera */}
        <div className="ge-modal-head" style={{ borderTop: `3px solid ${colorP}` }}>
          <div className="ge-modal-title">
            <span className="ge-modal-icono">{ICONO_TIPO[inc.tipo]}</span>
            <div>
              <h2 className="ge-modal-h2" style={{ color: colorP }}>{ETIQUETA_TIPO[inc.tipo]}</h2>
              <span className="ge-modal-id">ID: {inc.id}</span>
            </div>
          </div>
          <button className="ge-cerrar" onClick={onCerrar}>✕</button>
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
                  {r.foto_key ? ' 📷' : ''}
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
              <strong>{inc.severidad.charAt(0).toUpperCase()+inc.severidad.slice(1)}</strong>
            </div>
            <div className="ge-ia-fila">
              <span>Prioridad asignada:</span>
              <span className="ge-badge" style={{ background:`${COLOR_PRIORIDAD[inc.prioridad]}18`, color:COLOR_PRIORIDAD[inc.prioridad], border:`1px solid ${COLOR_PRIORIDAD[inc.prioridad]}45` }}>
                {ETIQUETA_PRIORIDAD[inc.prioridad]}
              </span>
            </div>
            <p className="ge-ia-nota">ℹ️ Clasificación generada automáticamente. Puede ser modificada.</p>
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
              <span className="ge-stat-n">{inc.con_foto ? '✓' : '—'}</span>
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
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/>
              </svg>
              <span>Lat {inc.lat.toFixed(5)}, Lon {inc.lon.toFixed(5)}</span>

            </div>
            <MiniMapa lat={inc.lat} lon={inc.lon} color={colorP} />
          </div>

          {/* Foto placeholder */}
          {inc.con_foto && (
            <div className="ge-bloque">
              <p className="ge-bloque-label">Fotografía adjunta</p>
              <div className="ge-foto-placeholder">
                📷 Foto disponible — se cargará desde S3 cuando el backend esté conectado
              </div>
            </div>
          )}

          {/* RF10: Modificar prioridad */}
          <div className="ge-bloque">
            <p className="ge-bloque-label">Modificar prioridad (RF10)</p>
            <div className="ge-select-grupo">
              {PRIORIDADES_POSIBLES.map(({ valor, label }) => (
                <button key={valor}
                  className={`ge-sel-btn ${prioridad === valor ? 'ge-sel-btn-on' : ''}`}
                  style={prioridad === valor ? { background:`${COLOR_PRIORIDAD[valor]}18`, color:COLOR_PRIORIDAD[valor], borderColor:COLOR_PRIORIDAD[valor] } : {}}
                  onClick={() => setPrioridad(valor)}>
                  {label}
                </button>
              ))}
            </div>
          </div>

          {/* RF11: Actualizar estado */}
          <div className="ge-bloque">
            <p className="ge-bloque-label">Actualizar estado (RF11)</p>
            <select className="ge-select" value={estado} onChange={e => setEstado(e.target.value as EstadoIncidencia)}>
              {ESTADOS_POSIBLES.map(({ valor, label }) => (
                <option key={valor} value={valor}>{label}</option>
              ))}
            </select>
          </div>
        </div>

        {/* Pie del modal */}
        <div className="ge-modal-pie">
          <button className="ge-btn-cancelar" onClick={onCerrar}>Cancelar</button>
          {errorGuardar && <span role="alert" style={{ color: '#dc2626', marginRight: 'auto' }}>{errorGuardar}</span>}
          <button className="ge-btn-guardar" onClick={handleGuardar} disabled={guardando}
            style={{ background: guardado ? '#16a34a' : undefined }}>
            {guardado ? '✓ Guardado' : guardando ? 'Guardando…' : 'Guardar cambios'}
          </button>
        </div>
      </div>
    </div>
  );
}

// ─── Fila de tabla ────────────────────────────────────────────────────────────

function FilaIncidencia({ inc, onDetalle }: { inc: Incidencia; onDetalle: () => void }) {
  const activa = inc.estado !== 'resuelta' && inc.estado !== 'descartada';
  return (
    <tr className={`ge-fila ${!activa ? 'ge-fila-off' : ''}`}>
      <td className="ge-td ge-td-tipo">
        <span className="ge-tipo-icono">{ICONO_TIPO[inc.tipo]}</span>
        <span style={{ color: COLOR_PRIORIDAD[inc.prioridad], fontWeight: 600 }}>{ETIQUETA_TIPO[inc.tipo]}</span>
      </td>
      <td className="ge-td">
        <span className="ge-badge"
          style={{ background:`${COLOR_PRIORIDAD[inc.prioridad]}18`, color:COLOR_PRIORIDAD[inc.prioridad], border:`1px solid ${COLOR_PRIORIDAD[inc.prioridad]}45` }}>
          {ETIQUETA_PRIORIDAD[inc.prioridad]}
        </span>
      </td>
      <td className="ge-td">
        <span className="ge-badge" style={{ color: COLOR_ESTADO[inc.estado] }}>{ETIQUETA_ESTADO[inc.estado]}</span>
      </td>
      <td className="ge-td ge-td-desc">{inc.descripcion ?? '—'}</td>
      <td className="ge-td ge-td-num">{inc.num_personas}</td>
      <td className="ge-td ge-td-num">{inc.num_reportes}</td>
      <td className="ge-td ge-td-foto">{inc.con_foto ? '📷' : '—'}</td>
      <td className="ge-td ge-td-t">{tiempoRelativo(inc.ultimo_reporte)}</td>
      <td className="ge-td">
        <button className="ge-btn-ver" onClick={onDetalle}>Ver detalle</button>
      </td>
    </tr>
  );
}

// ─── Página ───────────────────────────────────────────────────────────────────

export default function GestionEmergencias() {
  const { todas: datos, setTodas: setDatos, cargando, error, recargar } = useIncidencias('admin');
  const { sesion, cerrarSesion } = useAuth();
  const [vista,    setVista]    = useState<'lista' | 'mapa'>('lista');
  const [detalle,  setDetalle]  = useState<Incidencia | null>(null);
  const [busqueda, setBusqueda] = useState('');
  const [filTipo,  setFilTipo]  = useState<string>('todos');
  const [filEst,   setFilEst]   = useState<string>('activas');

  async function guardar(id: string, prioridad: PrioridadNivel, estado: EstadoIncidencia) {
    // Con API, el servidor es la fuente de verdad: se muestra lo que devolvió.
    const cambios = hayApi ? await api.actualizarIncidencia(id, { prioridad, estado }) : { prioridad, estado };
    setDatos(prev => prev.map(i => i.id === id ? { ...i, ...cambios } : i));
    setDetalle(d => d && d.id === id ? { ...d, ...cambios } : d);
  }

  const filtradas = datos.filter(i => {
    if (filTipo !== 'todos' && i.tipo !== filTipo) return false;
    if (filEst === 'activas' && (i.estado === 'resuelta' || i.estado === 'descartada')) return false;
    if (filEst !== 'activas' && filEst !== 'todos' && i.estado !== filEst) return false;
    if (busqueda) {
      const q = busqueda.toLowerCase();
      if (!i.descripcion?.toLowerCase().includes(q) && !i.tipo.includes(q) && !i.id.includes(q)) return false;
    }
    return true;
  });

  return (
    <div className="ge-pagina">
      {/* Header */}
      <header className="ge-header">
        <div className="ge-header-id">
          <div className="ge-logo">
            <svg width="22" height="22" viewBox="0 0 48 48" fill="none">
              <circle cx="24" cy="24" r="24" fill="#2563EB"/>
              <text x="24" y="31" textAnchor="middle" fontSize="20" fontWeight="bold" fill="white" fontFamily="system-ui">K</text>
            </svg>
          </div>
          <div>
            <span className="ge-titulo">Gestión de Emergencias</span>
            <span className="ge-sub">Panel del operador · Kiritos</span>
          </div>
        </div>
        <div className="ge-header-nav">
          {(!hayCognito || sesion?.rol === 'gerente') && (
            <a href="/municipalidad/gerente" className="ge-nav-link">Dashboard</a>
          )}
          {hayCognito && sesion && (
            <button className="ge-nav-link" onClick={() => void cerrarSesion()} style={{ background: 'none', border: 'none', cursor: 'pointer' }}>
              Salir
            </button>
          )}
        </div>
      </header>

      {/* Barra de herramientas */}
      <div className="ge-toolbar">
        <input className="ge-search" type="search" placeholder="Buscar por descripción o tipo…"
          value={busqueda} onChange={e => setBusqueda(e.target.value)} />
        <select className="ge-select-sm" value={filTipo} onChange={e => setFilTipo(e.target.value)}>
          <option value="todos">Todos los tipos</option>
          {(['inundacion','atoro','otro'] as TipoIncidencia[]).map(t => <option key={t} value={t}>{ETIQUETA_TIPO[t]}</option>)}
        </select>
        <select className="ge-select-sm" value={filEst} onChange={e => setFilEst(e.target.value)}>
          <option value="activas">Solo activas</option>
          <option value="todos">Todos los estados</option>
          {ESTADOS_POSIBLES.map(({ valor, label }) => <option key={valor} value={valor}>{label}</option>)}
        </select>
        <div className="ge-select-grupo" role="group" aria-label="Vista">
          <button className={`ge-sel-btn ${vista === 'lista' ? 'ge-sel-btn-on' : ''}`} onClick={() => setVista('lista')}>Lista</button>
          <button className={`ge-sel-btn ${vista === 'mapa' ? 'ge-sel-btn-on' : ''}`} onClick={() => setVista('mapa')}>Mapa</button>
        </div>
        <button className="ge-select-sm" onClick={() => void recargar()} disabled={cargando}>↻ Actualizar</button>
        <span className="ge-conteo">{filtradas.length} incidencia{filtradas.length !== 1 ? 's' : ''}</span>
      </div>

      {error && <p role="alert" className="ge-empty" style={{ color: '#dc2626' }}>{error}</p>}
      {cargando && !error && <p className="ge-empty">Cargando incidencias…</p>}
      {vista === 'mapa' ? (
        <div className="ge-mapa-area">
          <MapaIncidencias incidencias={filtradas} cargando={cargando} seleccionada={detalle}
            onSeleccionar={inc => { if (inc) setDetalle(inc); }} />
        </div>
      ) : (
        <div className="ge-tabla-wrapper">
          <table className="ge-tabla">
            <thead>
              <tr>
                <th className="ge-th">Tipo</th>
                <th className="ge-th">Prioridad</th>
                <th className="ge-th">Estado</th>
                <th className="ge-th ge-th-desc">Descripción</th>
                <th className="ge-th">Personas</th>
                <th className="ge-th">Reportes</th>
                <th className="ge-th">Foto</th>
                <th className="ge-th">Actualización</th>
                <th className="ge-th">Acciones</th>
              </tr>
            </thead>
            <tbody>
              {filtradas.map(i => (
                <FilaIncidencia key={i.id} inc={i} onDetalle={() => setDetalle(i)} />
              ))}
            </tbody>
          </table>
          {!cargando && filtradas.length === 0 && <p className="ge-empty">Sin resultados para los filtros actuales.</p>}
        </div>
      )}

      {/* Modal */}
      {detalle && <ModalDetalle key={detalle.id} inc={detalle} onCerrar={() => setDetalle(null)} onGuardar={guardar} />}
    </div>
  );
}
