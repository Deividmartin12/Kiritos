/**
 * Dashboard.tsx — ruta /municipalidad/dashboard
 * Resumen de toda la gestión: indicadores, evolución, atención pendiente, tipos, zonas y la
 * lista de incidencias que esperan ser atendidas. Los filtros afectan a todo el tablero.
 */
import {
  ArrowUpRight, CircleCheck, Clock, Info, LayoutDashboard, Lightbulb, ListChecks, LogOut,
  MapPin, RefreshCw, TriangleAlert, Users,
} from 'lucide-react';
import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import IconoTipo from '../components/IconoTipo';
import PanelFiltros, { BotonFiltros, ListaRadio, Segmentado, SeccionFiltro } from '../components/filtros/PanelFiltros';
import { hayCognito } from '../config';
import { RUTA_GESTION, useAuth } from '../features/auth/contextoAuth';
import { Bloques, GraficoArea, GraficoDona, Medidor } from '../features/dashboard/Graficos';
import {
  duracion, minutosATexto, pct, PRIORIDADES, RANGOS, requierenAtencion, resumir, serieNuevas, TIPOS, zonasPrincipales,
  type Rango,
} from '../features/dashboard/metricas';
import { useIncidencias } from '../features/incidencias/useIncidencias';
import { COLOR_ESTADO, COLOR_PRIORIDAD, ETIQUETA_ESTADO, ETIQUETA_PRIORIDAD, ETIQUETA_TIPO } from '../features/mapa/pines';
import type { EstadoIncidencia, PrioridadNivel, TipoIncidencia } from '../types';
import './dashboard.css';

const PRIORIDAD_CORTA: Record<PrioridadNivel, string> = { alta: 'Alta', media: 'Media', baja: 'Baja' };
const COLOR_TIPO: Record<TipoIncidencia, string> = { inundacion: '#2563EB', atoro: '#F59E0B', otro: '#8B5CF6' };

// ─── Panel de filtros ─────────────────────────────────────────────────────────

interface FiltrosDashboard {
  tipo: TipoIncidencia | 'todos';
  prioridad: PrioridadNivel | 'todos';
  estado: EstadoIncidencia | 'todos';
}

const FILTROS_INICIALES: FiltrosDashboard = { tipo: 'todos', prioridad: 'todos', estado: 'todos' };

function ContenidoFiltros({ f, set }: { f: FiltrosDashboard; set: (c: Partial<FiltrosDashboard>) => void }) {
  return (
    <>
      <SeccionFiltro>
        <Segmentado etiqueta="Estado" valor={f.estado} onCambio={(estado) => set({ estado })} opciones={[
          { valor: 'todos', etiqueta: 'Todos' },
          ...(Object.keys(ETIQUETA_ESTADO) as EstadoIncidencia[]).map((e) => ({ valor: e, etiqueta: ETIQUETA_ESTADO[e] })),
        ]} />
      </SeccionFiltro>
      <SeccionFiltro titulo="Prioridad">
        <Segmentado etiqueta="Prioridad" valor={f.prioridad} onCambio={(prioridad) => set({ prioridad })} opciones={[
          { valor: 'todos', etiqueta: 'Todas' },
          ...PRIORIDADES.map((p) => ({ valor: p, etiqueta: PRIORIDAD_CORTA[p], color: COLOR_PRIORIDAD[p] })),
        ]} />
      </SeccionFiltro>
      <SeccionFiltro titulo="Tipo de emergencia">
        <ListaRadio nombre="db-tipo" valor={f.tipo} onCambio={(tipo) => set({ tipo })} opciones={[
          { valor: 'todos', etiqueta: 'Todos los tipos' },
          ...TIPOS.map((t) => ({ valor: t, etiqueta: ETIQUETA_TIPO[t], color: COLOR_TIPO[t], icono: <IconoTipo tipo={t} size={14} /> })),
        ]} />
      </SeccionFiltro>
    </>
  );
}

function Chip({ tono, children }: { tono: 'rojo' | 'naranja' | 'verde' | 'gris'; children: ReactNode }) {
  return <span className={`db-chip db-chip-${tono}`}>{children}</span>;
}

