/**
 * useIncidencias — carga las incidencias desde la API REST.
 *   modo 'publico': GET /publico/incidencias (mapa ciudadano, solo abiertas)
 *   modo 'admin'  : GET /admin/incidencias    (personal, todos los estados; requiere sesión)
 * Sin VITE_API_URL usa datos mock centrados en Perú (modo demostración).
 */
import { useCallback, useEffect, useState } from 'react';
import { hayApi } from '../../config';
import { api, ErrorApi } from '../../services/api';
import type { Incidencia } from '../../types';

const ahora = Date.now();
const hace  = (min: number) => new Date(ahora - min * 60_000).toISOString();

export const MOCK_INCIDENCIAS: Incidencia[] = [
  // ── Lima Centro: cluster inundación alta prioridad (3 reportes cercanos) ──
  {
    id: 'inc-001', tipo: 'inundacion', severidad: 'alta', prioridad: 'alta',
    num_reportes: 14, num_personas: 11, con_foto: true,
    lat: -12.0431, lon: -77.0282, geohash: '6mg3',
    estado: 'atendido', atencion: { responsable: 'tercero', entidad: 'Bomberos Cía. N.º 27', por: 'demo', fecha: hace(4) }, creada: hace(90), ultimo_reporte: hace(5),
    descripcion: 'Inundación grave en av. Abancay. Agua supera 50 cm, bloquea el tránsito.',
  },
  {
    id: 'inc-002', tipo: 'inundacion', severidad: 'alta', prioridad: 'alta',
    num_reportes: 8, num_personas: 7, con_foto: true,
    lat: -12.0445, lon: -77.0298, geohash: '6mg3',
    estado: 'atendido', atencion: { responsable: 'municipalidad', por: 'demo', fecha: hace(4) }, creada: hace(60), ultimo_reporte: hace(12),
    descripcion: 'Desborde canal en jr. Lampa. Agua ingresando a galerías.',
  },
  {
    id: 'inc-003', tipo: 'inundacion', severidad: 'media', prioridad: 'alta',
    num_reportes: 6, num_personas: 5, con_foto: false,
    lat: -12.0418, lon: -77.0310, geohash: '6mg3',
    estado: 'pendiente', creada: hace(45), ultimo_reporte: hace(20),
    descripcion: 'Acumulación de agua en plaza Italia tras lluvias intensas.',
  },

  // ── Miraflores: atoro con múltiples reportes ──────────────────────────────
  {
    id: 'inc-004', tipo: 'atoro', severidad: 'media', prioridad: 'media',
    num_reportes: 5, num_personas: 4, con_foto: true,
    lat: -12.1211, lon: -77.0282, geohash: '6mg0',
    estado: 'atendido', atencion: { responsable: 'tercero', entidad: 'INDECI Lambayeque', por: 'demo', fecha: hace(4) }, creada: hace(120), ultimo_reporte: hace(30),
    descripcion: 'Alcantarilla obstruida en Av. Larco. Olores y agua estancada.',
  },
  {
    id: 'inc-005', tipo: 'atoro', severidad: 'baja', prioridad: 'media',
    num_reportes: 3, num_personas: 3, con_foto: false,
    lat: -12.1225, lon: -77.0265, geohash: '6mg0',
    estado: 'pendiente', creada: hace(80), ultimo_reporte: hace(40),
    descripcion: 'Rejilla colapsada frente al Larcomar. Desborde menor.',
  },

  // ── San Juan de Lurigancho: cluster alta densidad poblacional ─────────────
  {
    id: 'inc-006', tipo: 'inundacion', severidad: 'alta', prioridad: 'alta',
    num_reportes: 18, num_personas: 15, con_foto: true,
    lat: -11.9820, lon: -77.0056, geohash: '6mg5',
    estado: 'atendido', atencion: { responsable: 'municipalidad', por: 'demo', fecha: hace(4) }, creada: hace(50), ultimo_reporte: hace(3),
    descripcion: 'Desborde río Rímac sector Zárate. Familias evacuadas. CRÍTICO.',
  },
  {
    id: 'inc-007', tipo: 'inundacion', severidad: 'alta', prioridad: 'alta',
    num_reportes: 10, num_personas: 9, con_foto: true,
    lat: -11.9838, lon: -77.0070, geohash: '6mg5',
    estado: 'atendido', atencion: { responsable: 'tercero', entidad: 'Serenazgo Chiclayo – CECOM (24 h)', por: 'demo', fecha: hace(4) }, creada: hace(40), ultimo_reporte: hace(7),
    descripcion: 'Viviendas anegadas en Canto Rey. Riesgo de deslizamiento.',
  },
  {
    id: 'inc-008', tipo: 'otro', severidad: 'alta', prioridad: 'alta',
    num_reportes: 7, num_personas: 6, con_foto: true,
    lat: -11.9805, lon: -77.0040, geohash: '6mg5',
    estado: 'pendiente', creada: hace(35), ultimo_reporte: hace(10),
    descripcion: 'Deslizamiento de tierra bloquea vía principal. Personas atrapadas.',
  },

  // ── Callao: atoro + inundación ────────────────────────────────────────────
  {
    id: 'inc-009', tipo: 'atoro', severidad: 'alta', prioridad: 'alta',
    num_reportes: 9, num_personas: 7, con_foto: true,
    lat: -12.0565, lon: -77.1182, geohash: '6mfz',
    estado: 'atendido', atencion: { responsable: 'municipalidad', por: 'demo', fecha: hace(4) }, creada: hace(55), ultimo_reporte: hace(6),
    descripcion: 'Colector principal colapsado en Puerto Nuevo. Desborde masivo.',
  },
  {
    id: 'inc-010', tipo: 'inundacion', severidad: 'media', prioridad: 'media',
    num_reportes: 4, num_personas: 4, con_foto: false,
    lat: -12.0580, lon: -77.1200, geohash: '6mfz',
    estado: 'atendido', atencion: { responsable: 'tercero', entidad: 'Defensa Civil', por: 'demo', fecha: hace(4) }, creada: hace(100), ultimo_reporte: hace(45),
    descripcion: 'Agua estancada en Av. Faucett. Dificulta acceso al aeropuerto.',
  },

  // ── Villa El Salvador: emergencia aislada ─────────────────────────────────
  {
    id: 'inc-011', tipo: 'otro', severidad: 'media', prioridad: 'media',
    num_reportes: 2, num_personas: 2, con_foto: false,
    lat: -12.2124, lon: -76.9393, geohash: '6mft',
    estado: 'pendiente', creada: hace(25), ultimo_reporte: hace(22),
    descripcion: 'Poste caído sobre la calzada en sector industrial.',
  },

  // ── Ate Vitarte: inundación media ─────────────────────────────────────────
  {
    id: 'inc-012', tipo: 'inundacion', severidad: 'media', prioridad: 'media',
    num_reportes: 5, num_personas: 4, con_foto: true,
    lat: -12.0252, lon: -76.9218, geohash: '6mg6',
    estado: 'atendido', atencion: { responsable: 'municipalidad', por: 'demo', fecha: hace(4) }, creada: hace(70), ultimo_reporte: hace(35),
    descripcion: 'Huaico menor bloquea carretera central km 12.',
  },

  // ── Independencia: reporte único ──────────────────────────────────────────
  {
    id: 'inc-013', tipo: 'inundacion', severidad: 'baja', prioridad: 'baja',
    num_reportes: 1, num_personas: 1, con_foto: false,
    lat: -11.9975, lon: -77.0570, geohash: '6mg4',
    estado: 'pendiente', creada: hace(10), ultimo_reporte: hace(10),
    descripcion: 'Charco profundo en intersección de Túpac Amaru.',
  },

  // ── Chorrillos: atendida por Defensa Civil ────────────────────────────────
  {
    id: 'inc-014', tipo: 'inundacion', severidad: 'alta', prioridad: 'alta',
    num_reportes: 11, num_personas: 8, con_foto: true,
    lat: -12.1690, lon: -77.0211, geohash: '6mft',
    estado: 'atendido', atencion: { responsable: 'tercero', entidad: 'COER Lambayeque', por: 'demo', fecha: hace(4) }, creada: hace(300), ultimo_reporte: hace(120),
    descripcion: 'Inundación en La Chira. La atiende Defensa Civil.',
  },

  // ── Surco: atoro nuevo ────────────────────────────────────────────────────
  {
    id: 'inc-015', tipo: 'atoro', severidad: 'media', prioridad: 'media',
    num_reportes: 3, num_personas: 3, con_foto: true,
    lat: -12.1424, lon: -76.9930, geohash: '6mg1',
    estado: 'pendiente', creada: hace(15), ultimo_reporte: hace(15),
    descripcion: 'Colector bloqueado en Av. Primavera. Agua en vereda.',
  },

  // ── Los Olivos: cluster norte ─────────────────────────────────────────────
  {
    id: 'inc-016', tipo: 'inundacion', severidad: 'media', prioridad: 'media',
    num_reportes: 6, num_personas: 5, con_foto: true,
    lat: -11.9735, lon: -77.0680, geohash: '6mg4',
    estado: 'atendido', atencion: { responsable: 'municipalidad', por: 'demo', fecha: hace(4) }, creada: hace(65), ultimo_reporte: hace(18),
    descripcion: 'Desborde acequia en sector industrial Los Olivos.',
  },
  {
    id: 'inc-017', tipo: 'atoro', severidad: 'baja', prioridad: 'baja',
    num_reportes: 2, num_personas: 2, con_foto: false,
    lat: -11.9750, lon: -77.0665, geohash: '6mg4',
    estado: 'pendiente', creada: hace(30), ultimo_reporte: hace(28),
    descripcion: 'Rejilla obstruida por hojas. Riesgo de acumulación.',
  },
];

