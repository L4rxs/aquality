// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useEffect, useEffectEvent } from "react";
import { toast } from "sonner";
import ErrorWithRetry from "@/components/ErrorWithRetry";
import ProgressBar, { taskProgress } from "@/components/status/ProgressBar";
import {
  type CalibrationDetail,
  type RoughnessGroup,
  type RoughnessGroups,
  useCalibrationTask,
  useRequestRoughness,
  useRoughnessGroups,
} from "@/hooks/useCalibrations";
import { describeApiError } from "@/lib/api/errors";
import { fmtInt, fmtNum, NO_DATA } from "@/lib/format";
import { TIMEOUTS_MS } from "@/lib/tasks/wait";

const mwc = (v: number | null | undefined) => (v == null ? NO_DATA : `${fmtNum(v, 2)} mca`);
const factor = (v: number) => fmtNum(v, 2);

/** On a demand calibration: what it did not touch, and the button that calibrates the roughness on it. */
export function RoughnessRequest({
  d,
  networkId,
  canEdit,
  onRequested,
}: {
  d: CalibrationDetail;
  networkId: number;
  canEdit: boolean;
  onRequested: (id: number) => void;
}) {
  const request = useRequestRoughness(networkId);
  return (
    <section className="mt-3 border-t border-line pt-3" data-testid="rugosidad-solicitud">
      <h4 className="text-[13px] font-bold">Rugosidad de las tuberías</h4>
      <p className="mt-1 text-[13px] text-fg-muted">
        Esta calibración solo escaló las demandas con la facturación: no cambió la rugosidad de ninguna tubería. Calibrar
        la rugosidad crea otra calibración a partir de esta, con las presiones medidas en los últimos 30 días.
      </p>
      {!d.can_calibrate_roughness ? (
        <p className="mt-2 text-[13px] text-fg-muted" data-testid="rugosidad-no-disponible">
          No se puede calibrar la rugosidad sobre esta. {d.roughness_message}.
        </p>
      ) : canEdit ? (
        <button
          type="button"
          disabled={request.isPending}
          onClick={() =>
            request.mutate(d.id, {
              onSuccess: (r) => {
                toast.success(`Calibración de rugosidad ${r.calibration_id} en curso.`);
                onRequested(r.calibration_id);
              },
            })
          }
          data-testid="rugosidad-calibrar"
          className="mt-2 min-h-11 w-full rounded-md border border-line-strong px-4 text-[15px] font-bold transition-colors hover:bg-surface-raised focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-steel disabled:cursor-not-allowed disabled:opacity-50"
        >
          {request.isPending ? "Enviando…" : "Calibrar la rugosidad"}
        </button>
      ) : (
        <p className="mt-2 text-[13px] text-fg-muted">Solo los roles admin e ingeniero pueden calibrar la rugosidad.</p>
      )}
      {request.isError && (
        <p role="alert" className="mt-2 text-[13px] font-bold text-status-alarm">
          ■ No se pudo iniciar. {describeApiError(request.error)}
        </p>
      )}
    </section>
  );
}

/** Follows the task of a running calibration, also after closing and opening the screen. */
export function RoughnessProgress({ taskId, onFinished }: { taskId: string; onFinished: () => void }) {
  const task = useCalibrationTask(taskId, TIMEOUTS_MS.roughness);
  const status = task.data?.db_status;
  // An effect event: a new `onFinished` in each render must not announce the same end again (endless requests)
  const announce = useEffectEvent(onFinished);
  const finished = status === "COMPLETED" || status === "FAILED";
  useEffect(() => {
    if (finished) announce();
  }, [finished]);

  if (task.waitError) {
    return (
      <ErrorWithRetry
        title="No se pudo seguir la calibración de rugosidad."
        detail={task.waitError}
        onRetry={task.retry}
        buttonText="Volver a consultar"
        track="La calibración puede seguir corriendo en el servidor; consultar de nuevo no la repite."
      />
    );
  }
  return (
    <div className="py-2" data-testid="rugosidad-progreso">
      <ProgressBar title="Calibración de la rugosidad" progress={taskProgress(task.data)} />
      <p className="mt-1 text-[13px] text-fg-muted">Puede tardar varios minutos. Si cierra esta pantalla, sigue en el servidor.</p>
    </div>
  );
}

