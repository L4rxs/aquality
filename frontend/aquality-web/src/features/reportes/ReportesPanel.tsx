// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import BarraProgreso from "@/components/estado/BarraProgreso";
import React, { useState } from "react";
import { FileDown, FileText } from "lucide-react";
import ModulePanel from "@/components/layout/ModulePanel";
import { useRedes } from "@/hooks/useRedes";
import { useReportes, type Estadistica, type ReporteItem } from "@/hooks/useReportes";
import { describeApiError } from "@/lib/api/errors";
import { fmtDateTime, fmtInt, fmtNum } from "@/lib/format";
import { useMapStore } from "@/store/mapStore";
import ErrorConReintento from "@/components/ErrorConReintento";
import { OcupadoEnLinea } from "@/components/estado/Ocupado";

const campo =
  "h-11 w-full rounded-md border border-line-strong bg-surface-raised px-3 text-[15px] text-fg " +
  "focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-steel";
const botonPrimario =
  "flex h-11 w-full items-center justify-center gap-2 rounded-md bg-fg font-bold text-surface-base " +
  "hover:bg-fg/90 disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-steel";

function Alerta({ children }: { children: React.ReactNode }) {
  return (
    <p role="alert" className="rounded-md bg-status-alarm px-3 py-2 text-[15px] font-bold text-surface-base">
      ■ {children}
    </p>
  );
}

function Indicador({ nombre, s, unidad, digitos }: { nombre: string; s: Estadistica | null; unidad: string; digitos: number }) {
  return (
    <div className="min-w-0">
      <dt className="text-[13px] text-fg-muted">{nombre}</dt>
      {s ? (
        <dd>
          <span className="metric-value text-[17px] font-bold">{fmtNum(s.promedio, digitos)}</span>{" "}
          <span className="text-[13px] text-fg-muted">{unidad} prom.</span>
          <span className="block text-[13px] text-fg-subtle">
            {fmtInt(s.registros)} registros · {fmtNum(s.minimo, digitos)}–{fmtNum(s.maximo, digitos)}
            {s.registros_no_cumplen != null && s.registros_no_cumplen > 0 && (
              <span className="font-semibold text-status-warning"> · ▲ {fmtInt(s.registros_no_cumplen)} no conformes</span>
            )}
          </span>
        </dd>
      ) : (
        <dd className="text-[15px] text-fg-subtle" data-testid="sin-datos">Sin datos en el periodo</dd>
      )}
    </div>
  );
}

