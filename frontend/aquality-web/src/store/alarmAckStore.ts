// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { create } from "zustand";
import { persist, createJSONStorage } from "zustand/middleware";
import { almacenCompat } from "@/lib/clavesAntiguas";

type AlarmAckState = {
  /** id de anomalía -> instante en que se reconoció (ISO). */
  acks: Record<number, string>;
  acknowledge: (id: number) => void;
};

// Reconocimiento de alarmas del operador.
// LIMITACIÓN: hoy se guarda solo en este navegador (localStorage). El backend aún
// no expone un endpoint de reconocimiento, así que otro puesto de la sala no lo ve.
// Cuando exista, este store pasa a ser una caché de esa fuente.
export const useAlarmAckStore = create<AlarmAckState>()(
  persist(
    (set) => ({
      acks: {},
      acknowledge: (id) =>
        set((state) => ({ acks: { ...state.acks, [id]: new Date().toISOString() } })),
    }),
    {
      name: "aq-alarm-acks",
      storage: createJSONStorage(almacenCompat(() => localStorage)),
    }
  )
);
