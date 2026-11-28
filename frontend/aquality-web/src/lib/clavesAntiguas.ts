/**
 * Compatibilidad de F10a con las claves de `localStorage` y `sessionStorage` del nombre anterior
 * del producto. Un navegador que ya usaba la plataforma conserva su tema, la
 * posición del mapa, los escenarios y los reconocimientos de alarmas: la
 * primera lectura de la clave nueva copia el valor de la antigua y la borra.
 *
 * Es una ruta de compatibilidad documentada: el test de marca
 * (`tests/test_f10a_orden_estandar.py`) permite aquí los nombres antiguos.
 */
import type { StateStorage } from "zustand/middleware";

/** Clave nueva → clave antigua. */
export const CLAVES_ANTIGUAS: Readonly<Record<string, string>> = {
  "aq-theme": "blue360-theme",
  "aq-alarm-acks": "blue360-alarm-acks",
  "aq-map-store": "blue360-map-store",
  "aq-scenario-store": "blue360-scenario-store",
};

/** Lee `nueva` y, si no existe, migra el valor de su clave antigua. */
export function leerConMigracion(almacen: Storage, nueva: string): string | null {
  const actual = almacen.getItem(nueva);
  if (actual !== null) return actual;
  const antigua = CLAVES_ANTIGUAS[nueva];
  if (!antigua) return null;
  const valor = almacen.getItem(antigua);
  if (valor === null) return null;
  almacen.setItem(nueva, valor);
  almacen.removeItem(antigua);
  return valor;
}

/** Almacén para `persist` de Zustand con la migración de claves. */
export function almacenCompat(almacen: () => Storage): () => StateStorage {
  return () => ({
    getItem: (nombre) => leerConMigracion(almacen(), nombre),
    setItem: (nombre, valor) => almacen().setItem(nombre, valor),
    removeItem: (nombre) => almacen().removeItem(nombre),
  });
}
