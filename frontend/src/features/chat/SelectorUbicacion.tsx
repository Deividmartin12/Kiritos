/**
 * SelectorUbicacion — hoja de selección de ubicación con tres modos:
 *   1. GPS automático
 *   2. Búsqueda de dirección (Nominatim, solo modo simulado)
 *   3. Marcar en el mapa (callback al componente padre)
 *
 * Solo para modo simulado. En producción las direcciones viajan
 * como texto y la Lambda geocodifica con Amazon Location Service.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import type { UbicacionChat } from '../../types';
import { direccionDesdeCoordenadas, coordenadasDesdeDireccion } from '../../services/geocodificacion';
import { config } from '../../config';

// ─── Tipos ────────────────────────────────────────────────────────────────────

type ModoUbicacion = 'gps' | 'busqueda' | 'mapa';

interface ResultadoBusqueda {
  lat: number;
  lng: number;
  etiqueta: string;
}

interface SelectorUbicacionProps {
  /** Sesgo de búsqueda — centro actual del mapa */
  sesgoBusqueda?: { lat: number; lng: number };
  onConfirmar: (u: UbicacionChat) => void;
  onCancelar: () => void;
  /** Activa el modo "marcar en el mapa" en el mapa principal */
  onActivarMarcadoMapa?: () => void;
}

// ─── Helpers ─────────────────────────────────────────────────────────────────

type PermissoUbicacion = 'unknown' | 'granted' | 'denied' | 'prompt';

async function consultarPermisoUbicacion(): Promise<PermissoUbicacion> {
  try {
    if (!navigator.permissions) return 'unknown';
    const r = await navigator.permissions.query({ name: 'geolocation' });
    return r.state as PermissoUbicacion;
  } catch {
    return 'unknown';
  }
}

function textoErrorGPS(code: number): string {
  if (code === 1) {
    return 'Permiso denegado. Para activarlo, ve a Configuración de tu navegador › Privacidad y seguridad › Configuración de sitios › Ubicación, y permite el acceso.';
  }
  if (code === 2) {
    return 'No pudimos obtener tu señal GPS. Puede que estés en un lugar con mala cobertura. Prueba la búsqueda de dirección o marca en el mapa.';
  }
  return 'El tiempo de espera para obtener la ubicación se agotó. Prueba la búsqueda de dirección o marca en el mapa.';
}

// ─── Estados GPS ──────────────────────────────────────────────────────────────

type EstadoGPS =
  | { tipo: 'inactivo' }
  | { tipo: 'verificando_permiso' }
  | { tipo: 'obteniendo' }
  | { tipo: 'obtenido'; lat: number; lng: number; precision: number; etiqueta?: string; geocodificando: boolean }
  | { tipo: 'error'; mensaje: string; codigo: number };

// ─── Componente ───────────────────────────────────────────────────────────────

