// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowLeft, Crosshair, FileUp, Gauge } from "lucide-react";
import AqualityLogo from "@/components/brand/AqualityLogo";
import DemoBadge from "@/components/DemoBadge";
import { useNetworks } from "@/hooks/useNetworks";
import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import { useMapStore } from "@/store/mapStore";
import { useNetworkNodes, type NetworkNode } from "@/hooks/useNetworkNodes";
import {
  useFieldMeasurements,
  useFieldMetrics,
  useRegisterSpot,
  useConfidenceSummary,
  useUploadDatalogger,
  type DataloggerResult,
  type SpotResult,
} from "@/hooks/useFieldMeasurements";
import { describeApiError } from "@/lib/api/errors";
import { fmtDateTime, fmtInt, fmtNum, isoFromColombiaLocal, localColombia } from "@/lib/format";
import { deltaTrafficLight } from "@/lib/maplibre/styles";
import { useValidationThresholds } from "@/hooks/usePressureThresholds";
import { usePlan, usePlans, type PlanDetail } from "@/hooks/useVisits";
import { BusyInline } from "@/components/status/Busy";

const LEVEL_TEXT: Record<number, string> = {
  0: "N0 · Topología",
  1: "N1 · Simulado",
  2: "N2 · Calibrado (facturación)",
  3: "N3 · Validado en campo",
};
const UNITS = [
  { v: "mca", t: "mca" },
  { v: "psi", t: "psi" },
  { v: "bar", t: "bar" },
  { v: "kpa", t: "kPa" },
];
const INSTRUMENT_KEY = "aquality.campo.instrumento";

const field =
  "h-11 w-full rounded-md border border-line-strong bg-surface-raised px-3 text-[15px] text-fg " +
  "placeholder:text-fg-subtle focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-steel";
const tag = "mb-1 block text-[13px] font-semibold text-fg-muted";

function readStorage(k: string): string {
  try {
    return window.localStorage.getItem(k) ?? "";
  } catch {
    return "";
  }
}
function saveStorage(k: string, v: string) {
  try {
    window.localStorage.setItem(k, v);
  } catch {
    /* storage not available: it is only a convenience */
  }
}

/** "13,5" or "13.5" → 13.5 ; empty or invalid → null */
function parseNum(txt: string): number | null {
  const v = Number(txt.trim().replace(",", "."));
  return txt.trim() !== "" && Number.isFinite(v) ? v : null;
}

/** Now in Colombia time, for the date and time field of the reading. */
function localNow(): string {
  return localColombia(new Date());
}

/** Δ measured − simulated with its traffic light (audit_rules thresholds, F6). */
function Delta({ delta }: { delta: number | null }) {
  const { validation } = useValidationThresholds(useActiveNetworkId());
  if (delta == null) return <span className="text-fg-subtle">—</span>;
  const txt = `${delta > 0 ? "+" : ""}${fmtNum(delta, 2)} mca`;
  const trafficLight = deltaTrafficLight(Math.abs(delta), validation);
  if (trafficLight === "alarma")
    return <span className="rounded bg-status-alarm px-1.5 font-bold text-surface-base">■ {txt}</span>;
  if (trafficLight === "advertencia")
    return <span className="font-bold text-status-warning">▲ {txt}</span>;
  return <span>{txt}</span>;
}

function Alert({ children }: { children: React.ReactNode }) {
  return (
    <p role="alert" className="rounded-md bg-status-alarm px-3 py-2 text-[15px] font-bold text-surface-base">
      ■ {children}
    </p>
  );
}

// ─────────────────────────────── Node selector ───────────────────────────

