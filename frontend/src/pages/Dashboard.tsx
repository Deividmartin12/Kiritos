/**
 * Dashboard.tsx — Pantalla 4 (ruta /admin)
 * RF12: totales y distribución por prioridad
 * RF13: gráficos SVG (barras y dona) sin librería externa
 * RF14: filtros por categoría, prioridad, estado
 * RF15: incidentes recientes y zonas con mayor concentración
 */
import { useMemo, useState } from 'react';
import { hayCognito } from '../config';
import IconoTipo from '../components/IconoTipo';
import { useAuth } from '../features/auth/contextoAuth';
import { useIncidencias } from '../features/incidencias/useIncidencias';
import { COLOR_ESTADO, COLOR_PRIORIDAD, ETIQUETA_ESTADO, ETIQUETA_PRIORIDAD, ETIQUETA_TIPO } from '../features/mapa/pines';
import type { Incidencia, PrioridadNivel, TipoIncidencia } from '../types';
import './dashboard.css';

// ─── Helpers ──────────────────────────────────────────────────────────────────

function tiempoCorto(iso: string) {
  const m = Math.floor((Date.now() - new Date(iso).getTime()) / 60_000);
  if (m < 1) return 'ahora';
  if (m < 60) return `${m}m`;
  return `${Math.floor(m/60)}h`;
}

// ─── Gráfico de barras SVG ────────────────────────────────────────────────────

function GraficaBarras({ datos }: { datos: { label: string; valor: number; color: string }[] }) {
  const max = Math.max(...datos.map(d => d.valor), 1);
  const W = 280; const H = 110; const barW = 50; const gap = (W - datos.length * barW) / (datos.length + 1);
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} aria-label="Gráfico de barras">
      {datos.map((d, i) => {
        const h = Math.round((d.valor / max) * 80);
        const x = gap + i * (barW + gap);
        return (
          <g key={d.label}>
            <rect x={x} y={H - 24 - h} width={barW} height={h} rx="5" fill={d.color} opacity=".85"/>
            <text x={x + barW/2} y={H - 24 - h - 5} textAnchor="middle" fontSize="12" fontWeight="700" fill={d.color}>{d.valor}</text>
            <text x={x + barW/2} y={H - 6} textAnchor="middle" fontSize="10" fill="#64748b">{d.label}</text>
          </g>
        );
      })}
    </svg>
  );
}

// ─── Gráfico de dona SVG ──────────────────────────────────────────────────────

function GraficaDona({ segmentos }: { segmentos: { label: string; valor: number; color: string }[] }) {
  const total = segmentos.reduce((s, d) => s + d.valor, 0) || 1;
  const R = 44; const r = 26; const cx = 55; const cy = 55;
  let angulo = -Math.PI / 2;
  const arcos = segmentos.map(d => {
    const theta = (d.valor / total) * 2 * Math.PI;
    const x1 = cx + R * Math.cos(angulo);
    const y1 = cy + R * Math.sin(angulo);
    angulo += theta;
    const x2 = cx + R * Math.cos(angulo);
    const y2 = cy + R * Math.sin(angulo);
    const x3 = cx + r * Math.cos(angulo);
    const y3 = cy + r * Math.sin(angulo);
    const x4 = cx + r * Math.cos(angulo - theta);
    const y4 = cy + r * Math.sin(angulo - theta);
    const large = theta > Math.PI ? 1 : 0;
    return { d: `M${x1},${y1} A${R},${R} 0 ${large},1 ${x2},${y2} L${x3},${y3} A${r},${r} 0 ${large},0 ${x4},${y4} Z`, color: d.color, label: d.label, valor: d.valor };
  });
  return (
    <svg width="110" height="110" viewBox="0 0 110 110" aria-label="Gráfico de dona">
      {arcos.map((a, i) => <path key={i} d={a.d} fill={a.color} opacity=".90"/>)}
      <text x={cx} y={cy + 4} textAnchor="middle" fontSize="13" fontWeight="700" fill="#142B4A">{total}</text>
      <text x={cx} y={cy + 16} textAnchor="middle" fontSize="9" fill="#94a3b8">total</text>
    </svg>
  );
}

// ─── Zonas con mayor concentración ───────────────────────────────────────────

