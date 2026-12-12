import { createContext, useContext } from 'react';
import type { PasoLogin, RolPersonal, SesionUsuario } from '../../services/cognito';

/** Paso pendiente del login, o `listo` con el rol ya validado. */
export type ResultadoLogin = Exclude<PasoLogin, { paso: 'listo' }> | { paso: 'listo'; rol: RolPersonal };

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

/** Pantalla de inicio de cada rol. */
export const INICIO_POR_ROL: Record<RolPersonal, string> = {
  operador: '/municipalidad/operador',
  gerente: '/municipalidad/gerente',
};
