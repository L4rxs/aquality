// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import React from "react";
import ModulePanel, { ModulePanelSkeleton, ModulePanelMessage } from "@/components/layout/ModulePanel";
import RangeIndicator from "@/components/scada/RangeIndicator";
import Serie from "@/components/graficas/Serie";
import { useBalanceHidrico, type RedBalance } from "@/hooks/useBalanceHidrico";
import { useCodigoRed, useRedes } from "@/hooks/useRedes";
import { describeApiError } from "@/lib/api/errors";
import { fmtDiaMes, fmtFechaHoraCompleta, fmtNum } from "@/lib/format";

// Límite regulatorio de agua no contabilizada (SSPD), el mismo del centro de operaciones.
const LIMITE_IANC_PCT = 30;

/**
 * Composición del caudal de entrada: consumo autorizado más pérdida.
 * Neutra; la pérdida solo toma color si el IANC supera el límite.
 */
function BarraBalance({ registro }: { registro: RedBalance }) {
  const total = Math.max(registro.entrada_ls, 1e-9);
  const pctConsumo = Math.min(100, Math.max(0, (registro.facturado_ls / total) * 100));
  const alarma = registro.ianc_pct > LIMITE_IANC_PCT;
  return (
    <section aria-label="Composición del caudal de entrada" className="rounded-lg bg-surface-base px-4 py-3">
      <div className="flex items-baseline justify-between gap-2">
        <h3 className="font-bold">Caudal de entrada</h3>
        <span className="whitespace-nowrap">
          <span className="metric-value text-[26px] font-bold">{fmtNum(registro.entrada_ls, 2)}</span>
          <span className="ml-1 text-fg-muted">L/s</span>
        </span>
      </div>
      <div className="mt-2 flex h-3 w-full overflow-hidden rounded-sm" role="img" aria-label={`Consumo ${fmtNum(pctConsumo)} %, pérdida ${fmtNum(100 - pctConsumo)} %`}>
        <div className="h-full bg-fg/80" style={{ width: `${pctConsumo}%` }} />
        <div
          className={`h-full ${alarma ? "bg-status-alarm" : "bg-[repeating-linear-gradient(135deg,var(--line-strong)_0_4px,transparent_4px_8px)]"}`}
          style={{ width: `${100 - pctConsumo}%` }}
        />
      </div>
      <dl className="mt-2 grid grid-cols-2 gap-2 text-[13px]">
        <div>
          <dt className="flex items-center gap-1.5 text-fg-muted">
            <span className="inline-block h-2.5 w-2.5 rounded-[2px] bg-fg/80" aria-hidden /> Consumo en el modelo
          </dt>
          <dd className="metric-value text-[15px] font-bold">{fmtNum(registro.facturado_ls, 2)} L/s</dd>
        </div>
        <div className="text-right">
          <dt className="flex items-center justify-end gap-1.5 text-fg-muted">
            <span
              className={`inline-block h-2.5 w-2.5 rounded-[2px] ${alarma ? "bg-status-alarm" : "border border-line-strong"}`}
              aria-hidden
            />{" "}
            Pérdida
          </dt>
          <dd className={`metric-value text-[15px] font-bold ${alarma ? "text-status-alarm" : ""}`}>
            {alarma && <span aria-hidden>■ </span>}
            {fmtNum(registro.perdido_ls, 2)} L/s
          </dd>
        </div>
      </dl>
    </section>
  );
}

/**
 * Balance hídrico (F24b): IANC con su banda normal, composición del caudal de
 * entrada, tendencia y sectores. Hoy el IANC se estima desde la simulación
 * (no hay macromedición ni facturación conectadas) y así se rotula.
 */
