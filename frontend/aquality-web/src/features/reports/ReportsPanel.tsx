// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import ProgressBar from "@/components/status/ProgressBar";
import React, { useState } from "react";
import { FileDown, FileText } from "lucide-react";
import ModulePanel from "@/components/layout/ModulePanel";
import { useNetworks } from "@/hooks/useNetworks";
import { useReports, type Statistic, type ReportItem } from "@/hooks/useReports";
import { describeApiError } from "@/lib/api/errors";
import { fmtDateTime, fmtInt, fmtNum } from "@/lib/format";
import { useMapStore } from "@/store/mapStore";
import ErrorWithRetry from "@/components/ErrorWithRetry";
import { BusyInline } from "@/components/status/Busy";

const field =
  "h-11 w-full rounded-md border border-line-strong bg-surface-raised px-3 text-[15px] text-fg " +
  "focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-steel";
const primaryButton =
  "flex h-11 w-full items-center justify-center gap-2 rounded-md bg-fg font-bold text-surface-base " +
  "hover:bg-fg/90 disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-steel";

function Alert({ children }: { children: React.ReactNode }) {
  return (
    <p role="alert" className="rounded-md bg-status-alarm px-3 py-2 text-[15px] font-bold text-surface-base">
      ■ {children}
    </p>
  );
}

function Indicator({ name, s, unit, digits }: { name: string; s: Statistic | null; unit: string; digits: number }) {
  return (
    <div className="min-w-0">
      <dt className="text-[13px] text-fg-muted">{name}</dt>
      {s ? (
        <dd>
          <span className="metric-value text-[17px] font-bold">{fmtNum(s.mean, digits)}</span>{" "}
          <span className="text-[13px] text-fg-muted">{unit} prom.</span>
          <span className="block text-[13px] text-fg-subtle">
            {fmtInt(s.records)} registros · {fmtNum(s.minimum, digits)}–{fmtNum(s.maximum, digits)}
            {s.non_compliant_records != null && s.non_compliant_records > 0 && (
              <span className="font-semibold text-status-warning"> · ▲ {fmtInt(s.non_compliant_records)} no conformes</span>
            )}
          </span>
        </dd>
      ) : (
        <dd className="text-[15px] text-fg-subtle" data-testid="sin-datos">Sin datos en el periodo</dd>
      )}
    </div>
  );
}

function ReportRow({ r, download }: { r: ReportItem; download: (r: ReportItem) => Promise<string> }) {
  const [downloading, setDownloading] = useState(false);
  const [sha, setSha] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  return (
    <li className="flex flex-col gap-2 border-b border-line py-3" data-testid="reporte">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-semibold">
            Semana del {r.period_start} al {r.period_end}
          </p>
          <p className="text-[13px] text-fg-subtle">
            Generado {fmtDateTime(r.generated)} · {r.status === "bloqueado" ? "Bloqueado (inmutable)" : r.status}
            {r.signature && (
              <span data-testid="estado-firma-reporte">
                {" · "}{r.signature.status === "firmado" ? "Firmado" : <>▲ Pendiente de firma (<a href="/signatures" className="underline">firmar</a>)</>}
              </span>
            )}
          </p>
        </div>
        <button
          type="button"
          disabled={downloading}
          onClick={async () => {
            setDownloading(true);
            setError(null);
            try {
              setSha(await download(r));
            } catch (e) {
              setError(describeApiError(e));
            } finally {
              setDownloading(false);
            }
          }}
          className="flex h-11 shrink-0 items-center gap-2 rounded-md border border-line-strong px-3 font-semibold hover:bg-surface-raised disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-steel"
        >
          {downloading ? <BusyInline className="" /> : <FileDown className="h-4 w-4" aria-hidden />}
          PDF
        </button>
      </div>
      {r.indicators ? (
        <dl className="grid grid-cols-2 gap-3">
          <Indicator name="IANC" s={r.indicators.nrw_pct} unit="%" digits={1} />
          <Indicator name="Cloro residual" s={r.indicators.residual_chlorine_mg_l} unit="mg/L" digits={2} />
        </dl>
      ) : (
        <p className="text-[13px] text-fg-subtle">Reporte anterior a la Semana 4: los indicadores solo están en el PDF.</p>
      )}
      {r.sha256 && (
        <p className="break-all text-[13px] text-fg-subtle">
          SHA-256 <span className="font-mono">{r.sha256}</span>
          {sha && sha === r.sha256 && <span className="text-fg-muted"> · descarga verificada</span>}
        </p>
      )}
      {error && <Alert>{error}</Alert>}
    </li>
  );
}

