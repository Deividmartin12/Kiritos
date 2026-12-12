import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react';
import { hayCognito } from '../../config';
import {
  cerrarSesion as salir,
  responderPaso as responder,
  iniciarSesion as entrar,
  leerSesion,
  type SesionUsuario,
} from '../../services/cognito';
import { Contexto, type Auth, type ResultadoLogin } from './contextoAuth';
import type { PasoLogin } from '../../services/cognito';

export default function AuthProvider({ children }: { children: ReactNode }) {
  const [sesion, setSesion] = useState<SesionUsuario | null>(null);
  const [cargando, setCargando] = useState(hayCognito);

  const refrescar = useCallback(async (): Promise<SesionUsuario | null> => {
    try {
      const actual = await leerSesion();
      setSesion(actual);
      return actual;
    } catch {
      setSesion(null);
      return null;
    } finally {
      setCargando(false);
    }
  }, []);

  /** Tras un login correcto valida el rol: si no es personal, cierra la sesion y avisa. */
  const terminarLogin = useCallback(async () => {
    const actual = await refrescar();
    if (!actual?.rol) {
      await salir();
      setSesion(null);
      throw new Error('Tu cuenta no tiene acceso al panel de la municipalidad.');
    }
    return actual.rol;
  }, [refrescar]);

  const resolver = useCallback(
    async (paso: PasoLogin): Promise<ResultadoLogin> =>
      paso.paso === 'listo' ? { paso: 'listo', rol: await terminarLogin() } : paso,
    [terminarLogin],
  );

  useEffect(() => {
    if (hayCognito) void refrescar();
  }, [refrescar]);

  const valor = useMemo<Auth>(
    () => ({
      sesion,
      cargando,
      iniciarSesion: async (correo, clave) => {
        return resolver(await entrar(correo, clave));
      },
      responderPaso: async (valor) => {
        return resolver(await responder(valor));
      },
      cerrarSesion: async () => {
        await salir();
        setSesion(null);
      },
    }),
    [sesion, cargando, resolver],
  );

  return <Contexto.Provider value={valor}>{children}</Contexto.Provider>;
}