function NodeSelector({
  nodes,
  loading,
  value,
  onChange,
}: {
  nodes: NetworkNode[];
  loading: boolean;
  value: string;
  onChange: (id: string) => void;
}) {
  // The parent remounts this component (key) when the chosen node changes
  const [text, setText] = useState(value);
  const [open, setOpen] = useState(false);
  const options = useMemo(() => {
    const q = text.trim().toLowerCase();
    return nodes.filter((n) => n.type === "junction" && (!q || n.id.toLowerCase().includes(q))).slice(0, 8);
  }, [nodes, text]);

  return (
    <div className="relative">
      <label htmlFor="campo-nodo" className={tag}>Nodo</label>
      <input
        id="campo-nodo"
        role="combobox"
        aria-expanded={open}
        aria-controls="campo-nodo-lista"
        autoComplete="off"
        className={`${field} font-mono`}
        placeholder={loading ? "Cargando nodos…" : "Buscar por ID (p. ej. BQ_…)"}
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => {
          setTimeout(() => setOpen(false), 150);
          if (text.trim() === "" && value) onChange("");
        }}
      />
      {open && options.length > 0 && (
        <ul
          id="campo-nodo-lista"
          role="listbox"
          className="absolute z-30 mt-1 max-h-64 w-full overflow-y-auto rounded-md border border-line bg-surface-raised"
        >
          {options.map((n) => (
            <li key={n.id} role="option" aria-selected={n.id === value}>
              <button
                type="button"
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => {
                  onChange(n.id);
                  setText(n.id);
                  setOpen(false);
                }}
                className="flex min-h-[44px] w-full items-center justify-between gap-2 px-3 text-left hover:bg-line"
              >
                <span className="font-mono text-[15px]">{n.id}</span>
                <span className="text-[13px] text-fg-subtle">{LEVEL_TEXT[n.level]}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

// ─────────────────────────────── Visit plan (F12) ───────────────────────

/** Reading against a plan prepared by the office: choose the pending point. */
function VisitPlan({
  networkId,
  planId,
  onPlan,
  nodeId,
  onNode,
}: {
  networkId: number;
  planId: number | null;
  onPlan: (id: number | null) => void;
  nodeId: string;
  onNode: (id: string) => void;
}) {
  const plans = usePlans(networkId);
  const open = (plans.data ?? []).filter((p) => p.status === "abierto");
  const { data: plan } = usePlan(planId);
  const current: PlanDetail | undefined = plan && plan.network.id === networkId ? plan : undefined;
  const point = current?.points.find((p) => p.node_id === nodeId);

  return (
    <div className="flex flex-col gap-2" data-testid="campo-plan">
      <div>
        <label htmlFor="campo-plan-sel" className={tag}>Plan de visita (opcional)</label>
        <select
          id="campo-plan-sel"
          className={field}
          value={planId ?? ""}
          onChange={(e) => onPlan(e.target.value ? Number(e.target.value) : null)}
        >
          <option value="">{open.length ? "Sin plan: lectura suelta" : "Sin planes abiertos en esta red"}</option>
          {open.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name} · {p.covered}/{p.points} cubiertos
            </option>
          ))}
        </select>
      </div>
      {current && (
        <>
          <p className="text-[13px] text-fg-muted" data-testid="campo-plan-cobertura">
            Cubiertos {fmtInt(current.coverage.covered)} de {fmtInt(current.coverage.total)}. Elija el punto que va a registrar:
          </p>
          <div className="flex flex-wrap gap-1.5">
            {current.points.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => onNode(p.node_id)}
                aria-pressed={p.node_id === nodeId}
                data-testid="campo-plan-punto"
                className={`flex h-11 items-center gap-1.5 rounded-md border px-3 text-[13px] ${
                  p.node_id === nodeId ? "border-steel bg-surface-raised text-fg" : "border-line-strong text-fg-muted hover:text-fg"
                }`}
              >
                <span className="metric-value">{p.number}.</span>
                <span className="font-mono">{p.node_id}</span>
                {p.reading ? <span>· registrado</span> : <span>· pendiente</span>}
              </button>
            ))}
          </div>
          {point && (
            <p className="text-[13px] text-fg-muted">
              {point.expected_pressure_mwc != null
                ? `Presión esperada ${fmtNum(point.expected_pressure_mwc, 1)} mca (banda ${fmtNum(point.band_min_mwc, 1)}–${fmtNum(point.band_max_mwc, 1)}), simulada; no es una medición.`
                : "Sin simulación para esa hora."}
              {point.access ? ` Acceso: ${point.access}.` : ""} Instrumento: {point.instrument}.
            </p>
          )}
          {nodeId && !point && (
            <p className="text-[13px] font-bold text-status-warning">▲ El nodo elegido no es un punto del plan: elija uno de la lista.</p>
          )}
        </>
      )}
    </div>
  );
}

