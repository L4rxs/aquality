// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import { BusyInline } from "@/components/status/Busy";
import {
  classifyAnalyticsError,
  useCreateIpufBalance,
  useIpufBalances,
  type IpufBalanceRecord,
  type IpufBalanceInput,
} from "@/hooks/useAnalytics";
import { can, useCurrentUser } from "@/hooks/useCurrentUser";
import { NO_DATA, fmtFullDateTime, fmtInt, fmtNum, parseNum } from "@/lib/format";

const EDITOR_ROLES = ["admin", "ingeniero"];
const PENDING_FORMULA_FALLBACK = "IPUF: fórmula pendiente de confirmar contra el texto oficial";
const BUTTON_CLASS =
  "min-h-11 cursor-pointer rounded-md border border-line-strong px-3.5 text-[13px] font-semibold text-fg transition-colors hover:bg-fg/5 disabled:cursor-not-allowed disabled:opacity-50";
const INPUT_CLASS =
  "mt-1 block min-h-11 w-full rounded-md border border-line-strong bg-surface-card px-2.5 text-[13px] text-fg focus:outline-none focus-visible:ring-2 focus-visible:ring-fg";

function formatPeriod(start: string, end: string): string {
  const toCo = (iso: string) => iso.split("-").reverse().join("/");
  return `${toCo(start)} — ${toCo(end)}`;
}

const NUMBER_HELP = "Escriba los miles con punto y los decimales con coma, por ejemplo 12.500,5.";
/** A stored figure as it is typed in the form: 10500.5 -> "10500,5". */
const toTyped = (value: number) => String(value).replace(".", ",");
/** Up to 3 decimals, what is stored. */
const fmtVolume = (value: number) => `${value.toLocaleString("es-CO", { maximumFractionDigits: 3 })} m³`;

type Props = {
  networkId: number | null;
};

/**
 * Aggregate IPUF balance panel (E1c2): no subscriber rows and no personal data.
 * While the official formula is unconfirmed, the server always stores and returns `ipuf = null`.
 */