function ZonasConcentracion({ incidencias }: { incidencias: Incidencia[] }) {
  // Agrupa por geohash y suma personas
  const grupos: Record<string, { incidencias: Incidencia[]; total_personas: number; prioridad_max: PrioridadNivel }> = {};
  for (const inc of incidencias) {
    if (!grupos[inc.geohash]) grupos[inc.geohash] = { incidencias: [], total_personas: 0, prioridad_max: 'baja' };
    grupos[inc.geohash].incidencias.push(inc);
    grupos[inc.geohash].total_personas += inc.num_personas;
    const orden: PrioridadNivel[] = ['alta','media','baja'];
    if (orden.indexOf(inc.prioridad) < orden.indexOf(grupos[inc.geohash].prioridad_max))
      grupos[inc.geohash].prioridad_max = inc.prioridad;
  }
  const zonas = Object.entries(grupos)
    .map(([gh, g]) => ({ geohash: gh, ...g }))
    .sort((a, b) => b.total_personas - a.total_personas)
    .slice(0, 5);

  return (
    <div className="db-card db-card-full">
      <h3 className="db-card-titulo">Zonas con mayor concentración (RF15)</h3>
      <div className="db-zonas-lista">
        {zonas.map((z, i) => (
          <div key={z.geohash} className="db-zona-item">
            <span className="db-zona-rank" style={{ background: COLOR_PRIORIDAD[z.prioridad_max] }}>{i+1}</span>
            <div className="db-zona-info">
              <span className="db-zona-geo">Sector {z.geohash}</span>
              <span className="db-zona-inc">{z.incidencias.length} incidencia{z.incidencias.length>1?'s':''}</span>
            </div>
            <div className="db-zona-personas">
              <span style={{ color: COLOR_PRIORIDAD[z.prioridad_max], fontWeight: 700 }}>👥 {z.total_personas}</span>
              <span className="db-zona-prioridad" style={{ color: COLOR_PRIORIDAD[z.prioridad_max] }}>prioridad {z.prioridad_max}</span>
            </div>
            <div className="db-zona-barra-wrap">
              <div className="db-zona-barra" style={{ width: `${Math.min(100, (z.total_personas/40)*100)}%`, background: COLOR_PRIORIDAD[z.prioridad_max] }} />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

// ─── Tabla de recientes ───────────────────────────────────────────────────────

function TablaRecientes({ incidencias }: { incidencias: Incidencia[] }) {
  const recientes = [...incidencias].sort((a, b) => new Date(b.ultimo_reporte).getTime() - new Date(a.ultimo_reporte).getTime()).slice(0, 8);
  return (
    <div className="db-card db-card-full">
      <h3 className="db-card-titulo">Incidentes recientes (RF15)</h3>
      <div className="db-recientes-tabla-wrap">
        <table className="db-tabla">
          <thead>
            <tr>
              <th>Tipo</th><th>Prioridad</th><th>Estado</th><th>Personas</th><th>Descripción</th><th>Actualización</th>
            </tr>
          </thead>
          <tbody>
            {recientes.map(i => (
              <tr key={i.id} className="db-tr">
                <td><span className="db-tipo-icono"><IconoTipo tipo={i.tipo} size={14} /></span> <span style={{ color: COLOR_PRIORIDAD[i.prioridad], fontWeight:600 }}>{ETIQUETA_TIPO[i.tipo]}</span></td>
                <td><span className="db-badge" style={{ background:`${COLOR_PRIORIDAD[i.prioridad]}18`, color:COLOR_PRIORIDAD[i.prioridad], border:`1px solid ${COLOR_PRIORIDAD[i.prioridad]}45` }}>{ETIQUETA_PRIORIDAD[i.prioridad]}</span></td>
                <td><span style={{ color: COLOR_ESTADO[i.estado], fontWeight:600 }}>{ETIQUETA_ESTADO[i.estado]}</span></td>
                <td style={{ textAlign:'center', fontWeight:600 }}>{i.num_personas}</td>
                <td className="db-td-desc">{i.descripcion ?? '—'}</td>
                <td style={{ color:'#94a3b8', whiteSpace:'nowrap' }}>{tiempoCorto(i.ultimo_reporte)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// ─── Página ───────────────────────────────────────────────────────────────────

export default function Dashboard() {
  const { todas, cargando, error } = useIncidencias('admin');
  const { cerrarSesion } = useAuth();
  const [filTipo,  setFilTipo]  = useState('todos');
  const [filPrio,  setFilPrio]  = useState('todos');
  const [filEst,   setFilEst]   = useState('todos');
  const [filSoloA, setFilSoloA] = useState(false);

  const datos = useMemo(() => {
    return todas.filter(i => {
      if (filTipo !== 'todos' && i.tipo !== filTipo) return false;
      if (filPrio !== 'todos' && i.prioridad !== filPrio) return false;
      if (filEst  !== 'todos' && i.estado !== filEst) return false;
      if (filSoloA && (i.estado === 'resuelta' || i.estado === 'descartada')) return false;
      return true;
    });
  }, [todas, filTipo, filPrio, filEst, filSoloA]);

  // KPIs
  const total     = datos.length;
  const alta      = datos.filter(i => i.prioridad === 'alta').length;
  const media     = datos.filter(i => i.prioridad === 'media').length;
  const baja      = datos.filter(i => i.prioridad === 'baja').length;
  const enAten    = datos.filter(i => i.estado === 'en_atencion').length;
  const pendientes = datos.filter(i => i.estado === 'pendiente_validacion').length;
  const resueltas = datos.filter(i => i.estado === 'resuelta').length;
  const conFoto   = datos.filter(i => i.con_foto).length;
  const totalPers = datos.reduce((s, i) => s + i.num_personas, 0);

  const datosPrioridad = [
    { label: 'Alta',  valor: alta,  color: COLOR_PRIORIDAD.alta  },
    { label: 'Media', valor: media, color: COLOR_PRIORIDAD.media },
    { label: 'Baja',  valor: baja,  color: COLOR_PRIORIDAD.baja  },
  ];
  const datosEstado = [
    { label: 'Pend.',    valor: pendientes, color: COLOR_ESTADO.pendiente_validacion },
    { label: 'En atenc.',valor: enAten,     color: COLOR_ESTADO.en_atencion },
    { label: 'Resuelta', valor: resueltas,  color: COLOR_ESTADO.resuelta },
  ];
  const datosTipo = [
    { label: 'Inund.',    valor: datos.filter(i=>i.tipo==='inundacion').length, color: '#3b82f6' },
    { label: 'Atoro',     valor: datos.filter(i=>i.tipo==='atoro').length,      color: '#f59e0b' },
    { label: 'Otro',      valor: datos.filter(i=>i.tipo==='otro').length,       color: '#8b5cf6' },
  ];

  return (
    <div className="db-pagina">
      {/* Header */}
      <header className="db-header">
        <div className="db-header-id">
          <div className="db-logo">
            <svg width="22" height="22" viewBox="0 0 48 48" fill="none">
              <circle cx="24" cy="24" r="24" fill="#2563EB"/>
              <text x="24" y="31" textAnchor="middle" fontSize="20" fontWeight="bold" fill="white" fontFamily="system-ui">K</text>
            </svg>
          </div>
          <div>
            <span className="db-titulo">Dashboard de Autoridad</span>
            <span className="db-sub">Kiritos · Perú</span>
          </div>
        </div>
        <div className="db-header-nav">
          <a href="/municipalidad/gerente/operadores" className="db-nav-link">Operadores</a>
          <a href="/municipalidad/operador" className="db-nav-link">Gestión operador</a>
          {hayCognito && (
            <button className="db-nav-link" onClick={() => void cerrarSesion()} style={{ background: 'none', border: 'none', cursor: 'pointer' }}>
              Salir
            </button>
          )}
        </div>
      </header>
      {error && <p role="alert" style={{ color: '#dc2626', padding: '8px 20px' }}>{error}</p>}
      {cargando && !error && <p style={{ padding: '8px 20px' }}>Cargando incidencias…</p>}

      {/* Filtros RF14 */}
      <div className="db-filtros">
        <span className="db-filtros-label">Filtros (RF14):</span>
        <select className="db-sel" value={filTipo} onChange={e=>setFilTipo(e.target.value)}>
          <option value="todos">Todos los tipos</option>
          {(['inundacion','atoro','otro'] as TipoIncidencia[]).map(t=><option key={t} value={t}>{ETIQUETA_TIPO[t]}</option>)}
        </select>
        <select className="db-sel" value={filPrio} onChange={e=>setFilPrio(e.target.value)}>
          <option value="todos">Todas las prioridades</option>
          {(['alta','media','baja'] as PrioridadNivel[]).map(p=><option key={p} value={p}>{ETIQUETA_PRIORIDAD[p]}</option>)}
        </select>
        <select className="db-sel" value={filEst} onChange={e=>setFilEst(e.target.value)}>
          <option value="todos">Todos los estados</option>
          {Object.entries(ETIQUETA_ESTADO).map(([v,l])=><option key={v} value={v}>{l}</option>)}
        </select>
        <label className="db-toggle">
          <input type="checkbox" checked={filSoloA} onChange={()=>setFilSoloA(p=>!p)}/>
          Solo activas
        </label>
        <span className="db-fil-resultado">{total} incidencia{total!==1?'s':''}</span>
      </div>

      {/* Contenido */}
      <div className="db-scroll">
        {/* KPIs RF12 */}
        <div className="db-kpis">
          <div className="db-kpi db-kpi-total"><span className="db-kpi-n">{total}</span><span className="db-kpi-l">Total emergencias</span></div>
          <div className="db-kpi" style={{ borderTop:`3px solid ${COLOR_PRIORIDAD.alta}` }}><span className="db-kpi-n" style={{ color:COLOR_PRIORIDAD.alta }}>{alta}</span><span className="db-kpi-l">Alta prioridad</span></div>
          <div className="db-kpi" style={{ borderTop:`3px solid ${COLOR_PRIORIDAD.media}` }}><span className="db-kpi-n" style={{ color:COLOR_PRIORIDAD.media }}>{media}</span><span className="db-kpi-l">Media prioridad</span></div>
          <div className="db-kpi" style={{ borderTop:`3px solid ${COLOR_PRIORIDAD.baja}` }}><span className="db-kpi-n" style={{ color:COLOR_PRIORIDAD.baja }}>{baja}</span><span className="db-kpi-l">Baja prioridad</span></div>
          <div className="db-kpi" style={{ borderTop:`3px solid #2563EB` }}><span className="db-kpi-n" style={{ color:'#2563EB' }}>{enAten}</span><span className="db-kpi-l">En atención</span></div>
          <div className="db-kpi" style={{ borderTop:`3px solid #f97316` }}><span className="db-kpi-n" style={{ color:'#f97316' }}>{pendientes}</span><span className="db-kpi-l">Pendientes</span></div>
          <div className="db-kpi" style={{ borderTop:`3px solid #16a34a` }}><span className="db-kpi-n" style={{ color:'#16a34a' }}>{resueltas}</span><span className="db-kpi-l">Resueltas</span></div>
          <div className="db-kpi"><span className="db-kpi-n">{totalPers}</span><span className="db-kpi-l">Personas afectadas</span></div>
          <div className="db-kpi"><span className="db-kpi-n">{conFoto}</span><span className="db-kpi-l">Con fotografía</span></div>
        </div>

        {/* Gráficos RF13 */}
        <div className="db-graficos">
          <div className="db-card">
            <h3 className="db-card-titulo">Distribución por prioridad</h3>
            <div className="db-grafico-centro">
              <GraficaDona segmentos={datosPrioridad} />
              <div className="db-leyenda-dona">
                {datosPrioridad.map(d=>(
                  <div key={d.label} className="db-leyenda-item">
                    <span className="db-leyenda-punto" style={{ background:d.color }}/>
                    <span>{d.label}: <strong>{d.valor}</strong></span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="db-card">
            <h3 className="db-card-titulo">Por estado</h3>
            <GraficaBarras datos={datosEstado} />
          </div>

          <div className="db-card">
            <h3 className="db-card-titulo">Por tipo de emergencia</h3>
            <GraficaBarras datos={datosTipo} />
          </div>
        </div>

        {/* Zonas de concentración RF15 */}
        <ZonasConcentracion incidencias={datos} />

        {/* Tabla recientes RF15 */}
        <TablaRecientes incidencias={datos} />
      </div>
    </div>
  );
}
