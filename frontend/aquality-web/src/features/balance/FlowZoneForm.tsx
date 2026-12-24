// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useState } from "react";
import { describeApiError } from "@/lib/api/errors";
import { useAvailableMeters, useFlowZoneActions, type Direction, type ZoneMeter } from "@/hooks/useFlowZones";

const INTERVALS = [5, 10, 15, 20, 30, 60];
const FIELD =
  "w-full min-h-11 rounded-lg border border-line-strong bg-surface-card px-2 text-[13px] text-fg focus:outline-none focus-visible:ring-2 focus-visible:ring-fg";

type Row = ZoneMeter & { key: number };
const emptyRow = (key: number, direction: Direction): Row => ({
  key,
  node_id: "",
  pipe_id: "",
  direction,
  reading_interval_min: 5,
});

/** Which meters surround the stretch. The server checks that they really isolate it. */
export default function FlowZoneForm({ networkId, onClose }: { networkId: number | null; onClose: () => void }) {
  const meters = useAvailableMeters(networkId, true);
  const { create } = useFlowZoneActions(networkId);
  const [name, setName] = useState("");
  const [rows, setRows] = useState<Row[]>([emptyRow(0, "in"), emptyRow(1, "out")]);

  if (meters.isLoading) return <p className="text-[13px] text-fg-muted">Cargando los medidores…</p>;
  if (meters.isError)
    return <p role="alert" className="text-[13px] text-status-alarm">■ {describeApiError(meters.error)}</p>;
  if (!meters.data?.length)
    return (
      <p className="text-[13px] text-fg-muted">
        Sin datos: ningún medidor de caudal ha enviado lecturas en los últimos 7 días. Conecte los macromedidores para
        definir un tramo.
      </p>
    );

  const available = meters.data;
  const update = (key: number, change: Partial<Row>) =>
    setRows((all) => all.map((r) => (r.key === key ? { ...r, ...change } : r)));
  const complete = name.trim() !== "" && rows.length > 0 && rows.every((r) => r.node_id && r.pipe_id);

  return (
    <form
      aria-label="Definir un tramo"
      className="flex flex-col gap-3 rounded-lg border border-line-strong p-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (!complete) return;
        const zone = {
          name: name.trim(),
          meters: rows.map(({ node_id, pipe_id, direction, reading_interval_min }) => ({
            node_id,
            pipe_id,
            direction,
            reading_interval_min,
          })),
        };
        create.mutate(zone, { onSuccess: onClose });
      }}
    >
      <label className="text-[13px] font-bold">
        Nombre del tramo
        <input className={`${FIELD} mt-1`} maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
      </label>
      <p className="text-[13px] text-fg-muted">
        Indique todos los medidores por donde entra o sale agua. Si queda un camino sin medir, el tramo se rechaza.
      </p>
      {rows.map((row, i) => (
        <fieldset key={row.key} className="grid grid-cols-2 gap-2 border-t border-line pt-2 lg:grid-cols-4">
          <legend className="sr-only">Medidor {i + 1}</legend>
          <label className="text-[13px] text-fg-muted">
            Medidor
            <select
              className={FIELD}
              value={row.node_id}
              onChange={(e) => update(row.key, { node_id: e.target.value, pipe_id: "" })}
            >
              <option value="" disabled>Elegir…</option>
              {available.map((m) => (
                <option key={m.node_id} value={m.node_id}>{m.node_id}</option>
              ))}
            </select>
          </label>
          <label className="text-[13px] text-fg-muted">
            Tubería que mide
            <select
              className={FIELD}
              value={row.pipe_id}
              disabled={!row.node_id}
              onChange={(e) => update(row.key, { pipe_id: e.target.value })}
            >
              <option value="" disabled>Elegir…</option>
              {available.find((m) => m.node_id === row.node_id)?.pipes.map((p) => (
                <option key={p} value={p}>{p}</option>
              ))}
            </select>
          </label>
          <label className="text-[13px] text-fg-muted">
            El agua
            <select
              className={FIELD}
              value={row.direction}
              onChange={(e) => update(row.key, { direction: e.target.value as Direction })}
            >
              <option value="in">Entra al tramo</option>
              <option value="out">Sale del tramo</option>
            </select>
          </label>
          <div className="flex items-end gap-2">
            <label className="grow text-[13px] text-fg-muted">
              Reporta cada
              <select
                className={FIELD}
                value={row.reading_interval_min}
                onChange={(e) => update(row.key, { reading_interval_min: Number(e.target.value) })}
              >
                {INTERVALS.map((m) => (
                  <option key={m} value={m}>{m} min</option>
                ))}
              </select>
            </label>
            {rows.length > 1 && (
              <button
                type="button"
                aria-label={`Quitar el medidor ${i + 1}`}
                className="min-h-11 min-w-11 cursor-pointer rounded-lg border border-line-strong font-bold hover:bg-fg/5"
                onClick={() => setRows((all) => all.filter((r) => r.key !== row.key))}
              >
                ×
              </button>
            )}
          </div>
        </fieldset>
      ))}
      {create.isError && (
        <p role="alert" className="text-[13px] font-bold text-status-alarm">■ {describeApiError(create.error)}</p>
      )}
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          disabled={rows.length >= 20}
          className="min-h-11 cursor-pointer rounded-lg border border-line-strong px-3 text-[13px] font-bold hover:bg-fg/5"
          onClick={() => setRows((all) => [...all, emptyRow(Math.max(...all.map((r) => r.key)) + 1, "out")])}
        >
          Agregar otro medidor
        </button>
        <button
          type="submit"
          disabled={!complete || create.isPending}
          className="min-h-11 cursor-pointer rounded-lg bg-fg px-4 text-[13px] font-bold text-surface-card disabled:cursor-not-allowed disabled:bg-surface-raised disabled:text-fg-muted"
        >
          {create.isPending ? "Comprobando…" : "Guardar el tramo"}
        </button>
        <button
          type="button"
          className="min-h-11 cursor-pointer rounded-lg px-3 text-[13px] text-fg-muted hover:text-fg"
          onClick={onClose}
        >
          Cancelar
        </button>
      </div>
    </form>
  );
}