export default function IpufBalancePanel({ networkId }: Props) {
  const { data: user } = useCurrentUser();
  const canEdit = can(user, EDITOR_ROLES);
  const [includeReplaced, setIncludeReplaced] = useState(false);
  const { data, isLoading, isError, error, refetch } = useIpufBalances(networkId, includeReplaced);
  const createBalance = useCreateIpufBalance(networkId);

  const [periodStart, setPeriodStart] = useState("");
  const [periodEnd, setPeriodEnd] = useState("");
  const [inflowM3, setInflowM3] = useState("");
  const [billedM3, setBilledM3] = useState("");
  const [billedSubscribers, setBilledSubscribers] = useState("");
  const [sectorId, setSectorId] = useState("");
  const [note, setNote] = useState("");
  const [replacesRecord, setReplacesRecord] = useState<IpufBalanceRecord | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [savedMessage, setSavedMessage] = useState<string | null>(null);
  /** What is about to be stored: records are never deleted, so the figures are shown as understood first. */
  const [review, setReview] = useState<IpufBalanceInput | null>(null);

  const startCorrection = (record: IpufBalanceRecord) => {
    setReplacesRecord(record);
    setReview(null);
    setPeriodStart(record.period_start);
    setPeriodEnd(record.period_end);
    setInflowM3(toTyped(record.inflow_m3));
    setBilledM3(toTyped(record.billed_m3));
    setBilledSubscribers(String(record.billed_subscribers));
    setSectorId(record.sector_id != null ? String(record.sector_id) : "");
    setNote("");
    setFormError(null);
    setSavedMessage(null);
  };

  const resetForm = () => {
    setReplacesRecord(null);
    setReview(null);
    setPeriodStart("");
    setPeriodEnd("");
    setInflowM3("");
    setBilledM3("");
    setBilledSubscribers("");
    setSectorId("");
    setNote("");
    setFormError(null);
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    setSavedMessage(null);

    if (!periodStart || !periodEnd) {
      setFormError("Indique la fecha inicial y la fecha final del periodo.");
      return;
    }
    if (periodEnd <= periodStart) {
      setFormError("La fecha final debe ser posterior a la fecha inicial.");
      return;
    }
    const inflow = parseNum(inflowM3);
    if (inflow == null || inflow <= 0) {
      setFormError(`El volumen de entrada por macromedición debe ser un número mayor que 0. ${NUMBER_HELP}`);
      return;
    }
    const billed = parseNum(billedM3);
    if (billed == null || billed < 0) {
      setFormError(`El volumen facturado agregado debe ser un número mayor o igual a 0. ${NUMBER_HELP}`);
      return;
    }
    const subscribers = parseNum(billedSubscribers);
    if (subscribers == null || !Number.isInteger(subscribers) || subscribers <= 0) {
      setFormError("El número de suscriptores facturados debe ser un entero mayor que 0.");
      return;
    }
    const parsedSector = sectorId.trim() ? Number(sectorId.trim()) : null;
    if (parsedSector !== null && (!Number.isInteger(parsedSector) || parsedSector < 1)) {
      setFormError("El ID del sector debe ser un entero positivo o quedar vacío.");
      return;
    }

    setReview({
      period_start: periodStart,
      period_end: periodEnd,
      inflow_m3: inflow,
      inflow_source: "macromedicion",
      billed_m3: billed,
      billed_subscribers: subscribers,
      sector_id: parsedSector,
      replaces_id: replacesRecord?.id ?? null,
      note: note.trim() ? note.trim() : null,
    });
  };

  const save = async () => {
    if (!review) return;
    try {
      const created = await createBalance.mutateAsync(review);
      setSavedMessage(
        replacesRecord
          ? `Corrección registrada (#${created.id}, reemplaza #${replacesRecord.id}). ${created.message}`
          : `Registro agregado guardado (#${created.id}). ${created.message}`
      );
      resetForm();
    } catch (err) {
      setReview(null);
      setFormError(classifyAnalyticsError(err).message);
    }
  };

  if (networkId == null) {
    return (
      <section aria-label="Balance IPUF agregado" className="rounded-lg bg-surface-base px-4 py-3 text-[13px] text-fg-muted">
        Elija una red para consultar sus balances IPUF agregados.
      </section>
    );
  }

  const errInfo = isError ? classifyAnalyticsError(error) : null;
  const balances = data?.balances ?? [];
  const formulaMessage = data?.message ?? PENDING_FORMULA_FALLBACK;

  return (
    <section aria-label="Balance IPUF agregado" className="flex flex-col gap-3 rounded-lg bg-surface-base px-4 py-3 text-fg">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-base font-bold">Balance IPUF (agregados por periodo)</h3>
          <p className="mt-0.5 text-[13px] text-fg-muted">
            Solo totales por periodo y macromedición. No recibe filas por suscriptor ni datos personales.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setIncludeReplaced((prev) => !prev)}
          aria-pressed={includeReplaced}
          className={BUTTON_CLASS}
        >
          {includeReplaced ? "Ocultar corregidos" : "Mostrar corregidos"}
        </button>
      </div>

      <p
        role="status"
        data-testid="ipuf-formula-notice"
        className="rounded-md border border-status-warning/40 bg-status-warning/5 px-3 py-2 text-[13px] text-fg"
      >
        <span className="font-bold text-status-warning" aria-hidden>▲ </span>
        {formulaMessage}
      </p>

      {data && !data.analytics_enabled && (
        <p role="status" className="rounded-md border border-line-strong px-3 py-2 text-[13px] text-fg-muted">
          La analítica automática está apagada en esta instalación; los registros agregados se guardan sin cálculo automático del IPUF.
        </p>
      )}

      {isLoading && (
        <div className="flex items-center gap-2 py-4 text-[13px] text-fg-muted" role="status">
          <BusyInline className="w-5 text-fg-muted" />
          Cargando balances IPUF…
        </div>
      )}

      {!isLoading && errInfo?.kind === "forbidden" && (
        <p role="status" data-testid="ipuf-forbidden" className="rounded-md border border-line-strong px-3 py-2 text-[13px] text-fg-muted">
          No tienes permiso para consultar los balances IPUF de esta red. Solo administración, gerencia e ingeniería pueden verlos.
        </p>
      )}

      {!isLoading && errInfo && errInfo.kind !== "forbidden" && (
        <div role="alert" className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-status-alarm/40 bg-status-alarm/5 px-3 py-2 text-[13px]">
          <span className="text-status-alarm">
            <span aria-hidden>■ </span>
            No se pudo consultar el balance IPUF: {errInfo.message}
          </span>
          <button type="button" onClick={() => void refetch()} className={BUTTON_CLASS}>
            Reintentar
          </button>
        </div>
      )}

      {!isLoading && !isError && balances.length === 0 && (
        <p role="status" className="rounded-md border border-line-strong px-3 py-3 text-[13px] text-fg-muted">
          Sin datos de balance IPUF registrados para esta red.
        </p>
      )}

      {!isLoading && !isError && balances.length > 0 && (
        <div className="overflow-x-auto rounded-md border border-line">
          <table className="w-full min-w-[720px] border-collapse text-[13px]">
            <thead className="bg-surface-card text-left text-fg-muted">
              <tr>
                <th scope="col" className="px-3 py-2 font-semibold">Periodo</th>
                <th scope="col" className="px-3 py-2 font-semibold">Sector</th>
                <th scope="col" className="px-3 py-2 text-right font-semibold">Entrada (m³)</th>
                <th scope="col" className="px-3 py-2 text-right font-semibold">Facturado (m³)</th>
                <th scope="col" className="px-3 py-2 text-right font-semibold">Suscriptores</th>
                <th scope="col" className="px-3 py-2 text-right font-semibold">IPUF</th>
                <th scope="col" className="px-3 py-2 font-semibold">Estado</th>
                {canEdit && <th scope="col" className="px-3 py-2 text-right font-semibold">Acción</th>}
              </tr>
            </thead>
            <tbody>
              {balances.map((row) => (
                <tr key={row.id} className="border-t border-line bg-surface-base">
                  <td className="px-3 py-2 tabular-nums">
                    <div>{formatPeriod(row.period_start, row.period_end)}</div>
                    <div className="text-xs text-fg-muted">
                      #{row.id} · {fmtFullDateTime(row.created_at)}
                    </div>
                  </td>
                  <td className="px-3 py-2">{row.sector_name ?? (row.sector_id != null ? `Sector #${row.sector_id}` : "Toda la red")}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{fmtNum(row.inflow_m3, 1)}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{fmtNum(row.billed_m3, 1)}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{fmtInt(row.billed_subscribers)}</td>
                  <td className="px-3 py-2 text-right tabular-nums text-fg-muted">
                    {row.ipuf == null ? NO_DATA : fmtNum(row.ipuf, 2)}
                  </td>
                  <td className="px-3 py-2">
                    {row.is_current ? (
                      <span className="font-semibold text-fg">Vigente</span>
                    ) : (
                      <span className="text-fg-muted">Reemplazado por #{row.replaced_by_id}</span>
                    )}
                    {row.replaces_id != null && (
                      <div className="text-xs text-fg-muted">Corrige #{row.replaces_id}</div>
                    )}
                  </td>
                  {canEdit && (
                    <td className="px-3 py-2 text-right">
                      {row.is_current ? (
                        <button type="button" onClick={() => startCorrection(row)} className={BUTTON_CLASS}>
                          Corregir
                        </button>
                      ) : (
                        <span className="text-xs text-fg-subtle">—</span>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {!isLoading && errInfo?.kind !== "forbidden" && canEdit && (
        <form onSubmit={handleSubmit} className="mt-1 flex flex-col gap-3 rounded-md border border-line bg-surface-card p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h4 className="text-sm font-bold">
              {replacesRecord ? `Corregir registro #${replacesRecord.id}` : "Registrar balance IPUF agregado"}
            </h4>
            {replacesRecord && (
              <button type="button" onClick={resetForm} className={BUTTON_CLASS}>
                Cancelar corrección
              </button>
            )}
          </div>

          <fieldset disabled={review != null} className="grid grid-cols-1 gap-3 disabled:opacity-60 sm:grid-cols-2 lg:grid-cols-3">
            <label className="text-[13px] text-fg-muted">
              Fecha inicial
              <input
                type="date"
                value={periodStart}
                onChange={(e) => setPeriodStart(e.target.value)}
                required
                className={INPUT_CLASS}
              />
            </label>
            <label className="text-[13px] text-fg-muted">
              Fecha final
              <input
                type="date"
                value={periodEnd}
                onChange={(e) => setPeriodEnd(e.target.value)}
                required
                className={INPUT_CLASS}
              />
            </label>
            <label className="text-[13px] text-fg-muted">
              Fuente de entrada
              <input
                type="text"
                value="Macromedición"
                readOnly
                className={`${INPUT_CLASS} text-fg-muted`}
              />
            </label>
            <label className="text-[13px] text-fg-muted">
              Volumen de entrada (m³)
              <input
                type="text"
                inputMode="decimal"
                placeholder="Ej: 12.500"
                value={inflowM3}
                onChange={(e) => setInflowM3(e.target.value)}
                required
                className={INPUT_CLASS}
              />
            </label>
            <label className="text-[13px] text-fg-muted">
              Volumen facturado agregado (m³)
              <input
                type="text"
                inputMode="decimal"
                placeholder="Ej: 8.500"
                value={billedM3}
                onChange={(e) => setBilledM3(e.target.value)}
                required
                className={INPUT_CLASS}
              />
            </label>
            <label className="text-[13px] text-fg-muted">
              Suscriptores facturados (total)
              <input
                type="text"
                inputMode="numeric"
                placeholder="Ej: 450"
                value={billedSubscribers}
                onChange={(e) => setBilledSubscribers(e.target.value)}
                required
                className={INPUT_CLASS}
              />
            </label>
            <label className="text-[13px] text-fg-muted">
              ID del sector (opcional)
              <input
                type="text"
                inputMode="numeric"
                placeholder="Vacío = toda la red"
                value={sectorId}
                onChange={(e) => setSectorId(e.target.value)}
                className={INPUT_CLASS}
              />
            </label>
            <label className="text-[13px] text-fg-muted sm:col-span-2">
              Nota (opcional, sin datos personales)
              <input
                type="text"
                maxLength={1000}
                placeholder="Origen de la lectura o motivo de la corrección"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                className={INPUT_CLASS}
              />
            </label>
          </fieldset>

          {formError && (
            <p role="alert" className="text-[13px] text-status-alarm">
              <span aria-hidden>■ </span>
              {formError}
            </p>
          )}
          {savedMessage && (
            <p role="status" className="text-[13px] text-fg">
              {savedMessage}
            </p>
          )}

          {review && (
            <div role="group" aria-label="Revise antes de guardar" data-testid="ipuf-review" className="rounded-md border border-line-strong px-3 py-2 text-[13px]">
              <p className="font-bold">Revise antes de guardar: este registro no se puede borrar, solo corregir con otro.</p>
              <ul className="mt-1 tabular-nums">
                <li>Periodo: {formatPeriod(review.period_start, review.period_end)}</li>
                <li>Entrada: <strong>{fmtVolume(review.inflow_m3)}</strong></li>
                <li>Facturado: <strong>{fmtVolume(review.billed_m3)}</strong></li>
                <li>Suscriptores: <strong>{fmtInt(review.billed_subscribers)}</strong></li>
              </ul>
              {review.billed_m3 > review.inflow_m3 && (
                <p className="mt-1 font-bold text-status-warning">
                  <span aria-hidden>▲ </span>
                  Lo facturado es mayor que lo que entró. Revise las cifras y que las dos sean del mismo periodo.
                </p>
              )}
            </div>
          )}

          <div className="flex flex-wrap justify-end gap-2">
            {review ? (
              <>
                <button type="button" onClick={() => setReview(null)} disabled={createBalance.isPending} className={BUTTON_CLASS}>
                  Volver a editar
                </button>
                <button
                  type="button"
                  onClick={() => void save()}
                  disabled={createBalance.isPending}
                  className="min-h-11 cursor-pointer rounded-md bg-fg px-4 text-[13px] font-bold text-surface-base transition-colors hover:bg-fg/90 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {createBalance.isPending ? "Guardando…" : "Confirmar y guardar"}
                </button>
              </>
            ) : (
            <button
              type="submit"
              className="min-h-11 cursor-pointer rounded-md bg-fg px-4 text-[13px] font-bold text-surface-base transition-colors hover:bg-fg/90 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {replacesRecord ? "Revisar corrección" : "Revisar balance"}
            </button>
            )}
          </div>
        </form>
      )}
    </section>
  );
}
