// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useState } from "react";
import { ChevronDown } from "lucide-react";
import Serie from "@/components/graficas/Serie";
import { describeApiError } from "@/lib/api/errors";
import { SIN_DATOS, fmtDateTime, fmtHour, fmtNum } from "@/lib/format";
import { puede, useUsuarioActual } from "@/hooks/useUsuarioActual";
import { EDITOR_ROLES, useFlowZoneActions, useFlowZones, type FlowZone, type ZoneState } from "@/hooks/useFlowZones";
import FlowZoneForm from "./FlowZoneForm";

const STATE: Record<ZoneState, { text: string; warning: boolean }> = {
  loss: { text: "Pérdida sobre la tolerancia", warning: true },
  negative: { text: "Sale más de lo que entra: revise los medidores", warning: true },
  invalid: { text: "Definición por revisar", warning: true },
  within_tolerance: { text: "Dentro de la tolerancia", warning: false },
  no_tolerance: { text: "Diferencia sin evaluar: falta la tolerancia", warning: false },
  no_data: { text: SIN_DATOS, warning: false },
};
const BUTTON =
  "min-h-11 cursor-pointer rounded-lg border border-line-strong px-3 text-[13px] font-bold hover:bg-fg/5 disabled:cursor-not-allowed disabled:text-fg-muted";

const lps = (v: number | null) => (v == null ? SIN_DATOS : `${fmtNum(v, 1)} L/s`);

/** "2026-12-23" → "23/12": a calendar day, with no time zone to convert. */
const dayMonth = (date: string) => date.split("-").slice(1).reverse().join("/");

function Tolerance({ zone, networkId }: { zone: FlowZone; networkId: number | null }) {
  const { setTolerance } = useFlowZoneActions(networkId);
  const [value, setValue] = useState(zone.tolerance_pct == null ? "" : String(zone.tolerance_pct));
  const number = Number(value.replace(",", "."));
  const valid = value.trim() !== "" && Number.isFinite(number) && number >= 0 && number < 100;
  return (
    <form
      className="flex flex-wrap items-end gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        if (valid) setTolerance.mutate({ id: zone.id, tolerance_pct: number });
      }}
    >
      <label className="text-[13px] text-fg-muted">
        Tolerancia (% de la entrada)
        <input
          className="mt-1 block min-h-11 w-28 rounded-lg border border-line-strong bg-surface-card px-2 text-fg focus:outline-none focus-visible:ring-2 focus-visible:ring-fg"
          inputMode="decimal"
          value={value}
          onChange={(e) => setValue(e.target.value)}
        />
      </label>
      <button type="submit" className={BUTTON} disabled={!valid || setTolerance.isPending}>
        Fijar tolerancia
      </button>
      {setTolerance.isError && (
        <p role="alert" className="text-[13px] text-status-alarm">■ {describeApiError(setTolerance.error)}</p>
      )}
    </form>
  );
}

function Warnings({ zone }: { zone: FlowZone }) {
  const lines = [
    zone.no_consumption && "Sin consumo estimado: falta una simulación reciente de todo el tramo.",
    ...zone.meters.flatMap((m) => [
      m.hours_without_data
        ? `Medidor ${m.node_id}: ${m.hours_without_data} de las últimas 24 horas con lecturas incompletas.`
        : null,
      m.clock_offset_min != null &&
        `Medidor ${m.node_id}: sus lecturas llegan con ${fmtNum(Math.abs(m.clock_offset_min), 0)} min de ${
          m.clock_offset_min > 0 ? "atraso" : "adelanto"
        }. Revise su reloj; el dato por hora no es confiable.`,
    ]),
    zone.closed_boundaries.length > 0 &&
      `Se supone que están cerradas, como en el modelo: ${zone.closed_boundaries.join(", ")}.`,
  ].filter((x): x is string => Boolean(x));
  if (lines.length === 0) return null;
  return (
    <ul className="list-disc pl-5 text-[13px] text-fg-muted">
      {lines.map((x) => <li key={x}>{x}</li>)}
    </ul>
  );
}