export default function BalanceDashboard() {
  const activeRedId = useActiveNetworkId();
  const redCodigo = useCodigoRed(activeRedId);
  const { data: redes } = useRedes();
  const nombreRed = redes?.find((r) => r.codigo === redCodigo)?.nombre ?? redCodigo ?? "";
  const { data: balance, isLoading, error } = useBalanceHidrico(redCodigo);

  if (isLoading) return <ModulePanelSkeleton width={880} />;

  if (error || !balance) {
    return (
      <ModulePanelMessage
        width={880}
        title="No se pudo cargar el balance hídrico"
        message={error ? describeApiError(error) : "No hay una red seleccionada."}
      />
    );
  }

  if (!balance.ultimoRegistro) {
    return (
      <ModulePanelMessage
        width={880}
        title="Sin balance hídrico todavía"
        message="El servidor aún no ha calculado el balance de esta red. Se calcula después de cada simulación."
      />
    );
  }

  const ultimo = balance.ultimoRegistro;
  const historial = [...balance.historico].reverse();

  return (
    <ModulePanel title={`Balance hídrico · ${nombreRed || balance.red}`} width={880}>
      <div className="flex flex-col gap-4 text-fg">
        <p className="rounded-md border border-line-strong px-3 py-2 text-[13px] text-fg-muted">
          Estimación desde la simulación: la red no tiene macromedición ni facturación conectadas. Último cálculo:{" "}
          {fmtFechaHoraCompleta(ultimo.timestamp)}.
        </p>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <section aria-label="IANC global" className="rounded-lg bg-surface-base px-4 pb-1">
            <RangeIndicator
              label="IANC global"
              display={`${fmtNum(ultimo.ianc_pct, 2)} %`}
              value={ultimo.ianc_pct}
              min={0}
              max={Math.max(50, Math.ceil(ultimo.ianc_pct / 10) * 10)}
              bandFrom={0}
              bandTo={LIMITE_IANC_PCT}
              outOfBand="alarm"
              outLabel="sobre el límite"
              caption={`banda normal hasta ${LIMITE_IANC_PCT} % (SSPD)`}
            />
          </section>
          <BarraBalance registro={ultimo} />
        </div>

        <section aria-label="Tendencia del IANC" className="rounded-lg bg-surface-base px-4 py-3">
          <div className="flex items-baseline justify-between gap-2">
            <h3 className="font-bold">Tendencia del IANC</h3>
            <span className="text-[13px] text-fg-muted">últimos {historial.length} cálculos</span>
          </div>
          {historial.length < 2 ? (
            <p className="py-3 text-fg-muted">
              Hay un solo cálculo. La tendencia aparece desde el segundo, tras la próxima simulación.
            </p>
          ) : (
            <Serie
              className="mt-2"
              valores={historial.map((h) => h.ianc_pct)}
              banda={{ min: null, max: LIMITE_IANC_PCT }}
              fueraDeBanda={{ bajo: "alarm", alto: "alarm" }}
              referencia={{ valor: LIMITE_IANC_PCT, rotulo: `Límite SSPD ${LIMITE_IANC_PCT} %` }}
              dominio={[0, Math.max(50, ...historial.map((h) => h.ianc_pct + 5))]}
              alto={170}
              ejes={{ etiquetasX: historial.map((h) => fmtDiaMes(h.timestamp)), unidad: "%" }}
              etiqueta={`IANC de los últimos ${historial.length} cálculos, entre ${fmtNum(
                Math.min(...historial.map((h) => h.ianc_pct))
              )} y ${fmtNum(Math.max(...historial.map((h) => h.ianc_pct)))} %`}
            />
          )}
        </section>

        <section aria-label="Balance por sector" className="rounded-lg bg-surface-base px-4 py-3">
          <h3 className="font-bold">Por sector</h3>
          {balance.sectores.length === 0 ? (
            <p className="pt-1 text-fg-muted">
              Sin sectorización con macromedición: el IANC es global. El balance por sector aparece cuando cada sector
              tiene medición de entrada.
            </p>
          ) : (
            <table className="metric-value mt-2 w-full border-collapse text-right">
              <thead>
                <tr className="text-[13px] text-fg-subtle">
                  <th scope="col" className="py-1.5 text-left font-medium">Sector</th>
                  <th scope="col" className="py-1.5 font-medium">Entrada L/s</th>
                  <th scope="col" className="py-1.5 font-medium">Pérdida L/s</th>
                  <th scope="col" className="py-1.5 font-medium">IANC</th>
                </tr>
              </thead>
              <tbody>
                {balance.sectores.map((s) => {
                  const alarma = s.alerta_sspd || s.ianc_pct > LIMITE_IANC_PCT;
                  return (
                    <tr key={s.id} className="border-t border-line">
                      <th scope="row" className={`py-2 text-left ${alarma ? "font-bold text-status-alarm" : "font-normal"}`}>
                        {alarma && <span aria-hidden>■ </span>}
                        {s.nombre}
                      </th>
                      <td>{fmtNum(s.caudal_entrada_ls)}</td>
                      <td>{fmtNum(s.caudal_perdido_ls)}</td>
                      <td className={alarma ? "font-bold text-status-alarm" : ""}>{fmtNum(s.ianc_pct)} %</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </section>
      </div>
    </ModulePanel>
  );
}
