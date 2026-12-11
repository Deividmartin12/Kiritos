// Lee las variables VITE_* de import.meta.env (valores publicos).
export const config = {
  apiUrl: import.meta.env.VITE_API_URL as string,
  wsUrl: import.meta.env.VITE_WS_URL as string,
  region: import.meta.env.VITE_AWS_REGION as string,
};
