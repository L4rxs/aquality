// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import ModulePanel from "@/components/layout/ModulePanel";
import { useNetworkNodes } from "@/hooks/useNetworkNodes";
import { can, useCurrentUser } from "@/hooks/useCurrentUser";
import {
  type PlanDetail,
  type Reason,
  type PlanPoint,
  type Suggestion,
  useAddPoint,
  useClosePlan,
  useRenewLink,
  useCreatePlan,
  useDownloadPdf,
  useEditPoint,
  usePlan,
  usePlans,
  useRemovePoint,
  useRevokeLink,
  useSimulatePlan,
  useSuggestions,
} from "@/hooks/useVisits";
import { describeApiError } from "@/lib/api/errors";
import { fmtDateTime, fmtInt, fmtNum, colombiaToday, isoFromColombiaLocal } from "@/lib/format";
import type { MapPoint } from "@/features/visits/VisitsMapOverlay";
import { VISIT_PANEL_WIDTH } from "@/features/visits/measures";
import ErrorWithRetry from "@/components/ErrorWithRetry";

const EDITOR_ROLES = ["admin", "ingeniero"];
const DEFAULT_SUGGESTED = 15;
const LEVEL: Record<number, string> = { 0: "N0", 1: "N1", 2: "N2", 3: "N3" };
const REASON_BY_TYPE: Record<string, string> = {
  confianza: "Confianza",
  auditoria: "Auditoría",
  alerta: "Alerta",
  cierre: "Cierre",
};

const field =
  "h-11 w-full rounded-md border border-line-strong bg-surface-raised px-3 text-[15px] text-fg " +
  "placeholder:text-fg-subtle focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-steel";
const tag = "mb-1 block text-[13px] font-semibold text-fg-muted";
const primaryButton =
  "flex h-11 items-center justify-center gap-2 rounded-md bg-fg px-4 font-bold text-surface-base hover:bg-fg/90 " +
  "disabled:opacity-60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-steel";
const secondaryButton =
  "flex h-11 items-center justify-center gap-2 rounded-md border border-line-strong px-4 font-semibold text-fg " +
  "hover:bg-surface-raised disabled:opacity-60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-steel";

const levelText = (n: number | null | undefined) => (n == null ? "Sin calcular" : LEVEL[n] ?? String(n));

/** Tomorrow at 9:00, Colombia time, for the visit field. */
function tomorrowNine(): string {
  return `${colombiaToday(new Date(Date.now() + 24 * 3600 * 1000))}T09:00`;
}

function Alarm({ children }: { children: React.ReactNode }) {
  return (
    <p role="alert" className="rounded-md bg-status-alarm px-3 py-2 text-[13px] font-bold text-surface-base">
      ■ {children}
    </p>
  );
}

function Loading({ text }: { text: string }) {
  return (
    <div className="py-2" aria-live="polite">
      <p className="text-[13px] text-fg-muted">{text}</p>
      <div className="mt-1.5 h-0.5 w-full overflow-hidden rounded bg-line">
        <div className="h-full w-1/3 animate-[barra-indeterminada_1.4s_ease-in-out_infinite] bg-fg-muted" />
      </div>
    </div>
  );
}

function Section({ title, children, testId }: { title: string; children: React.ReactNode; testId?: string }) {
  return (
    <section className="border-t border-line pt-3" data-testid={testId}>
      <h3 className="mb-2 text-[15px] font-bold">{title}</h3>
      {children}
    </section>
  );
}

function Reasons({ reasons }: { reasons: Reason[] }) {
  if (!reasons.length) return <span className="text-fg-subtle">Agregado a mano, sin evidencia previa</span>;
  return (
    <ul className="flex flex-col gap-0.5">
      {reasons.map((m, i) => (
        <li key={i} className="text-[13px] text-fg-muted">
          <span className="font-semibold text-fg">{REASON_BY_TYPE[m.type] ?? m.type}:</span> {m.text}
        </li>
      ))}
    </ul>
  );
}

/** Expected pressure with its band, or the honest reason why there is none. */
function ExpectedPressure({ p }: { p: PlanPoint }) {
  if (p.expected_pressure_mwc == null)
    return <span className="text-fg-muted" data-testid="sin-simulacion">Sin simulación para esa hora</span>;
  return (
    <span className="metric-value">
      {fmtNum(p.expected_pressure_mwc, 1)} mca
      <span className="block text-[13px] text-fg-muted">
        banda {fmtNum(p.band_min_mwc, 1)}–{fmtNum(p.band_max_mwc, 1)}
      </span>
    </span>
  );
}

