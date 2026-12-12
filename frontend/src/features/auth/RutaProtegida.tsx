import type { ReactNode } from 'react';
import { Navigate } from 'react-router-dom';
import { hayCognito } from '../../config';
import { useAuth } from './contextoAuth';

/**
 * Deja pasar solo a trabajadores de la municipalidad. Es una comodidad de la interfaz:
 * la proteccion real esta en la API, que verifica el grupo en cada ruta /admin.
 * Sin Cognito configurado (modo demostracion) no se exige sesion.
 */
export default function RutaProtegida({ children }: { children: ReactNode }) {
  const { sesion, cargando } = useAuth();
  if (!hayCognito) return <>{children}</>;
  if (cargando) return <p style={{ padding: 24 }}>Cargando…</p>;
  if (!sesion?.esPersonal) return <Navigate to="/municipalidad/login" replace />;
  return <>{children}</>;
}
