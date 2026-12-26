// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { useMapStore } from "@/store/mapStore";
import { partesColombia } from "@/lib/format";
import type { ElementType, Failure } from "@/hooks/useContingency";

const TYPES: { value: ElementType; label: string; empty: string }[] = [
  { value: "pump", label: "Bomba", empty: "El modelo de esta red no tiene bombas." },
  { value: "reservoir", label: "Captación", empty: "El modelo de esta red no tiene captaciones." },
  { value: "tank", label: "Tanque", empty: "El modelo de esta red no tiene tanques." },
  { value: "pipe", label: "Tubería", empty: "Esta red no tiene tuberías." },
];
const MAX_ELEMENTS = 20;
const MAX_DURATION_H = 72;
const FIELD =
  "w-full min-h-11 rounded-lg border border-fg/10 bg-surface-base/60 px-3 text-xs font-semibold text-fg focus:outline-none focus-visible:ring-2 focus-visible:ring-fg";

type Props = {
  networkId: number | null;
  elements: { type: ElementType; id: string }[];
  loading: boolean;
  busy: boolean;
  /** Management can look at the module but not run simulations. */
  canRun: boolean;
  onSimulate: (failure: Failure) => void;
};

export default function FailureForm({ networkId, elements, loading, busy, canRun, onSimulate }: Props) {
  const [type, setType] = useState<ElementType>("pump");
  const [chosen, setChosen] = useState<string[]>([]);
  const [startHour, setStartHour] = useState(() => Math.floor(partesColombia(new Date()).minuto / 60));
  const [duration, setDuration] = useState("8");

  const pipes = useQuery({
    queryKey: ["cierre-tuberias", networkId], // same list as the shutdown analysis
    queryFn: async () =>
      (
        await apiClient.get<{ features: { properties: { id: string } }[] }>("/escenarios/cierre/tuberias", {
          params: { red_id: networkId },
        })
      ).data,
    enabled: networkId != null && type === "pipe",
    staleTime: 5 * 60_000,
  });
  const pipeIds = useMemo(() => pipes.data?.features.map((f) => f.properties.id) ?? [], [pipes.data]);

  // A pipe clicked on the map is the one that failed
  useEffect(() => {
    if (type !== "pipe") return;
    return useMapStore.subscribe(({ selectedElement: el }, previous) => {
      if (el !== previous.selectedElement && el?.type === "tuberia" && pipeIds.includes(el.id)) setChosen([el.id]);
    });
  }, [type, pipeIds]);

  const options = elements.filter((e) => e.type === type).map((e) => e.id);
  const listLoading = type === "pipe" ? pipes.isLoading : loading;
  const isEmpty = !listLoading && !pipes.isError && (type === "pipe" ? pipeIds : options).length === 0;
  const hours = Number(duration);
  const validDuration = Number.isInteger(hours) && hours >= 1 && hours <= MAX_DURATION_H;

  const toggle = (id: string) =>
    setChosen((c) => (c.includes(id) ? c.filter((x) => x !== id) : [...c, id].slice(0, MAX_ELEMENTS)));

  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (chosen.length > 0 && validDuration)
          onSimulate({ element_type: type, element_ids: chosen, start_hour: startHour, duration_h: hours });
      }}
    >
      <fieldset>
        <legend className="mb-1.5 text-xs font-bold text-fg-muted">¿Qué falló?</legend>
        <div className="grid grid-cols-4 gap-1 rounded-lg bg-surface-base/60 p-1">
          {TYPES.map((t) => (
            <label
              key={t.value}
              className="flex min-h-11 cursor-pointer items-center justify-center rounded-md text-xs font-semibold text-fg-muted has-checked:bg-fg has-checked:text-surface-card has-focus-visible:ring-2 has-focus-visible:ring-fg"
            >
              <input
                type="radio"
                name="element-type"
                className="sr-only"
                checked={type === t.value}
                onChange={() => {
                  setType(t.value);
                  setChosen([]);
                }}
              />
              {t.label}
            </label>
          ))}
        </div>
      </fieldset>

      {listLoading ? (
        <p className="text-xs text-fg-muted">Cargando los elementos de la red…</p>
      ) : type === "pipe" && pipes.isError ? (
        <p role="alert" className="text-xs text-status-alarm">■ No se pudieron cargar las tuberías.</p>
      ) : isEmpty ? (
        <p className="text-xs text-fg-muted">{TYPES.find((t) => t.value === type)!.empty}</p>
      ) : type === "pipe" ? (
        <label className="block text-xs font-bold text-fg-muted">
          <span className="mb-1.5 block">Tubería (elíjala aquí o en el mapa)</span>
          <select className={FIELD} value={chosen[0] ?? ""} onChange={(e) => setChosen([e.target.value])}>
            <option value="" disabled>Elegir una tubería…</option>
            {pipeIds.map((id) => (
              <option key={id} value={id} className="bg-surface-card">{id}</option>
            ))}
          </select>
        </label>
      ) : (
        <fieldset>
          <legend className="mb-1.5 text-xs font-bold text-fg-muted">
            ¿Cuál? Puede marcar varias si fallaron a la vez
          </legend>
          <div className="max-h-36 overflow-y-auto rounded-lg border border-fg/10">
            {options.map((id) => (
              <label key={id} className="flex min-h-11 cursor-pointer items-center gap-2.5 px-3 text-xs font-semibold text-fg hover:bg-fg/5">
                <input
                  type="checkbox"
                  className="size-4 accent-fg"
                  checked={chosen.includes(id)}
                  onChange={() => toggle(id)}
                />
                {id}
              </label>
            ))}
          </div>
        </fieldset>
      )}

      <div className="grid grid-cols-2 gap-3">
        <label className="block text-xs font-bold text-fg-muted">
          <span className="mb-1.5 block">Hora de la falla</span>
          <select className={FIELD} value={startHour} onChange={(e) => setStartHour(Number(e.target.value))}>
            {Array.from({ length: 24 }, (_, h) => (
              <option key={h} value={h} className="bg-surface-card">{`${String(h).padStart(2, "0")}:00`}</option>
            ))}
          </select>
        </label>
        <label className="block text-xs font-bold text-fg-muted">
          <span className="mb-1.5 block">Horas para repararla</span>
          <input
            className={FIELD}
            type="number"
            inputMode="numeric"
            min={1}
            max={MAX_DURATION_H}
            value={duration}
            onChange={(e) => setDuration(e.target.value)}
          />
        </label>
      </div>

      {canRun ? (
        <button
          type="submit"
          disabled={busy || chosen.length === 0 || !validDuration}
          className="min-h-11 w-full cursor-pointer rounded-lg bg-fg text-xs font-bold text-surface-card transition-colors hover:bg-fg/90 disabled:cursor-not-allowed disabled:bg-surface-raised disabled:text-fg-muted"
        >
          {busy ? "Simulando…" : "Simular la falla"}
        </button>
      ) : (
        <p className="text-xs text-fg-muted">Su rol puede consultar el módulo, pero no simular fallas.</p>
      )}
    </form>
  );
}