function ErrorsTable({ data }: { data: RoughnessGroups }) {
  const { fit, holdout } = data;
  if (!fit || !holdout) return null;
  const rows = [
    ["Modelo activo", "active_mae_mwc"],
    ["Candidato de demanda", "demand_mae_mwc"],
    ["Candidato de rugosidad", "roughness_mae_mwc"],
  ] as const;
  return (
    <table className="mt-3 w-full border-collapse text-[13px] tabular-nums" data-testid="rugosidad-errores">
      <caption className="mb-1 text-left text-[13px] font-bold">Error medio de presión de cada modelo</caption>
      <thead className="text-fg-muted">
        <tr className="border-b border-line align-bottom">
          <th scope="col" className="py-1.5 pr-2 text-left font-semibold">Modelo</th>
          <th scope="col" className="px-2 py-1.5 text-right font-semibold">
            Reservadas<span className="block font-normal">{fmtInt(holdout.points)} puntos</span>
          </th>
          <th scope="col" className="py-1.5 pl-2 text-right font-semibold">
            Ajuste<span className="block font-normal">{fmtInt(fit.points)} puntos</span>
          </th>
        </tr>
      </thead>
      <tbody className="divide-y divide-line">
        {rows.map(([label, key]) => (
          <tr key={key}>
            <th scope="row" className="py-1.5 pr-2 text-left font-normal">{label}</th>
            <td className="px-2 py-1.5 text-right font-bold whitespace-nowrap">{mwc(holdout[key])}</td>
            <td className="py-1.5 pl-2 text-right whitespace-nowrap text-fg-muted">{mwc(fit[key])}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function GroupRow({ group }: { group: RoughnessGroup }) {
  return (
    <tr>
      <th scope="row" className="px-2 py-1.5 text-left font-normal">
        {group.name}
        <span className="block text-fg-muted">
          {fmtInt(group.pipe_count)} {group.pipe_count === 1 ? "tubería" : "tuberías"} · {fmtNum(group.length_m / 1000, 1)} km
        </span>
        {group.note && (
          <span className={`block ${group.is_at_limit ? "font-bold text-status-warning" : "text-fg-muted"}`}>
            {group.is_at_limit ? "▲ " : ""}
            {group.note}
          </span>
        )}
      </th>
      <td className="px-2 py-1.5 text-right align-top whitespace-nowrap">
        {group.sensitivity_mwc == null ? NO_DATA : `${fmtNum(group.sensitivity_mwc, 2)} mca`}
      </td>
      <td className="px-2 py-1.5 text-right align-top">
        {group.is_identifiable ? (
          <>
            <span className="font-bold">{factor(group.factor)}</span>
            <span className="block whitespace-nowrap text-fg-muted">
              de {factor(group.min_factor)} a {factor(group.max_factor)}
            </span>
          </>
        ) : (
          <span className="text-fg-muted">No identificable</span>
        )}
      </td>
    </tr>
  );
}

/** Result of a roughness calibration: errors of the three models and factor of each group, also if it does not improve. */
export function RoughnessResult({ id }: { id: number }) {
  const { data, isLoading, isError, error } = useRoughnessGroups(id);
  if (isLoading) return <p className="py-2 text-[13px] text-fg-muted" aria-live="polite">Cargando los grupos de tuberías…</p>;
  if (isError || !data) {
    return (
      <p role="alert" className="mt-2 text-[13px] font-bold text-status-alarm">
        ■ No se pudieron leer los grupos. {describeApiError(error)}
      </p>
    );
  }
  if (data.groups.length === 0) return null; // it did not calibrate: the warning of the calibration says why
  return (
    <div data-testid="rugosidad-resultado">
      <ErrorsTable data={data} />
      <p className="mt-1 text-[13px] text-fg-subtle">
        Se juzga solo con las mediciones reservadas: puntos que no se usaron para ajustar. Para poder aprobarlo debe
        mejorar más de {mwc(data.required_improvement_mwc)} frente a los otros dos modelos, que es lo que puede explicar el
        ruido del manómetro ({mwc(data.noise_mwc)} por lectura).
      </p>
      <div className="mt-3 max-h-80 overflow-y-auto rounded-md border border-line" tabIndex={0} role="region" aria-label="Grupos de tuberías">
        <table className="w-full border-collapse text-[13px] tabular-nums" data-testid="rugosidad-grupos">
          <thead className="sticky top-0 bg-surface-card text-fg-muted">
            <tr className="border-b border-line">
              <th scope="col" className="px-2 py-1.5 text-left font-semibold">Grupo de tuberías</th>
              <th scope="col" className="px-2 py-1.5 text-right font-semibold">Efecto</th>
              <th scope="col" className="px-2 py-1.5 text-right font-semibold">Factor de C</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {data.groups.map((g) => <GroupRow key={g.name} group={g} />)}
          </tbody>
        </table>
      </div>
      <p className="mt-1 text-[13px] text-fg-subtle">
        El factor multiplica la C de Hazen-Williams del modelo: menos de 1 es una tubería más rugosa. El efecto es cuánto
        cambia la presión si la C baja 10 %. Un grupo no identificable no se calibró y conserva su C.
      </p>
      <p className="mt-1 text-[13px] text-fg-subtle">
        Las presiones no distinguen una tubería rugosa de agua que falta en las demandas, como las fugas. Revise el
        balance de agua antes de tomar estos factores como rugosidad.
      </p>
    </div>
  );
}