// ─────────────────────────────── Resultados ───────────────────────────────

function SpotResultCard({ r }: { r: SpotResult }) {
  return (
    <section aria-label="Medido vs simulado" data-testid="resultado-puntual" className="rounded-lg bg-surface-card p-4">
      <h2 className="text-[17px] font-bold">Medido vs simulado · <span className="font-mono">{r.node_id}</span></h2>
      <p className="text-[13px] text-fg-muted">
        {fmtDateTime(r.measured_at)}
        {r.node_distance_m != null && ` · GPS a ${fmtNum(r.node_distance_m, 0)} m del nodo`}
      </p>
      <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div><dt className="text-[13px] text-fg-muted">Medido</dt><dd className="metric-value text-[26px] font-bold">{fmtNum(r.pressure_mwc, 2)}<span className="ml-1 text-[15px] font-normal">mca</span></dd></div>
        <div><dt className="text-[13px] text-fg-muted">Simulado (misma hora)</dt><dd className="metric-value text-[26px] font-bold">{r.simulated_pressure_mwc != null ? fmtNum(r.simulated_pressure_mwc, 2) : "—"}<span className="ml-1 text-[15px] font-normal">mca</span></dd></div>
        <div><dt className="text-[13px] text-fg-muted">Diferencia</dt><dd className="metric-value text-[19px] font-bold"><Delta delta={r.delta_mwc} /></dd></div>
        <div><dt className="text-[13px] text-fg-muted">Error</dt><dd className="metric-value text-[19px] font-bold">{r.error_pct != null ? `${fmtNum(r.error_pct, 1)} %` : "—"}</dd></div>
      </dl>
      {!r.compared && (
        <p className="mt-3 rounded-md border border-status-warning px-3 py-2 text-[15px] text-status-warning">
          ▲ Guardada sin comparar: {r.not_compared_reason}. El nodo no cambia de nivel.
        </p>
      )}
      <p className="mt-3 text-[15px]" data-testid="impacto-confianza">
        Confianza del nodo: {r.confidence_before ? LEVEL_TEXT[r.confidence_before.level] : "sin calcular"} →{" "}
        <strong>{r.confidence_after ? LEVEL_TEXT[r.confidence_after.level] : "sin calcular"}</strong>
      </p>
    </section>
  );
}

function LoggerResultCard({ r }: { r: DataloggerResult }) {
  return (
    <section aria-label="Resultado del data-logger" data-testid="resultado-datalogger" className="rounded-lg bg-surface-card p-4">
      <h2 className="text-[17px] font-bold">Data-logger · <span className="font-mono">{r.node_id}</span></h2>
      <p className="text-[13px] text-fg-muted">
        {r.since && r.until ? `${fmtDateTime(r.since)} a ${fmtDateTime(r.until)}` : "Sin filas válidas"}
      </p>
      <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div><dt className="text-[13px] text-fg-muted">Guardadas</dt><dd className="metric-value text-[26px] font-bold">{fmtInt(r.inserted)}<span className="ml-1 text-[15px] font-normal">de {fmtInt(r.csv_rows)}</span></dd></div>
        <div><dt className="text-[13px] text-fg-muted">Comparadas</dt><dd className="metric-value text-[26px] font-bold">{fmtInt(r.compared)}</dd></div>
        <div><dt className="text-[13px] text-fg-muted">MAE del lote</dt><dd className="metric-value text-[19px] font-bold">{r.mae_mwc != null ? `${fmtNum(r.mae_mwc, 2)} mca` : "—"}</dd></div>
        <div><dt className="text-[13px] text-fg-muted">Sesgo (medido − sim.)</dt><dd className="metric-value text-[19px] font-bold"><Delta delta={r.bias_mwc} /></dd></div>
      </dl>
      {(r.duplicates > 0 || r.without_simulation > 0) && (
        <p className="mt-2 text-[15px] text-fg-muted">
          {r.duplicates > 0 && `${fmtInt(r.duplicates)} ya existían (ignoradas). `}
          {r.without_simulation > 0 && `${fmtInt(r.without_simulation)} sin simulación de su hora (guardadas sin comparar).`}
        </p>
      )}
      {r.rejected.length > 0 && (
        <details className="mt-2 text-[15px]">
          <summary className="cursor-pointer text-status-warning">▲ {fmtInt(r.rejected.length)} filas rechazadas</summary>
          <ul className="mt-1 max-h-40 overflow-y-auto text-[13px] text-fg-muted">
            {r.rejected.map((x) => <li key={x.line}>Línea {x.line}: {x.error}</li>)}
          </ul>
        </details>
      )}
      <p className="mt-3 text-[15px]" data-testid="impacto-confianza">
        Confianza del nodo: {r.confidence_before ? LEVEL_TEXT[r.confidence_before.level] : "sin calcular"} →{" "}
        <strong>{r.confidence_after ? LEVEL_TEXT[r.confidence_after.level] : "sin calcular"}</strong>
      </p>
    </section>
  );
}

