/**
 * Mapa.tsx — Pantalla 1 pública (ruta /)
 * RF05: genera reporte a partir de la conversación → abre PanelChat
 */
import { useMemo, useState } from 'react';
import MapaIncidencias from '../features/mapa/MapaIncidencias';
import IconoTipo from '../components/IconoTipo';
import PanelChat from '../features/chat/PanelChat';
import MenuMunicipalidad from '../components/MenuMunicipalidad';
import type { UbicacionChat } from '../types';
import { COLOR_ESTADO, COLOR_PRIORIDAD, ETIQUETA_ESTADO, ETIQUETA_PRIORIDAD, ETIQUETA_TIPO } from '../features/mapa/pines';
import { distanciaM, textoDistancia, type Punto } from '../features/mapa/geo';
import { describirIncidencia } from '../features/mapa/descripcion';
import { useIncidencias } from '../features/incidencias/useIncidencias';
import type { Incidencia, PrioridadNivel, TipoIncidencia } from '../types';
import './mapa.css';

// ─── Header ───────────────────────────────────────────────────────────────────

function Header({ onReportar }: { onReportar: () => void }) {
  return (
    <header className="km-header">
      <div className="km-header-id">
        <div className="km-logo">
          <svg width="24" height="24" viewBox="0 0 48 48" fill="none">
            <circle cx="24" cy="24" r="24" fill="#2563EB"/>
            <text x="24" y="31" textAnchor="middle" fontSize="20" fontWeight="bold" fill="white" fontFamily="system-ui">K</text>
          </svg>
        </div>
        <div>
          <span className="km-nombre">Kiritos</span>
          <span className="km-sub">Mapa de emergencias · Perú</span>
        </div>
      </div>
      <div className="km-header-acciones">
        <MenuMunicipalidad />
        <button className="km-btn km-btn-emergencia" onClick={onReportar}>
          <svg className="km-ico" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>
          </svg>
          <span className="km-txt-largo">Reportar emergencia</span>
          <span className="km-txt-corto">Reportar</span>
        </button>
      </div>
    </header>
  );
}

// ─── Leyenda ──────────────────────────────────────────────────────────────────

function Leyenda() {
  return (
    <div className="km-seccion">
      <p className="km-label">Prioridad</p>
      <div className="km-leyenda-filas">
        {(['alta','media','baja'] as PrioridadNivel[]).map(p => (
          <div key={p} className="km-leyenda-item">
            <span className="km-punto" style={{ background: COLOR_PRIORIDAD[p] }}/>
            <span>{ETIQUETA_PRIORIDAD[p]}</span>
          </div>
        ))}
      </div>
      <div className="km-leyenda-zona">
        <div className="km-zona-muestra"/>
        <span>Zona con múltiples reportes</span>
      </div>
    </div>
  );
}

// ─── Filtros ──────────────────────────────────────────────────────────────────

function Filtros({ filtros, setFiltros }: { filtros: ReturnType<typeof useIncidencias>['filtros']; setFiltros: ReturnType<typeof useIncidencias>['setFiltros'] }) {
  function toggleSet(campo: 'tipos' | 'prioridades', val: string) {
    setFiltros(prev => {
      const s = new Set(prev[campo]);
      s.has(val) ? s.delete(val) : s.add(val);
      return { ...prev, [campo]: s };
    });
  }

  return (
    <div className="km-seccion">
      <p className="km-label">Tipo</p>
      <div className="km-chips">
        {(['inundacion','atoro','otro'] as TipoIncidencia[]).map(t => (
          <button key={t} className={`km-chip ${filtros.tipos.has(t) ? 'km-chip-on' : ''}`}
            onClick={() => toggleSet('tipos', t)}>
            <IconoTipo tipo={t} size={13} /> {ETIQUETA_TIPO[t]}
          </button>
        ))}
      </div>
      <p className="km-label" style={{ marginTop: 10 }}>Prioridad</p>
      <div className="km-chips">
        {(['alta','media','baja'] as PrioridadNivel[]).map(p => (
          <button key={p} className={`km-chip ${filtros.prioridades.has(p) ? 'km-chip-on' : ''}`}
            style={filtros.prioridades.has(p) ? { borderColor: COLOR_PRIORIDAD[p], color: COLOR_PRIORIDAD[p], background: `${COLOR_PRIORIDAD[p]}12` } : {}}
            onClick={() => toggleSet('prioridades', p)}>
            {p.charAt(0).toUpperCase() + p.slice(1)}
          </button>
        ))}
      </div>
      <label className="km-toggle">
        <input type="checkbox" checked={filtros.soloActivas}
          onChange={() => setFiltros(p => ({ ...p, soloActivas: !p.soloActivas }))} />
        <span>Solo activas</span>
      </label>
    </div>
  );
}

