/**
 * App.tsx — enrutador principal de Kiritos.
 *
 * Rutas:
 *   /           → Mapa público con incidencias de Perú (ciudadano)
 *   /reportar   → Chat de reporte de emergencias (ciudadano) RF01-RF04
 *   /operador   → Gestión de emergencias (operador)          RF08-RF11
 *   /admin      → Dashboard administrativo (autoridad)       RF12-RF15
 */
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import Mapa               from './pages/Mapa';
import Reportar           from './pages/Reportar';
import GestionEmergencias from './pages/GestionEmergencias';
import Dashboard          from './pages/Dashboard';

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/"         element={<Mapa />} />
        <Route path="/reportar" element={<Reportar />} />
        <Route path="/operador" element={<GestionEmergencias />} />
        <Route path="/admin"    element={<Dashboard />} />
        <Route path="*"         element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
