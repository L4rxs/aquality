// Cliente HTTP centralizado para la API de BlueMetrics (R5, R9)
// Usa HttpOnly JWT cookies para autenticación (withCredentials: true)

import axios from 'axios';

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  timeout: 30_000,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Interceptor de respuesta: logging con prefijo [SCADA] (R16)
apiClient.interceptors.response.use(
  (response) => {
    console.log(
      '[SCADA] API OK:',
      response.config.method?.toUpperCase(),
      response.config.url
    );
    return response;
  },
  (error) => {
    const status = error.response?.status as number | undefined;
    const url = error.config?.url as string | undefined;

    console.error('[SCADA] API Error:', status, url, error.message);

    // Redirección a login si la sesión expiró (401)
    if (status === 401 && window.location.pathname !== '/login') {
      console.warn('[SCADA] Sesión expirada, redirigiendo a login');
      window.location.href = '/login';
    }

    return Promise.reject(error);
  }
);
