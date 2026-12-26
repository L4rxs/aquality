/**
 * F10a compatibility with the `localStorage` and `sessionStorage` keys of the previous name of the
 * product. A browser that already used the platform keeps its theme, the position of the map, the
 * scenarios and the alarm acknowledgements: the first read of the new key copies the value of the
 * old one and deletes it.
 *
 * It is a documented compatibility path: the brand test (`tests/test_f10a_standard_layout.py`)
 * allows the old names here.
 */
import type { StateStorage } from "zustand/middleware";

/** New key → old key. */
export const OLD_KEYS: Readonly<Record<string, string>> = {
  "aq-theme": "blue360-theme",
  "aq-alarm-acks": "blue360-alarm-acks",
  "aq-map-store": "blue360-map-store",
  "aq-scenario-store": "blue360-scenario-store",
};

/** Reads `newKey` and, if it does not exist, migrates the value of its old key. */
export function readWithMigration(storage: Storage, newKey: string): string | null {
  const current = storage.getItem(newKey);
  if (current !== null) return current;
  const old = OLD_KEYS[newKey];
  if (!old) return null;
  const value = storage.getItem(old);
  if (value === null) return null;
  storage.setItem(newKey, value);
  storage.removeItem(old);
  return value;
}

/** Storage for Zustand's `persist` with the key migration. */
export function compatStorage(storage: () => Storage): () => StateStorage {
  return () => ({
    getItem: (name) => readWithMigration(storage(), name),
    setItem: (name, value) => storage().setItem(name, value),
    removeItem: (name) => storage().removeItem(name),
  });
}
