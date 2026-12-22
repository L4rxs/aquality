// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.

const TIME_ZONE = "America/Bogota";

/** Title and date of the current shift in Colombia: morning 6–14, afternoon 14–22, night 22–6. */
export function currentShift(now: Date): { title: string; date: string } {
  const hour = Number(new Intl.DateTimeFormat("en-GB", { hour: "2-digit", hourCycle: "h23", timeZone: TIME_ZONE }).format(now));
  const name = hour >= 6 && hour < 14 ? "mañana" : hour >= 14 && hour < 22 ? "tarde" : "noche";
  const date = new Intl.DateTimeFormat("es-CO", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: TIME_ZONE,
  }).format(now);
  return { title: `Turno de la ${name}`, date: date.charAt(0).toUpperCase() + date.slice(1) };
}