// ─── Tarjeta ──────────────────────────────────────────────────────────────────

function tiempoCorto(iso: string): string {
  const m = Math.floor((Date.now() - new Date(iso).getTime()) / 60_000);
  if (m < 1) return 'ahora';
  if (m < 60) return `${m}m`;
  const h = Math.floor(m / 60);
  if (h < 24) return `${h}h`;
  return `${Math.floor(h/24)}d`;
}

function TarjetaInc({ inc, sel, onClick, distancia }: { inc: Incidencia; sel: boolean; onClick: () => void; distancia?: number }) {
  const activa = inc.estado !== 'resuelta' && inc.estado !== 'descartada';
  const color  = COLOR_PRIORIDAD[inc.prioridad];
  return (
    <button className={`km-tarjeta ${sel ? 'km-tarjeta-sel' : ''} ${!activa ? 'km-tarjeta-off' : ''}`} onClick={onClick}>
      <div className="km-tarjeta-cabeza">
        <span className="km-tarjeta-icono"><IconoTipo tipo={inc.tipo} size={14} /></span>
        <span className="km-tarjeta-tipo" style={{ color: activa ? color : '#9ca3af' }}>{ETIQUETA_TIPO[inc.tipo]}</span>
        <span className="km-tarjeta-badge"
          style={activa ? { background:`${color}15`, color, border:`1px solid ${color}45` } : {}}>
          {inc.prioridad.charAt(0).toUpperCase() + inc.prioridad.slice(1)}
        </span>
        <span className="km-tarjeta-t">{distancia !== undefined ? `${textoDistancia(distancia)} · ` : ''}{tiempoCorto(inc.ultimo_reporte)}</span>
      </div>
      <p className="km-tarjeta-desc">{describirIncidencia(inc)}</p>
      <div className="km-tarjeta-pie">
        <span className="km-tarjeta-personas">👥 {inc.num_personas}</span>
        {inc.num_personas >= 2 && <span className="km-zona-chip" style={{ background:`${color}12`, color }}>Zona activa</span>}
        <span className="km-tarjeta-estado" style={{ color: COLOR_ESTADO[inc.estado] }}>
          {ETIQUETA_ESTADO[inc.estado]}
        </span>
      </div>
    </button>
  );
}

// ─── Cerca de mí ──────────────────────────────────────────────────────────────
interface Cerca {
  ubicacion: Punto | null;
  radioKm: number;
  setRadioKm: (km: number) => void;
  buscando: boolean;
  error: string | null;
  localizar: () => void;
  quitar: () => void;
}

function CercaDeMi({ cerca, total }: { cerca: Cerca; total: number }) {
  return (
    <div className="km-seccion">
      <p className="km-label">Riesgos cerca de mí</p>
      {!cerca.ubicacion ? (
        <button className="km-btn km-btn-primario" onClick={cerca.localizar} disabled={cerca.buscando} style={{ width: '100%', justifyContent: 'center' }}>
          {cerca.buscando ? 'Buscando tu ubicación…' : '📍 Usar mi ubicación'}
        </button>
      ) : (
        <>
          <select className="km-select" value={cerca.radioKm} onChange={e => cerca.setRadioKm(Number(e.target.value))} aria-label="Radio de búsqueda">
            {[1, 2, 5, 10].map(km => <option key={km} value={km}>Dentro de {km} km</option>)}
          </select>
          <p className="km-empty" style={{ margin: '6px 0' }}>
            {total === 0 ? 'No hay riesgos reportados cerca de ti.' : `${total} riesgo${total !== 1 ? 's' : ''} cerca de ti, del más cercano al más lejano.`}
          </p>
          <button className="km-link" onClick={cerca.quitar}>Ver todo el mapa</button>
        </>
      )}
      {cerca.error && <div className="km-error">{cerca.error}</div>}
    </div>
  );
}

