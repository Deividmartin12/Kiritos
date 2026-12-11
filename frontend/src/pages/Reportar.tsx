/**
 * Reportar.tsx — ruta /reportar
 * Integra el chat de Kiritos con una miniatura del mapa.
 * El ciudadano puede reportar desde aquí sin salir del chat.
 */
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import VentanaChat from '../features/chat/VentanaChat';
import './reportar.css';

export default function Reportar() {
  const navigate = useNavigate();
  const [minimapVisible, setMinimapVisible] = useState(false);

  return (
    <div className="pagina-reportar">
      {/* Barra superior de navegación contextual */}
      <div className="reportar-topbar">
        <button
          className="reportar-volver"
          onClick={() => navigate('/')}
          aria-label="Volver al mapa"
        >
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <polyline points="15 18 9 12 15 6" />
          </svg>
          Ver mapa
        </button>

        <button
          className="reportar-minimap-btn"
          onClick={() => setMinimapVisible((v) => !v)}
          aria-label="Mostrar mapa de incidencias cercanas"
          aria-pressed={minimapVisible}
        >
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <polygon points="1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6"/>
            <line x1="8" y1="2" x2="8" y2="18"/><line x1="16" y1="6" x2="16" y2="22"/>
          </svg>
          {minimapVisible ? 'Ocultar mapa' : 'Ver incidencias cercanas'}
        </button>
      </div>

      {/* Chat principal */}
      <div className="reportar-chat">
        <VentanaChat />
      </div>
    </div>
  );
}
