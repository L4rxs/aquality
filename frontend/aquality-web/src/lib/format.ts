// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Format of figures and times for the interface (Colombian Spanish).

/** What is shown when there is no value: never an assumed 0. */
export const NO_DATA = "Sin datos";

/** Number with a decimal comma and the given decimals: 6.4 -> "6,4". Without a value, "Sin datos". */
export function fmtNum(value: number | null | undefined, digits = 1): string {
  if (value == null) return NO_DATA;
  return value.toLocaleString("es-CO", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

/** Integer with a thousands separator: 1920 -> "1.920". Without a value, "Sin datos". */
export function fmtInt(value: number | null | undefined): string {
  if (value == null) return NO_DATA;
  return Math.round(value).toLocaleString("es-CO");
}

/**
 * Number written the Colombian way: "12.500" -> 12500, "1.250.000,5" -> 1250000.5, "12,5" -> 12.5.
 * What cannot be understood without guessing ("12.5", "1,250.00") gives null.
 */
export function parseNum(raw: string): number | null {
  const typed = raw.trim();
  if (!/^(\d+|[1-9]\d{0,2}(\.\d{3})+)(,\d+)?$/.test(typed)) return null;
  const n = Number(typed.replace(/\./g, "").replace(",", "."));
  return Number.isFinite(n) ? n : null;
}

/** Elapsed time in short words: "hace 15 min", "hace 3 h", "hace 2 d". */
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

/** Local time of Colombia in 24 h: "14:55". */
export function fmtHour(iso: string): string {
  return new Date(iso).toLocaleTimeString("es-CO", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: "America/Bogota",
  });
}

/** Short date and time: "15 nov, 14:55". */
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

// ── Colombia time ────────────────────────────────────────────────────
// Every visible time goes in America/Bogota, whatever the time zone of the user's machine (step 0
// of F9: a UTC time was shown as local, 5 h ahead). Colombia has no daylight saving time: the
// offset is always −05:00.

export const COLOMBIA_TIME_ZONE = "America/Bogota";
const COLOMBIA_OFFSET = "-05:00";

const formatParts = (d: Date, options: Intl.DateTimeFormatOptions) =>
  Object.fromEntries(
    new Intl.DateTimeFormat("en-CA", { ...options, hourCycle: "h23", timeZone: COLOMBIA_TIME_ZONE })
      .formatToParts(d)
      .map((p) => [p.type, p.value])
  ) as Record<string, string>;

/** Date and minute of the day in Colombia: { date: "2026-11-24", minute: 717 }. */
export function colombiaParts(input: string | Date): { date: string; minute: number } {
  const d = typeof input === "string" ? new Date(input) : input;
  const p = formatParts(d, { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
  return { date: `${p.year}-${p.month}-${p.day}`, minute: Number(p.hour) * 60 + Number(p.minute) };
}

/** Today in Colombia: "2026-11-24". */
export function colombiaToday(now: Date = new Date()): string {
  return colombiaParts(now).date;
}

/** Instant of a date and minute of the day of Colombia ("2026-11-24", 0) → Date. */
export function colombiaInstant(date: string, minute = 0): Date {
  const d = new Date(`${date}T00:00:00${COLOMBIA_OFFSET}`);
  d.setTime(d.getTime() + minute * 60_000);
  return d;
}

/** Value for an `<input type="datetime-local">` with the Colombia time: "2026-11-24T11:57". */
export function localColombia(input: string | Date = new Date()): string {
  const d = typeof input === "string" ? new Date(input) : input;
  const p = formatParts(d, { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`;
}

/** A `datetime-local` written in Colombia time → ISO with its offset. */
export function isoFromColombiaLocal(local: string): string {
  return `${local.length === 16 ? `${local}:00` : local}${COLOMBIA_OFFSET}`;
}

/** Full date and time: "24/11/2026, 11:57". */
export function fmtFullDateTime(input: string | Date | null | undefined): string {
  if (!input) return "sin registro";
  const d = typeof input === "string" ? new Date(input) : input;
  if (Number.isNaN(d.getTime())) return "sin registro";
  return d.toLocaleString("es-CO", {
    day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit",
    hour12: false, timeZone: COLOMBIA_TIME_ZONE,
  });
}

/** Short day and month: "24 nov". */
export function fmtDayMonth(input: string | Date | number): string {
  const d = input instanceof Date ? input : new Date(input);
  return d.toLocaleDateString("es-CO", { day: "2-digit", month: "short", timeZone: COLOMBIA_TIME_ZONE });
}

/** Time with seconds and day: "11:57:03 (24 nov)". */
export function fmtTimeOfDay(input: string | Date): string {
  const d = typeof input === "string" ? new Date(input) : input;
  const hour = d.toLocaleTimeString("es-CO", {
    hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false, timeZone: COLOMBIA_TIME_ZONE,
  });
  return `${hour} (${fmtDayMonth(d)})`;
}

/** Compact stamp for identifiers: "20261124-1157". */
export function colombiaStamp(now: Date = new Date()): string {
  const p = formatParts(now, { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
  return `${p.year}${p.month}${p.day}-${p.hour}${p.minute}`;
}
