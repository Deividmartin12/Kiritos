import type { ReactNode } from 'react';
import { Navigate } from 'react-router-dom';
import { hayCognito } from '../../config';
import type { RolPersonal } from '../../services/cognito';
import { INICIO_POR_ROL, useAuth } from './contextoAuth';

/**
 * Deja pasar solo al personal con alguno de los `roles`. Es una comodidad de la interfaz:
 * la proteccion real esta en la API, que verifica el rol en cada ruta /admin.
 * Sin Cognito configurado (modo demostracion) no se exige sesion.
 */
export default function RutaProtegida({ roles, children }: { roles: RolPersonal[]; children: ReactNode }) {
  const { sesion, cargando } = useAuth();
  if (!hayCognito) return <>{children}</>;
  if (cargando) return <p style={{ padding: 24 }}>Cargando…</p>;
  if (!sesion?.rol) return <Navigate to="/municipalidad/login" replace />;
  // Un rol sin permiso para esta pantalla vuelve a la suya.
  if (!roles.includes(sesion.rol)) return <Navigate to={INICIO_POR_ROL[sesion.rol]} replace />;
  return <>{children}</>;
}