// ─── Panel ────────────────────────────────────────────────────────────────────

function Panel({ incidencias, cargando, error, filtros, setFiltros, recargar, sel, onSel, abierto, onToggle, cerca, distancias }:
  {
    incidencias: Incidencia[]; cargando: boolean; error: string|null;
    filtros: ReturnType<typeof useIncidencias>['filtros'];
    setFiltros: ReturnType<typeof useIncidencias>['setFiltros'];
    recargar: () => void; sel: Incidencia|null; onSel: (i: Incidencia|null) => void;
    abierto: boolean; onToggle: () => void;
    cerca: Cerca; distancias: Map<string, number>;
  }) {

  const activas   = incidencias.filter(i => i.estado !== 'resuelta' && i.estado !== 'descartada');
  const inactivas = incidencias.filter(i => i.estado === 'resuelta' || i.estado === 'descartada');

  return (
    <aside className={`km-panel ${abierto ? 'km-panel-open' : 'km-panel-closed'}`}>
      <button type="button" className="km-sheet-handle" onClick={onToggle} aria-expanded={abierto}>
        <span className="km-sheet-barra" aria-hidden="true" />
        <span className="km-sheet-titulo">
          Incidencias cerca
          <span className="km-badge-azul">{incidencias.length}</span>
        </span>
        <svg className="km-sheet-chevron" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"
          style={{ transform: abierto ? 'rotate(180deg)' : 'none' }}>
          <polyline points="18 15 12 9 6 15"/>
        </svg>
      </button>
      <button className="km-toggle-btn" onClick={onToggle} title={abierto ? 'Colapsar' : 'Expandir'}>
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"
          style={{ transform: abierto ? 'none' : 'rotate(180deg)', transition: 'transform .2s' }}>
          <polyline points="15 18 9 12 15 6"/>
        </svg>
      </button>

      <div className={`km-panel-body ${abierto ? '' : 'km-panel-body-hidden'}`}>
        <CercaDeMi cerca={cerca} total={incidencias.length} />
        <Leyenda />
        <Filtros filtros={filtros} setFiltros={setFiltros} />

        <div className="km-seccion km-lista-seccion">
          <div className="km-lista-cabeza">
            <p className="km-label">
              Incidencias
              <span className="km-badge-azul">{incidencias.length}</span>
            </p>
            <button className="km-btn-icon" onClick={recargar} title="Recargar">
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                <polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/>
              </svg>
            </button>
          </div>

          {cargando && <div className="km-loading"><div className="km-spin"/>Cargando…</div>}
          {error   && <div className="km-error">{error} <button className="km-link" onClick={recargar}>Reintentar</button></div>}
          {!cargando && !error && incidencias.length === 0 && <p className="km-empty">Sin incidencias con los filtros actuales.</p>}

          <div className="km-lista">
            {activas.map(i => <TarjetaInc key={i.id} inc={i} distancia={distancias.get(i.id)} sel={sel?.id===i.id} onClick={() => onSel(sel?.id===i.id ? null : i)} />)}
            {!filtros.soloActivas && inactivas.length > 0 && (
              <>
                <p className="km-sep-label">Resueltas / descartadas</p>
                {inactivas.map(i => <TarjetaInc key={i.id} inc={i} distancia={distancias.get(i.id)} sel={sel?.id===i.id} onClick={() => onSel(sel?.id===i.id ? null : i)} />)}
              </>
            )}
          </div>
        </div>
      </div>
    </aside>
  );
}

// ─── Página ───────────────────────────────────────────────────────────────────

