// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import axios from "axios";

import { loadExecutionConfig } from "@/lib/config/runtime";

// Create the Axios instance configured for Aquality. The origin of the API is not fixed at build
// time: the request interceptor takes it from /config.json (F1), so a single image serves any
// deployment.
export const apiClient = axios.create({
  baseURL: "/api/v1", // global version prefix; the interceptor completes the origin
  withCredentials: true, // CRITICAL (R8): sends the HttpOnly JWT cookies
  timeout: 30000, // 30 second timeout
  headers: {
    "Content-Type": "application/json",
  },
});

// Request interceptor for structured logging (R25)
apiClient.interceptors.request.use(
  async (config) => {
    const { apiUrl } = await loadExecutionConfig();
    config.baseURL = `${apiUrl}/api/v1`;
    // Development only; nothing is logged in production (neither URLs nor payloads)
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

// ── Session (F2) ───────────────────────────────────────────────────────────
// The access token lasts 30 min and travels in an httpOnly cookie. The refresh (httpOnly cookie
// limited to /api/v1/auth) renews it without cutting the session:
//   - ahead of time, every RENEW_EVERY_MS (scheduled by AuthGuard), so the map tiles (/tiles),
//     which do not go through this client, are not left without a session;
//   - and if a request answers 401, only once, and then it is repeated.

declare module "axios" {
  interface AxiosRequestConfig {
    /** Do not try to renew the session if this request answers 401. */
    _withoutRenewal?: boolean;
    /** The request was already repeated after renewing the session. */
    _retry?: boolean;
  }
}

/** Renew before the 30 min access expires. */
export const RENEW_EVERY_MS = 25 * 60 * 1000;

const NO_RENEWAL_PATHS = ["/auth/login", "/auth/refresh", "/auth/logout"];

let renewalInProgress: Promise<boolean> | null = null;

/**
 * POST /auth/refresh with `fetch` and `keepalive` (F24b). The refresh is rotating: the server
 * invalidates the previous one when it answers. If the page navigates while the request is in
 * flight, a normal request is aborted, the new cookie is never stored and the next attempt presents
 * the refresh already used, which the server takes for a theft and revokes the whole session. With
 * `keepalive` the request finishes even if the page goes away and the browser stores the new
 * cookie.
 */
export async function requestRenewal(): Promise<boolean> {
  const { apiUrl } = await loadExecutionConfig();
  const r = await fetch(`${apiUrl}/api/v1/auth/refresh`, { method: "POST", credentials: "include", keepalive: true });
  return r.ok;
}

/** Asks for a new access with the refresh. Several simultaneous calls share a single request. */
export function renewSession(): Promise<boolean> {
  if (!renewalInProgress) {
    renewalInProgress = requestRenewal()
      .catch(() => false)
      .finally(() => {
        renewalInProgress = null;
      });
  }
  return renewalInProgress;
}

/** Revokes the session on the server and deletes the cookies. It never throws. */
export async function logOut(): Promise<void> {
  try {
    await apiClient.post("/auth/logout", null, { _withoutRenewal: true });
  } catch {
    // Without a session to close or without connection: it goes back to the login anyway.
  }
}

let navigatingToLogin = false;

/**
 * Takes the user to the login only once (F24c, D-M2-3). Before, a 401 from /auth/me navigated two
 * or three times in a row (the interceptor, the `aq-unauthorized` notice and AuthGuard), and
 * whoever typed as soon as the form appeared lost it with the next navigation. `replace`: the
 * browser's back does not return to the protected screen without a session.
 */
export function goToLogin(): void {
  if (typeof window === "undefined" || navigatingToLogin) return;
  if (window.location.pathname.startsWith("/login")) return;
  navigatingToLogin = true;
  const next = encodeURIComponent(window.location.pathname + window.location.search);
  window.location.replace(`/login?next=${next}`);
}

/** Only for the tests: lets it navigate to the login again. */
export function _restartNavigationToLogin(): void {
  navigatingToLogin = false;
}

function goToLoginExpired() {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new CustomEvent("aq-unauthorized"));
  goToLogin();
}

// Response interceptor: session renewal and error handling
apiClient.interceptors.response.use(
  (response) => {
    return response;
  },
  async (error) => {
    const originalRequest = error.config;

    if (error.response?.status === 401) {
      const url = String(originalRequest?.url ?? "");
      const isSessionPath = NO_RENEWAL_PATHS.some((r) => url.includes(r));

      // The login itself must show "credenciales incorrectas"; a failed refresh or logout is solved
      // by whoever called them.
      if (isSessionPath || originalRequest?._withoutRenewal) {
        return Promise.reject({ message: "401_UNAUTHORIZED", handled: true, response: error.response });
      }

      if (originalRequest && !originalRequest._retry) {
        originalRequest._retry = true;
        if (await renewSession()) {
          return apiClient(originalRequest);
        }
      }

      goToLoginExpired();

      // Plain object so the hooks fall into catch() without triggering the development Error
      // Overlay of Next.js
      return Promise.reject({ message: "401_UNAUTHORIZED", handled: true });
    }

    if (process.env.NODE_ENV === "development") {
      console.warn(`[AQUALITY] API ✕ [${error.response?.status ?? "CONEXION"}] ${originalRequest?.url}`);
    }

    return Promise.reject(error);
  }
);