function Detail({ zone, networkId, canEdit }: { zone: FlowZone; networkId: number | null; canEdit: boolean }) {
  const { remove } = useFlowZoneActions(networkId);
  const total = zone.last_24h;
  const losses = zone.hourly.map((h) => h.loss_lps);
  return (
    <div className="flex flex-col gap-3 pb-3">
      {zone.problem ? (
        <p className="text-[13px]">{zone.problem} Borre el tramo y defínalo otra vez.</p>
      ) : (
        <>
          <dl className="grid grid-cols-2 gap-2 text-[13px] lg:grid-cols-4">
            {(
              [
                ["Entrada medida", lps(total.inflow_lps)],
                ["Salida medida", lps(total.outflow_lps)],
                ["Consumo estimado", lps(total.consumption_lps)],
                ["Agua que falta en 24 h", total.loss_m3 == null ? SIN_DATOS : `${fmtNum(total.loss_m3, 0)} m³`],
              ] as const
            ).map(([label, value]) => (
              <div key={label}>
                <dt className="text-fg-muted">{label}</dt>
                <dd className="metric-value text-[15px] font-bold">{value}</dd>
              </div>
            ))}
          </dl>
          {total.loss_lps == null && (
            <p className="text-[13px] text-fg-muted">
              {total.hours_with_data} de {total.hours} horas tienen todos los datos. El total aparece cuando no falta ninguna.
            </p>
          )}
          <Warnings zone={zone} />
          {total.hours_with_data > 1 && (
            <figure>
              <figcaption className="text-[13px] text-fg-muted">Diferencia por hora; los cortes son horas sin datos</figcaption>
              <Serie
                className="mt-1"
                valores={losses}
                alto={130}
                referencia={{ valor: 0, rotulo: "Sin pérdida" }}
                ejes={{ etiquetasX: zone.hourly.map((h) => fmtHour(h.start)), unidad: "L/s", decimales: 1 }}
                etiqueta={`Diferencia por hora del tramo ${zone.name}: ${total.hours_with_data} de ${total.hours} horas con datos`}
              />
            </figure>
          )}
          <table className="metric-value w-full border-collapse text-right text-[13px]">
            <caption className="pb-1 text-left text-fg-muted">Últimos 7 días</caption>
            <thead>
              <tr className="text-fg-subtle">
                <th scope="col" className="py-1 text-left font-medium">Día</th>
                <th scope="col" className="py-1 font-medium">Entrada</th>
                <th scope="col" className="py-1 font-medium">Diferencia</th>
                <th scope="col" className="py-1 font-medium">% de la entrada</th>
              </tr>
            </thead>
            <tbody>
              {zone.daily.map((d) => (
                <tr key={d.date} className="border-t border-line">
                  <th scope="row" className="py-1.5 text-left font-normal">{dayMonth(d.date)}</th>
                  <td>{lps(d.inflow_lps)}</td>
                  <td>{lps(d.loss_lps)}</td>
                  <td>{d.loss_pct == null ? SIN_DATOS : `${fmtNum(d.loss_pct, 1)} %`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
      {zone.tolerance_pct != null && (
        <p className="text-[13px] text-fg-muted">
          Tolerancia: {fmtNum(zone.tolerance_pct, 1)} %{zone.tolerance_set_by && `, fijada por ${zone.tolerance_set_by}`}
          {zone.tolerance_set_at && ` el ${fmtDateTime(zone.tolerance_set_at)}`}.
        </p>
      )}
      {canEdit && (
        <div className="flex flex-wrap items-end justify-between gap-2">
          {!zone.problem && <Tolerance zone={zone} networkId={networkId} />}
          <button
            type="button"
            className={BUTTON}
            disabled={remove.isPending}
            onClick={() => {
              if (window.confirm(`¿Borrar el tramo «${zone.name}»? Las lecturas de los medidores se conservan.`))
                remove.mutate(zone.id);
            }}
          >
            Borrar el tramo
          </button>
          {remove.isError && (
            <p role="alert" className="text-[13px] text-status-alarm">■ {describeApiError(remove.error)}</p>
          )}
        </div>
      )}
    </div>
  );
}

/** Where water is lost: stretches between bulk meters, largest difference first. */
export default function FlowZones({ networkId }: { networkId: number | null }) {
  const { data, isLoading, error } = useFlowZones(networkId);
  const { data: user } = useUsuarioActual();
  const canEdit = puede(user, EDITOR_ROLES);
  const [defining, setDefining] = useState(false);

  return (
    <section aria-label="Pérdidas por tramo" className="rounded-lg bg-surface-base px-4 py-3">
      <h3 className="font-bold">Pérdidas por tramo</h3>
      <p className="text-[13px] text-fg-muted">
        Lo que entra menos lo que sale y lo que se consume, en las últimas 24 horas. Entrada y salida son medidas; el
        consumo es una estimación del modelo
        {data?.consumption_simulated_at && ` (simulación hasta ${fmtDateTime(data.consumption_simulated_at)})`}.
      </p>
      {isLoading ? (
        <p className="py-3 text-fg-muted">Cargando los tramos…</p>
      ) : error ? (
        <p role="alert" className="py-3 text-status-alarm">■ {describeApiError(error)}</p>
      ) : !data?.zones.length ? (
        <p className="py-3 text-fg-muted">
          Sin tramos definidos. Con un macromedidor a la entrada y otro a la salida se sabe en qué tramo buscar la fuga.
        </p>
      ) : (
        <ol className="mt-2">
          {data.zones.map((zone) => {
            const { text, warning } = STATE[zone.state];
            const { loss_lps, loss_pct } = zone.last_24h;
            return (
              <li key={zone.id} className="border-t border-line">
                <details className="group">
                  <summary className="grid min-h-14 cursor-pointer list-none grid-cols-[1fr_auto_auto] items-center gap-3 py-2 focus-visible:ring-2 focus-visible:ring-fg">
                    <span>
                      <span className="block font-bold">{zone.name}</span>
                      <span className={`text-[13px] ${warning ? "font-bold text-status-warning" : "text-fg-muted"}`}>
                        {warning && <span aria-hidden>▲ </span>}
                        {text}
                      </span>
                      {zone.test_data && (
                        <span className="ml-2 rounded border border-line-strong px-1.5 text-[12px] text-fg-muted">
                          Datos de prueba
                        </span>
                      )}
                    </span>
                    {loss_lps != null && (
                      <span className="metric-value col-start-2 text-right">
                        <span className="block text-[18px] font-bold">{lps(loss_lps)}</span>
                        <span className="text-[13px] text-fg-muted">
                          {loss_pct == null ? "sin entrada de agua" : `${fmtNum(loss_pct, 1)} % de la entrada`}
                        </span>
                      </span>
                    )}
                    <ChevronDown
                      className="col-start-3 size-4 text-fg-muted transition-transform group-open:rotate-180 motion-reduce:transition-none"
                      aria-hidden
                    />
                  </summary>
                  <Detail key={zone.tolerance_pct} zone={zone} networkId={networkId} canEdit={canEdit} />
                </details>
              </li>
            );
          })}
        </ol>
      )}
      {canEdit &&
        !isLoading &&
        !error &&
        (defining ? (
          <FlowZoneForm key={networkId} networkId={networkId} onClose={() => setDefining(false)} />
        ) : (
          <button type="button" className={BUTTON} onClick={() => setDefining(true)}>
            Definir un tramo
          </button>
        ))}
    </section>
  );
}