export default function Mapa() {
  const { incidencias: todas, cargando, error, filtros, setFiltros, recargar } = useIncidencias();
  const [sel,    setSel]    = useState<Incidencia|null>(null);
  const [ubicacion, setUbicacion] = useState<Punto | null>(null);
  const [radioKm,   setRadioKm]   = useState(2);
  const [buscando,  setBuscando]  = useState(false);
  const [errorUbic, setErrorUbic] = useState<string | null>(null);
  const [panelAbierto, setPanelAbierto] = useState(false);
  const [marcando, setMarcando] = useState(false);
  const [marcada, setMarcada] = useState<UbicacionChat | null>(null);
  const [pinTemporal, setPinTemporal] = useState<{ lat: number; lng: number; etiqueta?: string } | null>(null);

  function localizar() {
    if (!navigator.geolocation) { setErrorUbic('Tu navegador no permite obtener la ubicación.'); return; }
    setBuscando(true);
    setErrorUbic(null);
    navigator.geolocation.getCurrentPosition(
      pos => { setUbicacion({ lat: pos.coords.latitude, lon: pos.coords.longitude }); setBuscando(false); },
      () => { setErrorUbic('No pudimos obtener tu ubicación. Revisa el permiso del navegador.'); setBuscando(false); },
      { enableHighAccuracy: true, timeout: 10_000 },
    );
  }

  // Con ubicación: solo lo que está dentro del radio, del más cercano al más lejano.
  const { incidencias, distancias } = useMemo(() => {
    const d = new Map<string, number>();
    if (!ubicacion) return { incidencias: todas, distancias: d };
    for (const i of todas) d.set(i.id, distanciaM(ubicacion, i));
    const cercanas = todas.filter(i => d.get(i.id)! <= radioKm * 1000).sort((a, b) => d.get(a.id)! - d.get(b.id)!);
    return { incidencias: cercanas, distancias: d };
  }, [todas, ubicacion, radioKm]);

  const cerca: Cerca = {
    ubicacion, radioKm, setRadioKm, buscando, error: errorUbic, localizar,
    quitar: () => { setUbicacion(null); setErrorUbic(null); },
  };
  // En móvil el panel inicia colapsado para dejar el mapa a la vista.
  const [abierto, setAbierto] = useState(() => !window.matchMedia('(max-width: 680px)').matches);

  return (
    <div className="km-pagina">
      <Header onReportar={() => setPanelAbierto(true)} />
      <div className="km-cuerpo">
        <Panel
          incidencias={incidencias} cargando={cargando} error={error}
          filtros={filtros} setFiltros={setFiltros} recargar={recargar}
          sel={sel} onSel={setSel} abierto={abierto} onToggle={() => setAbierto(p => !p)}
          cerca={cerca} distancias={distancias}
        />
        <div className="km-mapa-area">
          <MapaIncidencias
            incidencias={incidencias}
            cargando={cargando}
            seleccionada={sel}
            onSeleccionar={setSel}
            modoMarcado={marcando}
            onMarcar={(lat, lng) => {
              setMarcando(false);
              setMarcada({ lat, lng, fuente: 'mapa' });
              setPanelAbierto(true);
            }}
            ubicacionUsuario={
              pinTemporal
                ? { lat: pinTemporal.lat, lon: pinTemporal.lng }
                : ubicacion
            }
          />
          {marcando && (
            <div className="mapa-aviso-marcado" role="status">
              Toca el mapa donde ocurre la emergencia
              <button type="button" onClick={() => { setMarcando(false); setPanelAbierto(true); }}>Cancelar</button>
            </div>
          )}
        </div>
      </div>
      <PanelChat
        abierto={panelAbierto}
        onAbrir={() => setPanelAbierto(true)}
        onCerrar={() => setPanelAbierto(false)}
        onActivarMarcadoMapa={() => { setPanelAbierto(false); setMarcando(true); }}
        ubicacionMarcada={marcada}
        onUbicacionMarcadaUsada={() => setMarcada(null)}
        onUbicacionCompartida={(u: UbicacionChat) => {
          setPinTemporal({ lat: u.lat, lng: u.lng, etiqueta: u.etiqueta });
        }}
      />
    </div>
  );
}
