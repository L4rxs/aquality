// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import ReauthenticationField from "@/components/auth/ReauthenticationField";
import ProgressBar, { taskProgress } from "@/components/status/ProgressBar";
import React, { useEffect, useEffectEvent, useMemo, useState } from "react";
import { FileUp } from "lucide-react";
import { toast } from "sonner";
import ModulePanel from "@/components/layout/ModulePanel";
import {
  type CalibrationSummary,
  type CalibrationDetail,
  type CalibrationStatus,
  useApproveCalibration,
  useCalibrationDetail,
  useCalibrationHistory,
  useUploadCalibration,
  useCalibrationTask,
  useModelVersions,
} from "@/hooks/useCalibrations";
import { RoughnessProgress, RoughnessRequest, RoughnessResult } from "./RoughnessSection";
import { can, useCurrentUser } from "@/hooks/useCurrentUser";
import { describeApiError } from "@/lib/api/errors";
import ErrorWithRetry from "@/components/ErrorWithRetry";
import { fmtDateTime, fmtInt, fmtNum } from "@/lib/format";

const APPROVER_ROLES = ["admin", "ingeniero"];

const LABEL: Record<string, string> = {
  ejecutando: "En curso",
  pendiente_aprobacion: "Pendiente de aprobación",
  calibrado_solo_facturacion: "Solo facturación, sin validar",
  pechoso: "Rechazado por el criterio",
  aprobado: "Aprobado",
  error: "Error",
};

/** Status with double coding (DESIGN.md): ■ alarm, ▲ warning, normal without colour. */
function Status({ status }: { status: CalibrationStatus }) {
  const txt = LABEL[status] ?? status;
  if (status === "error" || status === "pechoso") return <span className="font-bold text-status-alarm">■ {txt}</span>;
  if (status === "calibrado_solo_facturacion") return <span className="font-bold text-status-warning">▲ {txt}</span>;
  return <span className="text-fg">{txt}</span>;
}

const fmtMwc = (v: number | null | undefined) => (v == null ? "Sin datos" : `${fmtNum(v, 2)} mca`);
const short = (sha: string | null | undefined) => (sha ? sha.slice(0, 12) : "Sin datos");

