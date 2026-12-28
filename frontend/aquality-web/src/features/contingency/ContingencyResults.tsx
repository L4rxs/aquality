// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useId, useState } from "react";
import { Copy } from "lucide-react";
import { toast } from "sonner";
import { NO_DATA, fmtDateTime, fmtInt, fmtNum } from "@/lib/format";
import type { ContingencyResult, ContingencyTank, ElementType } from "@/hooks/useContingency";

const FAILED: Record<ElementType, [string, string]> = {
  pump: ["la bomba", "las bombas"],
  reservoir: ["la captación", "las captaciones"],
  tank: ["el tanque", "los tanques"],
  pipe: ["la tubería", "las tuberías"],
};
/** Nodes listed in the panel; the map shows them all. */
const LISTED = 100;

const m3 = (v: number | null | undefined) => (v == null ? NO_DATA : `${fmtNum(v, 0)} m³`);
const sectorName = (name: string | null) => name ?? "Sin sector asignado";

/** 2.91 → "2 h 55 min": an operator plans with hours and minutes. */
export function hoursAndMinutes(hours: number): string {
  const total = Math.round(hours * 60);
  const [h, min] = [Math.floor(total / 60), total % 60];
  return min === 0 ? `${h} h` : h === 0 ? `${min} min` : `${h} h ${min} min`;
}

function tankText(t: ContingencyTank, durationH: number): string {
  if (t.outcome === "failed") return "Fuera de servicio por la falla";
  if (t.outcome === "no_data") return NO_DATA;
  if (t.outcome === "empties" && t.reserve_h != null)
    return `Dura ${hoursAndMinutes(t.reserve_h)}: se vacía a las ${t.empty_at_clock}`;
  return `Alcanza para las ${durationH} h de la falla`;
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="border-t border-fg/10 pt-3">
      <h3 className="mb-2 text-[13px] font-bold text-fg">{title}</h3>
      {children}
    </section>
  );
}

/** Editable draft: a person completes it and publishes it; Aquality sends nothing. */
function Notice({ text }: { text: string }) {
  const [draft, setDraft] = useState(text);
  const hint = useId();
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(draft);
      toast.success("Aviso copiado");
    } catch {
      toast.error("El navegador no permitió copiar. Seleccione el texto y cópielo a mano.");
    }
  };
  return (
    <>
      <p id={hint} className="mb-2 text-xs text-fg-muted">
        Complete la fecha y el teléfono, revíselo y publíquelo usted. Aquality no envía mensajes.
      </p>
      <textarea
        aria-label="Aviso a usuarios"
        aria-describedby={hint}
        className="h-52 w-full resize-y rounded-lg border border-fg/10 bg-surface-base/60 p-3 text-xs leading-relaxed text-fg focus:outline-none focus-visible:ring-2 focus-visible:ring-fg"
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
      />
      <button
        type="button"
        onClick={() => void copy()}
        className="mt-2 flex min-h-11 w-full cursor-pointer items-center justify-center gap-2 rounded-lg border border-fg/20 text-xs font-bold text-fg hover:bg-fg/5"
      >
        <Copy className="size-3.5" aria-hidden />
        Copiar el aviso
      </button>
    </>
  );
}

