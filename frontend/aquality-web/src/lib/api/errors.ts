// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Traduce errores de la API/red a un mensaje honesto para el usuario.
// Nunca se usa para "rellenar" datos: solo para explicar por qué no los hay.

/** Lo que se lee de un error de axios o del interceptor (que rechaza con un objeto plano). */
export type ApiErrorLike = {
  message?: string;
  code?: string;
  request?: unknown;
  response?: {
    status: number;
    data?: { detail?: unknown; [key: string]: unknown };
    headers?: Record<string, string | undefined>;
  };
};

/** Único punto donde un error desconocido se lee como error de la API. */
export const asApiError = (err: unknown): ApiErrorLike => (err ?? {}) as ApiErrorLike;

export const UNAUTHORIZED_MESSAGE = "401_UNAUTHORIZED";

export function isUnauthorized(err: unknown): boolean {
  const e = asApiError(err);
  return e.message === UNAUTHORIZED_MESSAGE || e.response?.status === 401;
}

export function describeApiError(err: unknown): string {
  const e = asApiError(err);
  if (isUnauthorized(e)) return "Sesión vencida o no iniciada. Inicia sesión de nuevo.";
  if (e.response) {
    const status = e.response.status;
    const detail = e.response.data?.detail as string | { detail?: string } | { msg?: string }[] | undefined;
    const texto =
      typeof detail === "string"
        ? detail
        : Array.isArray(detail)
        ? detail.map((d) => d.msg ?? JSON.stringify(d)).join("; ")
        : typeof detail?.detail === "string"
        ? detail.detail
        : null;
    if (status === 403) return texto ?? "Tu rol no tiene permiso para esta acción.";
    if (status === 404) return texto ?? "El recurso no existe en el servidor.";
    if (status >= 500) return `Error del servidor (${status})${texto ? `: ${texto}` : ""}.`;
    return texto ?? `La API respondió ${status}.`;
  }
  if (e.code === "ECONNABORTED") return "El servidor tardó demasiado en responder.";
  if (e.request || e.code === "ERR_NETWORK") {
    return "Sin conexión con el motor (API). No se muestran resultados.";
  }
  return typeof e.message === "string" && e.message ? e.message : "Error desconocido.";
}
