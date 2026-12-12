import { Navigate } from 'react-router-dom';
import { hayCognito } from '../../config';
import { RUTA_GESTION, useAuth } from './contextoAuth';

/** /municipalidad: lleva a la gestión de incidencias (o al login si no hay sesión). */
export default function RedirigirPanel() {
  const { sesion, cargando } = useAuth();
  if (!hayCognito) return <Navigate to={RUTA_GESTION} replace />;
  if (cargando) return <p style={{ padding: 24 }}>Cargando…</p>;
  return <Navigate to={sesion?.esPersonal ? RUTA_GESTION : '/municipalidad/login'} replace />;
}
