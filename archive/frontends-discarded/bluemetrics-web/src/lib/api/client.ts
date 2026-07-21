import axios from 'axios';

const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_URL || 'http://localhost:8000',
  withCredentials: true, // Crucial: envía cookies HttpOnly automáticamente
  timeout: 30_000,
  headers: {
    'Content-Type': 'application/json',
  },
});
// Interceptor para agregar automáticamente el prefijo /api/v1 a solicitudes relativas
apiClient.interceptors.request.use((config) => {
  if (config.url && !config.url.startsWith('http') && !config.url.startsWith('/api/v1')) {
    config.url = `/api/v1${config.url.startsWith('/') ? '' : '/'}${config.url}`;
  }
  return config;
});

// Interceptor para logging en desarrollo
if (import.meta.env.DEV) {
  apiClient.interceptors.request.use((config) => {
    console.log(`[API] ${config.method?.toUpperCase()} ${config.url}`);
    return config;
  });

  apiClient.interceptors.response.use(
    (response) => {
      console.log(`[API] ✓ ${response.status} ${response.config.url}`);
      return response;
    },
    (error) => {
      console.error(`[API] ✗ ${error.response?.status} ${error.config?.url}:`, error.message);
      return Promise.reject(error);
    }
  );
}

// Interceptor para manejo de errores 401 (no autorizado)
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      console.warn('[Auth] Sesión expirada, redirigiendo a login...');
      window.location.href = '/login';
    }
    return Promise.reject(error);
  }
);

export { apiClient };