// ─────────────────────────────── Nuevo plan ────────────────────────────────

function NewPlan({
  networkId,
  onCreated,
  onCancel,
  onPreview,
}: {
  networkId: number;
  onCreated: (id: number) => void;
  onCancel: () => void;
  onPreview: (points: MapPoint[] | null) => void;
}) {
  const sug = useSuggestions(networkId, true);
  const { data: nodes = [] } = useNetworkNodes(networkId);
  const create = useCreatePlan();
  const [name, setName] = useState("");
  const [date, setDate] = useState(tomorrowNine);
  const [notes, setNotes] = useState("");
  const [chosen, setChosen] = useState<string[] | null>(null);
  const [manual, setManual] = useState("");
  const [error, setError] = useState<string | null>(null);

  const list: Suggestion[] = useMemo(() => sug.data?.suggestions ?? [], [sug.data]);
  // By default the first suggestions are ticked
  const marked = chosen ?? list.slice(0, DEFAULT_SUGGESTED).map((s) => s.node_id);
  const manuales = marked.filter((n) => !list.some((s) => s.node_id === n));

  // Preview on the map: the suggestions, and the chosen ones (and those added by hand) with the
  // number they will have in the plan, the table and the PDF (the order of the list that is sent).
  const previousKey = `${list.map((s) => s.node_id).join(",")}|${marked.join(",")}|${nodes.length}`;
  useEffect(() => {
    const location = new Map(nodes.map((n) => [n.id, n]));
    const points: MapPoint[] = [
      ...marked.map((id, i) => {
        const s = list.find((x) => x.node_id === id);
        const n = location.get(id);
        return { node_id: id, number: i + 1, lat: s?.lat ?? n?.lat ?? null, lon: s?.lon ?? n?.lon ?? null };
      }),
      ...list
        .filter((s) => !marked.includes(s.node_id))
        .map((s) => ({ node_id: s.node_id, number: null, lat: s.lat, lon: s.lon })),
    ];
    onPreview(points);
    // Only when what is seen changes (the ticked ones are recomputed on each render)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [previousKey]);
  // On cancel or create, the preview disappears from the map
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => () => onPreview(null), []);

  const toggle = (id: string) =>
    setChosen(marked.includes(id) ? marked.filter((n) => n !== id) : [...marked, id]);

  const addManual = () => {
    const id = manual.trim();
    setError(null);
    if (!id) return;
    const node = nodes.find((n) => n.id === id);
    if (!node) return setError(`El nodo ${id} no existe en la red.`);
    if (node.type !== "junction") return setError("Solo se miden nudos de consumo (no tanques ni embalses).");
    if (!marked.includes(id)) setChosen([...marked, id]);
    setManual("");
  };

  const send = (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (name.trim().length < 3) return setError("Escriba un nombre para el plan (mínimo 3 caracteres).");
    if (!date) return setError("Indique la fecha y hora prevista de la visita.");
    if (marked.length === 0) return setError("Elija al menos un punto.");
    create.mutate(
      { network_id: networkId, name: name.trim(), visit_date: isoFromColombiaLocal(date), notes: notes.trim() || undefined, nodes: marked },
      { onSuccess: (d) => onCreated(d.id) }
    );
  };

  return (
    <form onSubmit={send} className="flex flex-col gap-3" aria-label="Nuevo plan de visita">
      <div className="grid gap-3 sm:grid-cols-[1fr_220px]">
        <div>
          <label htmlFor="plan-nombre" className={tag}>Nombre del plan</label>
          <input id="plan-nombre" className={field} value={name} onChange={(e) => setName(e.target.value)}
                 placeholder="p. ej. Campaña sector norte" />
        </div>
        <div>
          <label htmlFor="plan-fecha" className={tag}>Visita prevista (hora de Colombia)</label>
          <input id="plan-fecha" type="datetime-local" className={field} value={date} onChange={(e) => setDate(e.target.value)} />
        </div>
      </div>
      <div>
        <label htmlFor="plan-notas" className={tag}>Indicaciones para la cuadrilla (opcional)</label>
        <textarea id="plan-notas" rows={2} className={`${field} h-auto py-2`} value={notes} onChange={(e) => setNotes(e.target.value)} />
      </div>

      <Section title={`Puntos sugeridos (${fmtInt(marked.length)} elegidos)`} testId="sugerencias">
        {sug.data && <p className="mb-2 text-[13px] text-fg-muted">{sug.data.criterion}</p>}
        {sug.isLoading && <Loading text="Buscando qué medir…" />}
        {sug.error && <Alarm>{describeApiError(sug.error)}</Alarm>}
        {sug.data && list.length === 0 && (
          <p className="text-fg-muted">
            No hay evidencia para sugerir puntos en esta red (ningún nodo en N0/N1, sin hallazgos, alertas ni cierres
            recientes). Agregue los nodos a mano.
          </p>
        )}
        <ul className="flex max-h-[360px] flex-col divide-y divide-line overflow-y-auto">
          {list.map((s) => (
            <li key={s.node_id}>
              <label className="flex min-h-[44px] cursor-pointer items-start gap-3 py-2">
                <input type="checkbox" className="mt-1 h-5 w-5 accent-current" checked={marked.includes(s.node_id)}
                       onChange={() => toggle(s.node_id)} aria-label={`Incluir ${s.node_id}`} />
                {/* The same number it will have on the map, the table and the PDF */}
                <span className="metric-value mt-0.5 w-7 shrink-0 text-right text-fg-muted" data-testid="numero-previo">
                  {marked.includes(s.node_id) ? marked.indexOf(s.node_id) + 1 : ""}
                </span>
                <span className="min-w-0">
                  <span className="font-mono text-[15px]">{s.node_id}</span>
                  <span className="ml-2 text-[13px] text-fg-subtle">{levelText(s.level)}</span>
                  <Reasons reasons={s.reasons} />
                  {s.nearby && s.nearby.length > 0 && (
                    <span className="block text-[13px] text-fg-muted" data-testid="cercanos">
                      También cubre {s.nearby.map((c) => `${c.node_id} (${fmtInt(Math.round(c.distance_m))} m)`).join(", ")}
                    </span>
                  )}
                </span>
              </label>
            </li>
          ))}
        </ul>
        <div className="mt-2 flex gap-2">
          <input aria-label="Agregar nodo a mano" list="visitas-nodos" className={`${field} font-mono`} value={manual}
                 onChange={(e) => setManual(e.target.value)} placeholder="Agregar nodo a mano (ID)" />
          <datalist id="visitas-nodos">
            {nodes.filter((n) => n.type === "junction").map((n) => <option key={n.id} value={n.id} />)}
          </datalist>
          <button type="button" className={secondaryButton} onClick={addManual}>Agregar</button>
        </div>
        {manuales.length > 0 && (
          <p className="mt-2 text-[13px] text-fg-muted">
            Agregados a mano: <span className="font-mono">{manuales.join(", ")}</span>{" "}
            <button type="button" className="underline" onClick={() => setChosen(marked.filter((n) => !manuales.includes(n)))}>
              quitar
            </button>
          </p>
        )}
      </Section>

      {error && <Alarm>{error}</Alarm>}
      {create.error != null && <Alarm>{describeApiError(create.error)}</Alarm>}
      <div className="flex gap-2">
        <button type="submit" className={primaryButton} disabled={create.isPending}>
          Crear plan con {fmtInt(marked.length)} puntos
        </button>
        <button type="button" className={secondaryButton} onClick={onCancel}>Cancelar</button>
      </div>
    </form>
  );
}

// ─────────────────────────────── Detail ───────────────────────────────────

function PointRow({ p, editable, planId }: { p: PlanPoint; editable: boolean; planId: number }) {
  const edit = useEditPoint(planId);
  const remove = useRemovePoint(planId);
  const [access, setAccess] = useState(p.access ?? "");
  const [instr, setInstr] = useState(p.instrument);
  const uploaded = p.initial_level != null && p.current_level != null && p.current_level > p.initial_level;
  return (
    <tr className="border-t border-line align-top" data-testid="punto-plan">
      <td className="py-2 pr-2 metric-value">{p.number}</td>
      <td className="py-2 pr-2">
        <span className="font-mono">{p.node_id}</span>
        <span className="block font-mono text-[13px] text-fg-subtle">
          {p.lat != null && p.lon != null ? `${p.lat.toFixed(5)}, ${p.lon.toFixed(5)}` : "Sin ubicación"}
        </span>
      </td>
      <td className="py-2 pr-2"><ExpectedPressure p={p} /></td>
      <td className="py-2 pr-2">
        {editable ? (
          <div className="flex flex-col gap-1">
            <input aria-label={`Instrumento de ${p.node_id}`} className={`${field} h-9 text-[13px]`} value={instr}
                   onChange={(e) => setInstr(e.target.value)}
                   onBlur={() => instr !== p.instrument && edit.mutate({ id: p.id, instrument: instr })} />
            <input aria-label={`Acceso a ${p.node_id}`} className={`${field} h-9 text-[13px]`} value={access}
                   placeholder="Acceso (hidrante, acometida…)"
                   onChange={(e) => setAccess(e.target.value)}
                   onBlur={() => access !== (p.access ?? "") && edit.mutate({ id: p.id, access })} />
          </div>
        ) : (
          <span className="text-[13px]">
            {p.instrument}
            <span className="block text-fg-muted">{p.access ?? "Sin indicación de acceso"}</span>
          </span>
        )}
      </td>
      <td className="max-w-[240px] py-2 pr-2"><Reasons reasons={p.reasons} /></td>
      <td className="py-2 pr-2" data-testid="lectura-punto">
        {p.reading ? (
          <span className="metric-value">
            {fmtNum(p.reading.pressure_mwc, 1)} mca
            <span className="block text-[13px] text-fg-muted">{fmtDateTime(p.reading.measured_at)}</span>
          </span>
        ) : (
          <span className="text-fg-muted">Pendiente</span>
        )}
      </td>
      <td className="py-2 pr-2 whitespace-nowrap">
        {levelText(p.initial_level)} → <strong>{levelText(p.current_level)}</strong>
        {uploaded && <span className="sr-only"> (subió)</span>}
      </td>
      <td className="py-2">
        {editable && !p.reading && (
          <button type="button" className="h-11 rounded-md px-3 text-[13px] text-fg-muted hover:bg-surface-raised hover:text-fg"
                  onClick={() => {
                    // F24c: removing a point from the plan is confirmed (its order in the route is
                    // lost)
                    if (window.confirm(`¿Quitar ${p.node_id} del plan de visita?`)) remove.mutate(p.id);
                  }}
                  disabled={remove.isPending} aria-label={`Quitar ${p.node_id}`}>
            Quitar
          </button>
        )}
      </td>
    </tr>
  );
}

function Links({ plan, editable }: { plan: PlanDetail; editable: boolean }) {
  const create = useRenewLink(plan.id);
  const revoke = useRevokeLink(plan.id);
  const pdf = useDownloadPdf(plan.id);
  const [days, setDays] = useState("7");
  const [sheetLink, setSheetLink] = useState<{ url: string; isNew: boolean } | null>(null);
  const hasCurrent = plan.links.some((e) => e.is_current);
  const nDays = Math.min(90, Math.max(1, Number(days) || 7));
  const open = plan.status === "abierto";

  return (
    <Section title="Hoja imprimible y enlace para la cuadrilla" testId="enlaces">
      {editable && open ? (
        <>
          <div className="flex flex-wrap items-end gap-2">
            <div className="w-32">
              <label htmlFor="enlace-dias" className={tag}>Vigencia (días)</label>
              <input id="enlace-dias" inputMode="numeric" className={field} value={days} onChange={(e) => setDays(e.target.value)} />
            </div>
            <button type="button" className={primaryButton} disabled={pdf.isPending}
                    onClick={() =>
                      pdf.mutate(nDays, { onSuccess: (r) => r.link && setSheetLink({ url: r.link, isNew: r.isNew }) })
                    }>
              Imprimir hoja (PDF)
            </button>
            <button type="button" className={secondaryButton} disabled={create.isPending}
                    onClick={() => {
                      if (hasCurrent && !window.confirm(
                        "¿Generar un enlace nuevo? El enlace vigente queda revocado: las hojas ya impresas dejan de abrir el plan."
                      )) return;
                      create.mutate(nDays, { onSuccess: (e) => setSheetLink({ url: e.url, isNew: true }) });
                    }}>
              Generar enlace nuevo
            </button>
          </div>
          <p className="mt-1 text-[13px] text-fg-muted">
            El PDF lleva un QR al enlace vigente del plan; si no hay ninguno, crea uno con esta vigencia. Reimprimir
            no crea enlaces nuevos. «Generar enlace nuevo» revoca el anterior. El enlace solo muestra este plan, sin
            iniciar sesión, y todo queda en la bitácora de accesos.
          </p>
        </>
      ) : (
        <p className="text-[13px] text-fg-muted">
          {open ? "Solo ingeniero o admin generan la hoja y los enlaces." : "Plan cerrado: sus enlaces se revocaron al cerrarlo."}
        </p>
      )}
      {pdf.error != null && <Alarm>{describeApiError(pdf.error)}</Alarm>}
      {create.error != null && <Alarm>{describeApiError(create.error)}</Alarm>}
      {sheetLink && (
        <div className="mt-2 rounded-md border border-line-strong p-3" data-testid="enlace-nuevo">
          <p className="text-[13px] font-semibold">
            {sheetLink.isNew ? "Enlace nuevo del plan" : "Enlace vigente del plan (el mismo de la hoja anterior)"}
          </p>
          <div className="mt-1 flex gap-2">
            <input readOnly aria-label="Enlace del plan" className={`${field} font-mono text-[13px]`} value={sheetLink.url}
                   data-testid="enlace-url" onFocus={(e) => e.currentTarget.select()} />
            <button type="button" className={secondaryButton}
                    onClick={() => navigator.clipboard?.writeText(sheetLink.url).catch(() => undefined)}>
              Copiar
            </button>
          </div>
        </div>
      )}
      {plan.links.length > 0 && (
        <ul className="mt-2 flex flex-col divide-y divide-line text-[13px]">
          {plan.links.map((e) => (
            <li key={e.id} className="flex min-h-[44px] items-center justify-between gap-2 py-1">
              <span>
                Enlace {e.id} · creado {fmtDateTime(e.created_at)} por {e.created_by ?? "Sin datos"} ·{" "}
                {e.is_current ? `vence ${fmtDateTime(e.expires_at)}` : e.revoked_at ? `revocado ${fmtDateTime(e.revoked_at)}` : "vencido"}
                {" · "}
                {fmtInt(e.use_count)} {e.use_count === 1 ? "apertura" : "aperturas"}
              </span>
              {editable && e.is_current && (
                <button type="button" className={secondaryButton} onClick={() => revoke.mutate(e.id)} disabled={revoke.isPending}>
                  Revocar
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

function ShutdownSummaryView({ plan }: { plan: PlanDetail }) {
  const r = plan.closing_summary;
  if (!r) return null;
  return (
    <Section title="Resumen del cierre" testId="resumen-cierre">
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div><dt className="text-[13px] text-fg-muted">Cubiertos</dt><dd className="metric-value text-[26px] font-bold">{fmtInt(r.covered)} <span className="text-[15px] font-normal">de {fmtInt(r.points)}</span></dd></div>
        <div><dt className="text-[13px] text-fg-muted">Nodos que pasaron a N3</dt><dd className="metric-value text-[26px] font-bold" data-testid="nuevos-n3">{fmtInt(r.new_n3.length)}</dd></div>
        <div><dt className="text-[13px] text-fg-muted">Red en N3</dt><dd className="metric-value text-[19px] font-bold">{r.n3_percentage_before != null ? `${fmtNum(r.n3_percentage_before, 1)} %` : "Sin datos"} → {fmtNum(r.n3_percentage_after, 1)} %</dd></div>
        <div><dt className="text-[13px] text-fg-muted">MAE de las lecturas</dt><dd className="metric-value text-[19px] font-bold">{r.mae_mwc != null ? `${fmtNum(r.mae_mwc, 2)} mca` : "Sin datos"}</dd></div>
      </dl>
      {r.pending.length > 0 && (
        <p className="mt-2 font-bold text-status-warning">▲ Cerrado con {fmtInt(r.pending.length)} puntos sin lectura: <span className="font-mono font-normal">{r.pending.join(", ")}</span></p>
      )}
      {r.not_compared.length > 0 && (
        <p className="mt-1 text-status-warning">▲ Lecturas sin simulación de su hora (no suben a N3): <span className="font-mono">{r.not_compared.join(", ")}</span></p>
      )}
      <p className="mt-2 text-[13px] text-fg-muted">{r.note} Cerrado por {plan.closed_by ?? "Sin datos"} el {fmtDateTime(plan.closed_at)}.</p>
    </Section>
  );
}

function Detail({ planId, editable }: { planId: number; editable: boolean }) {
  const planQuery = usePlan(planId);
  const { data: plan, error, isLoading } = planQuery;
  const { data: nodes = [] } = useNetworkNodes(plan?.network.id ?? null);
  const simulate = useSimulatePlan(planId);
  const add = useAddPoint(planId);
  const close = useClosePlan(planId);
  const [manual, setManual] = useState("");
  const [confirming, setConfirming] = useState(false);

  if (isLoading) return <Loading text="Cargando el plan…" />;
  if (!plan) {
    return error ? (
      <ErrorWithRetry title="No se pudo abrir el plan." detail={planQuery.waitError} onRetry={planQuery.retry} />
    ) : null;
  }
  const open = plan.status === "abierto";
  const sim = plan.simulation;
  const inProgress = sim.status === "pendiente" || sim.status === "ejecutando";

  return (
    <div className="flex flex-col gap-3" data-testid="detalle-plan">
      <div>
        <h3 className="text-[17px] font-bold">{plan.name}</h3>
        <p className="text-[13px] text-fg-muted">
          Visita prevista {fmtDateTime(plan.visit_date)} · {fmtInt(plan.points.length)} puntos · creado por{" "}
          {plan.created_by ?? "Sin datos"} · <span data-testid="estado-plan">{open ? "Abierto" : "Cerrado"}</span>
        </p>
        {plan.notes && <p className="mt-1 text-[15px]">{plan.notes}</p>}
      </div>

      <div data-testid="estado-simulacion">
        {planQuery.waitError ? (
          <ErrorWithRetry
            title="No se pudo seguir la simulación del plan."
            detail={planQuery.waitError}
            onRetry={planQuery.retry}
            buttonText="Volver a consultar"
          />
        ) : inProgress ? (
          <Loading text={`Simulando el modelo activo a las ${String(sim.hour).padStart(2, "0")}:00 con su banda Monte Carlo…`} />
        ) : sim.is_current ? (
          <p className="text-[13px] text-fg-muted">
            Presión esperada: modelo activo a las {String(sim.hour).padStart(2, "0")}:00 (hora del patrón) y banda
            p05–p95 Monte Carlo a esa hora, calculada {fmtDateTime(sim.computed_at)}. Es una simulación, no una medición.
          </p>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            <p className="font-bold text-status-warning">▲ {sim.reason}</p>
            {editable && open && (
              <button type="button" className={secondaryButton} onClick={() => simulate.mutate()} disabled={simulate.isPending}>
                Simular de nuevo
              </button>
            )}
          </div>
        )}
      </div>

      <p className="text-[15px]" data-testid="cobertura">
        Cubiertos {fmtInt(plan.coverage.covered)} de {fmtInt(plan.coverage.total)} · pendientes{" "}
        {fmtInt(plan.coverage.pending)}
      </p>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[780px] text-left text-[15px]">
          <thead className="text-[13px] text-fg-muted">
            <tr>
              <th className="py-1.5 font-semibold">#</th>
              <th className="py-1.5 font-semibold">Nodo y coordenadas</th>
              <th className="py-1.5 font-semibold">Presión esperada</th>
              <th className="py-1.5 font-semibold">Instrumento y acceso</th>
              <th className="py-1.5 font-semibold">Por qué se mide</th>
              <th className="py-1.5 font-semibold">Lectura</th>
              <th className="py-1.5 font-semibold">Confianza</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {plan.points.map((p) => (
              <PointRow key={`${p.id}-${p.access}-${p.instrument}`} p={p} planId={plan.id} editable={editable && open} />
            ))}
          </tbody>
        </table>
      </div>

      {editable && open && (
        <div className="flex gap-2">
          <input aria-label="Agregar nodo al plan" list="plan-nodos" className={`${field} font-mono`} value={manual}
                 onChange={(e) => setManual(e.target.value)} placeholder="Agregar nodo a mano (ID)" />
          <datalist id="plan-nodos">
            {nodes.filter((n) => n.type === "junction" && !plan.points.some((p) => p.node_id === n.id))
              .map((n) => <option key={n.id} value={n.id} />)}
          </datalist>
          <button type="button" className={secondaryButton} disabled={!manual.trim() || add.isPending}
                  onClick={() => add.mutate({ node_id: manual.trim() }, { onSuccess: () => setManual("") })}>
            Agregar
          </button>
        </div>
      )}
      {add.error != null && <Alarm>{describeApiError(add.error)}</Alarm>}

      <Links plan={plan} editable={editable} />

      {open && (
        <Section title="Lecturas y cierre">
          <div className="flex flex-wrap gap-2">
            <Link href={`/field?network=${plan.network.id}&plan=${plan.id}`} className={secondaryButton} data-testid="ir-a-campo">
              Registrar lecturas en Campo
            </Link>
            {editable && !confirming && (
              <button type="button" className={primaryButton} disabled={close.isPending}
                      onClick={() => (plan.coverage.pending > 0 ? setConfirming(true) : close.mutate(false))}>
                Cerrar plan
              </button>
            )}
          </div>
          {confirming && (
            <div className="mt-2 rounded-md border border-status-warning p-3">
              <p className="font-bold text-status-warning">
                ▲ Quedan {fmtInt(plan.coverage.pending)} puntos sin lectura. Al cerrar, quedan como pendientes en el
                resumen y se revocan los enlaces.
              </p>
              <div className="mt-2 flex gap-2">
                <button type="button" className={primaryButton} onClick={() => close.mutate(true, { onSuccess: () => setConfirming(false) })}>
                  Cerrar con pendientes
                </button>
                <button type="button" className={secondaryButton} onClick={() => setConfirming(false)}>Cancelar</button>
              </div>
            </div>
          )}
          {close.error != null && <Alarm>{describeApiError(close.error)}</Alarm>}
        </Section>
      )}
      <ShutdownSummaryView plan={plan} />
    </div>
  );
}

// ─────────────────────────────── Panel ─────────────────────────────────────

export default function VisitsPanel({
  networkId,
  networkName,
  selection,
  onSelect,
  onPreview,
}: {
  networkId: number | null;
  networkName: string | null;
  selection: number | null;
  onSelect: (id: number | null) => void;
  /** Points of a new plan for the map, before creating it (`null` on leaving). */
  onPreview: (points: MapPoint[] | null) => void;
}) {
  const { data: user } = useCurrentUser();
  const editable = can(user, EDITOR_ROLES);
  const plans = usePlans(networkId);
  // The open form belongs to one network: when the network changes it closes
  const [creatingAt, setCreatingAt] = useState<number | null>(null);
  const creating = creatingAt != null && creatingAt === networkId;
  const setCreating = (si: boolean) => setCreatingAt(si ? networkId : null);

  return (
    <ModulePanel title="Visitas de campo" width={VISIT_PANEL_WIDTH}>
      <div className="flex flex-col gap-3 text-[15px]">
        <p className="text-[13px] text-fg-muted">
          Red: <span className="font-semibold text-fg">{networkName ?? "Sin red"}</span>. La oficina prepara la visita;
          la cuadrilla mide y la lectura se registra en el módulo Campo contra el plan.
        </p>
        {networkId == null ? (
          <Loading text="Cargando redes…" />
        ) : creating ? (
          <NewPlan networkId={networkId} onCancel={() => setCreating(false)} onPreview={onPreview}
                     onCreated={(id) => { setCreating(false); onSelect(id); }} />
        ) : (
          <>
            <div className="flex flex-wrap items-end gap-2">
              <div className="min-w-[260px] flex-1">
                <label htmlFor="plan-elegido" className={tag}>Plan de visita</label>
                <select id="plan-elegido" className={field} value={selection ?? ""}
                        onChange={(e) => onSelect(e.target.value ? Number(e.target.value) : null)}>
                  <option value="">{plans.data?.length ? "Elija un plan" : "Sin planes en esta red"}</option>
                  {(plans.data ?? []).map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} · {fmtDateTime(p.visit_date)} · {p.covered}/{p.points} · {p.status === "abierto" ? "abierto" : "cerrado"}
                    </option>
                  ))}
                </select>
              </div>
              {editable && (
                <button type="button" className={primaryButton} onClick={() => setCreating(true)}>Nuevo plan</button>
              )}
            </div>
            {plans.error != null && <Alarm>{describeApiError(plans.error)}</Alarm>}
            {selection != null && <Detail planId={selection} editable={editable} />}
          </>
        )}
      </div>
    </ModulePanel>
  );
}
