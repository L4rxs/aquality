// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import type { Execution, JustifiedException, ImpactOnExisting, ImpactUser } from "@/hooks/useAudits";
import { useJustifiedException } from "@/hooks/useAudits";
import { describeApiError } from "@/lib/api/errors";
import { fmtDateTime, fmtNum } from "@/lib/format";

// F24c (D-M2-5): impacto incremental del proyecto sobre los usuarios existentes y excepción
// justificada del ingeniero firmante. Criterio técnico del ingeniero civil revisor (ADR 0017).

const CLASS_TEXT: Record<ImpactUser["class"], string> = {
  despreciable: "Despreciable",
  menor: "Menor",
  requiere_revision: "Requiere revisión",
  significativa: "Significativa",
};

const field =
  "w-full rounded-md border border-line-strong bg-surface-raised px-3 py-2 text-[15px] text-fg " +
  "focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-steel";

/** Número con 2 decimales; sin dato, "—" (nunca un 0 inventado). */
const num = (v: number | null | undefined, d = 2) => (v == null ? "—" : fmtNum(v, d));
const pct = (f: number) => `${num(f * 100)} %`;

/** Cuántas filas del resto se muestran por página. */
export const REST_PER_PAGE = 50;

/**
 * F24d (D-M2b-3, ADR 0017): cruces de límite agrupados por límite (del absoluto al más alto),
 * completos aunque la caída sea despreciable, y el resto por caída. Se calcula desde `cruza`,
 * así que también sirve para los resultados de F24c. Un usuario que cruza dos límites aparece
 * en los dos grupos.
 */
export function groupImpact(imp: ImpactOnExisting): { groups: { limit: number; users: ImpactUser[] }[]; rest: ImpactUser[] } {
  const byDrop = (a: ImpactUser, b: ImpactUser) => a.variation_m - b.variation_m || a.junction.localeCompare(b.junction);
  const limits = [...new Set([...imp.limits_mwc, ...imp.users.flatMap((u) => u.crosses)])].sort((a, b) => a - b);
  const groups = limits
    .map((limit) => ({ limit, users: imp.users.filter((u) => u.crosses.includes(limit)).sort(byDrop) }))
    .filter((g) => g.users.length > 0);
  const rest = imp.users.filter((u) => u.crosses.length === 0).sort(byDrop);
  return { groups, rest };
}

/** Área nueva bajo el límite (el "aumento" del ADR 0017). */
const newArea = (b: ImpactOnExisting["bands"][number]) => b.fraction_added ?? b.increase_due_to_project;

