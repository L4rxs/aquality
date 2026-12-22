// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Formato de cifras y tiempos para la interfaz (español de Colombia).

/** Lo que se muestra cuando no hay valor: nunca un 0 supuesto. */
export const SIN_DATOS = "Sin datos";

/** Número con coma decimal y los decimales indicados: 6.4 -> "6,4". Sin valor, "Sin datos". */
export function fmtNum(value: number | null | undefined, digits = 1): string {
  if (value == null) return SIN_DATOS;
  return value.toLocaleString("es-CO", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

/** Entero con separador de miles: 1920 -> "1.920". Sin valor, "Sin datos". */
export function fmtInt(value: number | null | undefined): string {
  if (value == null) return SIN_DATOS;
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

export const ZONA_COLOMBIA = "America/Bogota";
const DESFASE_COLOMBIA = "-05:00";

const partesFormato = (d: Date, opciones: Intl.DateTimeFormatOptions) =>
  Object.fromEntries(
    new Intl.DateTimeFormat("en-CA", { ...opciones, hourCycle: "h23", timeZone: ZONA_COLOMBIA })
      .formatToParts(d)
      .map((p) => [p.type, p.value])
  ) as Record<string, string>;

/** Fecha y minuto del día en Colombia: { fecha: "2026-11-24", minuto: 717 }. */
export function partesColombia(entrada: string | Date): { fecha: string; minuto: number } {
  const d = typeof entrada === "string" ? new Date(entrada) : entrada;
  const p = partesFormato(d, { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
  return { fecha: `${p.year}-${p.month}-${p.day}`, minuto: Number(p.hour) * 60 + Number(p.minute) };
}

/** Hoy en Colombia: "2026-11-24". */
export function hoyColombia(ahora: Date = new Date()): string {
  return partesColombia(ahora).fecha;
}

/** Instante de una fecha y minuto del día de Colombia ("2026-11-24", 0) → Date. */
export function instanteColombia(fecha: string, minuto = 0): Date {
  const d = new Date(`${fecha}T00:00:00${DESFASE_COLOMBIA}`);
  d.setTime(d.getTime() + minuto * 60_000);
  return d;
}

/** Valor para un `<input type="datetime-local">` con la hora de Colombia: "2026-11-24T11:57". */
export function localColombia(entrada: string | Date = new Date()): string {
  const d = typeof entrada === "string" ? new Date(entrada) : entrada;
  const p = partesFormato(d, { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`;
}

/** Un `datetime-local` escrito en hora de Colombia → ISO con su desfase. */
export function isoDesdeLocalColombia(local: string): string {
  return `${local.length === 16 ? `${local}:00` : local}${DESFASE_COLOMBIA}`;
}

/** Fecha y hora completas: "24/11/2026, 11:57". */
export function fmtFechaHoraCompleta(entrada: string | Date | null | undefined): string {
  if (!entrada) return "sin registro";
  const d = typeof entrada === "string" ? new Date(entrada) : entrada;
  if (Number.isNaN(d.getTime())) return "sin registro";
  return d.toLocaleString("es-CO", {
    day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit",
    hour12: false, timeZone: ZONA_COLOMBIA,
  });
}

/** Día y mes cortos: "24 nov". */
export function fmtDiaMes(entrada: string | Date | number): string {
  const d = entrada instanceof Date ? entrada : new Date(entrada);
  return d.toLocaleDateString("es-CO", { day: "2-digit", month: "short", timeZone: ZONA_COLOMBIA });
}

/** Hora con segundos y día: "11:57:03 (24 nov)". */
export function fmtHoraSegundosDia(entrada: string | Date): string {
  const d = typeof entrada === "string" ? new Date(entrada) : entrada;
  const hora = d.toLocaleTimeString("es-CO", {
    hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false, timeZone: ZONA_COLOMBIA,
  });
  return `${hora} (${fmtDiaMes(d)})`;
}

/** Sello compacto para identificadores: "20261124-1157". */
export function selloColombia(ahora: Date = new Date()): string {
  const p = partesFormato(ahora, { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
  return `${p.year}${p.month}${p.day}-${p.hour}${p.minute}`;
}
