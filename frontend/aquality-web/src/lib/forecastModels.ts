// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.

// Models of the demand forecast (E1a, api.services.analytics.forecast) with their name in Spanish.
const FORECAST_MODELS: Record<string, string> = {
  seasonal_naive_24: "Repetir el día anterior",
  seasonal_naive_168: "Repetir la semana anterior",
  mstl: "Estacional diario y semanal (MSTL)",
  gradient_boosting: "Árboles de decisión",
};

/** Name of a forecast model; an unknown one is shown as it comes. */
export function forecastModelName(model: string): string {
  return FORECAST_MODELS[model] ?? model;
}
