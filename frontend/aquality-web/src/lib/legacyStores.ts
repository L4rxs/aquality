/**
 * Compatibilidad de E0i4 con lo que el navegador guardó antes de pasar los nombres al inglés.
 *
 * Los stores persistidos conservan su nombre (`aq-map-store`, `aq-scenario-store`), pero algunas
 * de sus claves cambiaron. Al abrir la plataforma, `persist` de Zustand entrega aquí lo guardado
 * con la versión 0 y estas funciones devuelven lo mismo con las claves nuevas: nadie pierde la
 * red elegida, los niveles visibles ni los resultados del escenario que estaba mirando.
 */

type Stored = Record<string, unknown>;

/** Versión de los stores desde E0i4 (antes, 0). */
export const STORE_VERSION = 1;

const NETWORK_CONFIG_KEYS = { teselasVersion: "tilesVersion" };

const ELEMENT_KEYS = {
  tipo: "type",
  elevacion: "elevation",
  demanda_base: "base_demand",
  presion_actual: "current_pressure",
  presion_prom: "avg_pressure",
  diametro_mm: "diameter_mm",
  longitud_m: "length_m",
  ano_instalacion: "installation_year",
  roturas_historicas: "past_breaks",
};

const RESULT_KEYS = {
  nodo_id: "node_id",
  hora_simulacion: "simulation_hour",
  presion_mca: "pressure_mwc",
  presion_delta_mca: "pressure_delta_mwc",
};

function isObject(value: unknown): value is Stored {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** Copia con las claves nuevas; si ya estaba la nueva, manda la nueva. */
function renameKeys(value: unknown, keys: Readonly<Record<string, string>>): unknown {
  if (!isObject(value)) return value;
  const out: Stored = {};
  for (const [key, item] of Object.entries(value)) {
    const current = Object.hasOwn(keys, key) ? keys[key] : key;
    if (current !== key && Object.hasOwn(value, current)) continue;
    out[current] = item;
  }
  return out;
}

function element(value: unknown): unknown {
  return isObject(value) ? { ...value, properties: renameKeys(value.properties, ELEMENT_KEYS) } : value;
}

/** `aq-map-store` guardado antes de E0i4 → claves actuales. */
export function migrateMapStore(stored: unknown): unknown {
  const state = renameKeys(stored, { confianzaNiveles: "confidenceLevels" });
  if (!isObject(state)) return state;
  const out: Stored = { ...state };
  if ("selectedElement" in out) out.selectedElement = element(out.selectedElement);
  if ("hoveredElement" in out) out.hoveredElement = element(out.hoveredElement);
  if ("activeNetworkConfig" in out) out.activeNetworkConfig = renameKeys(out.activeNetworkConfig, NETWORK_CONFIG_KEYS);
  if (isObject(out.networkConfigs)) {
    out.networkConfigs = Object.fromEntries(
      Object.entries(out.networkConfigs).map(([id, config]) => [id, renameKeys(config, NETWORK_CONFIG_KEYS)])
    );
  }
  return out;
}

/** `aq-scenario-store` guardado antes de E0i4 → claves actuales. */
export function migrateScenarioStore(stored: unknown): unknown {
  if (!isObject(stored) || !Array.isArray(stored.activeScenarioResults)) return stored;
  return { ...stored, activeScenarioResults: stored.activeScenarioResults.map((r) => renameKeys(r, RESULT_KEYS)) };
}
