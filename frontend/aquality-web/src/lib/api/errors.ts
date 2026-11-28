// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Traduce errores de la API/red a un mensaje honesto para el usuario.
// Nunca se usa para "rellenar" datos: solo para explicar por qué no los hay.

export const UNAUTHORIZED_MESSAGE = "401_UNAUTHORIZED";

export function isUnauthorized(err: unknown): boolean {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const e = err as any;
  return e?.message === UNAUTHORIZED_MESSAGE || e?.response?.status === 401;
}

export function describeApiError(err: unknown): string {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const e = err as any;
  if (isUnauthorized(e)) return "Sesión vencida o no iniciada. Inicia sesión de nuevo.";
  if (e?.response) {
    const status = e.response.status;
    const detail = e.response.data?.detail;
    const texto =
      typeof detail === "string"
        ? detail
        : typeof detail?.detail === "string"
        ? detail.detail
        : Array.isArray(detail)
        ? detail.map((d: { msg?: string }) => d.msg ?? JSON.stringify(d)).join("; ")
        : null;
    if (status === 403) return texto ?? "Tu rol no tiene permiso para esta acción.";
    if (status === 404) return texto ?? "El recurso no existe en el servidor.";
    if (status >= 500) return `Error del servidor (${status})${texto ? `: ${texto}` : ""}.`;
    return texto ?? `La API respondió ${status}.`;
  }
  if (e?.code === "ECONNABORTED") return "El servidor tardó demasiado en responder.";
  if (e?.request || e?.code === "ERR_NETWORK") {
    return "Sin conexión con el motor (API). No se muestran resultados.";
  }
  return typeof e?.message === "string" && e.message ? e.message : "Error desconocido.";
}
