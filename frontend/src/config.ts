// Lee las variables VITE_* de import.meta.env (valores publicos).
export const config = {
  apiUrl: (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') ?? '',
  wsUrl: import.meta.env.VITE_WS_URL as string,
  region: import.meta.env.VITE_AWS_REGION as string,
  userPoolId: (import.meta.env.VITE_COGNITO_USER_POOL_ID as string | undefined) ?? '',
  clientId: (import.meta.env.VITE_COGNITO_CLIENT_ID as string | undefined) ?? '',
};

/** Sin VITE_API_URL el front usa datos de demostracion (mock) en lugar del backend. */
export const hayApi = config.apiUrl !== '';
/** Sin Cognito configurado no hay inicio de sesion: las rutas de personal quedan abiertas (solo demo). */
export const hayCognito = config.userPoolId !== '' && config.clientId !== '';
