// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowLeft, Crosshair, FileUp, Gauge } from "lucide-react";
import AqualityLogo from "@/components/brand/AqualityLogo";
import { useRedes } from "@/hooks/useNetworks";
import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import { useMapStore } from "@/store/mapStore";
import { useNodosRed, type NodoRed } from "@/hooks/useNetworkNodes";
import {
  useMedicionesCampo,
  useMetricasCampo,
  useRegistrarPuntual,
  useResumenConfianza,
  useSubirDatalogger,
  type ResultadoDatalogger,
  type ResultadoPuntual,
} from "@/hooks/useFieldMeasurements";
import { describeApiError } from "@/lib/api/errors";
import { fmtDateTime, fmtInt, fmtNum, isoDesdeLocalColombia, localColombia } from "@/lib/format";
import { semaforoDelta } from "@/lib/maplibre/styles";
import { useUmbralesValidacion } from "@/hooks/usePressureThresholds";
import { usePlan, usePlanes, type DetallePlan } from "@/hooks/useVisits";
import { OcupadoEnLinea } from "@/components/status/Busy";

const NIVEL_TXT: Record<number, string> = {
  0: "N0 · Topología",
  1: "N1 · Simulado",
  2: "N2 · Calibrado (facturación)",
  3: "N3 · Validado en campo",
};
const UNIDADES = [
  { v: "mca", t: "mca" },
  { v: "psi", t: "psi" },
  { v: "bar", t: "bar" },
  { v: "kpa", t: "kPa" },
];
const CLAVE_INSTRUMENTO = "aquality.campo.instrumento";

const campo =
  "h-11 w-full rounded-md border border-line-strong bg-surface-raised px-3 text-[15px] text-fg " +
  "placeholder:text-fg-subtle focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-steel";
const etiqueta = "mb-1 block text-[13px] font-semibold text-fg-muted";

function leerStorage(k: string): string {
  try {
    return window.localStorage.getItem(k) ?? "";
  } catch {
    return "";
  }
}
function guardarStorage(k: string, v: string) {
  try {
    window.localStorage.setItem(k, v);
  } catch {
    /* almacenamiento no disponible: es solo una comodidad */
  }
}

/** "13,5" o "13.5" → 13.5 ; vacío o inválido → null */
function parseNum(txt: string): number | null {
  const v = Number(txt.trim().replace(",", "."));
  return txt.trim() !== "" && Number.isFinite(v) ? v : null;
}

/** Ahora en hora de Colombia, para el campo de fecha y hora de la lectura. */
function ahoraLocal(): string {
  return localColombia(new Date());
}

/** Δ medido − simulado con su semáforo (umbrales de auditoria_reglas, F6). */
function Delta({ delta }: { delta: number | null }) {
  const { validacion } = useUmbralesValidacion(useActiveNetworkId());
  if (delta == null) return <span className="text-fg-subtle">—</span>;
  const txt = `${delta > 0 ? "+" : ""}${fmtNum(delta, 2)} mca`;
  const semaforo = semaforoDelta(Math.abs(delta), validacion);
  if (semaforo === "alarma")
    return <span className="rounded bg-status-alarm px-1.5 font-bold text-surface-base">■ {txt}</span>;
  if (semaforo === "advertencia")
    return <span className="font-bold text-status-warning">▲ {txt}</span>;
  return <span>{txt}</span>;
}

function Alerta({ children }: { children: React.ReactNode }) {
  return (
    <p role="alert" className="rounded-md bg-status-alarm px-3 py-2 text-[15px] font-bold text-surface-base">
      ■ {children}
    </p>
  );
}

// ─────────────────────────────── Selector de nodo ───────────────────────────

