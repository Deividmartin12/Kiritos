/** Inicio de sesion con Cognito (Amplify). El token se envia a la API en cada llamada. */
import { Amplify } from 'aws-amplify';
import { confirmSignIn, fetchAuthSession, signIn, signOut } from 'aws-amplify/auth';
import { config, hayCognito } from '../config';

if (hayCognito) {
  Amplify.configure({
    Auth: { Cognito: { userPoolId: config.userPoolId, userPoolClientId: config.clientId } },
  });
}

/** Roles del personal de la municipalidad; cada uno es un grupo de Cognito. */
export type RolPersonal = 'operador' | 'gerente';

export interface SesionUsuario {
  grupos: string[];
  /** Rol del personal, o null si la cuenta no pertenece a la municipalidad. Gerente prevalece. */
  rol: RolPersonal | null;
}

export function rolDesdeGrupos(grupos: string[]): RolPersonal | null {
  if (grupos.includes('gerente')) return 'gerente';
  if (grupos.includes('operador')) return 'operador';
  return null;
}

/**
 * Paso en el que queda el inicio de sesion.
 *  - listo: sesion abierta
 *  - codigo: pedir el codigo de la app autenticadora (MFA)
 *  - nueva_clave: cuenta nueva, debe elegir su clave
 *  - configurar_totp: primer ingreso, debe registrar la app autenticadora con `secreto`/`uri`
 */
export type PasoLogin =
  | { paso: 'listo' }
  | { paso: 'codigo' }
  | { paso: 'nueva_clave' }
  | { paso: 'configurar_totp'; secreto: string; uri: string };

type RespuestaSignIn = Awaited<ReturnType<typeof signIn>>;

function interpretar(r: RespuestaSignIn, cuenta: string): PasoLogin {
  if (r.isSignedIn) return { paso: 'listo' };
  const siguiente = r.nextStep;
  switch (siguiente.signInStep) {
    case 'CONFIRM_SIGN_IN_WITH_TOTP_CODE':
      return { paso: 'codigo' };
    case 'CONFIRM_SIGN_IN_WITH_NEW_PASSWORD_REQUIRED':
      return { paso: 'nueva_clave' };
    case 'CONTINUE_SIGN_IN_WITH_TOTP_SETUP':
      return {
        paso: 'configurar_totp',
        secreto: siguiente.totpSetupDetails.sharedSecret,
        uri: siguiente.totpSetupDetails.getSetupUri('Kiritos', cuenta).toString(),
      };
    default:
      throw new Error(`Paso de inicio de sesion no soportado: ${siguiente.signInStep}`);
  }
}

let cuentaActual = '';

export async function iniciarSesion(correo: string, clave: string): Promise<PasoLogin> {
  cuentaActual = correo;
  // Si quedo una sesion abierta (o a medias), se cierra para poder entrar con otra cuenta.
  await signOut();
  return interpretar(await signIn({ username: correo, password: clave }), correo);
}

/** Responde al paso pendiente: la clave nueva o el codigo de la app autenticadora. */
export async function responderPaso(valor: string): Promise<PasoLogin> {
  return interpretar(await confirmSignIn({ challengeResponse: valor }), cuentaActual);
}

export async function cerrarSesion(): Promise<void> {
  await signOut();
}

/** Sesion actual (o null). Amplify renueva el token si hace falta. */
export async function leerSesion(): Promise<SesionUsuario | null> {
  if (!hayCognito) return null;
  const { tokens } = await fetchAuthSession();
  if (!tokens?.idToken) return null;
  const crudo = tokens.idToken.payload['cognito:groups'];
  const grupos = Array.isArray(crudo) ? crudo.map(String) : [];
  return { grupos, rol: rolDesdeGrupos(grupos) };
}

/** Token (ID token) para el encabezado Authorization, o null si no hay sesion. */
export async function leerToken(): Promise<string | null> {
  if (!hayCognito) return null;
  const { tokens } = await fetchAuthSession();
  return tokens?.idToken?.toString() ?? null;
}
