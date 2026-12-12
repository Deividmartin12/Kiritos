/**
 * App.tsx — enrutador principal de Kiritos. Dos grupos de pantallas, una por tipo de usuario.
 *
 * Ciudadano (sin login):
 *   /                          → Mapa con los riesgos cercanos
 *   /reportar                  → Chat de reporte de emergencias
 * Municipalidad (login obligatorio, grupo de Cognito `municipalidad`):
 *   /municipalidad/login       → Acceso de los trabajadores
 *   /municipalidad/gestion     → Gestión: lista y mapa, estado y prioridad
 *   /municipalidad/dashboard   → Dashboard de toda la gestión
 */
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import AuthProvider       from './features/auth/AuthProvider';
import RutaProtegida      from './features/auth/RutaProtegida';
import Mapa               from './pages/Mapa';
import Reportar           from './pages/Reportar';
import RedirigirPanel from './features/auth/RedirigirPanel';
import { RUTA_DASHBOARD, RUTA_GESTION } from './features/auth/contextoAuth';
import Login              from './pages/Login';
import GestionEmergencias from './pages/GestionEmergencias';
import Dashboard          from './pages/Dashboard';

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/"         element={<Mapa />} />
          <Route path="/reportar" element={<Reportar />} />
          <Route path="/municipalidad"          element={<RedirigirPanel />} />
          <Route path="/municipalidad/login"    element={<Login />} />
          <Route path={RUTA_GESTION}   element={<RutaProtegida><GestionEmergencias /></RutaProtegida>} />
          <Route path={RUTA_DASHBOARD} element={<RutaProtegida><Dashboard /></RutaProtegida>} />
          {/* Rutas antiguas (roles operador y gerente) */}
          <Route path="/municipalidad/operador" element={<Navigate to={RUTA_GESTION} replace />} />
          <Route path="/municipalidad/gerente"  element={<Navigate to={RUTA_DASHBOARD} replace />} />
          <Route path="/municipalidad/gerente/operadores" element={<Navigate to={RUTA_DASHBOARD} replace />} />
          <Route path="/operador" element={<Navigate to="/municipalidad" replace />} />
          <Route path="/admin"    element={<Navigate to="/municipalidad" replace />} />
          <Route path="*"         element={<Navigate to="/" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}
