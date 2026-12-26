// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import { AlertTriangle, CheckCircle2, Info, XCircle } from "lucide-react";
import type { PreliminaryReport } from "@/hooks/useNetworkImport";

const ELEMENT_LABELS: Record<string, string> = {
  junctions: "Nudos",
  reservoirs: "Embalses",
  tanks: "Tanques",
  pipes: "Tuberías",
  valves: "Válvulas",
  pumps: "Bombas",
  emitters: "Emisores",
  controls: "Controles",
  rules: "Reglas",
  patterns: "Patrones",
  curves: "Curvas",
};

const fmt = (n: number) => n.toLocaleString("es-CO");

function Row({ tag, value }: { tag: string; value: React.ReactNode }) {
  return (
    <div className="flex justify-between gap-3 text-sm">
      <span className="text-fg-muted">{tag}</span>
      <span className="text-fg text-right">{value}</span>
    </div>
  );
}

/** Preliminary report of an import: what the file brings and what the platform will do with it. */
export default function PreliminaryReportView({ report }: { report: PreliminaryReport }) {
  const { file, model, elements, diagnosis, test_simulation: test } = report;
  const valveTypes = (elements.valves_by_type ?? {}) as Record<string, number>;

  return (
    <div className="space-y-4" data-testid="informe-previo">
      <section className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="space-y-1.5 p-3 rounded-lg border border-fg/10 bg-surface-base/20">
          <h4 className="text-sm font-semibold text-fg mb-1">Archivo</h4>
          <Row tag="Nombre" value={file.name} />
          <Row tag="Tamaño" value={`${(file.bytes / 1024).toFixed(0)} KB · ${fmt(file.lines)} líneas`} />
          <Row tag="Codificación" value={<span title={file.encoding_detail}>{file.encoding}</span>} />
          <Row tag="Unidades de caudal" value={model.flow_units} />
          <Row tag="Fórmula de pérdidas" value={model.formula_name} />
          <Row tag="Duración / paso" value={`${model.times.duration} h / ${model.times.hydraulic_step} h`} />
          <Row tag="Calidad" value={model.quality.parameter} />
        </div>
        <div className="space-y-1.5 p-3 rounded-lg border border-fg/10 bg-surface-base/20">
          <h4 className="text-sm font-semibold text-fg mb-1">Elementos</h4>
          {Object.entries(ELEMENT_LABELS).map(([key, tag]) =>
            typeof elements[key] === "number" && (elements[key] as number) > 0 ? (
              <Row key={key} tag={tag} value={fmt(elements[key] as number)} />
            ) : null
          )}
          {Object.keys(valveTypes).length > 0 && (
            <Row
              tag="Tipos de válvula"
              value={Object.entries(valveTypes)
                .map(([t, n]) => `${t} ${n}`)
                .join(" · ")}
            />
          )}
          <Row
            tag="Sectores ([TAGS])"
            value={
              <span data-testid="sectores-detectados" title={report.sectors?.criterion}>
                {report.sectors ? (report.sectors.detected > 0 ? `${report.sectors.detected} · ${report.sectors.codes.slice(0, 8).join(", ")}` : "No declara") : "Sin datos"}
              </span>
            }
          />
        </div>
        {report.sectors && Object.keys(report.sectors.discarded_tags ?? {}).length > 0 && (
          <details className="mt-2 text-xs text-fg-muted" data-testid="etiquetas-descartadas">
            <summary className="cursor-pointer">
              {Object.keys(report.sectors.discarded_tags ?? {}).length} etiquetas de [TAGS] no se toman como sector
            </summary>
            <p className="mt-1">{report.sectors.criterion}</p>
            <ul className="mt-1 space-y-0.5">
              {Object.entries(report.sectors.discarded_tags ?? {}).map(([t, reason]) => (
                <li key={t}><span className="font-mono text-fg">{t}</span>: {reason}</li>
              ))}
            </ul>
          </details>
        )}
      </section>

      <section className="p-3 rounded-lg border border-fg/10 bg-surface-base/20 space-y-2">
        <h4 className="text-sm font-semibold text-fg">Diagnóstico topológico</h4>
        <p className={`flex items-center gap-2 text-sm ${test.ok ? "text-fg" : "text-status-alarm"}`}>
          {test.ok ? <CheckCircle2 className="h-4 w-4" /> : <XCircle className="h-4 w-4" />}
          Simulación de prueba: {test.message}
        </p>
        {diagnosis.problems.length === 0 ? (
          <p className="text-sm text-fg-muted">Sin problemas de topología.</p>
        ) : (
          <ul className="space-y-1">
            {diagnosis.problems.map((p) => (
              <li
                key={p.code}
                className={`flex items-start gap-2 text-sm ${
                  p.severity === "bloqueante" ? "text-status-alarm" : "text-fg-muted"
                }`}
              >
                {p.severity === "bloqueante" ? (
                  <XCircle className="h-4 w-4 mt-0.5 shrink-0" />
                ) : (
                  <AlertTriangle className="h-4 w-4 mt-0.5 shrink-0" />
                )}
                <span>
                  {p.message} ({fmt(p.total)}
                  {p.examples.length > 0 ? `: ${p.examples.join(", ")}${p.total > p.examples.length ? "…" : ""}` : ""})
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="p-3 rounded-lg border border-fg/10 bg-surface-base/20">
          <h4 className="text-sm font-semibold text-fg mb-1">Se respeta</h4>
          <ul className="list-disc pl-5 space-y-1 text-xs text-fg-muted">
            {report.honored.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
        </div>
        <div className="p-3 rounded-lg border border-fg/10 bg-surface-base/20">
          <h4 className="text-sm font-semibold text-fg mb-1 flex items-center gap-1.5">
            <Info className="h-4 w-4" /> No se usa o se aproxima
          </h4>
          {report.unsupported.length === 0 ? (
            <p className="text-xs text-fg-muted">Todo el contenido del archivo se usa.</p>
          ) : (
            <ul className="space-y-1 text-xs text-fg-muted">
              {report.unsupported.map((n) => (
                <li key={n.element + n.detail}>
                  <span className="font-semibold text-fg">{n.element}</span>: {n.detail} {n.effect}
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>
    </div>
  );
}
