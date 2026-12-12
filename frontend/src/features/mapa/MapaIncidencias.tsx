/**
 * MapaIncidencias — mapa MapLibre centrado en Perú.
 *
 * Capas (de fondo a frente):
 *  1. zonas-pulso   — halo animado (keyframes CSS) para incidencias críticas
 *  2. zonas-relleno — círculo translúcido por color de prioridad
 *  3. zonas-borde   — anillo exterior con color de prioridad
 *  4. incidencias-pines — íconos SVG (tamaño ∝ num_personas)
 *  5. incidencias-conteo — badge numérico encima del pin si personas >= 2
 *
 * Las zonas de impacto solo se renderizan cuando num_personas >= 2.
 * El radio crece con la cantidad de personas: 120 m / 200 m / 320 m.
 */
import * as maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import type { Feature, FeatureCollection, Point } from 'geojson';
import { useEffect, useRef, useState } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { Camera } from 'lucide-react';
import IconoTipo from '../../components/IconoTipo';
import type { Incidencia, PrioridadNivel, TipoIncidencia } from '../../types';
import { ESTILO_MAPA, FUENTE_ETIQUETAS } from './estilo';
import {
  bucketPersonas,
  claveImagenPin,
  COLOR_ESTADO,
  COLOR_PRIORIDAD,
  COLOR_PRIORIDAD_ZONA,
  COLOR_PRIORIDAD_ZONA_BORDE,
  dataUrlPin,
  ETIQUETA_ESTADO,
  ETIQUETA_PRIORIDAD,
  ETIQUETA_TIPO,
  N_BUCKET,
  RADIO_ZONA_M,
  todasLasClavesPines,
  type BucketTamaño,
} from './pines';
import { describirIncidencia, escaparHtml } from './descripcion';

// Lima, Perú
const CENTRO_PERU: [number, number] = [-77.0428, -12.0464];
const ZOOM_LIMA = 11;

// ─── Helpers ─────────────────────────────────────────────────────────────────

function tiempoRelativo(iso: string): string {
  const diff = Date.now() - new Date(iso).getTime();
  const min  = Math.floor(diff / 60_000);
  if (min < 1)  return 'ahora mismo';
  if (min < 60) return `hace ${min} min`;
  const h = Math.floor(min / 60);
  if (h < 24)   return `hace ${h} h`;
  return `hace ${Math.floor(h / 24)} días`;
}

// ─── Tipos GeoJSON internos ───────────────────────────────────────────────────

interface PropsPunto {
  id:            string;
  tipo:          TipoIncidencia;
  prioridad:     PrioridadNivel;
  num_personas:  number;
  num_reportes:  number;
  con_foto:      boolean;
  estado:        string;
  descripcion:   string;
  ultimo_reporte: string;
  imageKey:      string;
  activa:        boolean;
  color:         string;
}

interface PropsZona {
  prioridad:     PrioridadNivel;
  num_personas:  number;
  radio_m:       number;
  colorZona:     string;
  colorBorde:    string;
  critica:       boolean;
}

// ─── Componente ───────────────────────────────────────────────────────────────

interface Props {
  incidencias:    Incidencia[];
  cargando:       boolean;
  seleccionada?:  Incidencia | null;
  onSeleccionar?: (inc: Incidencia | null) => void;
  /** Si se pasa, el popup del pin muestra un botón "Ver detalle" que llama a esta función. */
  onVerDetalle?: (inc: Incidencia) => void;
  /** Ubicación de la persona (mapa ciudadano): se marca y se centra el mapa en ella. */
  ubicacionUsuario?: { lat: number; lon: number } | null;
  /** Modo "marcar en el mapa": el siguiente clic elige un punto y se avisa por `onMarcar`. */
  modoMarcado?: boolean;
  onMarcar?: (lat: number, lon: number) => void;
}

