// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { create } from "zustand";
import { persist, createJSONStorage } from "zustand/middleware";
import { compatStorage } from "@/lib/legacyKeys";

type AlarmAckState = {
  /** anomaly id -> instant when it was acknowledged (ISO). */
  acks: Record<number, string>;
  acknowledge: (id: number) => void;
};

// Alarm acknowledgement by the operator. LIMITATION: today it is only stored in this browser
// (localStorage). The backend does not expose an acknowledgement endpoint yet, so another
// workstation of the room does not see it. When it exists, this store becomes a cache of that
// source.
export const useAlarmAckStore = create<AlarmAckState>()(
  persist(
    (set) => ({
      acks: {},
      acknowledge: (id) =>
        set((state) => ({ acks: { ...state.acks, [id]: new Date().toISOString() } })),
    }),
    {
      name: "aq-alarm-acks",
      storage: createJSONStorage(compatStorage(() => localStorage)),
    }
  )
);