function Alarm({ children }: { children: React.ReactNode }) {
  return (
    <p role="alert" className="rounded-md bg-status-alarm px-3 py-2 text-[13px] font-bold text-surface-base">
      ■ {children}
    </p>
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

function Loading({ text }: { text: string }) {
  return (
    <div className="py-2" aria-live="polite">
      <p className="text-[13px] text-fg-muted">{text}</p>
      <div className="mt-1.5 h-0.5 w-full overflow-hidden rounded bg-line">
        <div className="barra-indeterminada h-full w-1/3 bg-fg-muted" />
      </div>
    </div>
  );
}

// ───────────────────────────── Upload CSV and follow the task ─────────────────────────────

function NewCalibration({ networkId, onFinished }: { networkId: number; onFinished: (id: number) => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [taskId, setTaskId] = useState<string | null>(null);
  const upload = useUploadCalibration(networkId);
  const task = useCalibrationTask(taskId);
  const dbStatus = task.data?.db_status ?? null;
  const result = task.data?.result ?? null;

  // An effect event: a new `onFinished` in each render must not announce the same end again (endless requests)
  const announce = useEffectEvent(onFinished);
  const finishedId = dbStatus === "COMPLETED" ? (result?.calibration_id ?? null) : null;
  useEffect(() => {
    if (finishedId != null) announce(finishedId);
  }, [finishedId]);

  const send = (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setTaskId(null);
    upload.mutate(file, {
      onSuccess: (d) => {
        setTaskId(d.task_id);
        toast.success(`CSV recibido: ${fmtInt(d.records)} registros. Calibración en curso.`);
      },
    });
  };

  const failure =
    dbStatus === "FAILED" || (dbStatus === "COMPLETED" && result?.status === "error")
      ? result?.message ?? task.data?.error ?? "La calibración terminó con error"
      : null;

  return (
    <Section title="Nueva calibración" testId="calibracion-nueva">
      <form onSubmit={send} className="flex flex-col gap-2">
        <p className="text-[13px] text-fg-muted">
          CSV de facturación (UTF-8, separador coma): <span className="font-mono">conexion_id, periodo_mes, periodo_ano,
          consumo_m3, latitud, longitud</span>. Solo escala las demandas de los nodos; no cambia la rugosidad de las tuberías.
          El modelo activo no cambia: se genera un candidato aparte.
        </p>
        <label className="flex min-h-11 cursor-pointer items-center gap-2 rounded-md border border-line-strong bg-surface-raised px-3 text-[15px] hover:bg-line focus-within:ring-2 focus-within:ring-steel">
          <FileUp className="h-4 w-4 shrink-0 text-fg-muted" aria-hidden />
          <span className="truncate">{file ? file.name : "Elegir archivo CSV…"}</span>
          <input
            type="file"
            accept=".csv,text/csv"
            className="sr-only"
            data-testid="calibracion-csv"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
        </label>
        <button
          type="submit"
          disabled={!file || upload.isPending}
          className="min-h-11 rounded-md bg-fg px-4 text-[15px] font-bold text-surface-base transition-colors hover:bg-fg/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-steel disabled:cursor-not-allowed disabled:opacity-50"
        >
          {upload.isPending ? "Subiendo…" : "Subir y calibrar"}
        </button>
      </form>
      {upload.isError && <div className="mt-2"><Alarm>No se pudo subir el CSV. {describeApiError(upload.error)}</Alarm></div>}
      {taskId && task.waitError && (
        <div className="mt-2">
          <ErrorWithRetry
            title="No se pudo seguir la calibración."
            detail={task.waitError}
            onRetry={task.retry}
            buttonText="Volver a consultar"
            track="La calibración puede seguir corriendo en el servidor; consultar de nuevo no la repite."
          />
        </div>
      )}
      {taskId && !task.waitError && !dbStatus && <Loading text="Calibración en cola…" />}
      {taskId && !task.waitError && dbStatus && !["COMPLETED", "FAILED"].includes(dbStatus) && (
        <div data-testid="calibracion-tarea">
          <div className="py-2">
            <ProgressBar title="Calibración" progress={taskProgress(task.data)} />
          </div>
        </div>
      )}
      {failure && <div className="mt-2"><Alarm>{failure}. Revise el CSV y que el worker de calibración esté activo.</Alarm></div>}
      {dbStatus === "COMPLETED" && result && result.status !== "error" && (
        <p className="mt-2 text-[13px] text-fg" data-testid="calibracion-tarea-fin">
          Calibración {result.calibration_id} terminada: <Status status={result.status} />. {result.message}
        </p>
      )}
    </Section>
  );
}

// ───────────────────────────── Comparison and approval ─────────────────────────────

function Approval({ d, networkId }: { d: CalibrationDetail; networkId: number }) {
  const [open, setOpen] = useState(false);
  const [phrase, setPhrase] = useState("");
  const [password, setPassword] = useState("");
  const approve = useApproveCalibration(networkId);
  const phraseOk = !d.requires_phrase || phrase.trim() === d.confirmation_phrase;

  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        data-testid="calibracion-aprobar"
        className="min-h-11 w-full rounded-md bg-fg px-4 text-[15px] font-bold text-surface-base hover:bg-fg/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-steel"
      >
        Aprobar candidato…
      </button>
    );
  }

  const close = () => {
    setOpen(false);
    setPhrase("");
    setPassword("");
  };
  const send = (e: React.FormEvent) => {
    e.preventDefault();
    if (!phraseOk || !password || approve.isPending) return;
    approve.mutate(
      { id: d.id, phrase: d.requires_phrase ? phrase.trim() : null, password },
      {
        onSuccess: () => {
          toast.success(`Calibración ${d.id} aprobada: es el nuevo modelo activo de ${d.network.name}.`);
          close();
        },
      }
    );
  };

  return (
    <form onSubmit={send} className="flex flex-col gap-2 rounded-lg border border-line-strong p-3" data-testid="calibracion-confirmacion" aria-label="Confirmar aprobación">
      <p className="text-[13px] text-fg">
        Al aprobar, el candidato <span className="font-mono">{short(d.model.candidate_sha256)}</span> reemplaza el modelo
        activo de <strong>{d.network.name}</strong> (<span className="font-mono">{short(d.model.active_sha256)}</span>), que
        queda respaldado.{" "}
        {d.type === "rugosidad"
          ? "Cambia la rugosidad de las tuberías de los grupos calibrados, sobre las demandas de la calibración de la que parte."
          : "Los nodos ajustados pasan a N2."}{" "}
        La red se vuelve a simular. Queda registrado con su usuario.
      </p>
      {d.requires_phrase && (
        <>
          <p className="text-[13px] font-bold text-status-warning">
            ▲ Este candidato no está validado contra mediciones de campo: solo se ajustó con facturación.
          </p>
          <label className="flex flex-col gap-1 text-[13px] text-fg-muted">
            Para aprobarlo de todas formas, escriba: <span className="font-bold text-fg">{d.confirmation_phrase}</span>
            <input
              value={phrase}
              onChange={(e) => setPhrase(e.target.value)}
              data-testid="calibracion-frase"
              autoComplete="off"
              className="min-h-11 rounded-md border border-line-strong bg-surface-raised px-3 text-[15px] text-fg focus:outline-none focus:ring-2 focus:ring-steel"
            />
          </label>
        </>
      )}
      <ReauthenticationField
        id={`clave-calibracion-${d.id}`}
        action="aprobar la calibración"
        value={password}
        onChange={setPassword}
        error={approve.error}
        testId="calibracion-password"
      />
      <div className="flex gap-2">
        <button
          type="button"
          onClick={() => {
            close();
            approve.reset();
          }}
          className="min-h-11 flex-1 rounded-md border border-line-strong px-3 text-[15px] hover:bg-surface-raised focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-steel"
        >
          Cancelar
        </button>
        <button
          type="submit"
          disabled={!phraseOk || !password || approve.isPending}
          data-testid="calibracion-confirmar"
          className="min-h-11 flex-[2] rounded-md bg-fg px-3 text-[15px] font-bold text-surface-base hover:bg-fg/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-steel disabled:cursor-not-allowed disabled:opacity-50"
        >
          {approve.isPending ? "Aprobando…" : "Aprobar y reemplazar el modelo activo"}
        </button>
      </div>
    </form>
  );
}

/** Demand calibration: error, factors and adjusted nodes. */
function DemandResult({ d }: { d: CalibrationDetail }) {
  const clamped = useMemo(() => d.nodes.filter((n) => n.was_clamped), [d]);
  const m = d.metrics;
  return (
    <>
      <dl className="mt-3 grid grid-cols-3 gap-3" data-testid="calibracion-mae">
        <div>
          <dt className="text-[13px] text-fg-muted">MAE activo</dt>
          <dd className="metric-value text-[19px] font-bold">{fmtMwc(m.mae_before_mwc)}</dd>
        </div>
        <div>
          <dt className="text-[13px] text-fg-muted">MAE candidato</dt>
          <dd className={`metric-value text-[19px] font-bold ${m.mae_after_mwc != null && m.mae_after_mwc >= m.mae_criterion_mwc ? "text-status-alarm" : ""}`}>
            {m.mae_after_mwc != null && m.mae_after_mwc >= m.mae_criterion_mwc ? "■ " : ""}
            {fmtMwc(m.mae_after_mwc)}
          </dd>
        </div>
        <div>
          <dt className="text-[13px] text-fg-muted">Lecturas</dt>
          <dd className="metric-value text-[19px] font-bold">{m.validated_pairs ? fmtInt(m.validated_pairs) : "Sin datos"}</dd>
        </div>
      </dl>
      <p className="mt-1 text-[13px] text-fg-subtle">
        MAE contra mediciones de presión reales de campo o telemetría (criterio: menos de {fmtNum(m.mae_criterion_mwc, 0)} mca y
        no empeorar el activo). Sin mediciones no hay MAE: se muestra «Sin datos».
      </p>
      {d.warning && <p className="mt-2 text-[13px] font-bold text-status-warning">▲ {d.warning}</p>}

      <dl className="mt-3 grid grid-cols-[1fr_auto] gap-x-3 gap-y-1 text-[13px]" data-testid="calibracion-factores">
        <dt className="text-fg-muted">Nodos ajustados</dt>
        <dd className="metric-value text-right">{fmtInt(d.factors.applied)}</dd>
        <dt className="text-fg-muted">Factor aplicado (mín.–máx.)</dt>
        <dd className="metric-value text-right">
          {d.factors.minimum == null ? "Sin datos" : `${fmtNum(d.factors.minimum, 2)}–${fmtNum(d.factors.maximum, 2)}`}
        </dd>
        <dt className="text-fg-muted">
          Limitados al rango {fmtNum(d.factors.range[0], 1)}–{fmtNum(d.factors.range[1], 1)}
        </dt>
        <dd className={`metric-value text-right ${d.factors.clamped ? "font-bold text-status-warning" : ""}`}>
          {d.factors.clamped == null ? "Sin datos" : `${d.factors.clamped ? "▲ " : ""}${fmtInt(d.factors.clamped)}`}
        </dd>
      </dl>
      {d.factors.without_clamp_data > 0 && (
        <p className="mt-1 text-[13px] text-fg-subtle">
          {fmtInt(d.factors.without_clamp_data)} nodos de una calibración anterior a F6: no se registró si su factor se limitó.
        </p>
      )}

      <div className="mt-3 max-h-56 overflow-y-auto rounded-md border border-line" data-testid="calibracion-nodos">
        <table className="w-full border-collapse text-[13px] tabular-nums">
          <thead className="sticky top-0 bg-surface-card text-fg-muted">
            <tr className="border-b border-line">
              <th className="px-2 py-1.5 text-left font-semibold">Nodo</th>
              <th className="px-2 py-1.5 text-right font-semibold">Antes L/s</th>
              <th className="px-2 py-1.5 text-right font-semibold">Después L/s</th>
              <th className="px-2 py-1.5 text-right font-semibold">Factor</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {d.nodes.map((n) => (
              <tr key={n.node_id}>
                <td className="px-2 py-1.5 font-mono break-all">{n.node_id}</td>
                <td className="px-2 py-1.5 text-right">{fmtNum(n.demand_before_lps, 3)}</td>
                <td className="px-2 py-1.5 text-right">{fmtNum(n.demand_after_lps, 3)}</td>
                <td className="px-2 py-1.5 text-right whitespace-nowrap" title={n.computed_factor != null ? `Calculado: ${fmtNum(n.computed_factor, 2)}` : undefined}>
                  {n.was_clamped ? <span className="font-bold text-status-warning">▲ </span> : null}
                  {n.applied_factor == null ? "Sin datos" : fmtNum(n.applied_factor, 2)}
                </td>
              </tr>
            ))}
            {d.nodes.length === 0 && (
              <tr><td colSpan={4} className="px-2 py-2 text-fg-muted">Ningún nodo ajustado.</td></tr>
            )}
          </tbody>
        </table>
      </div>
      <p className="mt-1 text-[13px] text-fg-subtle">
        En el mapa: nodos ajustados con anillo claro; ▲ factor limitado ({fmtInt(clamped.length)}).
        {d.nodes_without_location > 0 ? ` ${fmtInt(d.nodes_without_location)} sin ubicación en la base.` : ""}
      </p>
    </>
  );
}

function Comparison({
  id,
  networkId,
  canApprove,
  onFinished,
}: {
  id: number;
  networkId: number;
  canApprove: boolean;
  onFinished: (id: number) => void;
}) {
  const { data: d, isLoading, isError, error, refetch } = useCalibrationDetail(id);
  const onRoughnessFinished = React.useCallback(() => {
    void refetch();
    onFinished(id);
  }, [refetch, onFinished, id]);

  if (isLoading) return <Loading text="Cargando la comparación…" />;
  if (isError || !d) return <Alarm>No se pudo leer la calibración {id}. {describeApiError(error)}</Alarm>;

  return (
    <Section title={`Calibración ${d.id}: candidato frente al modelo activo`} testId="calibracion-comparacion">
      <p className="text-[13px]">
        <Status status={d.status} /> <span className="text-fg-muted">· periodo {d.period} · {fmtDateTime(d.executed_at)}
        {d.executed_by_user ? ` · ${d.executed_by_user}` : ""}</span>
      </p>
      {d.message && <p className="mt-1 text-[13px] text-fg-muted">{d.message}</p>}

      {d.type === "rugosidad" ? (
        <>
          <p className="mt-1 text-[13px] text-fg-muted">
            Rugosidad por grupos de tuberías, sobre las demandas de la calibración {d.base_calibration_id}.
          </p>
      {d.warning && <p className="mt-2 text-[13px] font-bold text-status-warning">▲ {d.warning}</p>}
          {d.status === "ejecutando" && d.task_id ? (
            <RoughnessProgress taskId={d.task_id} onFinished={onRoughnessFinished} />
          ) : (
            <RoughnessResult id={d.id} />
          )}
        </>
      ) : (
        <DemandResult d={d} />
      )}

      <div className="mt-3 flex flex-col gap-2">
        {d.model.is_obsolete && (
          <Alarm>El modelo activo cambió después de generar este candidato: no se puede aprobar. Calibre de nuevo.</Alarm>
        )}
        {!d.model.candidate_exists && !["aprobado", "ejecutando", "error"].includes(d.status) && (
          <Alarm>El archivo del candidato ya no existe en el servidor.</Alarm>
        )}
        {d.status === "aprobado" && (
          <p className="text-[13px] text-fg">
            Aprobada por {d.approved_by_user ?? "Sin datos"} el {fmtDateTime(d.approved_at)}. Modelo resultante{" "}
            <span className="font-mono">{short(d.model.approved_sha256)}</span>.
          </p>
        )}
        {d.can_approve && canApprove && <Approval key={d.id} d={d} networkId={networkId} />}
        {d.can_approve && !canApprove && (
          <p className="text-[13px] text-fg-muted">Solo los roles admin e ingeniero pueden aprobar un candidato.</p>
        )}
      </div>
      {d.type !== "rugosidad" && d.status !== "ejecutando" && (
        <RoughnessRequest d={d} networkId={networkId} canEdit={canApprove} onRequested={onFinished} />
      )}
    </Section>
  );
}

// ───────────────────────────── History and versions ─────────────────────────────

function History({
  rows,
  selection,
  onChoose,
}: {
  rows: CalibrationSummary[];
  selection: number | null;
  onChoose: (id: number) => void;
}) {
  if (rows.length === 0) {
    return (
      <p className="text-[13px] text-fg-muted">
        Esta red aún no tiene calibraciones. Suba el CSV de facturación del último periodo para generar el primer candidato.
      </p>
    );
  }
  return (
    <ul className="flex max-h-72 flex-col gap-1 overflow-y-auto scrollbar-thin" data-testid="calibracion-historial">
      {rows.map((c) => (
        <li key={c.id}>
          <button
            type="button"
            onClick={() => onChoose(c.id)}
            aria-pressed={selection === c.id}
            className={`flex min-h-11 w-full items-center justify-between gap-2 rounded-md border px-2.5 py-1.5 text-left text-[13px] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-steel ${
              selection === c.id ? "border-line-strong bg-surface-raised" : "border-line hover:border-line-strong"
            }`}
          >
            <span className="flex min-w-0 flex-col">
              <span className="font-bold">
                Calibración {c.id} · {c.type === "rugosidad" ? "rugosidad" : "demanda"} · periodo {c.period}
              </span>
              <span className="truncate text-fg-muted">
                {fmtDateTime(c.date)} ·{" "}
                {c.type === "rugosidad"
                  ? `sobre la ${c.base_calibration_id}`
                  : c.adjusted_nodes == null
                    ? "Sin datos"
                    : `${fmtInt(c.adjusted_nodes)} nodos`}{" "}
                · MAE{" "}
                {c.mae_after == null ? "Sin datos" : `${fmtNum(c.mae_after, 2)} mca`}
              </span>
            </span>
            <span className="shrink-0 text-right"><Status status={c.status} /></span>
          </button>
        </li>
      ))}
    </ul>
  );
}

export function ModelVersions({ networkId }: { networkId: number }) {
  const { data, isLoading, isError, error } = useModelVersions(networkId);
  if (isLoading) return <Loading text="Cargando versiones del modelo…" />;
  if (isError || !data) return <Alarm>No se pudieron leer las versiones. {describeApiError(error)}</Alarm>;
  return (
    <div data-testid="calibracion-versiones">
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-[13px]">
        <dt className="text-fg-muted">Modelo activo</dt>
        <dd className="font-mono" title={data.active_model?.sha256}>{data.active_model ? short(data.active_model.sha256) : "Sin modelo"}</dd>
        <dt className="text-fg-muted">Desde</dt>
        <dd>
          {data.active_since_calibration
            ? `Calibración ${data.active_since_calibration}`
            : "Importación del modelo (sin calibración aprobada)"}
          {data.active_model ? ` · archivo del ${fmtDateTime(data.active_model.modified_at)}` : ""}
        </dd>
      </dl>
      {data.versions.length > 0 ? (
        <ol className="mt-2 flex flex-col gap-1 text-[13px]">
          {data.versions.map((v) => (
            <li key={v.calibration_id} className="rounded-md border border-line px-2.5 py-1.5">
              <span className="font-bold">
                Calibración {v.calibration_id} · {v.type === "rugosidad" ? "rugosidad" : "demanda"}
              </span>
              {v.is_active ? <span className="text-fg-muted"> · activa</span> : null}
              <span className="block text-fg-muted">
                {fmtDateTime(v.approved_at)} · {v.approved_by ?? "Sin datos"} ·{" "}
                {v.field_validated ? "validada en campo" : "sin validación de campo (confirmada por escrito)"}
              </span>
              <span className="block font-mono text-fg-subtle">
                {short(v.previous_sha256)} → {short(v.sha256)}
              </span>
            </li>
          ))}
        </ol>
      ) : (
        <p className="mt-2 text-[13px] text-fg-muted">Ninguna calibración aprobada todavía en esta red.</p>
      )}
      <p className="mt-2 text-[13px] text-fg-subtle">{data.note}</p>
    </div>
  );
}

// ───────────────────────────── Panel ─────────────────────────────

export default function CalibrationPanel({
  networkId,
  networkName,
  selection,
  onSelect,
}: {
  networkId: number | null;
  networkName: string | null;
  selection: number | null;
  onSelect: (id: number | null) => void;
}) {
  const { data: user } = useCurrentUser();
  const history = useCalibrationHistory(networkId);
  const canEdit = can(user, APPROVER_ROLES);
  const rows = useMemo(() => history.data?.calibrations ?? [], [history.data]);

  // On open, the most recent calibration of the network
  useEffect(() => {
    if (selection == null && rows.length > 0) onSelect(rows[0].id);
  }, [selection, rows, onSelect]);

  const { refetch: refetchHistory } = history;
  const onFinish = React.useCallback(
    (id: number) => {
      void refetchHistory();
      onSelect(id);
    },
    [refetchHistory, onSelect]
  );

  return (
    <ModulePanel title="Calibración del modelo" width={460}>
      <div className="flex h-full flex-col gap-3 overflow-y-auto pb-4 text-[15px] scrollbar-thin" data-testid="calibracion-panel">
        <p className="text-[13px] text-fg-muted" data-testid="calibracion-red">
          Red: <span className="font-bold text-fg">{networkName ?? "Sin red seleccionada"}</span>
        </p>
        {networkId == null ? (
          <p className="text-[13px] text-fg-muted">Elija una red en la barra superior.</p>
        ) : (
          <>
            {canEdit && <NewCalibration key={networkId} networkId={networkId} onFinished={onFinish} />}
            <Section title="Calibraciones de la red">
              {history.isLoading ? (
                <Loading text="Cargando el historial…" />
              ) : history.isError ? (
                <Alarm>No se pudo leer el historial. {describeApiError(history.error)}</Alarm>
              ) : (
                <History rows={rows} selection={selection} onChoose={onSelect} />
              )}
            </Section>
            {selection != null && <Comparison key={selection} id={selection} networkId={networkId} canApprove={canEdit} onFinished={onFinish} />}
            <Section title="Versiones del modelo activo">
              <ModelVersions networkId={networkId} />
            </Section>
          </>
        )}
      </div>
    </ModulePanel>
  );
}
