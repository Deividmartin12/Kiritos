/**
 * App.tsx — enrutador principal de Kiritos. Dos grupos de pantallas, una por tipo de usuario.
 *
 * Ciudadano (sin login):
 *   /                          → Mapa con los riesgos cercanos
 *   /reportar                  → Chat de reporte de emergencias
 * Municipalidad (login obligatorio, se valida el rol):
 *   /municipalidad/login       → Acceso del personal
 *   /municipalidad/operador    → Gestión: lista y mapa            (operador y gerente)
 *   /municipalidad/gerente     → Dashboard de toda la gestión     (solo gerente)
 *   /municipalidad/gerente/operadores → Alta, edición y baja de operadores (solo gerente)
 */
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import AuthProvider       from './features/auth/AuthProvider';
import RutaProtegida      from './features/auth/RutaProtegida';
import Mapa               from './pages/Mapa';
import Reportar           from './pages/Reportar';
import RedirigirPanel from './features/auth/RedirigirPanel';
import Login              from './pages/Login';
import GestionEmergencias from './pages/GestionEmergencias';
import Dashboard          from './pages/Dashboard';
import GestionOperadores  from './pages/GestionOperadores';

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/"         element={<Mapa />} />
          <Route path="/reportar" element={<Reportar />} />
          <Route path="/municipalidad"          element={<RedirigirPanel />} />
          <Route path="/municipalidad/login"    element={<Login />} />
          <Route path="/municipalidad/operador" element={<RutaProtegida roles={['operador', 'gerente']}><GestionEmergencias /></RutaProtegida>} />
          <Route path="/municipalidad/gerente"  element={<RutaProtegida roles={['gerente']}><Dashboard /></RutaProtegida>} />
          <Route path="/municipalidad/gerente/operadores" element={<RutaProtegida roles={['gerente']}><GestionOperadores /></RutaProtegida>} />
          {/* Rutas antiguas */}
          <Route path="/operador" element={<Navigate to="/municipalidad" replace />} />
          <Route path="/admin"    element={<Navigate to="/municipalidad" replace />} />
          <Route path="*"         element={<Navigate to="/" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}
