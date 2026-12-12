import { Navigate } from 'react-router-dom';
import { hayCognito } from '../../config';
import { INICIO_POR_ROL, useAuth } from './contextoAuth';

/** /municipalidad: lleva a cada persona a la pantalla de su rol (o al login). */
export default function RedirigirPanel() {
  const { sesion, cargando } = useAuth();
  if (!hayCognito) return <Navigate to={INICIO_POR_ROL.gerente} replace />;
  if (cargando) return <p style={{ padding: 24 }}>Cargando…</p>;
  return <Navigate to={sesion?.rol ? INICIO_POR_ROL[sesion.rol] : '/municipalidad/login'} replace />;
}
