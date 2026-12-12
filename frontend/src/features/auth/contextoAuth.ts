import { createContext, useContext } from 'react';
import type { PasoLogin, SesionUsuario } from '../../services/cognito';

/** Paso pendiente del login, o `listo` con la cuenta ya validada como de la municipalidad. */
export type ResultadoLogin = PasoLogin;

export interface Auth {
  sesion: SesionUsuario | null;
  cargando: boolean;
  /** Lanza error si las credenciales son incorrectas o si la cuenta no es de personal. */
  iniciarSesion: (correo: string, clave: string) => Promise<ResultadoLogin>;
  /** Responde al paso pendiente (clave nueva o codigo de la app autenticadora). */
  responderPaso: (valor: string) => Promise<ResultadoLogin>;
  cerrarSesion: () => Promise<void>;
}

export const Contexto = createContext<Auth | null>(null);

export function useAuth(): Auth {
  const ctx = useContext(Contexto);
  if (!ctx) throw new Error('useAuth debe usarse dentro de AuthProvider');
  return ctx;
}

/** Pantallas del panel de la municipalidad. */
export const RUTA_GESTION = '/municipalidad/gestion';
export const RUTA_DASHBOARD = '/municipalidad/dashboard';