// ─────────────────────────────── Page ───────────────────────────────────

export default function FieldPage() {
  const params = useSearchParams();
  const { data: networks } = useNetworks();
  const selected = useMapStore((s) => s.selectedNetworkId);
  const setNetworkId = useMapStore((s) => s.setNetworkId);

  // ?network= from the "Registrar medición aquí" link of the map (?red= before E0i4)
  useEffect(() => {
    const r = Number(params.get("network") ?? params.get("red"));
    if (r && r !== selected) setNetworkId(r);
  }, [params, selected, setNetworkId]);

  const networkId = useActiveNetworkId();
  const network = networks?.find((r) => r.id === networkId);
  const { data: nodes = [], isLoading: loadingNodes } = useNetworkNodes(networkId);
  const metrics = useFieldMetrics(networkId);
  const summary = useConfidenceSummary(networkId);
  const history = useFieldMeasurements(networkId);

  const [mode, setMode] = useState<"manometro" | "logger">("manometro");
  const [nodeId, setNodeId] = useState(params.get("node") ?? params.get("nodo") ?? "");
  const [gps, setGps] = useState<{ lat: number; lon: number; precision: number } | null>(null);
  const [gpsStatus, setGpsStatus] = useState<string | null>(null);
  const [pressure, setPressure] = useState("");
  const [unit, setUnit] = useState("mca");
  const [date, setDate] = useState(localNow);
  const [instrument, setInstrument] = useState(() =>
    typeof window === "undefined" ? "" : readStorage(INSTRUMENT_KEY)
  );
  const [obs, setObs] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [zone, setZone] = useState("America/Bogota");
  const [errorForm, setErrorForm] = useState<string | null>(null);
  // F12: visit plan against which it is recorded (?network=&plan= from /visits)
  const [plan, setPlan] = useState<{ network: number; id: number | null } | null>(() => {
    const p = Number(params.get("plan"));
    const r = Number(params.get("network") ?? params.get("red"));
    return p && r ? { network: r, id: p } : null;
  });
  const planId = plan && plan.network === networkId ? plan.id : null;


  const spot = useRegisterSpot();
  const logger = useUploadDatalogger();
  const sending = spot.isPending || logger.isPending;

  const useLocation = () => {
    setGpsStatus("Obteniendo ubicación…");
    if (!("geolocation" in navigator)) {
      setGpsStatus("Este dispositivo no permite obtener la ubicación.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (p) => {
        setGps({ lat: p.coords.latitude, lon: p.coords.longitude, precision: p.coords.accuracy });
        setNodeId("");
        setGpsStatus(null);
      },
      (e) => setGpsStatus(`No se pudo obtener la ubicación: ${e.message}`),
      { enableHighAccuracy: true, timeout: 15000 }
    );
  };

  const send = (e: React.FormEvent) => {
    e.preventDefault();
    setErrorForm(null);
    if (networkId === null) return setErrorForm("Elija la red en la que tomó la lectura.");
    if (!nodeId && !gps) return setErrorForm("Elija el nodo o use su ubicación GPS.");
    if (!instrument.trim()) return setErrorForm("Indique el código del instrumento.");
    saveStorage(INSTRUMENT_KEY, instrument.trim());
    const location = nodeId ? { node_id: nodeId } : { lat: gps!.lat, lon: gps!.lon };

    if (mode === "manometro") {
      const value = parseNum(pressure);
      if (value == null) return setErrorForm("Escriba la presión leída (número).");
      if (!date) return setErrorForm("Indique fecha y hora de la lectura.");
      spot.mutate({
        network_id: networkId, ...location, pressure: value, unit,
        measured_at: isoFromColombiaLocal(date), instrument_code: instrument.trim(),
        remarks: obs.trim() || undefined,
        ...(planId != null ? { visit_plan_id: planId } : {}),
      });
    } else {
      if (!file) return setErrorForm("Seleccione el archivo CSV del data-logger.");
      const form = new FormData();
      form.append("network_id", String(networkId));
      form.append("instrument_code", instrument.trim());
      form.append("unit", unit);
      form.append("time_zone", zone);
      if (nodeId) form.append("node_id", nodeId);
      else { form.append("lat", String(gps!.lat)); form.append("lon", String(gps!.lon)); }
      if (obs.trim()) form.append("remarks", obs.trim());
      if (planId != null) form.append("visit_plan_id", String(planId));
      form.append("file", file);
      logger.mutate(form);
    }
  };

  const submissionError = mode === "manometro" ? spot.error : logger.error;
  const m = metrics.data;

  return (
    // html/body are 100vh without scroll (the map fills the viewport): this view defines its own
    // scrollable container so it works on a phone.
    <div data-testid="campo-scroll" className="h-screen overflow-y-auto bg-surface-base text-[15px] text-fg">
      <header className="sticky top-0 z-40 flex h-14 items-center gap-3 border-b border-line bg-surface-card px-4">
        <AqualityLogo href="/overview" wordmark={false} size={28} label="AQUALITY: ir al centro de operaciones" />
        <div className="flex min-w-0 items-center gap-3 max-sm:flex-col max-sm:items-start max-sm:gap-0">
          <h1 className="max-w-full truncate text-[17px] font-bold tracking-[-0.01em]">Mediciones de campo</h1>
          <span className="hidden truncate text-fg-muted sm:inline">· {network?.name ?? "Red"}</span>
          {network?.is_demo && (
            <DemoBadge className="max-sm:border-0 max-sm:bg-transparent max-sm:p-0 max-sm:leading-3" />
          )}
        </div>
        <Link href="/map" className="ml-auto flex h-10 items-center gap-1.5 rounded-md px-3 text-fg-muted hover:bg-surface-raised hover:text-fg">
          <ArrowLeft className="h-4 w-4" aria-hidden /> Mapa
        </Link>
      </header>

      <main className="mx-auto grid max-w-6xl gap-4 p-4 lg:grid-cols-[minmax(0,420px)_minmax(0,1fr)]">
        {/* ── Form ── */}
        <form onSubmit={send} className="flex flex-col gap-4 rounded-lg bg-surface-card p-4" aria-label="Registrar medición">
          <div role="tablist" aria-label="Tipo de captura" className="grid grid-cols-2 gap-1 rounded-md bg-surface-base p-1">
            {([["manometro", "Manómetro", Gauge], ["logger", "Data-logger (CSV)", FileUp]] as const).map(([k, t, Icon]) => (
              <button
                key={k}
                type="button"
                role="tab"
                aria-selected={mode === k}
                onClick={() => setMode(k)}
                className={`flex h-11 items-center justify-center gap-2 rounded-md font-semibold ${
                  mode === k ? "bg-surface-raised text-fg" : "text-fg-muted hover:text-fg"
                }`}
              >
                <Icon className="h-4 w-4" aria-hidden /> {t}
              </button>
            ))}
          </div>

          {networkId !== null && (
            <VisitPlan
              networkId={networkId}
              planId={planId}
              onPlan={(id) => setPlan({ network: networkId, id })}
              nodeId={nodeId}
              onNode={(id) => { setNodeId(id); setGps(null); }}
            />
          )}

          <NodeSelector
            key={nodeId}
            nodes={nodes}
            loading={loadingNodes}
            value={nodeId}
            onChange={(id) => { setNodeId(id); if (id) setGps(null); }}
          />
          <div className="-mt-2 flex flex-wrap items-center gap-2 text-[13px] text-fg-muted">
            <span>o</span>
            <button type="button" onClick={useLocation} className="flex h-9 items-center gap-1.5 rounded-md border border-line-strong px-3 text-fg hover:bg-surface-raised">
              <Crosshair className="h-4 w-4" aria-hidden /> Usar mi ubicación
            </button>
            {gps && !nodeId && (
              <span>
                GPS {gps.lat.toFixed(5)}, {gps.lon.toFixed(5)} (±{Math.round(gps.precision)} m): se asignará el nudo más cercano (≤ 50 m)
              </span>
            )}
            {gpsStatus && <span>{gpsStatus}</span>}
          </div>

          {mode === "manometro" ? (
            <>
              <div className="grid grid-cols-[1fr_110px] gap-2">
                <div>
                  <label htmlFor="campo-presion" className={tag}>Presión leída</label>
                  <input id="campo-presion" inputMode="decimal" className={`${field} metric-value`} placeholder="p. ej. 18,5" value={pressure} onChange={(e) => setPressure(e.target.value)} />
                </div>
                <div>
                  <label htmlFor="campo-unidad" className={tag}>Unidad</label>
                  <select id="campo-unidad" className={field} value={unit} onChange={(e) => setUnit(e.target.value)}>
                    {UNITS.map((u) => <option key={u.v} value={u.v}>{u.t}</option>)}
                  </select>
                </div>
              </div>
              <div>
                <label htmlFor="campo-fecha" className={tag}>Fecha y hora de la lectura (hora de Colombia)</label>
                <input id="campo-fecha" type="datetime-local" className={field} value={date} onChange={(e) => setDate(e.target.value)} />
              </div>
            </>
          ) : (
            <>
              <div>
                <label htmlFor="campo-archivo" className={tag}>Archivo CSV</label>
                <input id="campo-archivo" type="file" accept=".csv,.txt,text/csv" className={`${field} pt-2`} onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
                <p className="mt-1 text-[13px] text-fg-subtle">
                  Columnas: fecha (<code>fecha_hora</code>, <code>timestamp</code> o <code>fecha</code>) y presión (<code>presion_mca</code>, <code>presion</code> o <code>valor</code>). Separador coma o punto y coma.
                </p>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label htmlFor="campo-unidad-l" className={tag}>Unidad del logger</label>
                  <select id="campo-unidad-l" className={field} value={unit} onChange={(e) => setUnit(e.target.value)}>
                    {UNITS.map((u) => <option key={u.v} value={u.v}>{u.t}</option>)}
                  </select>
                </div>
                <div>
                  <label htmlFor="campo-zona" className={tag}>Zona horaria</label>
                  <select id="campo-zona" className={field} value={zone} onChange={(e) => setZone(e.target.value)}>
                    <option value="America/Bogota">Colombia (UTC−5)</option>
                    <option value="UTC">UTC</option>
                  </select>
                </div>
              </div>
            </>
          )}

          <div>
            <label htmlFor="campo-instrumento" className={tag}>Código del instrumento</label>
            <input id="campo-instrumento" className={`${field} font-mono`} placeholder="p. ej. MAN-07" value={instrument} onChange={(e) => setInstrument(e.target.value)} />
          </div>
          <div>
            <label htmlFor="campo-obs" className={tag}>Observaciones (opcional)</label>
            <textarea id="campo-obs" rows={2} className={`${field} h-auto py-2`} placeholder="Ubicación exacta de la toma, estado del medidor…" value={obs} onChange={(e) => setObs(e.target.value)} />
          </div>

          {errorForm && <Alert>{errorForm}</Alert>}
          {submissionError != null && <Alert>{describeApiError(submissionError)}</Alert>}

          <button
            type="submit"
            disabled={sending}
            className="flex h-12 items-center justify-center gap-2 rounded-md bg-fg font-bold text-surface-base hover:bg-fg/90 disabled:opacity-60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-steel"
          >
            {sending && <BusyInline className="" />}
            {mode === "manometro" ? "Registrar y comparar" : "Subir y comparar"}
          </button>
        </form>

        {/* ── Result, metrics and history ── */}
        <div className="flex min-w-0 flex-col gap-4">
          {mode === "manometro" && spot.data && <SpotResultCard r={spot.data} />}
          {mode === "logger" && logger.data && <LoggerResultCard r={logger.data} />}

          <section aria-label="Error real del gemelo" className="rounded-lg bg-surface-card p-4">
            <h2 className="text-[17px] font-bold">Error real del gemelo en {network?.name ?? "la red"}</h2>
            {metrics.error ? (
              <Alert>{describeApiError(metrics.error)}</Alert>
            ) : !m ? (
              <p className="text-fg-muted">Cargando…</p>
            ) : m.compared === 0 ? (
              <p className="mt-1 text-fg-muted">
                Sin datos reales disponibles aún: registre la primera medición para conocer el error del modelo.
              </p>
            ) : (
              <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div><dt className="text-[13px] text-fg-muted">MAE</dt><dd className="metric-value text-[26px] font-bold">{fmtNum(m.mae_mwc, 2)}<span className="ml-1 text-[15px] font-normal">mca</span></dd></div>
                <div><dt className="text-[13px] text-fg-muted">RMSE</dt><dd className="metric-value text-[26px] font-bold">{fmtNum(m.rmse_mwc, 2)}<span className="ml-1 text-[15px] font-normal">mca</span></dd></div>
                <div><dt className="text-[13px] text-fg-muted">Sesgo</dt><dd className="metric-value text-[19px] font-bold"><Delta delta={m.bias_mwc} /></dd></div>
                <div>
                  <dt className="text-[13px] text-fg-muted" title={m.validation_thresholds.warning.rule ?? undefined}>
                    {m.validation_thresholds.warning.value != null
                      ? `Dentro de ±${fmtNum(m.validation_thresholds.warning.value, 1)} mca`
                      : "Dentro del umbral de advertencia"}
                  </dt>
                  <dd className="metric-value text-[26px] font-bold">
                    {m.pct_within_warning != null ? `${fmtNum(m.pct_within_warning, 0)} %` : "Sin datos"}
                  </dd>
                </div>
              </dl>
            )}
            {m && (
              <p className="mt-2 text-[13px] text-fg-muted">
                {fmtInt(m.compared)} lecturas comparadas en {fmtInt(m.measured_nodes)} de {fmtInt(m.total_nodes)} nodos
                {summary.data && ` · ${fmtNum(summary.data.field_validated_percentage, 1)} % de la red en N3`}.
                Diferencia = medido − simulado de la misma hora.
              </p>
            )}
          </section>

          <section aria-label="Historial de mediciones" className="rounded-lg bg-surface-card p-4">
            <h2 className="mb-2 text-[17px] font-bold">Últimas mediciones</h2>
            {history.error ? (
              <Alert>{describeApiError(history.error)}</Alert>
            ) : history.data && history.data.length === 0 ? (
              <p className="text-fg-muted">Todavía no hay mediciones de campo en esta red.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[520px] text-left text-[15px]">
                  <thead className="text-[13px] text-fg-muted">
                    <tr>
                      <th className="py-1.5 font-semibold">Fecha</th>
                      <th className="py-1.5 font-semibold">Nodo</th>
                      <th className="py-1.5 text-right font-semibold">Medido</th>
                      <th className="py-1.5 text-right font-semibold">Simulado</th>
                      <th className="py-1.5 text-right font-semibold">Diferencia</th>
                      <th className="py-1.5 pl-3 font-semibold">Origen</th>
                    </tr>
                  </thead>
                  <tbody className="metric-value">
                    {(history.data ?? []).map((h) => (
                      <tr key={h.id} className="border-t border-line">
                        <td className="py-1.5">{fmtDateTime(h.measured_at)}</td>
                        <td className="py-1.5 font-mono">{h.node_id}</td>
                        <td className="py-1.5 text-right">{fmtNum(h.pressure_mwc, 2)}</td>
                        <td className="py-1.5 text-right">{h.simulated_pressure_mwc != null ? fmtNum(h.simulated_pressure_mwc, 2) : "—"}</td>
                        <td className="py-1.5 text-right"><Delta delta={h.delta_mwc} /></td>
                        <td className="py-1.5 pl-3 text-fg-muted">{h.capture_type === "datalogger_csv" ? "Logger" : "Manómetro"} · {h.instrument_code}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      </main>
    </div>
  );
}
