// Formato de cifras y tiempos para la interfaz (español de Colombia).

/** Número con coma decimal y los decimales indicados: 6.4 -> "6,4". */
export function fmtNum(value: number, digits = 1): string {
  return value.toLocaleString("es-CO", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

/** Entero con separador de miles: 1920 -> "1.920". */
export function fmtInt(value: number): string {
  return Math.round(value).toLocaleString("es-CO");
}

/** Tiempo transcurrido en lenguaje corto: "hace 15 min", "hace 3 h", "hace 2 d". */
export function timeAgo(iso: string | null | undefined, now: number = Date.now()): string {
  if (!iso) return "sin registro";
  const t = new Date(iso).getTime();
  if (Number.isNaN(t)) return "sin registro";
  const mins = Math.max(0, Math.round((now - t) / 60000));
  if (mins < 1) return "ahora";
  if (mins < 60) return `hace ${mins} min`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return `hace ${hours} h`;
  return `hace ${Math.round(hours / 24)} d`;
}

/** Hora local de Colombia en 24 h: "14:55". */
export function fmtHour(iso: string): string {
  return new Date(iso).toLocaleTimeString("es-CO", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: "America/Bogota",
  });
}

/** Fecha y hora cortas: "15 nov, 14:55". */
export function fmtDateTime(iso: string | null | undefined): string {
  if (!iso) return "sin registro";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "sin registro";
  return d.toLocaleString("es-CO", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: "America/Bogota",
  });
}