function FilaReporte({ r, descargar }: { r: ReporteItem; descargar: (r: ReporteItem) => Promise<string> }) {
  const [bajando, setBajando] = useState(false);
  const [sha, setSha] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  return (
    <li className="flex flex-col gap-2 border-b border-line py-3" data-testid="reporte">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-semibold">
            Semana del {r.periodo_inicio} al {r.periodo_fin}
          </p>
          <p className="text-[13px] text-fg-subtle">
            Generado {fmtDateTime(r.generado)} · {r.estado === "bloqueado" ? "Bloqueado (inmutable)" : r.estado}
            {r.firma && (
              <span data-testid="estado-firma-reporte">
                {" · "}{r.firma.estado === "firmado" ? "Firmado" : <>▲ Pendiente de firma (<a href="/firma" className="underline">firmar</a>)</>}
              </span>
            )}
          </p>
        </div>
        <button
          type="button"
          disabled={bajando}
          onClick={async () => {
            setBajando(true);
            setError(null);
            try {
              setSha(await descargar(r));
            } catch (e) {
              setError(describeApiError(e));
            } finally {
              setBajando(false);
            }
          }}
          className="flex h-11 shrink-0 items-center gap-2 rounded-md border border-line-strong px-3 font-semibold hover:bg-surface-raised disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-steel"
        >
          {bajando ? <OcupadoEnLinea className="" /> : <FileDown className="h-4 w-4" aria-hidden />}
          PDF
        </button>
      </div>
      {r.indicadores ? (
        <dl className="grid grid-cols-2 gap-3">
          <Indicador nombre="IANC" s={r.indicadores.ianc_pct} unidad="%" digitos={1} />
          <Indicador nombre="Cloro residual" s={r.indicadores.cloro_residual_mg_l} unidad="mg/L" digitos={2} />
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
      {error && <Alerta>{error}</Alerta>}
    </li>
  );
}

export default function ReportesPanel() {
  const { data: redes, error: errorRedes, isLoading: cargandoRedes } = useRedes();
  const seleccionGlobal = useMapStore((s) => s.selectedNetworkId);
  const [redId, setRedId] = useState<number | null>(null);
  const idEfectivo = redId ?? seleccionGlobal;
  const red = (redes ?? []).find((r) => r.id === idEfectivo) ?? null;
  const { reportes, cargando, errorHistorial, estado, errorGeneracion, reconsultar, generar, descargar, progreso } = useReportes(
    red?.codigo ?? null
  );
  const ocupado = estado === "encolado" || estado === "generando";

  return (
    <ModulePanel title="Reportes regulatorios" width={480}>
      <div className="flex flex-col gap-4 text-[15px]">
        <p className="text-[13px] text-fg-muted">
          Reporte semanal de IANC y calidad del agua en PDF, generado en el servidor solo con registros reales. Cada
          reporte queda bloqueado con su huella SHA-256.
        </p>

        <div>
          <label htmlFor="rep-red" className="mb-1 block text-[13px] font-semibold text-fg-muted">
            Red hidráulica
          </label>
          <select
            id="rep-red"
            className={campo}
            value={idEfectivo ?? ""}
            onChange={(e) => setRedId(e.target.value ? Number(e.target.value) : null)}
            disabled={cargandoRedes}
          >
            <option value="">Elegir…</option>
            {(redes ?? []).map((r) => (
              <option key={r.id} value={r.id}>
                {r.nombre}
              </option>
            ))}
          </select>
        </div>
        {errorRedes != null && <Alerta>{describeApiError(errorRedes)}</Alerta>}

        <button type="button" className={botonPrimario} disabled={!red || ocupado} onClick={generar}>
          <FileText className="h-4 w-4" aria-hidden />
          {ocupado ? "Generando en el servidor…" : "Generar reporte de los últimos 7 días"}
        </button>
        {ocupado && <BarraProgreso titulo="Reporte semanal" progreso={progreso} />}
        {errorGeneracion && (
          <ErrorConReintento
            titulo={reconsultar ? "No se pudo seguir la generación del reporte." : "No se generó el reporte."}
            detalle={errorGeneracion}
            onReintentar={reconsultar ?? (red ? generar : undefined)}
            textoBoton={reconsultar ? "Volver a consultar" : "Reintentar"}
          />
        )}

        <section aria-label="Historial de reportes" className="flex flex-col">
          <h3 className="font-bold">Historial{red ? ` · ${red.nombre}` : ""}</h3>
          {!red ? (
            <p className="text-fg-muted">Elija una red hidráulica para ver sus reportes.</p>
          ) : cargando ? (
            <p className="text-fg-muted">Cargando historial…</p>
          ) : errorHistorial ? (
            <Alerta>{errorHistorial}</Alerta>
          ) : reportes.length === 0 ? (
            <p className="text-fg-muted" data-testid="reportes-vacio">
              Esta red aún no tiene reportes generados. El reporte usa el balance hídrico y los resultados de calidad
              del periodo; si no existen, lo indicará como &ldquo;sin datos&rdquo; en lugar de estimarlos.
            </p>
          ) : (
            <ul data-testid="lista-reportes">
              {reportes.map((r) => (
                <FilaReporte key={r.id} r={r} descargar={descargar} />
              ))}
            </ul>
          )}
        </section>
      </div>
    </ModulePanel>
  );
}
