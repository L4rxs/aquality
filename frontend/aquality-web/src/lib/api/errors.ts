// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Translates API/network errors into an honest message for the user. It is never used to "fill in"
// data: only to explain why there is none.

/** What is read of an axios error or of the interceptor (which rejects with a plain object). */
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

/** Single point where an unknown error is read as an API error. */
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
    const text =
      typeof detail === "string"
        ? detail
        : Array.isArray(detail)
        ? detail.map((d) => d.msg ?? JSON.stringify(d)).join("; ")
        : typeof detail?.detail === "string"
        ? detail.detail
        : null;
    if (status === 403) return text ?? "Tu rol no tiene permiso para esta acción.";
    if (status === 404) return text ?? "El recurso no existe en el servidor.";
    if (status >= 500) return `Error del servidor (${status})${text ? `: ${text}` : ""}.`;
    return text ?? `La API respondió ${status}.`;
  }
  if (e.code === "ECONNABORTED") return "El servidor tardó demasiado en responder.";
  if (e.request || e.code === "ERR_NETWORK") {
    return "Sin conexión con el motor (API). No se muestran resultados.";
  }
  return typeof e.message === "string" && e.message ? e.message : "Error desconocido.";
}
