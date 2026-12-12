// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import axios from "axios";

import { cargarConfigEjecucion } from "@/lib/config/runtime";

// Crear instancia de Axios configurada para Aquality.
// El origen del API no se fija al compilar: el interceptor de petición lo toma
// de /config.json (F1), así una misma imagen sirve a cualquier despliegue.
export const apiClient = axios.create({
  baseURL: "/api/v1", // prefijo de versión global; el origen lo completa el interceptor
  withCredentials: true, // CRÍTICO (R8): transmite cookies HttpOnly JWT
  timeout: 30000, // Timeout de 30 segundos
  headers: {
    "Content-Type": "application/json",
  },
});

// Interceptor de petición para logging estructurado (R25)
apiClient.interceptors.request.use(
  async (config) => {
    const { apiUrl } = await cargarConfigEjecucion();
    config.baseURL = `${apiUrl}/api/v1`;
    // Solo en desarrollo; en producción no se loguea nada (ni URLs ni payloads)
    if (process.env.NODE_ENV === "development") {
      console.debug(`[AQUALITY] API → ${config.method?.toUpperCase()} ${config.url}`);
    }
    return config;
  },
  (error) => {
    console.error("[AQUALITY] Error en interceptor de petición:", error);
    return Promise.reject(error);
  }
);

// ── Sesión (F2) ───────────────────────────────────────────────────────────
// El token de acceso dura 30 min y viaja en una cookie httpOnly. El refresh
// (cookie httpOnly limitada a /api/v1/auth) lo renueva sin cortar la sesión:
//   - por adelantado, cada RENOVAR_CADA_MS (lo programa AuthGuard), para que
//     las teselas del mapa (/tiles), que no pasan por este cliente, no se
//     queden sin sesión;
//   - y si una petición responde 401, una sola vez, y luego se repite.

declare module "axios" {
  interface AxiosRequestConfig {
    /** No intentar renovar la sesión si esta petición responde 401. */
    _sinRenovar?: boolean;
    /** La petición ya se repitió tras renovar la sesión. */
    _retry?: boolean;
  }
}

/** Renovar antes de que venza el acceso de 30 min. */
export const RENOVAR_CADA_MS = 25 * 60 * 1000;

const RUTAS_SIN_RENOVACION = ["/auth/login", "/auth/refresh", "/auth/logout"];

let renovacionEnCurso: Promise<boolean> | null = null;

/**
 * POST /auth/refresh con `fetch` y `keepalive` (F24b). El refresh es rotativo: el
 * servidor invalida el anterior al responder. Si la página navega mientras la
 * petición está en vuelo, una petición normal se aborta, la cookie nueva nunca se
 * guarda y el siguiente intento presenta el refresh ya usado, que el servidor toma
 * por un robo y revoca la sesión entera. Con `keepalive` la petición termina aunque
 * la página se vaya y el navegador guarda la cookie nueva.
 */
export async function pedirRenovacion(): Promise<boolean> {
  const { apiUrl } = await cargarConfigEjecucion();
  const r = await fetch(`${apiUrl}/api/v1/auth/refresh`, { method: "POST", credentials: "include", keepalive: true });
  return r.ok;
}

/** Pide un acceso nuevo con el refresh. Varias llamadas simultáneas comparten una sola petición. */
export function renovarSesion(): Promise<boolean> {
  if (!renovacionEnCurso) {
    renovacionEnCurso = pedirRenovacion()
      .catch(() => false)
      .finally(() => {
        renovacionEnCurso = null;
      });
  }
  return renovacionEnCurso;
}

/** Revoca la sesión en el servidor y borra las cookies. Nunca lanza. */
export async function cerrarSesion(): Promise<void> {
  try {
    await apiClient.post("/auth/logout", null, { _sinRenovar: true });
  } catch {
    // Sin sesión que cerrar o sin conexión: igual se vuelve al login.
  }
}

let navegandoAlLogin = false;

/**
 * Lleva al login una sola vez (F24c, D-M2-3). Antes, un 401 de /auth/me navegaba dos o
 * tres veces seguidas (el interceptor, el aviso `aq-unauthorized` y el AuthGuard), y quien
 * escribía apenas aparecía el formulario perdía lo escrito con la navegación siguiente.
 * `replace`: el atrás del navegador no vuelve a la pantalla protegida sin sesión.
 */
export function irAlLogin(): void {
  if (typeof window === "undefined" || navegandoAlLogin) return;
  if (window.location.pathname.startsWith("/login")) return;
  navegandoAlLogin = true;
  const next = encodeURIComponent(window.location.pathname + window.location.search);
  window.location.replace(`/login?next=${next}`);
}

/** Solo para las pruebas: permite volver a navegar al login. */
export function _reiniciarNavegacionAlLogin(): void {
  navegandoAlLogin = false;
}

function irALoginPorSesionVencida() {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new CustomEvent("aq-unauthorized"));
  irAlLogin();
}

// Interceptor de respuesta: renovación de sesión y manejo de errores
apiClient.interceptors.response.use(
  (response) => {
    return response;
  },
  async (error) => {
    const originalRequest = error.config;

    if (error.response?.status === 401) {
      const url = String(originalRequest?.url ?? "");
      const esRutaDeSesion = RUTAS_SIN_RENOVACION.some((r) => url.includes(r));

      // El propio login debe mostrar "credenciales incorrectas"; refresh y
      // logout fallidos los resuelve quien los llamó.
      if (esRutaDeSesion || originalRequest?._sinRenovar) {
        return Promise.reject({ message: "401_UNAUTHORIZED", handled: true, response: error.response });
      }

      if (originalRequest && !originalRequest._retry) {
        originalRequest._retry = true;
        if (await renovarSesion()) {
          return apiClient(originalRequest);
        }
      }

      irALoginPorSesionVencida();

      // Objeto plano para que los hooks caigan en catch() sin activar el
      // Error Overlay de desarrollo de Next.js
      return Promise.reject({ message: "401_UNAUTHORIZED", handled: true });
    }

    if (process.env.NODE_ENV === "development") {
      console.warn(`[AQUALITY] API ✕ [${error.response?.status ?? "CONEXION"}] ${originalRequest?.url}`);
    }

    return Promise.reject(error);
  }
);
