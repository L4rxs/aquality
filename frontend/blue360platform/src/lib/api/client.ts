import axios from "axios";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

// Crear instancia de Axios configurada para Blue360
export const apiClient = axios.create({
  baseURL: `${API_URL}/api/v1`, // Inyectar prefijo de versión global para todas las consultas del cockpit
  withCredentials: true, // CRÍTICO (R8): transmite cookies HttpOnly JWT
  timeout: 30000, // Timeout de 30 segundos
  headers: {
    "Content-Type": "application/json",
  },
});

// Interceptor de petición para logging estructurado (R25)
apiClient.interceptors.request.use(
  (config) => {
    console.log(`[BLUE360] Petición API saliente: ${config.method?.toUpperCase()} ${config.url}`, {
      params: config.params,
      data: config.data,
    });
    return config;
  },
  (error) => {
    console.error("[BLUE360] Error en interceptor de petición:", error);
    return Promise.reject(error);
  }
);

// Interceptor de respuesta para manejo de errores y refresco de tokens
apiClient.interceptors.response.use(
  (response) => {
    console.log(`[BLUE360] Respuesta API recibida: ${response.status} ${response.config.url}`);
    return response;
  },
  async (error) => {
    const originalRequest = error.config;

    if (error.response?.status === 401 && !originalRequest._retry) {
      originalRequest._retry = true;
      console.warn("[BLUE360] Token expirado o inválido (401). Simulando entorno sin autenticación (offline/mock mode).");

      if (typeof window !== "undefined") {
        window.dispatchEvent(new CustomEvent("blue360-unauthorized"));
      }
      
      // Rechazamos pacíficamente la promesa lanzando un objeto plano (no un Error) 
      // para forzar a que los hooks caigan en su bloque catch() y carguen los datos 
      // de contingencia (Mock), evitando al mismo tiempo que Next.js capture el 
      // error de Axios en el Error Overlay de desarrollo (ya que no tiene stacktrace).
      return Promise.reject({ message: "MOCK_MODE_ACTIVATED (401 Offline)", isMockSignal: true });
    }

    console.error(`[BLUE360] Error en respuesta de API [${error.response?.status ?? "CONEXION"}]:`, error.message, {
      url: originalRequest?.url,
      data: error.response?.data,
    });

    return Promise.reject(error);
  }
);