function SelectorNodo({
  nodos,
  cargando,
  valor,
  onChange,
}: {
  nodos: NodoRed[];
  cargando: boolean;
  valor: string;
  onChange: (id: string) => void;
}) {
  // El padre remonta este componente (key) cuando cambia el nodo elegido
  const [texto, setTexto] = useState(valor);
  const [abierto, setAbierto] = useState(false);
  const opciones = useMemo(() => {
    const q = texto.trim().toLowerCase();
    return nodos.filter((n) => n.tipo === "junction" && (!q || n.id.toLowerCase().includes(q))).slice(0, 8);
  }, [nodos, texto]);

  return (
    <div className="relative">
      <label htmlFor="campo-nodo" className={etiqueta}>Nodo</label>
      <input
        id="campo-nodo"
        role="combobox"
        aria-expanded={abierto}
        aria-controls="campo-nodo-lista"
        autoComplete="off"
        className={`${campo} font-mono`}
        placeholder={cargando ? "Cargando nodos…" : "Buscar por ID (p. ej. BQ_…)"}
        value={texto}
        onChange={(e) => {
          setTexto(e.target.value);
          setAbierto(true);
        }}
        onFocus={() => setAbierto(true)}
        onBlur={() => {
          setTimeout(() => setAbierto(false), 150);
          if (texto.trim() === "" && valor) onChange("");
        }}
      />
      {abierto && opciones.length > 0 && (
        <ul
          id="campo-nodo-lista"
          role="listbox"
          className="absolute z-30 mt-1 max-h-64 w-full overflow-y-auto rounded-md border border-line bg-surface-raised"
        >
          {opciones.map((n) => (
            <li key={n.id} role="option" aria-selected={n.id === valor}>
              <button
                type="button"
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => {
                  onChange(n.id);
                  setTexto(n.id);
                  setAbierto(false);
                }}
                className="flex min-h-[44px] w-full items-center justify-between gap-2 px-3 text-left hover:bg-line"
              >
                <span className="font-mono text-[15px]">{n.id}</span>
                <span className="text-[13px] text-fg-subtle">{NIVEL_TXT[n.nivel]}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

// ─────────────────────────────── Plan de visita (F12) ───────────────────────

/** Lectura contra un plan preparado por la oficina: elegir el punto pendiente. */
function PlanDeVisita({
  redId,
  planId,
  onPlan,
  nodoId,
  onNodo,
}: {
  redId: number;
  planId: number | null;
  onPlan: (id: number | null) => void;
  nodoId: string;
  onNodo: (id: string) => void;
}) {
  const planes = usePlanes(redId);
  const abiertos = (planes.data ?? []).filter((p) => p.estado === "abierto");
  const { data: plan } = usePlan(planId);
  const actual: DetallePlan | undefined = plan && plan.red.id === redId ? plan : undefined;
  const punto = actual?.puntos.find((p) => p.nodo_id === nodoId);

  return (
    <div className="flex flex-col gap-2" data-testid="campo-plan">
      <div>
        <label htmlFor="campo-plan-sel" className={etiqueta}>Plan de visita (opcional)</label>
        <select
          id="campo-plan-sel"
          className={campo}
          value={planId ?? ""}
          onChange={(e) => onPlan(e.target.value ? Number(e.target.value) : null)}
        >
          <option value="">{abiertos.length ? "Sin plan: lectura suelta" : "Sin planes abiertos en esta red"}</option>
          {abiertos.map((p) => (
            <option key={p.id} value={p.id}>
              {p.nombre} · {p.cubiertos}/{p.puntos} cubiertos
            </option>
          ))}
        </select>
      </div>
      {actual && (
        <>
          <p className="text-[13px] text-fg-muted" data-testid="campo-plan-cobertura">
            Cubiertos {fmtInt(actual.cobertura.cubiertos)} de {fmtInt(actual.cobertura.total)}. Elija el punto que va a registrar:
          </p>
          <div className="flex flex-wrap gap-1.5">
            {actual.puntos.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => onNodo(p.nodo_id)}
                aria-pressed={p.nodo_id === nodoId}
                data-testid="campo-plan-punto"
                className={`flex h-11 items-center gap-1.5 rounded-md border px-3 text-[13px] ${
                  p.nodo_id === nodoId ? "border-steel bg-surface-raised text-fg" : "border-line-strong text-fg-muted hover:text-fg"
                }`}
              >
                <span className="metric-value">{p.numero}.</span>
                <span className="font-mono">{p.nodo_id}</span>
                {p.lectura ? <span>· registrado</span> : <span>· pendiente</span>}
              </button>
            ))}
          </div>
          {punto && (
            <p className="text-[13px] text-fg-muted">
              {punto.presion_esperada_mca != null
                ? `Presión esperada ${fmtNum(punto.presion_esperada_mca, 1)} mca (banda ${fmtNum(punto.banda_min_mca, 1)}–${fmtNum(punto.banda_max_mca, 1)}), simulada; no es una medición.`
                : "Sin simulación para esa hora."}
              {punto.acceso ? ` Acceso: ${punto.acceso}.` : ""} Instrumento: {punto.instrumento}.
            </p>
          )}
          {nodoId && !punto && (
            <p className="text-[13px] font-bold text-status-warning">▲ El nodo elegido no es un punto del plan: elija uno de la lista.</p>
          )}
        </>
      )}
    </div>
  );
}

// ─────────────────────────────── Resultados ───────────────────────────────

function ResultadoPuntualCard({ r }: { r: ResultadoPuntual }) {
  return (
    <section aria-label="Medido vs simulado" data-testid="resultado-puntual" className="rounded-lg bg-surface-card p-4">
      <h2 className="text-[17px] font-bold">Medido vs simulado · <span className="font-mono">{r.nodo_id}</span></h2>
      <p className="text-[13px] text-fg-muted">
        {fmtDateTime(r.fecha_hora)}
        {r.distancia_nodo_m != null && ` · GPS a ${fmtNum(r.distancia_nodo_m, 0)} m del nodo`}
      </p>
      <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div><dt className="text-[13px] text-fg-muted">Medido</dt><dd className="metric-value text-[26px] font-bold">{fmtNum(r.presion_mca, 2)}<span className="ml-1 text-[15px] font-normal">mca</span></dd></div>
        <div><dt className="text-[13px] text-fg-muted">Simulado (misma hora)</dt><dd className="metric-value text-[26px] font-bold">{r.presion_simulada_mca != null ? fmtNum(r.presion_simulada_mca, 2) : "—"}<span className="ml-1 text-[15px] font-normal">mca</span></dd></div>
        <div><dt className="text-[13px] text-fg-muted">Diferencia</dt><dd className="metric-value text-[19px] font-bold"><Delta delta={r.delta_mca} /></dd></div>
        <div><dt className="text-[13px] text-fg-muted">Error</dt><dd className="metric-value text-[19px] font-bold">{r.error_porcentual != null ? `${fmtNum(r.error_porcentual, 1)} %` : "—"}</dd></div>
      </dl>
      {!r.comparada && (
        <p className="mt-3 rounded-md border border-status-warning px-3 py-2 text-[15px] text-status-warning">
          ▲ Guardada sin comparar: {r.motivo_sin_comparacion}. El nodo no cambia de nivel.
        </p>
      )}
      <p className="mt-3 text-[15px]" data-testid="impacto-confianza">
        Confianza del nodo: {r.confianza_antes ? NIVEL_TXT[r.confianza_antes.nivel] : "sin calcular"} →{" "}
        <strong>{r.confianza_despues ? NIVEL_TXT[r.confianza_despues.nivel] : "sin calcular"}</strong>
      </p>
    </section>
  );
}

function ResultadoLoggerCard({ r }: { r: ResultadoDatalogger }) {
  return (
    <section aria-label="Resultado del data-logger" data-testid="resultado-datalogger" className="rounded-lg bg-surface-card p-4">
      <h2 className="text-[17px] font-bold">Data-logger · <span className="font-mono">{r.nodo_id}</span></h2>
      <p className="text-[13px] text-fg-muted">
        {r.desde && r.hasta ? `${fmtDateTime(r.desde)} a ${fmtDateTime(r.hasta)}` : "Sin filas válidas"}
      </p>
      <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div><dt className="text-[13px] text-fg-muted">Guardadas</dt><dd className="metric-value text-[26px] font-bold">{fmtInt(r.insertadas)}<span className="ml-1 text-[15px] font-normal">de {fmtInt(r.filas_csv)}</span></dd></div>
        <div><dt className="text-[13px] text-fg-muted">Comparadas</dt><dd className="metric-value text-[26px] font-bold">{fmtInt(r.comparadas)}</dd></div>
        <div><dt className="text-[13px] text-fg-muted">MAE del lote</dt><dd className="metric-value text-[19px] font-bold">{r.mae_mca != null ? `${fmtNum(r.mae_mca, 2)} mca` : "—"}</dd></div>
        <div><dt className="text-[13px] text-fg-muted">Sesgo (medido − sim.)</dt><dd className="metric-value text-[19px] font-bold"><Delta delta={r.sesgo_mca} /></dd></div>
      </dl>
      {(r.duplicadas > 0 || r.sin_simulacion > 0) && (
        <p className="mt-2 text-[15px] text-fg-muted">
          {r.duplicadas > 0 && `${fmtInt(r.duplicadas)} ya existían (ignoradas). `}
          {r.sin_simulacion > 0 && `${fmtInt(r.sin_simulacion)} sin simulación de su hora (guardadas sin comparar).`}
        </p>
      )}
      {r.rechazadas.length > 0 && (
        <details className="mt-2 text-[15px]">
          <summary className="cursor-pointer text-status-warning">▲ {fmtInt(r.rechazadas.length)} filas rechazadas</summary>
          <ul className="mt-1 max-h-40 overflow-y-auto text-[13px] text-fg-muted">
            {r.rechazadas.map((x) => <li key={x.linea}>Línea {x.linea}: {x.error}</li>)}
          </ul>
        </details>
      )}
      <p className="mt-3 text-[15px]" data-testid="impacto-confianza">
        Confianza del nodo: {r.confianza_antes ? NIVEL_TXT[r.confianza_antes.nivel] : "sin calcular"} →{" "}
        <strong>{r.confianza_despues ? NIVEL_TXT[r.confianza_despues.nivel] : "sin calcular"}</strong>
      </p>
    </section>
  );
}

// ─────────────────────────────── Página ───────────────────────────────────

export default function CampoPage() {
  const params = useSearchParams();
  const { data: redes } = useRedes();
  const seleccionada = useMapStore((s) => s.selectedNetworkId);
  const setNetworkId = useMapStore((s) => s.setNetworkId);

  // ?red= del enlace "Registrar medición aquí" del mapa
  useEffect(() => {
    const r = Number(params.get("red"));
    if (r && r !== seleccionada) setNetworkId(r);
  }, [params, seleccionada, setNetworkId]);

  const redId = useActiveNetworkId();
  const red = redes?.find((r) => r.id === redId);
  const { data: nodos = [], isLoading: cargandoNodos } = useNodosRed(redId);
  const metricas = useMetricasCampo(redId);
  const resumen = useResumenConfianza(redId);
  const historial = useMedicionesCampo(redId);

  const [modo, setModo] = useState<"manometro" | "logger">("manometro");
  const [nodoId, setNodoId] = useState(params.get("nodo") ?? "");
  const [gps, setGps] = useState<{ lat: number; lon: number; precision: number } | null>(null);
  const [gpsEstado, setGpsEstado] = useState<string | null>(null);
  const [presion, setPresion] = useState("");
  const [unidad, setUnidad] = useState("mca");
  const [fecha, setFecha] = useState(ahoraLocal);
  const [instrumento, setInstrumento] = useState(() =>
    typeof window === "undefined" ? "" : leerStorage(CLAVE_INSTRUMENTO)
  );
  const [obs, setObs] = useState("");
  const [archivo, setArchivo] = useState<File | null>(null);
  const [zona, setZona] = useState("America/Bogota");
  const [errorForm, setErrorForm] = useState<string | null>(null);
  // F12: plan de visita contra el que se registra (?red=&plan= desde /visitas)
  const [plan, setPlan] = useState<{ red: number; id: number | null } | null>(() => {
    const p = Number(params.get("plan"));
    const r = Number(params.get("red"));
    return p && r ? { red: r, id: p } : null;
  });
  const planId = plan && plan.red === redId ? plan.id : null;


  const puntual = useRegistrarPuntual();
  const logger = useSubirDatalogger();
  const enviando = puntual.isPending || logger.isPending;

  const usarUbicacion = () => {
    setGpsEstado("Obteniendo ubicación…");
    if (!("geolocation" in navigator)) {
      setGpsEstado("Este dispositivo no permite obtener la ubicación.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (p) => {
        setGps({ lat: p.coords.latitude, lon: p.coords.longitude, precision: p.coords.accuracy });
        setNodoId("");
        setGpsEstado(null);
      },
      (e) => setGpsEstado(`No se pudo obtener la ubicación: ${e.message}`),
      { enableHighAccuracy: true, timeout: 15000 }
    );
  };

  const enviar = (e: React.FormEvent) => {
    e.preventDefault();
    setErrorForm(null);
    if (redId === null) return setErrorForm("Elija la red en la que tomó la lectura.");
    if (!nodoId && !gps) return setErrorForm("Elija el nodo o use su ubicación GPS.");
    if (!instrumento.trim()) return setErrorForm("Indique el código del instrumento.");
    guardarStorage(CLAVE_INSTRUMENTO, instrumento.trim());
    const ubicacion = nodoId ? { nodo_id: nodoId } : { lat: gps!.lat, lon: gps!.lon };

    if (modo === "manometro") {
      const valor = parseNum(presion);
      if (valor == null) return setErrorForm("Escriba la presión leída (número).");
      if (!fecha) return setErrorForm("Indique fecha y hora de la lectura.");
      puntual.mutate({
        red_id: redId, ...ubicacion, presion: valor, unidad,
        fecha_hora: isoDesdeLocalColombia(fecha), instrumento_codigo: instrumento.trim(),
        observaciones: obs.trim() || undefined,
        ...(planId != null ? { plan_visita_id: planId } : {}),
      });
    } else {
      if (!archivo) return setErrorForm("Seleccione el archivo CSV del data-logger.");
      const form = new FormData();
      form.append("red_id", String(redId));
      form.append("instrumento_codigo", instrumento.trim());
      form.append("unidad", unidad);
      form.append("zona_horaria", zona);
      if (nodoId) form.append("nodo_id", nodoId);
      else { form.append("lat", String(gps!.lat)); form.append("lon", String(gps!.lon)); }
      if (obs.trim()) form.append("observaciones", obs.trim());
      if (planId != null) form.append("plan_visita_id", String(planId));
      form.append("file", archivo);
      logger.mutate(form);
    }
  };

  const errorEnvio = modo === "manometro" ? puntual.error : logger.error;
  const m = metricas.data;

  return (
    // html/body son 100vh sin scroll (el mapa ocupa el viewport): esta vista
    // define su propio contenedor desplazable para que funcione en celular.
    <div data-testid="campo-scroll" className="h-screen overflow-y-auto bg-surface-base text-[15px] text-fg">
      <header className="sticky top-0 z-40 flex h-14 items-center gap-3 border-b border-line bg-surface-card px-4">
        <AqualityLogo href="/overview" wordmark={false} size={28} label="AQUALITY: ir al centro de operaciones" />
        <h1 className="truncate text-[17px] font-bold tracking-[-0.01em]">Mediciones de campo</h1>
        <span className="hidden truncate text-fg-muted sm:inline">· {red?.nombre ?? "Red"}</span>
        <Link href="/map" className="ml-auto flex h-10 items-center gap-1.5 rounded-md px-3 text-fg-muted hover:bg-surface-raised hover:text-fg">
          <ArrowLeft className="h-4 w-4" aria-hidden /> Mapa
        </Link>
      </header>

      <main className="mx-auto grid max-w-6xl gap-4 p-4 lg:grid-cols-[minmax(0,420px)_minmax(0,1fr)]">
        {/* ── Formulario ── */}
        <form onSubmit={enviar} className="flex flex-col gap-4 rounded-lg bg-surface-card p-4" aria-label="Registrar medición">
          <div role="tablist" aria-label="Tipo de captura" className="grid grid-cols-2 gap-1 rounded-md bg-surface-base p-1">
            {([["manometro", "Manómetro", Gauge], ["logger", "Data-logger (CSV)", FileUp]] as const).map(([k, t, Icon]) => (
              <button
                key={k}
                type="button"
                role="tab"
                aria-selected={modo === k}
                onClick={() => setModo(k)}
                className={`flex h-11 items-center justify-center gap-2 rounded-md font-semibold ${
                  modo === k ? "bg-surface-raised text-fg" : "text-fg-muted hover:text-fg"
                }`}
              >
                <Icon className="h-4 w-4" aria-hidden /> {t}
              </button>
            ))}
          </div>

          {redId !== null && (
            <PlanDeVisita
              redId={redId}
              planId={planId}
              onPlan={(id) => setPlan({ red: redId, id })}
              nodoId={nodoId}
              onNodo={(id) => { setNodoId(id); setGps(null); }}
            />
          )}

          <SelectorNodo
            key={nodoId}
            nodos={nodos}
            cargando={cargandoNodos}
            valor={nodoId}
            onChange={(id) => { setNodoId(id); if (id) setGps(null); }}
          />
          <div className="-mt-2 flex flex-wrap items-center gap-2 text-[13px] text-fg-muted">
            <span>o</span>
            <button type="button" onClick={usarUbicacion} className="flex h-9 items-center gap-1.5 rounded-md border border-line-strong px-3 text-fg hover:bg-surface-raised">
              <Crosshair className="h-4 w-4" aria-hidden /> Usar mi ubicación
            </button>
            {gps && !nodoId && (
              <span>
                GPS {gps.lat.toFixed(5)}, {gps.lon.toFixed(5)} (±{Math.round(gps.precision)} m): se asignará el nudo más cercano (≤ 50 m)
              </span>
            )}
            {gpsEstado && <span>{gpsEstado}</span>}
          </div>

          {modo === "manometro" ? (
            <>
              <div className="grid grid-cols-[1fr_110px] gap-2">
                <div>
                  <label htmlFor="campo-presion" className={etiqueta}>Presión leída</label>
                  <input id="campo-presion" inputMode="decimal" className={`${campo} metric-value`} placeholder="p. ej. 18,5" value={presion} onChange={(e) => setPresion(e.target.value)} />
                </div>
                <div>
                  <label htmlFor="campo-unidad" className={etiqueta}>Unidad</label>
                  <select id="campo-unidad" className={campo} value={unidad} onChange={(e) => setUnidad(e.target.value)}>
                    {UNIDADES.map((u) => <option key={u.v} value={u.v}>{u.t}</option>)}
                  </select>
                </div>
              </div>
              <div>
                <label htmlFor="campo-fecha" className={etiqueta}>Fecha y hora de la lectura (hora de Colombia)</label>
                <input id="campo-fecha" type="datetime-local" className={campo} value={fecha} onChange={(e) => setFecha(e.target.value)} />
              </div>
            </>
          ) : (
            <>
              <div>
                <label htmlFor="campo-archivo" className={etiqueta}>Archivo CSV</label>
                <input id="campo-archivo" type="file" accept=".csv,.txt,text/csv" className={`${campo} pt-2`} onChange={(e) => setArchivo(e.target.files?.[0] ?? null)} />
                <p className="mt-1 text-[13px] text-fg-subtle">
                  Columnas: fecha (<code>fecha_hora</code>, <code>timestamp</code> o <code>fecha</code>) y presión (<code>presion_mca</code>, <code>presion</code> o <code>valor</code>). Separador coma o punto y coma.
                </p>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label htmlFor="campo-unidad-l" className={etiqueta}>Unidad del logger</label>
                  <select id="campo-unidad-l" className={campo} value={unidad} onChange={(e) => setUnidad(e.target.value)}>
                    {UNIDADES.map((u) => <option key={u.v} value={u.v}>{u.t}</option>)}
                  </select>
                </div>
                <div>
                  <label htmlFor="campo-zona" className={etiqueta}>Zona horaria</label>
                  <select id="campo-zona" className={campo} value={zona} onChange={(e) => setZona(e.target.value)}>
                    <option value="America/Bogota">Colombia (UTC−5)</option>
                    <option value="UTC">UTC</option>
                  </select>
                </div>
              </div>
            </>
          )}

          <div>
            <label htmlFor="campo-instrumento" className={etiqueta}>Código del instrumento</label>
            <input id="campo-instrumento" className={`${campo} font-mono`} placeholder="p. ej. MAN-07" value={instrumento} onChange={(e) => setInstrumento(e.target.value)} />
          </div>
          <div>
            <label htmlFor="campo-obs" className={etiqueta}>Observaciones (opcional)</label>
            <textarea id="campo-obs" rows={2} className={`${campo} h-auto py-2`} placeholder="Ubicación exacta de la toma, estado del medidor…" value={obs} onChange={(e) => setObs(e.target.value)} />
          </div>

          {errorForm && <Alerta>{errorForm}</Alerta>}
          {errorEnvio != null && <Alerta>{describeApiError(errorEnvio)}</Alerta>}

          <button
            type="submit"
            disabled={enviando}
            className="flex h-12 items-center justify-center gap-2 rounded-md bg-fg font-bold text-surface-base hover:bg-fg/90 disabled:opacity-60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-steel"
          >
            {enviando && <OcupadoEnLinea className="" />}
            {modo === "manometro" ? "Registrar y comparar" : "Subir y comparar"}
          </button>
        </form>

        {/* ── Resultado, métricas e historial ── */}
        <div className="flex min-w-0 flex-col gap-4">
          {modo === "manometro" && puntual.data && <ResultadoPuntualCard r={puntual.data} />}
          {modo === "logger" && logger.data && <ResultadoLoggerCard r={logger.data} />}

          <section aria-label="Error real del gemelo" className="rounded-lg bg-surface-card p-4">
            <h2 className="text-[17px] font-bold">Error real del gemelo en {red?.nombre ?? "la red"}</h2>
            {metricas.error ? (
              <Alerta>{describeApiError(metricas.error)}</Alerta>
            ) : !m ? (
              <p className="text-fg-muted">Cargando…</p>
            ) : m.comparadas === 0 ? (
              <p className="mt-1 text-fg-muted">
                Sin datos reales disponibles aún: registre la primera medición para conocer el error del modelo.
              </p>
            ) : (
              <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div><dt className="text-[13px] text-fg-muted">MAE</dt><dd className="metric-value text-[26px] font-bold">{fmtNum(m.mae_mca, 2)}<span className="ml-1 text-[15px] font-normal">mca</span></dd></div>
                <div><dt className="text-[13px] text-fg-muted">RMSE</dt><dd className="metric-value text-[26px] font-bold">{fmtNum(m.rmse_mca, 2)}<span className="ml-1 text-[15px] font-normal">mca</span></dd></div>
                <div><dt className="text-[13px] text-fg-muted">Sesgo</dt><dd className="metric-value text-[19px] font-bold"><Delta delta={m.sesgo_mca} /></dd></div>
                <div>
                  <dt className="text-[13px] text-fg-muted" title={m.umbrales_validacion.advertencia.regla ?? undefined}>
                    {m.umbrales_validacion.advertencia.valor != null
                      ? `Dentro de ±${fmtNum(m.umbrales_validacion.advertencia.valor, 1)} mca`
                      : "Dentro del umbral de advertencia"}
                  </dt>
                  <dd className="metric-value text-[26px] font-bold">
                    {m.pct_dentro_advertencia != null ? `${fmtNum(m.pct_dentro_advertencia, 0)} %` : "Sin datos"}
                  </dd>
                </div>
              </dl>
            )}
            {m && (
              <p className="mt-2 text-[13px] text-fg-muted">
                {fmtInt(m.comparadas)} lecturas comparadas en {fmtInt(m.nodos_medidos)} de {fmtInt(m.total_nodos)} nodos
                {resumen.data && ` · ${fmtNum(resumen.data.porcentaje_validado_campo, 1)} % de la red en N3`}.
                Diferencia = medido − simulado de la misma hora.
              </p>
            )}
          </section>

          <section aria-label="Historial de mediciones" className="rounded-lg bg-surface-card p-4">
            <h2 className="mb-2 text-[17px] font-bold">Últimas mediciones</h2>
            {historial.error ? (
              <Alerta>{describeApiError(historial.error)}</Alerta>
            ) : historial.data && historial.data.length === 0 ? (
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
                    {(historial.data ?? []).map((h) => (
                      <tr key={h.id} className="border-t border-line">
                        <td className="py-1.5">{fmtDateTime(h.fecha_hora)}</td>
                        <td className="py-1.5 font-mono">{h.nodo_id}</td>
                        <td className="py-1.5 text-right">{fmtNum(h.presion_mca, 2)}</td>
                        <td className="py-1.5 text-right">{h.presion_simulada_mca != null ? fmtNum(h.presion_simulada_mca, 2) : "—"}</td>
                        <td className="py-1.5 text-right"><Delta delta={h.delta_mca} /></td>
                        <td className="py-1.5 pl-3 text-fg-muted">{h.tipo_captura === "datalogger_csv" ? "Logger" : "Manómetro"} · {h.instrumento_codigo}</td>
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