export default function SelectorUbicacion({
  sesgoBusqueda,
  onConfirmar,
  onCancelar,
  onActivarMarcadoMapa,
}: SelectorUbicacionProps) {
  const [modo, setModo] = useState<ModoUbicacion>('gps');
  const [gps,  setGps]  = useState<EstadoGPS>({ tipo: 'inactivo' });

  // Búsqueda
  const [textoBusqueda,    setTextoBusqueda]    = useState('');
  const [resultados,       setResultados]       = useState<ResultadoBusqueda[]>([]);
  const [buscando,         setBuscando]         = useState(false);
  const [errorBusqueda,    setErrorBusqueda]    = useState<string | null>(null);
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const abortRef    = useRef<AbortController | null>(null);

  // ── GPS: verificar permiso al abrir pestaña ───────────────────
  const iniciarGPS = useCallback(async () => {
    if (!navigator.geolocation) {
      setGps({ tipo: 'error', mensaje: 'Tu navegador no admite geolocalización. Usa la búsqueda o marca en el mapa.', codigo: 2 });
      return;
    }

    setGps({ tipo: 'verificando_permiso' });
    const permiso = await consultarPermisoUbicacion();

    if (permiso === 'denied') {
      setGps({
        tipo: 'error',
        mensaje: textoErrorGPS(1),
        codigo: 1,
      });
      return;
    }

    setGps({ tipo: 'obteniendo' });
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        const lat = pos.coords.latitude;
        const lng = pos.coords.longitude;
        const precision = Math.round(pos.coords.accuracy);

        setGps({ tipo: 'obtenido', lat, lng, precision, geocodificando: !config.wsUrl });

        // En modo simulado intentar obtener etiqueta
        if (!config.wsUrl) {
          const etiqueta = await direccionDesdeCoordenadas(lat, lng);
          setGps(prev =>
            prev.tipo === 'obtenido' ? { ...prev, etiqueta, geocodificando: false } : prev,
          );
        }
      },
      (err) => {
        setGps({ tipo: 'error', mensaje: textoErrorGPS(err.code), codigo: err.code });
      },
      { enableHighAccuracy: true, timeout: 10_000, maximumAge: 0 },
    );
  }, []);

  // Iniciar GPS automáticamente al abrir pestaña GPS
  useEffect(() => {
    if (modo === 'gps' && gps.tipo === 'inactivo') {
      void iniciarGPS();
    }
  }, [modo, gps.tipo, iniciarGPS]);

  // ── Búsqueda con debounce y AbortController ───────────────────
  useEffect(() => {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    if (textoBusqueda.trim().length < 3) {
      setResultados([]);
      setErrorBusqueda(null);
      return;
    }

    debounceRef.current = setTimeout(async () => {
      // Cancelar petición anterior
      abortRef.current?.abort();
      abortRef.current = new AbortController();

      setBuscando(true);
      setErrorBusqueda(null);
      try {
        const r = await coordenadasDesdeDireccion(textoBusqueda.trim(), sesgoBusqueda);
        if (r) {
          setResultados([{ lat: r.lat, lng: r.lng, etiqueta: r.etiqueta ?? textoBusqueda.trim() }]);
        } else {
          setResultados([]);
          setErrorBusqueda('No se encontró esa dirección. Intenta con más detalle o agrega el nombre del distrito.');
        }
      } catch {
        // Error de red — no mostrar mensaje de error, solo limpiar
        setResultados([]);
      } finally {
        setBuscando(false);
      }
    }, 500);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [textoBusqueda]);

  // ── Confirmar GPS ─────────────────────────────────────────────
  function confirmarGPS() {
    if (gps.tipo !== 'obtenido') return;
    onConfirmar({
      lat: gps.lat,
      lng: gps.lng,
      etiqueta: gps.etiqueta,
      precision: gps.precision,
      fuente: 'gps',
    });
  }

  // ── Confirmar búsqueda ────────────────────────────────────────
  function confirmarBusqueda(r: ResultadoBusqueda) {
    onConfirmar({
      lat: r.lat,
      lng: r.lng,
      etiqueta: r.etiqueta,
      fuente: 'busqueda',
    });
  }

  // ── Activar marcado en el mapa ────────────────────────────────
  function activarMapa() {
    onActivarMarcadoMapa?.();
    onCancelar(); // cerrar el selector mientras el usuario elige
  }

  // ─── Render ───────────────────────────────────────────────────
  return (
    <div className="su-panel" role="dialog" aria-modal="true" aria-label="Seleccionar ubicación">
      {/* Encabezado */}
      <div className="su-header">
        <span className="su-titulo">¿Dónde ocurre la emergencia?</span>
        <button
          type="button"
          className="su-btn-cerrar"
          onClick={onCancelar}
          aria-label="Cerrar selector de ubicación"
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" aria-hidden="true">
            <line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>
          </svg>
        </button>
      </div>

      {/* Pestañas */}
      <div className="su-tabs" role="tablist">
        {(['gps', 'busqueda', 'mapa'] as ModoUbicacion[]).map(m => (
          <button
            key={m}
            role="tab"
            type="button"
            className={`su-tab${modo === m ? ' su-tab-activo' : ''}`}
            aria-selected={modo === m}
            onClick={() => { setModo(m); if (m === 'gps' && gps.tipo === 'inactivo') void iniciarGPS(); }}
          >
            {m === 'gps'      && '📍 Mi ubicación'}
            {m === 'busqueda' && '🔍 Buscar'}
            {m === 'mapa'     && '🗺️ En el mapa'}
          </button>
        ))}
      </div>

      {/* Contenido */}
      <div className="su-cuerpo">

        {/* ── GPS ────────────────────────────────────────────── */}
        {modo === 'gps' && (
          <div className="su-seccion">
            {(gps.tipo === 'inactivo' || gps.tipo === 'verificando_permiso' || gps.tipo === 'obteniendo') && (
              <div className="su-estado-cargando">
                <div className="su-spin" aria-hidden="true"/>
                <span>
                  {gps.tipo === 'verificando_permiso' ? 'Verificando permisos…' : 'Obteniendo ubicación…'}
                </span>
              </div>
            )}

            {gps.tipo === 'obtenido' && (
              <div className="su-gps-resultado">
                <div className="su-gps-info">
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#2563EB" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/>
                  </svg>
                  <div className="su-gps-textos">
                    {gps.geocodificando && (
                      <span className="su-gps-geocodificando">Obteniendo dirección…</span>
                    )}
                    {!gps.geocodificando && gps.etiqueta && (
                      <span className="su-gps-etiqueta">{gps.etiqueta}</span>
                    )}
                    {!gps.geocodificando && !gps.etiqueta && (
                      <span className="su-gps-etiqueta">Ubicación obtenida</span>
                    )}
                    <span className="su-gps-coords">
                      {gps.lat.toFixed(5)}, {gps.lng.toFixed(5)}
                    </span>
                    <span className={`su-gps-precision${gps.precision > 100 ? ' su-gps-precision-baja' : ''}`}>
                      Precisión: ±{gps.precision} m
                      {gps.precision > 100 && ' — baja precisión'}
                    </span>
                    {gps.precision > 100 && (
                      <p className="su-gps-aviso-precision">
                        La precisión es baja. Puedes usar "Buscar" o "En el mapa" para ajustar la ubicación.
                      </p>
                    )}
                  </div>
                </div>
                <div className="su-gps-acciones">
                  <button
                    type="button"
                    className="su-btn-confirmar"
                    onClick={confirmarGPS}
                    disabled={gps.geocodificando}
                  >
                    {gps.geocodificando ? 'Obteniendo dirección…' : 'Usar esta ubicación'}
                  </button>
                  <button type="button" className="su-btn-reintentar" onClick={iniciarGPS}>
                    Reintentar GPS
                  </button>
                </div>
              </div>
            )}

            {gps.tipo === 'error' && (
              <div className="su-gps-error">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#DC2626" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/>
                </svg>
                <p className="su-error-texto">{gps.mensaje}</p>
                {gps.codigo !== 1 && (
                  <button type="button" className="su-btn-reintentar" onClick={() => { setGps({ tipo: 'inactivo' }); void iniciarGPS(); }}>
                    Reintentar
                  </button>
                )}
                <p className="su-error-alternativas">
                  También puedes usar{' '}
                  <button type="button" className="su-link" onClick={() => setModo('busqueda')}>buscar dirección</button>
                  {' '}o{' '}
                  <button type="button" className="su-link" onClick={() => setModo('mapa')}>marcar en el mapa</button>.
                </p>
              </div>
            )}
          </div>
        )}

        {/* ── Búsqueda ────────────────────────────────────────── */}
        {modo === 'busqueda' && (
          <div className="su-seccion">
            {config.wsUrl && (
              <p className="su-nota-ws">
                En modo conectado, escribe la dirección directamente en el chat y el asistente la procesará.
              </p>
            )}
            {!config.wsUrl && (
              <>
                <div className="su-busqueda-campo">
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#94a3b8" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>
                  </svg>
                  <input
                    type="text"
                    className="su-input"
                    placeholder="Ej: Av. Abancay 123, Lima · Hospital María · Jr. Lampa"
                    value={textoBusqueda}
                    onChange={e => setTextoBusqueda(e.target.value)}
                    autoFocus
                    aria-label="Buscar dirección o lugar"
                    autoComplete="off"
                  />
                  {buscando && <div className="su-spin-inline" aria-hidden="true"/>}
                </div>

                {textoBusqueda.length > 0 && textoBusqueda.length < 3 && (
                  <p className="su-busqueda-hint">Escribe al menos 3 caracteres para buscar</p>
                )}

                {errorBusqueda && !buscando && (
                  <p className="su-error-busqueda">{errorBusqueda}</p>
                )}

                {resultados.length > 0 && (
                  <ul className="su-resultados" role="listbox" aria-label="Resultados de búsqueda">
                    {resultados.map((r, i) => (
                      <li key={i} role="option" aria-selected={false}>
                        <button
                          type="button"
                          className="su-resultado-btn"
                          onClick={() => confirmarBusqueda(r)}
                        >
                          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="#2563EB" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                            <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/>
                          </svg>
                          <span>{r.etiqueta}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </>
            )}
          </div>
        )}

        {/* ── Marcar en el mapa ────────────────────────────────── */}
        {modo === 'mapa' && (
          <div className="su-seccion su-mapa-seccion">
            <p className="su-mapa-desc">
              Pulsa el botón para activar el modo de marcado. Luego toca o haz clic en el mapa donde ocurre la emergencia.
            </p>
            <button
              type="button"
              className="su-btn-confirmar"
              onClick={activarMapa}
              disabled={!onActivarMarcadoMapa}
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/>
              </svg>
              Activar marcado en el mapa
            </button>
            {!onActivarMarcadoMapa && (
              <p className="su-nota">Esta función no está disponible en esta pantalla. Ve al mapa principal para usarla.</p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