export default function ContingencyResults({ result }: { result: ContingencyResult }) {
  const { failure, summary, model, confidence, restoration } = result;
  const several = failure.element_ids.length > 1;
  const out = result.nodes.filter((n) => n.state === "sin_servicio");
  const validated = confidence.levels.validado_campo ?? 0;

  return (
    <div className="flex flex-col gap-4" data-testid="contingency-result">
      <div>
        {summary.without_service > 0 ? (
          <p className="text-base font-bold leading-snug text-status-alarm">
            ■ {fmtInt(summary.without_service)} de {fmtInt(summary.nodes)} nudos se quedan sin agua, los primeros a las{" "}
            {summary.first_out_clock}
          </p>
        ) : (
          <p className="text-base font-bold leading-snug text-fg">Ningún nudo se queda sin agua por esta falla</p>
        )}
        <p className="mt-1 text-xs text-fg">
          Falla {FAILED[failure.element_type][several ? 1 : 0]} {failure.element_ids.join(", ")}, de{" "}
          {failure.start_clock} a {failure.end_clock}.
        </p>
        {result.min_pressure_mwc == null ? (
          <p className="mt-1 text-xs text-fg-muted">Presión baja: {NO_DATA} (la red no tiene población registrada).</p>
        ) : (
          summary.low_pressure > 0 && (
            <p className="mt-1 text-xs font-semibold text-status-warning">
              ▲ {fmtInt(summary.low_pressure)} {summary.low_pressure === 1 ? "nudo más queda" : "nudos más quedan"} con presión baja (mínima: {fmtNum(result.min_pressure_mwc, 0)} mca)
            </p>
          )
        )}
        {summary.already_without_service > 0 && (
          <p className="mt-1 text-xs text-fg-muted">
            {fmtInt(summary.already_without_service)} nudos ya estaban sin servicio en el modelo antes de la falla.
          </p>
        )}
        {failure.isolation_messages.map((m) => (
          <p key={m} className="mt-1 text-xs text-fg-muted">{m}</p>
        ))}
        <p className="mt-2 text-xs text-fg-muted" data-testid="contingency-source">
          Resultado simulado, no medido. Modelo {model.version == null ? "sin versión registrada" : `versión ${model.version}`},{" "}
          {fmtDateTime(model.simulated_at)}.{" "}
          {confidence.total === 0
            ? `Confianza del modelo: ${NO_DATA}.`
            : validated === 0
              ? "Ningún nudo está validado con mediciones de campo: tome las horas como una guía."
              : `${fmtInt(validated)} de ${fmtInt(confidence.total)} nudos validados con mediciones de campo.`}
        </p>
        {result.simulation.full_demand_pressure_mwc != null && (
          <p className="mt-1 text-xs text-fg-muted">
            Supuesto: el consumo es completo desde {fmtNum(result.simulation.full_demand_pressure_mwc, 0)} mca de presión y
            baja hasta cero sin presión.
          </p>
        )}
        {result.simulation.unconverged_hours.length > 0 && (
          <p className="mt-1 text-xs font-semibold text-status-warning">
            ▲ EPANET no logró un resultado estable en algunas horas ({result.simulation.unconverged_hours.slice(0, 6).join(", ")}).
          </p>
        )}
      </div>

      <Section title="Reserva de los tanques">
        {result.tanks.length === 0 ? (
          <p className="text-xs text-fg-muted">El modelo de esta red no tiene tanques: no hay reserva.</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {result.tanks.map((t) => (
              <li key={t.id} className="text-xs">
                <span className="font-semibold text-fg">{t.id}</span>
                <span className={t.outcome === "empties" ? "block text-status-warning" : "block text-fg-muted"}>
                  {t.outcome === "empties" && "▲ "}
                  {tankText(t, failure.duration_h)}
                </span>
                {t.usable_volume_m3 != null && (
                  <span className="block text-fg-muted">{m3(t.usable_volume_m3)} útiles al empezar la falla</span>
                )}
              </li>
            ))}
          </ul>
        )}
      </Section>

      {restoration.order.length > 0 && (
        <Section title="Orden para restablecer el servicio">
          <p className="mb-2 text-xs text-fg-muted">
            {!restoration.endorsed && <strong className="text-fg">Criterio propuesto, sin aval de un ingeniero. </strong>}
            {restoration.criterion}
          </p>
          <ol className="flex flex-col gap-2">
            {restoration.order.map((o) => {
              const s = result.sectors.find((x) => x.name === o.name);
              return (
                <li key={o.position} className="flex gap-3 text-xs">
                  <span className="metric-value w-4 shrink-0 text-right font-bold text-fg">{o.position}</span>
                  <span>
                    <span className="font-semibold text-fg">{sectorName(o.name)}</span>
                    <span className="block text-fg-muted">
                      Sin agua desde las {o.first_out_clock} · {m3(o.undelivered_m3)} sin entregar
                      {s && ` · ${fmtInt(s.nodes_without_service)} de ${fmtInt(s.nodes)} nudos`}
                    </span>
                  </span>
                </li>
              );
            })}
          </ol>
        </Section>
      )}

      {result.notice && (
        <Section title="Aviso a usuarios">
          <Notice key={`${model.simulated_at}`} text={result.notice} />
        </Section>
      )}

      {out.length > 0 && (
        <details className="border-t border-fg/10 pt-3 text-xs">
          <summary className="min-h-11 cursor-pointer content-center font-bold text-fg">
            Ver los {fmtInt(out.length)} nudos sin agua
          </summary>
          <ul className="flex flex-col gap-1.5">
            {out.slice(0, LISTED).map((n) => (
              <li key={n.id} className="flex justify-between gap-3">
                <span className="text-fg">{n.id}</span>
                <span className="text-fg-muted">
                  desde las {n.first_out_clock}, {fmtNum(n.hours_out, 1)} h
                </span>
              </li>
            ))}
          </ul>
          {out.length > LISTED && (
            <p className="mt-2 text-fg-muted">Se listan los primeros {LISTED}. El mapa los muestra todos.</p>
          )}
        </details>
      )}
    </div>
  );
}
