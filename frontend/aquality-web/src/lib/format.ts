// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Formato de cifras y tiempos para la interfaz (español de Colombia).

/** Lo que se muestra cuando no hay valor: nunca un 0 supuesto. */
export const NO_DATA = "Sin datos";

/** Número con coma decimal y los decimales indicados: 6.4 -> "6,4". Sin valor, "Sin datos". */
export function fmtNum(value: number | null | undefined, digits = 1): string {
  if (value == null) return NO_DATA;
  return value.toLocaleString("es-CO", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

/** Entero con separador de miles: 1920 -> "1.920". Sin valor, "Sin datos". */
export function fmtInt(value: number | null | undefined): string {
  if (value == null) return NO_DATA;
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

// ── Hora de Colombia ────────────────────────────────────────────────────
// Toda hora visible va en America/Bogota, sin importar la zona del equipo del
// usuario (paso 0 de F9: una hora UTC se mostraba como local, 5 h adelantada).
// Colombia no tiene horario de verano: el desfase es siempre −05:00.

export const COLOMBIA_TIME_ZONE = "America/Bogota";
const COLOMBIA_OFFSET = "-05:00";

const formatParts = (d: Date, options: Intl.DateTimeFormatOptions) =>
  Object.fromEntries(
    new Intl.DateTimeFormat("en-CA", { ...options, hourCycle: "h23", timeZone: COLOMBIA_TIME_ZONE })
      .formatToParts(d)
      .map((p) => [p.type, p.value])
  ) as Record<string, string>;

/** Fecha y minuto del día en Colombia: { fecha: "2026-11-24", minuto: 717 }. */
export function colombiaParts(input: string | Date): { date: string; minute: number } {
  const d = typeof input === "string" ? new Date(input) : input;
  const p = formatParts(d, { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
  return { date: `${p.year}-${p.month}-${p.day}`, minute: Number(p.hour) * 60 + Number(p.minute) };
}

/** Hoy en Colombia: "2026-11-24". */
export function colombiaToday(now: Date = new Date()): string {
  return colombiaParts(now).date;
}

/** Instante de una fecha y minuto del día de Colombia ("2026-11-24", 0) → Date. */
export function colombiaInstant(date: string, minute = 0): Date {
  const d = new Date(`${date}T00:00:00${COLOMBIA_OFFSET}`);
  d.setTime(d.getTime() + minute * 60_000);
  return d;
}

/** Valor para un `<input type="datetime-local">` con la hora de Colombia: "2026-11-24T11:57". */
export function localColombia(input: string | Date = new Date()): string {
  const d = typeof input === "string" ? new Date(input) : input;
  const p = formatParts(d, { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`;
}

/** Un `datetime-local` escrito en hora de Colombia → ISO con su desfase. */
export function isoFromColombiaLocal(local: string): string {
  return `${local.length === 16 ? `${local}:00` : local}${COLOMBIA_OFFSET}`;
}

/** Fecha y hora completas: "24/11/2026, 11:57". */
export function fmtFullDateTime(input: string | Date | null | undefined): string {
  if (!input) return "sin registro";
  const d = typeof input === "string" ? new Date(input) : input;
  if (Number.isNaN(d.getTime())) return "sin registro";
  return d.toLocaleString("es-CO", {
    day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit",
    hour12: false, timeZone: COLOMBIA_TIME_ZONE,
  });
}

/** Día y mes cortos: "24 nov". */
export function fmtDayMonth(input: string | Date | number): string {
  const d = input instanceof Date ? input : new Date(input);
  return d.toLocaleDateString("es-CO", { day: "2-digit", month: "short", timeZone: COLOMBIA_TIME_ZONE });
}

/** Hora con segundos y día: "11:57:03 (24 nov)". */
export function fmtTimeOfDay(input: string | Date): string {
  const d = typeof input === "string" ? new Date(input) : input;
  const hour = d.toLocaleTimeString("es-CO", {
    hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false, timeZone: COLOMBIA_TIME_ZONE,
  });
  return `${hour} (${fmtDayMonth(d)})`;
}

/** Sello compacto para identificadores: "20261124-1157". */
export function colombiaStamp(now: Date = new Date()): string {
  const p = formatParts(now, { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
  return `${p.year}${p.month}${p.day}-${p.hour}${p.minute}`;
}
