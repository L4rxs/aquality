// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import type { Ejecucion, ExcepcionJustificada, ImpactoExistentes, UsuarioImpacto } from "@/hooks/useAuditoria";
import { useExcepcionJustificada } from "@/hooks/useAuditoria";
import { describeApiError } from "@/lib/api/errors";
import { fmtDateTime, fmtNum } from "@/lib/format";

// F24c (D-M2-5): impacto incremental del proyecto sobre los usuarios existentes y excepción
// justificada del ingeniero firmante. Criterio técnico del ingeniero civil revisor (ADR 0017).

const CLASE_TXT: Record<UsuarioImpacto["clase"], string> = {
  despreciable: "Despreciable",
  menor: "Menor",
  requiere_revision: "Requiere revisión",
  significativa: "Significativa",
};

const campo =
  "w-full rounded-md border border-line-strong bg-surface-raised px-3 py-2 text-[15px] text-fg " +
  "focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-steel";

/** Número con 2 decimales; sin dato, "—" (nunca un 0 inventado). */
const num = (v: number | null | undefined, d = 2) => (v == null ? "—" : fmtNum(v, d));
const pct = (f: number) => `${num(f * 100)} %`;

/** Tabla del impacto incremental: A, B, variación, clase, cruces e indicadores complementarios. */
export function ImpactoExistentesVista({ imp }: { imp: ImpactoExistentes }) {
  const c = imp.conteo_por_clase;
  return (
    <section aria-label="Impacto sobre usuarios existentes" data-testid="impacto-existentes" className="flex flex-col gap-2">
      <h3 className="font-bold">Impacto sobre usuarios existentes</h3>
      <p className="text-[13px] text-fg-muted">
        Hora de máxima demanda ({num(imp.hora, 0)} h): A sin el proyecto, B con él. Caídas: {c.despreciable} despreciables,{" "}
        {c.menor} menores, {c.requiere_revision} que requieren revisión y {c.significativa} significativas. Límite absoluto{" "}
        {num(imp.limite_absoluto_mca, 0)} mca.
      </p>
      <p className="text-[13px] text-fg-muted" data-testid="deficit-preexistente">
        Déficit preexistente (de la red existente, no del proyecto): {imp.deficit_preexistente.usuarios} usuarios,{" "}
        {pct(imp.deficit_preexistente.fraccion_area)} del área.
      </p>
      <table className="w-full text-left text-[13px]">
        <caption className="sr-only">Área bajo cada límite del art. 61, sin y con el proyecto</caption>
        <thead className="text-fg-muted">
          <tr>
            <th className="py-1 font-semibold">Bajo</th>
            <th className="py-1 font-semibold">Sin proyecto</th>
            <th className="py-1 font-semibold">Con proyecto</th>
            <th className="py-1 font-semibold">Aumento</th>
          </tr>
        </thead>
        <tbody>
          {imp.bandas.map((b) => (
            <tr key={b.limite} className="border-t border-line">
              <td className="py-1">{num(b.limite, 0)} mca</td>
              <td className="py-1 metric-value">{pct(b.fraccion_sin_proyecto)}</td>
              <td className="py-1 metric-value">{pct(b.fraccion_con_proyecto)}</td>
              <td className="py-1 metric-value">{pct(b.aumento_por_proyecto)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {imp.usuarios.length === 0 ? (
        <p className="text-[13px] text-fg-muted">Ningún usuario existente cruza un límite ni tiene una caída que requiera revisión.</p>
      ) : (
        <div className="max-h-64 overflow-auto rounded-md border border-line" tabIndex={0} aria-label="Usuarios existentes afectados">
          <table className="w-full text-left text-[13px]">
            <thead className="sticky top-0 bg-surface-base text-fg-muted">
              <tr>
                <th className="px-2 py-1 font-semibold">Usuario</th>
                <th className="px-2 py-1 font-semibold">A → B (mca)</th>
                <th className="px-2 py-1 font-semibold">Clase</th>
                <th className="px-2 py-1 font-semibold" title="Indicadores complementarios: no deciden el veredicto">Media / mín. A → B</th>
              </tr>
            </thead>
            <tbody>
              {imp.usuarios.map((u) => (
                <tr key={u.nudo} className="border-t border-line" data-testid={`impacto-${u.nudo}`}>
                  <td className="px-2 py-1">
                    <span className={u.resultado === "rechaza" ? "font-bold text-status-alarm" : "font-bold text-status-warning"} aria-hidden>
                      {u.resultado === "rechaza" ? "■ " : "▲ "}
                    </span>
                    <span className="font-mono">{u.nudo}</span>
                    {u.deficit_previo && <span className="block text-fg-subtle">déficit previo</span>}
                  </td>
                  <td className="px-2 py-1 metric-value">
                    {num(u.presion_a)} → {num(u.presion_b)}
                    <span className="block text-fg-subtle">{num(u.variacion_m)} m</span>
                  </td>
                  <td className="px-2 py-1">
                    {CLASE_TXT[u.clase]}
                    {u.cruza.length > 0 && <span className="block">cruza {u.cruza.map((x) => num(x, 0)).join(", ")}</span>}
                    <span className="block text-fg-subtle">{u.resultado === "rechaza" ? "Requiere corrección" : "Revisión técnica"}</span>
                  </td>
                  <td className="px-2 py-1 metric-value text-fg-muted">
                    {num(u.media_a)} → {num(u.media_b)}
                    <span className="block">{num(u.minimo_a)} → {num(u.minimo_b)}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="text-[13px] text-fg-subtle">{imp.interpretacion}</p>
    </section>
  );
}

/** Veredicto automático original y la excepción emitida. */
export function ExcepcionVista({ e }: { e: ExcepcionJustificada }) {
  return (
    <section aria-label="Excepción justificada" data-testid="excepcion-justificada" className="rounded-md border border-status-warning p-3 text-[13px]">
      <p className="font-bold text-status-warning">▲ Excepción justificada</p>
      <p>Veredicto automático: <b>Rechazado</b>. Emitida por {e.nombre} (matrícula {e.matricula}) el {fmtDateTime(e.emitida_en)}.</p>
      <p className="mt-1"><b>Justificación técnica:</b> {e.justificacion}</p>
      <p className="mt-1"><b>Medidas de mitigación:</b> {e.mitigacion}</p>
    </section>
  );
}

/** Formulario de la excepción: solo si lo único que rechaza son usuarios existentes y el dictamen no está firmado. */
export function FormularioExcepcion({ pid, run }: { pid: number; run: Ejecucion }) {
  const emitir = useExcepcionJustificada(pid, run.id);
  const [justificacion, setJustificacion] = useState("");
  const [mitigacion, setMitigacion] = useState("");
  const [password, setPassword] = useState("");
  const listo = justificacion.trim().length >= 20 && mitigacion.trim().length >= 20 && password.length > 0;
  return (
    <details data-testid="formulario-excepcion" className="rounded-md border border-line p-3">
      <summary className="cursor-pointer font-semibold">Emitir una excepción justificada (ingeniero firmante)</summary>
      <form
        className="mt-2 flex flex-col gap-2"
        onSubmit={(ev) => {
          ev.preventDefault();
          if (listo) emitir.mutate({ justificacion, mitigacion, password });
        }}
      >
        <p className="text-[13px] text-fg-muted">
          Solo para usuarios existentes llevados bajo el límite absoluto; nunca para un incumplimiento del propio proyecto. El
          dictamen conserva el veredicto automático y queda en la bitácora con su nombre y matrícula.
        </p>
        <label className="text-[13px] font-semibold text-fg-muted" htmlFor="exc-justificacion">Justificación técnica (obligatoria)</label>
        <textarea id="exc-justificacion" className={campo} rows={3} value={justificacion} onChange={(e) => setJustificacion(e.target.value)} />
        <label className="text-[13px] font-semibold text-fg-muted" htmlFor="exc-mitigacion">Medidas de mitigación (obligatorias)</label>
        <textarea id="exc-mitigacion" className={campo} rows={3} value={mitigacion} onChange={(e) => setMitigacion(e.target.value)} />
        <label className="text-[13px] font-semibold text-fg-muted" htmlFor="exc-password">Su contraseña</label>
        <input id="exc-password" type="password" autoComplete="current-password" className={`${campo} h-11`} value={password} onChange={(e) => setPassword(e.target.value)} />
        <button
          type="submit"
          disabled={!listo || emitir.isPending}
          className="flex h-11 items-center justify-center rounded-md border border-line-strong px-3 font-semibold hover:bg-surface-raised disabled:opacity-50"
        >
          Emitir excepción justificada
        </button>
        {emitir.error != null && (
          <p role="alert" className="rounded-md bg-status-alarm px-3 py-2 font-bold text-surface-base">■ {describeApiError(emitir.error)}</p>
        )}
      </form>
    </details>
  );
}