// ─── Hook ─────────────────────────────────────────────────────────────────────

export interface FiltrosIncidencias {
  tipos:       Set<string>;
  prioridades: Set<string>;
  estados:     Set<string>;
  busqueda:    string;
}

export const FILTROS_INICIALES: FiltrosIncidencias = {
  tipos:       new Set(['inundacion', 'atoro', 'otro']),
  prioridades: new Set(['alta', 'media', 'baja']),
  estados:     new Set(['pendiente', 'atendido']),
  busqueda:    '',
};

export type ModoIncidencias = 'publico' | 'admin';

async function fetchMock(): Promise<Incidencia[]> {
  await new Promise((r) => setTimeout(r, 500));
  return MOCK_INCIDENCIAS;
}

async function obtener(modo: ModoIncidencias): Promise<Incidencia[]> {
  if (!hayApi) return fetchMock();
  return modo === 'admin' ? api.listarAdmin() : api.listarPublicas();
}

export function useIncidencias(modo: ModoIncidencias = 'publico') {
  const [todas,     setTodas]     = useState<Incidencia[]>([]);
  const [cargando,  setCargando]  = useState(true);
  const [error,     setError]     = useState<string | null>(null);
  const [filtros,   setFiltros]   = useState<FiltrosIncidencias>(FILTROS_INICIALES);

  const cargar = useCallback(async () => {
    setCargando(true);
    setError(null);
    try {
      setTodas(await obtener(modo));
    } catch (e) {
      setError(
        e instanceof ErrorApi && (e.estado === 401 || e.estado === 403)
          ? 'No tienes permiso para ver estas incidencias.'
          : 'No se pudieron cargar las incidencias.',
      );
    } finally {
      setCargando(false);
    }
  }, [modo]);

  useEffect(() => { cargar(); }, [cargar]);

  const incidencias = todas.filter((inc) => {
    if (!filtros.tipos.has(inc.tipo))           return false;
    if (!filtros.prioridades.has(inc.prioridad)) return false;
    if (!filtros.estados.has(inc.estado))        return false;
    if (filtros.busqueda) {
      const q = filtros.busqueda.toLowerCase();
      if (!inc.descripcion?.toLowerCase().includes(q) && !inc.tipo.includes(q)) return false;
    }
    return true;
  });

  return { incidencias, todas, setTodas, cargando, error, filtros, setFiltros, recargar: cargar };
}
