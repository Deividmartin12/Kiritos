/** Mapa MapLibre pequeño con un solo punto (detalle de una incidencia). */
import * as maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import { useEffect, useRef } from 'react';
import { ESTILO_MAPA } from './estilo';

export default function MiniMapa({ lat, lon, color = '#dc2626' }: { lat: number; lon: number; color?: string }) {
  const divRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!divRef.current) return;
    const mapa = new maplibregl.Map({
      container: divRef.current,
      style: ESTILO_MAPA,
      center: [lon, lat],
      zoom: 15,
      attributionControl: false,
    });
    mapa.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
    mapa.addControl(new maplibregl.AttributionControl({ compact: true }), 'bottom-left');
    new maplibregl.Marker({ color }).setLngLat([lon, lat]).addTo(mapa);
    return () => mapa.remove();
  }, [lat, lon, color]);

  return <div ref={divRef} style={{ height: 180, borderRadius: 8, overflow: 'hidden', marginTop: 8 }} />;
}