function UsersTable({ users, tag, prefix }: { users: ImpactUser[]; tag: string; prefix: string }) {
  return (
    <div className="max-h-80 overflow-auto rounded-md border border-line" tabIndex={0} role="region" aria-label={tag}>
      <table className="w-full text-left text-[13px]">
        <caption className="sr-only">{tag}</caption>
        <thead className="sticky top-0 bg-surface-base text-fg-muted">
          <tr>
            <th className="px-2 py-1 font-semibold">Usuario</th>
            <th className="px-2 py-1 font-semibold">A → B (mca)</th>
            <th className="px-2 py-1 font-semibold">Clase</th>
            <th className="px-2 py-1 font-semibold" title="Indicadores complementarios: no deciden el veredicto">Media / mín. A → B</th>
          </tr>
        </thead>
        <tbody>
          {users.map((u) => (
            <tr key={u.junction} className="border-t border-line" data-testid={`impacto-${prefix}${u.junction}`}>
              <td className="px-2 py-1">
                <span className={u.result === "rechaza" ? "font-bold text-status-alarm" : "font-bold text-status-warning"} aria-hidden>
                  {u.result === "rechaza" ? "■ " : "▲ "}
                </span>
                <span className="font-mono">{u.junction}</span>
                {u.prior_deficit && <span className="block text-fg-subtle">déficit previo</span>}
              </td>
              <td className="px-2 py-1 metric-value">
                {num(u.pressure_a)} → {num(u.pressure_b)}
                <span className="block text-fg-subtle">{num(u.variation_m)} m</span>
              </td>
              <td className="px-2 py-1">
                {CLASS_TEXT[u.class]}
                {u.crosses.length > 0 && <span className="block">cruza {u.crosses.map((x) => num(x, 0)).join(", ")}</span>}
                <span className="block text-fg-subtle">{u.result === "rechaza" ? "Requiere corrección" : "Revisión técnica"}</span>
              </td>
              <td className="px-2 py-1 metric-value text-fg-muted">
                {num(u.mean_a)} → {num(u.mean_b)}
                <span className="block">{num(u.minimum_a)} → {num(u.minimum_b)}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const secondaryButtonSmall =
  "flex h-11 items-center justify-center rounded-md border border-line-strong px-3 text-[13px] font-semibold hover:bg-surface-raised";

/** Tabla del impacto incremental: A, B, variación, clase, cruces e indicadores complementarios. */
export function ImpactOnExistingView({ imp }: { imp: ImpactOnExisting }) {
  const c = imp.count_by_class;
  const { groups, rest } = groupImpact(imp);
  const [visible, setVisible] = useState(REST_PER_PAGE);
  const shown = rest.slice(0, visible);
  return (
    <section aria-label="Impacto sobre usuarios existentes" data-testid="impacto-existentes" className="flex flex-col gap-2">
      <h3 className="font-bold">Impacto sobre usuarios existentes</h3>
      <p className="text-[13px] text-fg-muted">
        Hora de máxima demanda ({num(imp.hour, 0)} h): A sin el proyecto, B con él. Caídas: {c.despreciable} despreciables,{" "}
        {c.menor} menores, {c.requiere_revision} que requieren revisión y {c.significativa} significativas. Límite absoluto{" "}
        {num(imp.absolute_limit_mwc, 0)} mca.
      </p>
      <p className="text-[13px] text-fg-muted" data-testid="deficit-preexistente">
        Déficit preexistente (de la red existente, no del proyecto): {imp.preexisting_deficit.users} usuarios,{" "}
        {pct(imp.preexisting_deficit.area_fraction)} del área.
      </p>
      <table className="w-full text-left text-[13px]" data-testid="impacto-bandas">
        <caption className="sr-only">Área bajo cada límite del art. 61, sin y con el proyecto</caption>
        <thead className="text-fg-muted">
          <tr>
            <th className="py-1 font-semibold">Bajo</th>
            <th className="py-1 font-semibold">Sin proyecto</th>
            <th className="py-1 font-semibold">Con proyecto</th>
            <th className="py-1 font-semibold" title="Área que estaba en o sobre el límite sin el proyecto y queda bajo él con el proyecto">
              Aumento (área nueva)
            </th>
            <th className="py-1 font-semibold" title="Con proyecto menos sin proyecto: descuenta a quienes suben">Variación neta</th>
          </tr>
        </thead>
        <tbody>
          {imp.bands.map((b) => (
            <tr key={b.limit} className="border-t border-line" data-testid={`banda-${b.limit}`}>
              <td className="py-1">{num(b.limit, 0)} mca</td>
              <td className="py-1 metric-value">{pct(b.fraction_without_project)}</td>
              <td className="py-1 metric-value">{pct(b.fraction_with_project)}</td>
              <td className="py-1 metric-value">
                {num(newArea(b) * 100, 3)} %<span className="block text-fg-subtle">{b.moved_by_project} usuarios</span>
              </td>
              <td className="py-1 metric-value">{num((b.fraction_with_project - b.fraction_without_project) * 100)} %</td>
            </tr>
          ))}
        </tbody>
      </table>
      {imp.users.length === 0 ? (
        <p className="text-[13px] text-fg-muted">Ningún usuario existente cruza un límite ni tiene una caída que requiera revisión.</p>
      ) : (
        <>
          {groups.map((g) => (
            <div key={g.limit} className="flex flex-col gap-1" data-testid={`cruzan-${g.limit}`}>
              <h4 className="text-[13px] font-bold">
                Cruzan {num(g.limit, 0)} mca: {g.users.length} usuarios <span className="font-normal text-fg-muted">(todos, sea cual sea la caída)</span>
              </h4>
              <UsersTable users={g.users} tag={`Usuarios existentes que cruzan ${num(g.limit, 0)} mca`} prefix={`${g.limit}-`} />
            </div>
          ))}
          {rest.length > 0 && (
            <div className="flex flex-col gap-1" data-testid="impacto-resto">
              <h4 className="text-[13px] font-bold">
                Resto con una caída que requiere revisión: {rest.length} usuarios{" "}
                <span className="font-normal text-fg-muted">(de mayor a menor caída)</span>
              </h4>
              <UsersTable users={shown} tag="Resto de usuarios existentes afectados" prefix="" />
              {rest.length > shown.length && (
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-[13px] text-fg-muted" data-testid="impacto-resto-conteo">
                    Se muestran {shown.length} de {rest.length}.
                  </span>
                  <button type="button" className={secondaryButtonSmall} onClick={() => setVisible((v) => v + REST_PER_PAGE)}>
                    Ver {Math.min(REST_PER_PAGE, rest.length - shown.length)} más
                  </button>
                  <button type="button" className={secondaryButtonSmall} onClick={() => setVisible(rest.length)}>
                    Ver todos ({rest.length})
                  </button>
                </div>
              )}
            </div>
          )}
        </>
      )}
      <p className="text-[13px] text-fg-subtle">{imp.interpretation}</p>
    </section>
  );
}

/** Veredicto automático original y la excepción emitida. */
export function ExceptionView({ e }: { e: JustifiedException }) {
  return (
    <section aria-label="Excepción justificada" data-testid="excepcion-justificada" className="rounded-md border border-status-warning p-3 text-[13px]">
      <p className="font-bold text-status-warning">▲ Excepción justificada</p>
      <p>Veredicto automático: <b>Rechazado</b>. Emitida por {e.name} (matrícula {e.license_number}) el {fmtDateTime(e.issued_at)}.</p>
      <p className="mt-1"><b>Justificación técnica:</b> {e.justification}</p>
      <p className="mt-1"><b>Medidas de mitigación:</b> {e.mitigation}</p>
    </section>
  );
}

/** Formulario de la excepción: solo si lo único que rechaza son usuarios existentes y el dictamen no está firmado. */
export function ExceptionForm({ pid, run }: { pid: number; run: Execution }) {
  const issue = useJustifiedException(pid, run.id);
  const [justification, setJustification] = useState("");
  const [mitigation, setMitigation] = useState("");
  const [password, setPassword] = useState("");
  const ready = justification.trim().length >= 20 && mitigation.trim().length >= 20 && password.length > 0;
  return (
    <details data-testid="formulario-excepcion" className="rounded-md border border-line p-3">
      <summary className="cursor-pointer font-semibold">Emitir una excepción justificada (ingeniero firmante)</summary>
      <form
        className="mt-2 flex flex-col gap-2"
        onSubmit={(ev) => {
          ev.preventDefault();
          if (ready) issue.mutate({ justification, mitigation, password });
        }}
      >
        <p className="text-[13px] text-fg-muted">
          Solo para usuarios existentes llevados bajo el límite absoluto; nunca para un incumplimiento del propio proyecto. El
          dictamen conserva el veredicto automático y queda en la bitácora con su nombre y matrícula.
        </p>
        <label className="text-[13px] font-semibold text-fg-muted" htmlFor="exc-justificacion">Justificación técnica (obligatoria)</label>
        <textarea id="exc-justificacion" className={field} rows={3} value={justification} onChange={(e) => setJustification(e.target.value)} />
        <label className="text-[13px] font-semibold text-fg-muted" htmlFor="exc-mitigacion">Medidas de mitigación (obligatorias)</label>
        <textarea id="exc-mitigacion" className={field} rows={3} value={mitigation} onChange={(e) => setMitigation(e.target.value)} />
        <label className="text-[13px] font-semibold text-fg-muted" htmlFor="exc-password">Su contraseña</label>
        <input id="exc-password" type="password" autoComplete="current-password" className={`${field} h-11`} value={password} onChange={(e) => setPassword(e.target.value)} />
        <button
          type="submit"
          disabled={!ready || issue.isPending}
          className="flex h-11 items-center justify-center rounded-md border border-line-strong px-3 font-semibold hover:bg-surface-raised disabled:opacity-50"
        >
          Emitir excepción justificada
        </button>
        {issue.error != null && (
          <p role="alert" className="rounded-md bg-status-alarm px-3 py-2 font-bold text-surface-base">■ {describeApiError(issue.error)}</p>
        )}
      </form>
    </details>
  );
}
