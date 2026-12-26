/**
 * Compatibilidad de F10a con las claves de `localStorage` y `sessionStorage` del nombre anterior
 * del producto. Un navegador que ya usaba la plataforma conserva su tema, la
 * posición del mapa, los escenarios y los reconocimientos de alarmas: la
 * primera lectura de la clave nueva copia el valor de la antigua y la borra.
 *
 * Es una ruta de compatibilidad documentada: el test de marca
 * (`tests/test_f10a_standard_layout.py`) permite aquí los nombres antiguos.
 */
import type { StateStorage } from "zustand/middleware";

/** Clave nueva → clave antigua. */
export const OLD_KEYS: Readonly<Record<string, string>> = {
  "aq-theme": "blue360-theme",
  "aq-alarm-acks": "blue360-alarm-acks",
  "aq-map-store": "blue360-map-store",
  "aq-scenario-store": "blue360-scenario-store",
};

/** Lee `nueva` y, si no existe, migra el valor de su clave antigua. */
export function readWithMigration(storage: Storage, newOne: string): string | null {
  const current = storage.getItem(newOne);
  if (current !== null) return current;
  const old = OLD_KEYS[newOne];
  if (!old) return null;
  const value = storage.getItem(old);
  if (value === null) return null;
  storage.setItem(newOne, value);
  storage.removeItem(old);
  return value;
}

/** Almacén para `persist` de Zustand con la migración de claves. */
export function compatStorage(storage: () => Storage): () => StateStorage {
  return () => ({
    getItem: (name) => readWithMigration(storage(), name),
    setItem: (name, value) => storage().setItem(name, value),
    removeItem: (name) => storage().removeItem(name),
  });
}