function Nota({ tono, children }: { tono: 'alerta' | 'ok' | 'info'; children: ReactNode }) {
  const Icono = tono === 'alerta' ? TriangleAlert : tono === 'ok' ? CircleCheck : Info;
  return (
    <div className={`db-nota db-nota-${tono}`}>
      <Icono size={15} aria-hidden="true" />
      <p>{children}</p>
    </div>
  );
}

export default function Dashboard() {
  const { todas, cargando, error, recargar } = useIncidencias('admin');
  const { cerrarSesion } = useAuth();
  const [filTipo, setFilTipo] = useState<TipoIncidencia | 'todos'>('todos');
  const [filPrio, setFilPrio] = useState<PrioridadNivel | 'todos'>('todos');
  const [filEst, setFilEst] = useState<EstadoIncidencia | 'todos'>('todos');
  // El panel de filtros edita un borrador; los filtros reales cambian solo al pulsar «Aplicar».
  const [borrador, setBorrador] = useState<FiltrosDashboard | null>(null);
  const [rango, setRango] = useState<Rango>('6h');
  const [ahora, setAhora] = useState(() => Date.now());

  // Los tiempos relativos ("lleva 40 min") se actualizan cada minuto.
  useEffect(() => {
    const t = setInterval(() => setAhora(Date.now()), 60_000);
    return () => clearInterval(t);
  }, []);

  async function actualizar() {
    await recargar();
    setAhora(Date.now());
  }

  const datos = useMemo(
    () => todas.filter((i) =>
      (filTipo === 'todos' || i.tipo === filTipo) &&
      (filPrio === 'todos' || i.prioridad === filPrio) &&
      (filEst === 'todos' || i.estado === filEst)),
    [todas, filTipo, filPrio, filEst],
  );
  const r = useMemo(() => resumir(datos, ahora), [datos, ahora]);
  const serie = useMemo(() => serieNuevas(datos, rango, ahora), [datos, rango, ahora]);
  const atencion = useMemo(() => requierenAtencion(datos), [datos]);
  const zonas = useMemo(() => zonasPrincipales(datos), [datos]);

  const nuevasEnRango = serie.reduce((s, p) => s + p.valor, 0);
  const maxMatriz = Math.max(1, ...TIPOS.flatMap((t) => PRIORIDADES.map((p) => r.matriz[t][p])));
  const tipoTop = TIPOS.reduce((a, b) => (r.porTipo[b] > r.porTipo[a] ? b : a), TIPOS[0]);
  const celdaTop = TIPOS.flatMap((t) => PRIORIDADES.map((p) => ({ t, p, n: r.matriz[t][p] }))).sort((a, b) => b.n - a.n)[0];
  const pctAtendidas = pct(r.atendidas, r.total);
  const hayFiltros = filTipo !== 'todos' || filPrio !== 'todos' || filEst !== 'todos';
  const filtrosActivos = [filTipo, filPrio, filEst].filter((v) => v !== 'todos').length;

  function aplicarFiltros() {
    if (borrador) { setFilTipo(borrador.tipo); setFilPrio(borrador.prioridad); setFilEst(borrador.estado); }
    setBorrador(null);
  }

  // Mensaje principal: lo más urgente primero.
  const destacado = r.altaPendientes.length > 0
    ? {
      texto: <>Hay <mark>{r.altaPendientes.length}</mark> incidencia{r.altaPendientes.length > 1 ? 's' : ''} de prioridad alta sin atender. La más antigua espera desde hace {duracion(r.altaPendientes[0].creada, ahora)}.</>,
    }
    : zonas[0]
      ? { texto: <>La zona con más reportes es el sector <mark>{zonas[0].sector}</mark>: {zonas[0].personas} personas en {zonas[0].incidencias} incidencia{zonas[0].incidencias > 1 ? 's' : ''}.</> }
      : { texto: <>No hay incidencias abiertas con los filtros actuales.</> };

  return (
    <div className="db-pagina">
      {/* ── Barra superior ── */}
      <header className="db-barra">
        <div className="db-marca">
          <span className="db-logo" aria-hidden="true">K</span>
          <span className="db-marca-nombre">Kiritos</span>
        </div>
        <nav className="db-nav" aria-label="Secciones">
          <span className="db-nav-item db-nav-activo" aria-current="page"><LayoutDashboard size={15} /> Resumen</span>
          <Link to={RUTA_GESTION} className="db-nav-item"><ListChecks size={15} /> Gestión</Link>
        </nav>
        <div className="db-barra-acciones">
          <button className="db-icono-btn" onClick={() => void actualizar()} disabled={cargando} aria-label="Actualizar datos" title="Actualizar">
            <RefreshCw size={16} className={cargando ? 'db-girando' : undefined} />
          </button>
          {hayCognito && (
            <button className="db-icono-btn" onClick={() => void cerrarSesion()} aria-label="Cerrar sesión" title="Cerrar sesión">
              <LogOut size={16} />
            </button>
          )}
        </div>
      </header>

      <main className="db-scroll">
        {/* ── Título y filtros ── */}
        <div className="db-titulo-fila">
          <div>
            <h1 className="db-titulo">Resumen de emergencias</h1>
            <p className="db-subtitulo">
              Actualizado a las {new Date(ahora).toLocaleTimeString('es-PE', { hour: '2-digit', minute: '2-digit', hour12: false })}
              {hayFiltros && ' · con filtros'}
            </p>
          </div>
          <div className="db-filtros">
            {hayFiltros && (
              <button type="button" className="db-limpiar" onClick={() => { setFilTipo('todos'); setFilPrio('todos'); setFilEst('todos'); }}>
                Limpiar
              </button>
            )}
            <BotonFiltros activos={filtrosActivos} onClick={() => setBorrador({ tipo: filTipo, prioridad: filPrio, estado: filEst })} />
          </div>
        </div>

        <PanelFiltros abierto={borrador !== null} onCerrar={() => setBorrador(null)}
          onRestablecer={() => setBorrador(FILTROS_INICIALES)} onAplicar={aplicarFiltros}>
          {borrador && <ContenidoFiltros f={borrador} set={(c) => setBorrador((b) => b && { ...b, ...c })} />}
        </PanelFiltros>

        {error && <Nota tono="alerta">{error}</Nota>}

        <div className="db-grid">
          {/* ── Indicadores ── */}
          <section className="db-card db-kpi db-k1">
            <div className="db-kpi-cabeza"><span><TriangleAlert size={15} /> Incidencias abiertas</span>
              <Link to={RUTA_GESTION} className="db-ir" aria-label="Ver en gestión"><ArrowUpRight size={15} /></Link></div>
            <div className="db-kpi-valor">{r.total}
              <Chip tono={r.nuevasUltimaHora > 0 ? 'rojo' : 'gris'}>+{r.nuevasUltimaHora} última hora</Chip></div>
          </section>

          <section className="db-card db-kpi db-k2">
            <div className="db-kpi-cabeza"><span><Users size={15} /> Personas que reportaron</span></div>
            <div className="db-kpi-valor">{r.personas}
              <Chip tono="gris">{r.reportes} reportes</Chip></div>
          </section>

          <section className="db-card db-kpi db-k3">
            <div className="db-kpi-cabeza"><span><Clock size={15} /> Sin atender</span>
              <Link to={RUTA_GESTION} className="db-ir" aria-label="Ver en gestión"><ArrowUpRight size={15} /></Link></div>
            <div className="db-kpi-valor">{r.pendientes}
              {r.pendienteMasAntigua
                ? <Chip tono="naranja">la más antigua: {duracion(r.pendienteMasAntigua.creada, ahora)}</Chip>
                : <Chip tono="verde">al día</Chip>}
            </div>
          </section>

          {/* ── Tipo × prioridad ── */}
          <section className="db-card db-matriz-card">
            <h2 className="db-card-titulo">Tipo y prioridad</h2>
            <div className="db-matriz" role="table" aria-label="Incidencias por tipo y prioridad">
              <span role="columnheader" />
              {PRIORIDADES.map((p) => <span key={p} role="columnheader" className="db-matriz-col">{PRIORIDAD_CORTA[p]}</span>)}
              {TIPOS.map((t) => (
                <div key={t} role="row" className="db-matriz-fila">
                  <span role="rowheader" className="db-matriz-tipo"><IconoTipo tipo={t} size={14} /> {ETIQUETA_TIPO[t]}</span>
                  {PRIORIDADES.map((p) => {
                    const n = r.matriz[t][p];
                    const intensidad = n === 0 ? 0 : 0.18 + 0.82 * (n / maxMatriz);
                    return (
                      <span key={p} role="cell" className="db-celda"
                        style={n ? { background: `rgba(37,99,235,${intensidad})`, color: intensidad > 0.55 ? '#fff' : '#1E3A8A' } : undefined}
                        title={`${ETIQUETA_TIPO[t]} · ${ETIQUETA_PRIORIDAD[p]}: ${n}`}>
                        {n}
                      </span>
                    );
                  })}
                </div>
              ))}
            </div>
            <div className="db-barra-prioridad" aria-hidden="true">
              {PRIORIDADES.map((p) => r.porPrioridad[p] > 0 && (
                <span key={p} style={{ flexGrow: r.porPrioridad[p], background: COLOR_PRIORIDAD[p] }} />
              ))}
            </div>
            <div className="db-prioridad-pcts">
              {PRIORIDADES.map((p) => (
                <div key={p}>
                  <strong>{pct(r.porPrioridad[p], r.total)}%</strong>
                  <span><i style={{ background: COLOR_PRIORIDAD[p] }} /> {PRIORIDAD_CORTA[p]}</span>
                </div>
              ))}
            </div>
            {celdaTop && celdaTop.n > 0 && (
              <Nota tono="info">Lo más frecuente: <strong>{ETIQUETA_TIPO[celdaTop.t].toLowerCase()} de prioridad {celdaTop.p}</strong> ({celdaTop.n}).</Nota>
            )}
          </section>

          {/* ── Evolución ── */}
          <section className="db-card db-evolucion">
            <div className="db-card-cabeza">
              <div>
                <h2 className="db-card-titulo">Incidencias nuevas</h2>
                <p className="db-card-sub">{nuevasEnRango} en las últimas {RANGOS[rango].etiqueta}</p>
              </div>
              <div className="db-segmentos" role="group" aria-label="Periodo">
                {(Object.keys(RANGOS) as Rango[]).map((k) => (
                  <button key={k} className={k === rango ? 'db-seg-activo' : undefined} aria-pressed={k === rango} onClick={() => setRango(k)}>
                    {RANGOS[k].etiqueta}
                  </button>
                ))}
              </div>
            </div>
            <GraficoArea serie={serie} unidad="incidencias nuevas" />
          </section>

          {/* ── Atención ── */}
          <section className="db-card db-atencion">
            <div className="db-card-cabeza">
              <h2 className="db-card-titulo">Atención</h2>
              {r.minutosAtencion !== null && (
                <span className="db-tiempo" title="Promedio entre la creación de la incidencia y el registro de su atención">
                  <Clock size={13} /> {minutosATexto(r.minutosAtencion)} en promedio
                </span>
              )}
            </div>
            <div className="db-atencion-cols">
              <div>
                <span className="db-atencion-n">{r.pendientes}</span>
                <span className="db-atencion-l">Pendientes</span>
                <Bloques valor={r.pendientes} total={r.total} color={COLOR_ESTADO.pendiente} />
              </div>
              <div>
                <span className="db-atencion-n">{r.atendidas}</span>
                <span className="db-atencion-l">Atendidas</span>
                <Bloques valor={r.atendidas} total={r.total} color={COLOR_ESTADO.atendido} />
              </div>
            </div>
            {r.altaPendientes.length > 0
              ? <Nota tono="alerta"><strong>{r.altaPendientes.length} de prioridad alta</strong> siguen pendientes.</Nota>
              : <Nota tono="ok">No hay incidencias de prioridad alta pendientes.</Nota>}
            {r.atendidas > 0 && (
              <p className="db-card-sub">Atienden: municipalidad {r.porMunicipalidad} · otras entidades {r.porTerceros}</p>
            )}
          </section>

          {/* ── Destacado ── */}
          <section className="db-card db-destacado">
            <span className="db-destacado-etiqueta"><Lightbulb size={14} /> Lo más importante</span>
            <p className="db-destacado-texto">{destacado.texto}</p>
            <div>
              <div className="db-progreso" aria-hidden="true">
                {Array.from({ length: 10 }, (_, i) => <span key={i} className={i < Math.round(pctAtendidas / 10) ? 'db-progreso-on' : undefined} />)}
              </div>
              <p className="db-destacado-pie">{pctAtendidas}% de las incidencias ya se están atendiendo</p>
              <Link to={RUTA_GESTION} className="db-destacado-btn">Ir a gestión <ArrowUpRight size={14} /></Link>
            </div>
          </section>

          {/* ── Por tipo ── */}
          <section className="db-card db-tipos">
            <h2 className="db-card-titulo">Por tipo</h2>
            <div className="db-tipos-cuerpo">
              <GraficoDona
                centro={String(r.total)}
                subtitulo="incidencias"
                segmentos={TIPOS.map((t) => ({ etiqueta: ETIQUETA_TIPO[t], valor: r.porTipo[t], color: COLOR_TIPO[t] }))}
              />
              <ul className="db-leyenda">
                {TIPOS.map((t) => (
                  <li key={t}>
                    <span className="db-leyenda-nombre"><i style={{ background: COLOR_TIPO[t] }} /> {ETIQUETA_TIPO[t]}</span>
                    <span className="db-leyenda-n">{r.porTipo[t]}</span>
                    <span className="db-leyenda-pct">{pct(r.porTipo[t], r.total)}%</span>
                  </li>
                ))}
              </ul>
            </div>
            {r.total > 0 && (
              <Nota tono="info">{ETIQUETA_TIPO[tipoTop]} concentra el {pct(r.porTipo[tipoTop], r.total)}% de los casos. {pct(r.conFoto, r.total)}% tienen foto.</Nota>
            )}
          </section>

          {/* ── Confirmación ciudadana ── */}
          <section className="db-card db-confirmacion">
            <h2 className="db-card-titulo">Confirmación ciudadana</h2>
            <Medidor porcentaje={pct(r.confirmadas, r.total)} etiqueta="confirmadas" />
            <p className="db-card-sub db-centro">
              {r.confirmadas} de {r.total} incidencias tienen reportes de 2 o más personas distintas.
            </p>
          </section>

          {/* ── Requieren atención ── */}
          <section className="db-card db-lista">
            <div className="db-card-cabeza">
              <h2 className="db-card-titulo">Esperan atención</h2>
              <Link to={RUTA_GESTION} className="db-link">Ver todas <ArrowUpRight size={14} /></Link>
            </div>
            {atencion.length === 0 ? (
              <p className="db-vacio">{cargando ? 'Cargando…' : 'No hay incidencias pendientes.'}</p>
            ) : (
              <div className="db-tabla-wrap">
                <table className="db-tabla">
                  <thead>
                    <tr><th>Tipo</th><th>Prioridad</th><th>Descripción</th><th className="db-num">Personas</th><th>Esperando</th></tr>
                  </thead>
                  <tbody>
                    {atencion.map((i) => (
                      <tr key={i.id}>
                        <td><span className="db-tipo"><IconoTipo tipo={i.tipo} size={15} style={{ color: COLOR_TIPO[i.tipo] }} /> {ETIQUETA_TIPO[i.tipo]}</span></td>
                        <td><span className="db-badge" style={{ color: COLOR_PRIORIDAD[i.prioridad], background: `${COLOR_PRIORIDAD[i.prioridad]}14` }}>{PRIORIDAD_CORTA[i.prioridad]}</span></td>
                        <td className="db-desc">{i.descripcion ?? '—'}</td>
                        <td className="db-num">{i.num_personas}</td>
                        <td className="db-espera">{duracion(i.creada, ahora)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {/* ── Zonas ── */}
          <section className="db-card db-zonas">
            <h2 className="db-card-titulo">Zonas con más reportes</h2>
            {zonas.length === 0 ? <p className="db-vacio">Sin datos.</p> : (
              <ol className="db-zonas-lista">
                {zonas.map((z) => (
                  <li key={z.sector}>
                    <div className="db-zona-fila">
                      <span className="db-zona-nombre"><MapPin size={14} style={{ color: COLOR_PRIORIDAD[z.prioridad] }} /> Sector {z.sector}</span>
                      <span className="db-zona-n">{z.personas} <small>personas</small></span>
                    </div>
                    <div className="db-zona-barra"><span style={{ width: `${pct(z.personas, zonas[0].personas)}%`, background: COLOR_PRIORIDAD[z.prioridad] }} /></div>
                    <span className="db-zona-detalle">{z.incidencias} incidencia{z.incidencias > 1 ? 's' : ''} · máx. prioridad {z.prioridad}</span>
                  </li>
                ))}
              </ol>
            )}
          </section>
        </div>
      </main>
    </div>
  );
}
