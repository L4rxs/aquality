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
    // Solo en desarrollo; en producción no se loguea nada (ni URLs ni payloads)
    if (process.env.NODE_ENV === "development") {
      console.debug(`[BLUE360] API → ${config.method?.toUpperCase()} ${config.url}`);
    }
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
    return response;
  },
  async (error) => {
    const originalRequest = error.config;

    if (error.response?.status === 401 && !originalRequest?._retry) {
      if (originalRequest) originalRequest._retry = true;

      if (typeof window !== "undefined") {
        window.dispatchEvent(new CustomEvent("blue360-unauthorized"));

        // Sesión ausente o vencida → login obligatorio (excepto el propio
        // intento de login, que debe mostrar "credenciales incorrectas").
        const esLogin = String(originalRequest?.url ?? "").includes("/auth/login");
        if (!esLogin && !window.location.pathname.startsWith("/login")) {
          const next = encodeURIComponent(window.location.pathname + window.location.search);
          window.location.assign(`/login?next=${next}`);
        }
      }

      // Objeto plano para que los hooks caigan en catch() sin activar el
      // Error Overlay de desarrollo de Next.js
      return Promise.reject({ message: "401_UNAUTHORIZED", handled: true });
    }

    if (process.env.NODE_ENV === "development") {
      console.warn(`[BLUE360] API ✕ [${error.response?.status ?? "CONEXION"}] ${originalRequest?.url}`);
    }

    return Promise.reject(error);
  }
);