export default function MapaIncidencias({ incidencias, cargando, seleccionada, onSeleccionar, onVerDetalle, ubicacionUsuario, modoMarcado, onMarcar }: Props) {
  const divRef    = useRef<HTMLDivElement>(null);
  const mapaRef   = useRef<maplibregl.Map | null>(null);
  const popupRef  = useRef<maplibregl.Popup | null>(null);
  const verDetalleRef = useRef(onVerDetalle);
  useEffect(() => { verDetalleRef.current = onVerDetalle; });
  const marcandoRef = useRef(false);
  useEffect(() => { marcandoRef.current = !!modoMarcado; }, [modoMarcado]);
  const [listo,   setListo]   = useState(false);
  const [cargandoPines, setCargandoPines] = useState(false);

  // ── Inicializar mapa ──────────────────────────────────────────────────────
  useEffect(() => {
    if (!divRef.current || mapaRef.current) return;

    const mapa = new maplibregl.Map({
      container: divRef.current,
      style:     ESTILO_MAPA,
      center:    CENTRO_PERU,
      zoom:      ZOOM_LIMA,
      minZoom:   4,
      maxZoom:   19,
      attributionControl: false,
    });

    mapa.addControl(new maplibregl.NavigationControl({ showCompass: true }), 'bottom-right');
    mapa.addControl(new maplibregl.ScaleControl({ unit: 'metric' }), 'bottom-left');
    mapa.addControl(new maplibregl.AttributionControl({ compact: true }), 'bottom-left');
    mapa.addControl(new maplibregl.FullscreenControl(), 'top-right');

    mapa.on('load', () => {
      mapaRef.current = mapa;
      setListo(true);
    });

    // MapLibre solo escucha el tamaño de la ventana: si el contenedor cambia (por ejemplo al abrir un
    // panel lateral), hay que avisarle.
    const observador = new ResizeObserver(() => mapa.resize());
    observador.observe(divRef.current);

    return () => {
      observador.disconnect();
      mapa.remove();
      mapaRef.current = null;
      setListo(false);
    };
  }, []);

  // ── Pre-cargar todos los pines ────────────────────────────────────────────
  useEffect(() => {
    const mapa = mapaRef.current;
    if (!mapa || !listo) return;

    setCargandoPines(true);
    const entradas = todasLasClavesPines();
    const promesas = entradas.map(({ clave, tipo, prioridad, bucket }) => {
      if (mapa.hasImage(clave)) return Promise.resolve();
      const nPersonas = N_BUCKET[bucket as BucketTamaño];
      const url = dataUrlPin(tipo, prioridad, nPersonas);
      const img = new Image();
      img.src = url;
      return new Promise<void>((res) => {
        img.onload = () => {
          if (!mapa.hasImage(clave)) mapa.addImage(clave, img);
          res();
        };
        img.onerror = () => res();
      });
    });

    Promise.all(promesas).finally(() => setCargandoPines(false));
  }, [listo]);

  // ── Actualizar datos y capas ──────────────────────────────────────────────
  useEffect(() => {
    const mapa = mapaRef.current;
    if (!mapa || !listo || cargandoPines) return;

    // --- GeoJSON pines ---
    const fcPines: FeatureCollection<Point, PropsPunto> = {
      type: 'FeatureCollection',
      features: incidencias.map((inc): Feature<Point, PropsPunto> => ({
        type: 'Feature',
        geometry: { type: 'Point', coordinates: [inc.lon, inc.lat] },
        properties: {
          id:            inc.id,
          tipo:          inc.tipo,
          prioridad:     inc.prioridad,
          num_personas:  inc.num_personas,
          num_reportes:  inc.num_reportes,
          con_foto:      inc.con_foto,
          estado:        inc.estado,
          descripcion:   inc.descripcion ?? '',
          ultimo_reporte: inc.ultimo_reporte,
          imageKey:      claveImagenPin(inc.tipo, inc.prioridad, bucketPersonas(inc.num_personas)),
          activa:        inc.estado !== 'resuelta' && inc.estado !== 'descartada',
          color:         COLOR_PRIORIDAD[inc.prioridad],
        },
      })),
    };

    // --- GeoJSON zonas (solo num_personas >= 2 y activas) ---
    const fcZonas: FeatureCollection<Point, PropsZona> = {
      type: 'FeatureCollection',
      features: incidencias
        .filter((inc) => inc.num_personas >= 2 && inc.estado !== 'resuelta' && inc.estado !== 'descartada')
        .map((inc): Feature<Point, PropsZona> => {
          const bucket = bucketPersonas(inc.num_personas);
          return {
            type: 'Feature',
            geometry: { type: 'Point', coordinates: [inc.lon, inc.lat] },
            properties: {
              prioridad:    inc.prioridad,
              num_personas: inc.num_personas,
              radio_m:      RADIO_ZONA_M[bucket],
              colorZona:    COLOR_PRIORIDAD_ZONA[inc.prioridad],
              colorBorde:   COLOR_PRIORIDAD_ZONA_BORDE[inc.prioridad],
              critica:      inc.prioridad === 'alta' && inc.num_personas >= 10,
            },
          };
        }),
    };

    // --- Actualizar o crear fuentes ---
    const srcPines = mapa.getSource('src-pines') as maplibregl.GeoJSONSource | undefined;
    if (srcPines) srcPines.setData(fcPines);
    else mapa.addSource('src-pines', { type: 'geojson', data: fcPines });

    const srcZonas = mapa.getSource('src-zonas') as maplibregl.GeoJSONSource | undefined;
    if (srcZonas) srcZonas.setData(fcZonas);
    else mapa.addSource('src-zonas', { type: 'geojson', data: fcZonas });

    // ── Crear capas (solo la primera vez) ────────────────────────────────

    // 1. Relleno de zona de impacto
    if (!mapa.getLayer('zonas-relleno')) {
      mapa.addLayer({
        id: 'zonas-relleno', type: 'circle', source: 'src-zonas',
        paint: {
          // radio en píxeles: escalamos metros → píxeles según zoom
          'circle-radius': [
            'interpolate', ['exponential', 2], ['zoom'],
            6,  ['/', ['get', 'radio_m'], 600],
            10, ['/', ['get', 'radio_m'], 40],
            13, ['/', ['get', 'radio_m'], 7],
            16, ['/', ['get', 'radio_m'], 1.2],
          ],
          'circle-color':   ['get', 'colorZona'],
          'circle-opacity': 1,
          'circle-blur':    0.6,
          'circle-pitch-alignment': 'map',
        },
      });
    }

    // 2. Borde de zona
    if (!mapa.getLayer('zonas-borde')) {
      mapa.addLayer({
        id: 'zonas-borde', type: 'circle', source: 'src-zonas',
        paint: {
          'circle-radius': [
            'interpolate', ['exponential', 2], ['zoom'],
            6,  ['/', ['get', 'radio_m'], 600],
            10, ['/', ['get', 'radio_m'], 40],
            13, ['/', ['get', 'radio_m'], 7],
            16, ['/', ['get', 'radio_m'], 1.2],
          ],
          'circle-color':        'transparent',
          'circle-stroke-width': [
            'interpolate', ['linear'], ['zoom'],
            8, 1, 14, 2.5,
          ],
          'circle-stroke-color': ['get', 'colorBorde'],
          'circle-pitch-alignment': 'map',
        },
      });
    }

    // 3. Pulso para zonas críticas (segundo círculo más grande y semitransparente)
    if (!mapa.getLayer('zonas-pulso')) {
      mapa.addLayer({
        id: 'zonas-pulso', type: 'circle', source: 'src-zonas',
        filter: ['==', ['get', 'critica'], true],
        paint: {
          'circle-radius': [
            'interpolate', ['exponential', 2], ['zoom'],
            6,  ['/', ['get', 'radio_m'], 400],
            10, ['/', ['get', 'radio_m'], 28],
            13, ['/', ['get', 'radio_m'], 5],
            16, ['/', ['get', 'radio_m'], 0.9],
          ],
          'circle-color':   'rgba(239,68,68,0.08)',
          'circle-stroke-width': 1,
          'circle-stroke-color': 'rgba(239,68,68,0.30)',
          'circle-pitch-alignment': 'map',
        },
      });
    }

    // 4. Pines
    if (!mapa.getLayer('pines')) {
      mapa.addLayer({
        id: 'pines', type: 'symbol', source: 'src-pines',
        layout: {
          'icon-image':            ['get', 'imageKey'],
          'icon-size':             1,
          'icon-anchor':           'bottom',
          'icon-allow-overlap':    true,
          'icon-ignore-placement': true,
          'symbol-sort-key': ['match', ['get', 'prioridad'], 'alta', 3, 'media', 2, 1],
        },
        paint: {
          'icon-opacity': ['case', ['get', 'activa'], 1.0, 0.35],
        },
      });
    } else {
      // Si ya existe la capa, forzar re-render cambiando un paint irrelevante
      // (no es necesario con setData arriba, pero por si las dudas)
    }

    // 5. Badge numérico de personas
    if (!mapa.getLayer('pines-conteo')) {
      mapa.addLayer({
        id: 'pines-conteo', type: 'symbol', source: 'src-pines',
        filter: ['>=', ['get', 'num_personas'], 2],
        layout: {
          'text-field':            ['to-string', ['get', 'num_personas']],
          'text-font':             [FUENTE_ETIQUETAS],
          'text-size':             ['interpolate', ['linear'], ['zoom'], 10, 9, 15, 12],
          'text-anchor':           'bottom',
          'text-offset':           [0, -2.1],
          'text-allow-overlap':    true,
          'text-ignore-placement': true,
        },
        paint: {
          'text-color':      '#ffffff',
          'text-halo-color': ['get', 'color'],
          'text-halo-width': 2,
          'text-opacity':    ['case', ['get', 'activa'], 1.0, 0.35],
        },
      });
    }

    // ── Eventos de interacción ────────────────────────────────────────────
    const handleClic = (e: maplibregl.MapMouseEvent & { features?: maplibregl.MapGeoJSONFeature[] }) => {
      if (marcandoRef.current) return; // al marcar, un clic sobre un pin elige el punto, no abre su popup
      const f = e.features?.[0];
      if (!f) return;
      const props = f.properties as PropsPunto;
      const inc   = incidencias.find((i) => i.id === props.id);
      if (!inc) return;

      // Primero se cierra el popup anterior (su evento `close` avisa onSeleccionar(null)); si fuera al
      // revés, esa notificación borraría la selección que se acaba de hacer.
      popupRef.current?.remove();
      onSeleccionar?.(inc);

      const coords = (f.geometry as Point).coordinates as [number, number];
      const color  = COLOR_PRIORIDAD[inc.prioridad];

      popupRef.current = new maplibregl.Popup({
        closeButton:  true,
        closeOnClick: false,
        maxWidth:     '300px',
        className:    'popup-kiritos',
        offset:       [0, -32],
      })
        .setLngLat(coords)
        .setHTML(`
          <div class="kpopup">
            <div class="kpopup-cabeza">
              <span class="kpopup-icono">${renderToStaticMarkup(<IconoTipo tipo={inc.tipo} size={22} color={color} />)}</span>
              <div>
                <div class="kpopup-tipo" style="color:${color}">${ETIQUETA_TIPO[inc.tipo]}</div>
                <span class="kpopup-prioridad" style="background:${color}18;color:${color};border:1px solid ${color}55">
                  ${ETIQUETA_PRIORIDAD[inc.prioridad]}
                </span>
              </div>
            </div>
            <p class="kpopup-desc">${escaparHtml(describirIncidencia(inc))}</p>
            <div class="kpopup-fila">
              <span class="kpopup-estado" style="color:${COLOR_ESTADO[inc.estado]}">${ETIQUETA_ESTADO[inc.estado] ?? inc.estado}</span>
              <span class="kpopup-sep">·</span>
              <span class="kpopup-tiempo">${tiempoRelativo(inc.ultimo_reporte)}</span>
            </div>
            <div class="kpopup-stats">
              <div class="kpopup-stat">
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/>
                  <path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>
                </svg>
                <strong>${inc.num_personas}</strong> persona${inc.num_personas !== 1 ? 's' : ''}
              </div>
              <div class="kpopup-stat">
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/>
                </svg>
                <strong>${inc.num_reportes}</strong> reporte${inc.num_reportes !== 1 ? 's' : ''}
              </div>
              ${inc.con_foto ? `<div class="kpopup-stat kpopup-foto">${renderToStaticMarkup(<Camera size={13} />)} Con foto</div>` : ''}
            </div>
            ${inc.num_personas >= 2 ? `
              <div class="kpopup-zona-aviso" style="border-left:3px solid ${color}">
                <strong>Zona de impacto activa</strong> — ${inc.num_personas} personas reportan este sector
              </div>` : ''}
            ${verDetalleRef.current ? '<button type="button" class="kpopup-btn-detalle" data-accion="ver-detalle">Ver detalle</button>' : ''}
          </div>`)
        .addTo(mapa);

      const popup = popupRef.current;
      popup.on('close', () => onSeleccionar?.(null));
      popup.getElement()?.querySelector('[data-accion="ver-detalle"]')?.addEventListener('click', () => {
        verDetalleRef.current?.(inc);
        popup.remove(); // El detalle se muestra en el panel; el popup ya no hace falta
      });
    };

    mapa.on('click', 'pines', handleClic);
    mapa.on('mouseenter', 'pines', () => { mapa.getCanvas().style.cursor = 'pointer'; });
    mapa.on('mouseleave', 'pines', () => { mapa.getCanvas().style.cursor = ''; });

    return () => {
      mapa.off('click', 'pines', handleClic);
    };
  }, [incidencias, listo, cargandoPines, onSeleccionar]);

  // ── Modo marcar en el mapa ────────────────────────────────────────────────
  useEffect(() => {
    const mapa = mapaRef.current;
    if (!mapa || !listo || !modoMarcado || !onMarcar) return;
    popupRef.current?.remove();
    const alClic = (e: maplibregl.MapMouseEvent) => onMarcar(e.lngLat.lat, e.lngLat.lng);
    mapa.on('click', alClic);
    return () => { mapa.off('click', alClic); };
  }, [modoMarcado, onMarcar, listo]);

  // ── Volar a incidencia seleccionada desde panel ───────────────────────────
  useEffect(() => {
    const mapa = mapaRef.current;
    if (!mapa || !seleccionada) return;
    mapa.flyTo({ center: [seleccionada.lon, seleccionada.lat], zoom: 15, speed: 1.6, curve: 1.4 });
  }, [seleccionada]);

  // ── Marcar y centrar en la ubicación de la persona ────────────────────────
  const marcadorRef = useRef<maplibregl.Marker | null>(null);
  useEffect(() => {
    const mapa = mapaRef.current;
    if (!mapa || !listo) return;
    marcadorRef.current?.remove();
    marcadorRef.current = null;
    if (!ubicacionUsuario) return;
    const punto = document.createElement('div');
    punto.title = 'Tu ubicación';
    punto.style.cssText = 'width:16px;height:16px;border-radius:50%;background:#2563EB;border:3px solid #fff;box-shadow:0 0 0 2px #2563EB,0 2px 6px rgba(0,0,0,.35)';
    marcadorRef.current = new maplibregl.Marker({ element: punto })
      .setLngLat([ubicacionUsuario.lon, ubicacionUsuario.lat])
      .addTo(mapa);
    mapa.flyTo({ center: [ubicacionUsuario.lon, ubicacionUsuario.lat], zoom: 14, speed: 1.4 });
  }, [ubicacionUsuario, listo]);

  return (
    <div className={`mapa-contenedor${modoMarcado ? ' mapa-marcando' : ''}`}>
      <div ref={divRef} className="mapa-lienzo" />
      {(cargando || cargandoPines) && (
        <div className="mapa-overlay-cargando">
          <div className="mapa-spinner" />
          <span>Cargando mapa…</span>
        </div>
      )}
    </div>
  );
}