export default function ReportsPanel() {
  const { data: networks, error: networksError, isLoading: loadingNetworks } = useNetworks();
  const globalSelection = useMapStore((s) => s.selectedNetworkId);
  const [networkId, setNetworkId] = useState<number | null>(null);
  const effectiveId = networkId ?? globalSelection;
  const network = (networks ?? []).find((r) => r.id === effectiveId) ?? null;
  const { reports, loading, historyError, status, generationError, refetch, generate, download, progress } = useReports(
    network?.code ?? null
  );
  const busy = status === "encolado" || status === "generando";

  return (
    <ModulePanel title="Reportes regulatorios" width={480}>
      <div className="flex flex-col gap-4 text-[15px]">
        <p className="text-[13px] text-fg-muted">
          Reporte semanal de IANC y calidad del agua en PDF, generado en el servidor solo con registros guardados; el IANC solo aparece si hay macromedición y facturación, porque el modelo no puede medir pérdidas. Cada
          reporte queda bloqueado con su huella SHA-256.
        </p>

        <div>
          <label htmlFor="rep-red" className="mb-1 block text-[13px] font-semibold text-fg-muted">
            Red hidráulica
          </label>
          <select
            id="rep-red"
            className={field}
            value={effectiveId ?? ""}
            onChange={(e) => setNetworkId(e.target.value ? Number(e.target.value) : null)}
            disabled={loadingNetworks}
          >
            <option value="">Elegir…</option>
            {(networks ?? []).map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
          </select>
        </div>
        {networksError != null && <Alert>{describeApiError(networksError)}</Alert>}

        <button type="button" className={primaryButton} disabled={!network || busy} onClick={generate}>
          <FileText className="h-4 w-4" aria-hidden />
          {busy ? "Generando en el servidor…" : "Generar reporte de los últimos 7 días"}
        </button>
        {busy && <ProgressBar title="Reporte semanal" progress={progress} />}
        {generationError && (
          <ErrorWithRetry
            title={refetch ? "No se pudo seguir la generación del reporte." : "No se generó el reporte."}
            detail={generationError}
            onRetry={refetch ?? (network ? generate : undefined)}
            buttonText={refetch ? "Volver a consultar" : "Reintentar"}
          />
        )}

        <section aria-label="Historial de reportes" className="flex flex-col">
          <h3 className="font-bold">Historial{network ? ` · ${network.name}` : ""}</h3>
          {!network ? (
            <p className="text-fg-muted">Elija una red hidráulica para ver sus reportes.</p>
          ) : loading ? (
            <p className="text-fg-muted">Cargando historial…</p>
          ) : historyError ? (
            <Alert>{historyError}</Alert>
          ) : reports.length === 0 ? (
            <p className="text-fg-muted" data-testid="reportes-vacio">
              Esta red aún no tiene reportes generados. El reporte usa el balance hídrico y los resultados de calidad
              del periodo; si no existen, lo indicará como &ldquo;sin datos&rdquo; en lugar de estimarlos.
            </p>
          ) : (
            <ul data-testid="lista-reportes">
              {reports.map((r) => (
                <ReportRow key={r.id} r={r} download={download} />
              ))}
            </ul>
          )}
        </section>
      </div>
    </ModulePanel>
  );
}
