/**
 * E0i4 compatibility with what the browser stored before the names moved to English.
 *
 * The persisted stores keep their name (`aq-map-store`, `aq-scenario-store`), but some of their
 * keys changed. When the platform opens, Zustand's `persist` hands over here what was stored with
 * version 0 and these functions return the same with the new keys: nobody loses the chosen network,
 * the visible levels or the results of the scenario they were looking at.
 */

type Stored = Record<string, unknown>;

/** Version of the stores since E0i4 (before, 0). */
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

/** Copy with the new keys; if the new one was already there, the new one rules. */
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

/** `aq-map-store` stored before E0i4 → current keys. */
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

/** `aq-scenario-store` stored before E0i4 → current keys. */
export function migrateScenarioStore(stored: unknown): unknown {
  if (!isObject(stored) || !Array.isArray(stored.activeScenarioResults)) return stored;
  return { ...stored, activeScenarioResults: stored.activeScenarioResults.map((r) => renameKeys(r, RESULT_KEYS)) };
}
