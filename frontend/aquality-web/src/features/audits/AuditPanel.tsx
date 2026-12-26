// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import Link from "next/link";
import React, { useEffect, useMemo, useState } from "react";
import { ArrowLeft, FileDown, Play, Plus, ScanSearch } from "lucide-react";
import ModulePanel from "@/components/layout/ModulePanel";
import { useNetworks } from "@/hooks/useNetworks";
import {
  downloadOpinion,
  useUpdateRule,
  useConfirmConnections,
  useCreateProject,
  useDiagnose,
  useExecuteAudit,
  useAuditProject,
  useAuditProjects,
  useAuditRules,
  useAuditResult,
  type Diagnosis,
  type AuditError,
  type Rule,
  type DiagnosisResult,
  type Verdict,
} from "@/hooks/useAudits";
import { describeApiError } from "@/lib/api/errors";
import { describeWaitError } from "@/lib/tasks/wait";
import ErrorWithRetry from "@/components/ErrorWithRetry";
import { EndorsementSummary } from "@/features/signatures/RuleEndorsement";
import { fmtDateTime, fmtInt, fmtNum } from "@/lib/format";
import { SOURCE_TYPE_TEXT, useMapAudit, type Severity } from "./store";
import { BusyInline } from "@/components/status/Busy";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { ExceptionView, ExceptionForm, ImpactOnExistingView } from "./ImpactOnExisting";

const field =
  "h-11 w-full rounded-md border border-line-strong bg-surface-raised px-3 text-[15px] text-fg " +
  "placeholder:text-fg-subtle focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-steel";
const tag = "mb-1 block text-[13px] font-semibold text-fg-muted";
const primaryButton =
  "flex h-11 w-full items-center justify-center gap-2 rounded-md bg-fg font-bold text-surface-base " +
  "hover:bg-fg/90 disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-steel";
const secondaryButton =
  "flex h-11 items-center justify-center gap-2 rounded-md border border-line-strong px-3 font-semibold " +
  "hover:bg-surface-raised disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-steel";

const SCENARIOS: Record<string, string> = {
  estatico: "Estático / demanda mínima",
  qmh: "Hora de máximo consumo",
  eps72: "Extendida 72 h",
  incendio: "Incendio",
  empalme: "Empalme con red existente",
  topologia: "Saneamiento topológico",
  diseno: "Criterios de diseño",
  operacion: "Operación (escenarios y telecontrol)",
};

const ORDER = Object.keys(SCENARIOS);

function isAuditError(e: unknown): e is AuditError {
  return !!e && typeof e === "object" && "status" in e && "detail" in e;
}
function errorText(e: unknown): string {
  return isAuditError(e) ? e.detail : describeApiError(e);
}

function Alert({ children }: { children: React.ReactNode }) {
  return (
    <p role="alert" className="rounded-md bg-status-alarm px-3 py-2 text-[15px] font-bold text-surface-base">
      ■ {children}
    </p>
  );
}

export function VerdictBadge({ v }: { v: Verdict | null }) {
  if (!v) return <span className="text-fg-subtle">Sin auditar</span>;
  if (v === "RECHAZADO")
    return <span data-testid="veredicto" className="rounded bg-status-alarm px-2 py-0.5 font-bold text-surface-base">■ Rechazado</span>;
  if (v === "APROBADO_CON_OBSERVACIONES")
    return <span data-testid="veredicto" className="rounded border border-status-warning px-2 py-0.5 font-bold text-status-warning">▲ Con observaciones</span>;
  return <span data-testid="veredicto" className="rounded border border-line-strong px-2 py-0.5 font-bold">Aprobado</span>;
}

// ─────────────────────────────── Diagnosis ──────────────────────────────

function DiagnosisView({ d, crs }: { d: Diagnosis; crs?: DiagnosisResult["crs"] }) {
  const r = d.summary;
  return (
    <section aria-label="Diagnóstico topológico" data-testid="diagnostico" className="flex flex-col gap-2">
      <h3 className="font-bold">Diagnóstico topológico</h3>
      {crs && (
        <p className="text-[15px]">
          Coordenadas: <strong>{crs.origin}</strong> ({crs.detected ? "detectado" : "indicado"}) → EPSG:4326
        </p>
      )}
      {r && (
        <p className="text-[13px] text-fg-muted">
          {fmtInt(r.junctions as number | undefined)} nudos · {fmtInt(r.pipes as number | undefined)} tuberías ·{" "}
          {fmtInt(r.reservoirs as number | undefined)} embalses · {fmtInt(r.tanks as number | undefined)} tanques ·{" "}
          {fmtInt(r.pipes_with_vertices as number | undefined)} tramos con vértices · {String(r.units ?? "")} / {String(r.headloss_formula ?? "")}
        </p>
      )}
      {d.problems.length === 0 ? (
        <p className="text-[15px]">Sin problemas topológicos.</p>
      ) : (
        <ul className="max-h-48 overflow-y-auto rounded-md border border-line text-[13px]">
          {d.problems.map((p, i) => (
            <li key={i} className="flex gap-2 border-b border-line px-2 py-1.5 last:border-0">
              <span className={p.severity === "bloqueante" ? "font-bold text-status-alarm" : "font-bold text-status-warning"}>
                {p.severity === "bloqueante" ? "■" : "▲"}
              </span>
              <span className="min-w-0">
                <span className="font-mono">{p.element_id}</span> — {p.message}
              </span>
            </li>
          ))}
        </ul>
      )}
      <p className="text-[13px] text-fg-muted">
        {d.blockers} bloqueantes · {d.warnings} advertencias.{" "}
        {d.is_ready_for_audit ? "Apto para auditar." : "Corrija los bloqueantes en el modelo y vuelva a cargarlo."}
      </p>
    </section>
  );
}

// ─────────────────────────────── New project ───────────────────────────

const ZONE_TYPES = [
  ["residencial_unifamiliar", "Residencial unifamiliar"],
  ["residencial_multifamiliar", "Residencial multifamiliar"],
  ["comercial", "Comercial"],
  ["industrial", "Industrial"],
  ["publica", "Pública"],
] as const;

const DECLARED = [
  ["net_supply_rate", "Dotación neta (L/hab·día)"],
  ["altitude_masl", "Altitud (m s. n. m.)"],
  ["k1", "K1"],
  ["k2", "K2"],
  ["losses_pct", "Pérdidas técnicas (%)"],
  ["hydrant_diameter_mm", "Diámetro de los hidrantes (mm, Art. 72)"],
  ["density_pop_ha", "Densidad residencial (hab/ha, Art. 72)"],
] as const;

function NewProject({ onCreated, onBack }: { onCreated: (id: number) => void; onBack: () => void }) {
  const { data: networks } = useNetworks();
  const setNetwork = useMapAudit((s) => s.setNetwork);
  const setFindings = useMapAudit((s) => s.setFindings);
  const [name, setName] = useState("");
  const [type, setType] = useState<"diseno_nuevo" | "ampliacion">("diseno_nuevo");
  const [networkId, setNetworkId] = useState("");
  const [population, setPopulation] = useState("");
  const [contractor, setContractor] = useState("");
  const [supervisingEngineer, setSupervisor] = useState("");
  const [zone, setZone] = useState("");
  const [zoneType, setZoneType] = useState("");
  const [hydrantDistance, setHydrantDistance] = useState("");
  const [declared, setDeclared] = useState<Record<string, string>>({});
  const [crs, setCrs] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [errorForm, setErrorForm] = useState<string | null>(null);
  const diag = useDiagnose();
  const create = useCreateProject();

  const errDiag = diag.error as unknown;
  const candidates = isAuditError(errDiag) ? errDiag.candidate_crs : undefined;

  const base = () => {
    const f = new FormData();
    f.append("type", type);
    if (crs) f.append("crs", crs);
    if (type === "ampliacion" && networkId) f.append("target_network_id", networkId);
    f.append("file", file as File);
    return f;
  };

  const diagnose = () => {
    setErrorForm(null);
    if (!file) return setErrorForm("Seleccione el archivo .inp del proyecto.");
    if (type === "ampliacion" && !networkId) return setErrorForm("Elija la red existente que se amplía.");
    diag.mutate(base(), {
      onSuccess: (d) => {
        setNetwork(d.geojson);
        setFindings([]);
      },
    });
  };

  const createProject = () => {
    setErrorForm(null);
    const designPopulation = Number(population);
    if (name.trim().length < 3) return setErrorForm("Escriba el nombre del proyecto.");
    if (!Number.isInteger(designPopulation) || designPopulation <= 0) return setErrorForm("La población de diseño debe ser un entero positivo (Art. 61).");
    if (!zone) return setErrorForm("Indique si el proyecto está en zona urbana o rural (diámetro mínimo, Art. 63).");
    if (!zoneType) return setErrorForm("Indique el tipo de zona (hidrantes, Arts. 70 y 71).");
    const residential = zoneType.startsWith("residencial");
    const dist = Number(hydrantDistance.replace(",", "."));
    if (!residential && !(dist > 0))
      return setErrorForm("Fuera de zona residencial, escriba la distancia entre hidrantes del cuerpo de bomberos o del prestador (Art. 71).");
    const f = base();
    f.append("name", name.trim());
    f.append("design_population", String(designPopulation));
    f.append("zone", zone);
    f.append("zone_type", zoneType);
    if (!residential) f.append("hydrant_spacing_m", String(dist));
    for (const [k, v] of Object.entries(declared)) if (v.trim()) f.append(k, v.trim().replace(",", "."));
    if (contractor.trim()) f.append("contractor", contractor.trim());
    if (supervisingEngineer.trim()) f.append("supervising_engineer", supervisingEngineer.trim());
    create.mutate(f, { onSuccess: (r) => onCreated(r.id) });
  };

  const d = diag.data;
  return (
    <div className="flex flex-col gap-4">
      <button type="button" onClick={onBack} className="flex items-center gap-1.5 self-start text-fg-muted hover:text-fg">
        <ArrowLeft className="h-4 w-4" aria-hidden /> Proyectos
      </button>
      <p className="text-[13px] text-fg-muted">
        El proyecto se evalúa aislado: nunca modifica la red operativa. Una ampliación se acopla en memoria a una copia del
        modelo existente solo para simular.
      </p>

      <fieldset className="flex flex-col gap-2">
        <legend className={tag}>Tipo de proyecto</legend>
        <div className="grid grid-cols-2 gap-1 rounded-md bg-surface-base p-1">
          {([["diseno_nuevo", "Diseño nuevo"], ["ampliacion", "Ampliación de red"]] as const).map(([v, t]) => (
            <button key={v} type="button" aria-pressed={type === v} onClick={() => setType(v)}
              className={`h-10 rounded-md font-semibold ${type === v ? "bg-surface-raised text-fg" : "text-fg-muted hover:text-fg"}`}>
              {t}
            </button>
          ))}
        </div>
      </fieldset>

      {type === "ampliacion" && (
        <div>
          <label htmlFor="aud-red" className={tag}>Red existente que se amplía</label>
          <select id="aud-red" className={field} value={networkId} onChange={(e) => setNetworkId(e.target.value)}>
            <option value="">Elegir…</option>
            {(networks ?? []).map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
          </select>
        </div>
      )}

      <div>
        <label htmlFor="aud-archivo" className={tag}>Modelo EPANET (.inp)</label>
        <input id="aud-archivo" type="file" accept=".inp" className={`${field} pt-2`}
          onChange={(e) => { setFile(e.target.files?.[0] ?? null); diag.reset(); }} />
      </div>

      <div>
        <label htmlFor="aud-crs" className={tag}>Sistema de coordenadas</label>
        <select id="aud-crs" className={field} value={crs} onChange={(e) => setCrs(e.target.value)}>
          <option value="">Detectar automáticamente</option>
          <option value="EPSG:9377">EPSG:9377 · MAGNA-SIRGAS Origen Nacional</option>
          <option value="EPSG:3116">EPSG:3116 · MAGNA-SIRGAS Bogotá</option>
          <option value="EPSG:3115">EPSG:3115 · MAGNA-SIRGAS Oeste</option>
          <option value="EPSG:4326">EPSG:4326 · Grados (WGS84)</option>
        </select>
        {candidates && candidates.length > 0 && (
          <p className="mt-1 text-[13px] text-status-warning">▲ Coordenadas ambiguas: elija entre {candidates.join(" o ")}.</p>
        )}
      </div>

      <button type="button" className={secondaryButton} onClick={diagnose} disabled={diag.isPending}>
        {diag.isPending ? <BusyInline className="" /> : <ScanSearch className="h-4 w-4" aria-hidden />}
        Diagnosticar
      </button>

      {diag.error != null && (
        <>
          <Alert>{errorText(diag.error)}</Alert>
          {isAuditError(diag.error) && diag.error.diagnosis && <DiagnosisView d={diag.error.diagnosis} />}
        </>
      )}

      {d && (
        <>
          <DiagnosisView d={d.diagnosis} crs={d.crs} />
          {type === "ampliacion" && (
            <p className="text-[15px]">
              {d.connections.length} posibles empalmes con la red existente. Se confirman después de crear el proyecto.
              {(d.existing_demand?.length ?? 0) > 0 && (
                <> Hay {d.existing_demand?.length} nudos existentes con{" "}
                  {fmtNum(d.existing_demand?.reduce((a, x) => a + x.demand_lps, 0) ?? 0, 2)} L/s de demanda dentro del área
                  del proyecto: al confirmar los empalmes indique cuáles reemplaza el proyecto.</>
              )}
            </p>
          )}
          {d.diagnosis.is_ready_for_audit && (
            <div className="flex flex-col gap-3 border-t border-line pt-3">
              <div>
                <label htmlFor="aud-nombre" className={tag}>Nombre del proyecto</label>
                <input id="aud-nombre" className={field} value={name} onChange={(e) => setName(e.target.value)} placeholder="p. ej. Urbanización El Prado, etapa 1" />
              </div>
              <div>
                <label htmlFor="aud-poblacion" className={tag}>Población de diseño (hab.)</label>
                <input id="aud-poblacion" inputMode="numeric" className={`${field} metric-value`} value={population}
                  onChange={(e) => setPopulation(e.target.value.replace(/\D/g, ""))} placeholder="Define la presión mínima (Art. 61)" />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label htmlFor="aud-zona" className={tag}>Zona</label>
                  <select id="aud-zona" className={field} value={zone} onChange={(e) => setZone(e.target.value)}>
                    <option value="">Elegir…</option>
                    <option value="urbana">Urbana</option>
                    <option value="rural">Rural</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="aud-tipo-zona" className={tag}>Tipo de zona</label>
                  <select id="aud-tipo-zona" className={field} value={zoneType} onChange={(e) => setZoneType(e.target.value)}>
                    <option value="">Elegir…</option>
                    {ZONE_TYPES.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
                  </select>
                </div>
              </div>
              {zoneType && !zoneType.startsWith("residencial") && (
                <div>
                  <label htmlFor="aud-dist-hidrantes" className={tag}>Distancia entre hidrantes del cuerpo de bomberos o del prestador (m)</label>
                  <input id="aud-dist-hidrantes" inputMode="decimal" className={`${field} metric-value`} value={hydrantDistance}
                    onChange={(e) => setHydrantDistance(e.target.value)} placeholder="Art. 71: fuera de zona residencial" />
                </div>
              )}
              <details>
                <summary className="cursor-pointer text-[13px] font-semibold">Valores de diseño declarados (opcionales)</summary>
                <p className="mt-1 text-[13px] text-fg-muted">Sin ellos, las comprobaciones de dotación, K1, K2 y pérdidas quedan sin evaluar.</p>
                <div className="mt-2 grid grid-cols-2 gap-2">
                  {DECLARED.map(([k, t]) => (
                    <div key={k}>
                      <label htmlFor={`aud-${k}`} className={tag}>{t}</label>
                      <input id={`aud-${k}`} inputMode="decimal" className={`${field} metric-value`} value={declared[k] ?? ""}
                        onChange={(e) => setDeclared((d) => ({ ...d, [k]: e.target.value }))} />
                    </div>
                  ))}
                </div>
              </details>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label htmlFor="aud-contratista" className={tag}>Contratista</label>
                  <input id="aud-contratista" className={field} value={contractor} onChange={(e) => setContractor(e.target.value)} />
                </div>
                <div>
                  <label htmlFor="aud-interventor" className={tag}>Interventor</label>
                  <input id="aud-interventor" className={field} value={supervisingEngineer} onChange={(e) => setSupervisor(e.target.value)} />
                </div>
              </div>
              <button type="button" className={primaryButton} onClick={createProject} disabled={create.isPending}>
                {create.isPending && <BusyInline className="" />}
                Crear proyecto de auditoría
              </button>
              {create.error != null && <Alert>{errorText(create.error)}</Alert>}
            </div>
          )}
        </>
      )}
      {errorForm && <Alert>{errorForm}</Alert>}
    </div>
  );
}

// ─────────────────────────────── Project ─────────────────────────────────

function ProjectView({ id, onBack }: { id: number; onBack: () => void }) {
  const project = useAuditProject(id);
  const { data: p, error, isLoading } = project;
  const run = p?.last_audit ?? null;
  const result = useAuditResult(id, run?.status === "completado" ? run.id : null);
  const execute = useExecuteAudit(id);
  const confirm = useConfirmConnections(id);
  const { setNetwork, setFindings, visibleSeverities, toggleSeverity, setActiveFinding } = useMapAudit();
  const [selection, setSelection] = useState<string[] | null>(null);
  const [demandSelection, setDemandSelection] = useState<string[] | null>(null);
  const [scenario, setScenario] = useState<string>("");
  const [download, setDownload] = useState<string | null>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);

  useEffect(() => { if (p) setNetwork(p.network_geojson); }, [p, setNetwork]);
  useEffect(() => { setFindings(result.data?.findings ?? []); }, [result.data, setFindings]);

  const findings = useMemo(
    () => (result.data?.findings ?? []).filter(
      (h) => visibleSeverities.includes(h.severity) && (!scenario || h.scenario === scenario)),
    [result.data, visibleSeverities, scenario]);

  if (isLoading) return <p className="text-fg-muted">Cargando proyecto…</p>;
  if (!p) {
    return (
      <ErrorWithRetry
        title="No se pudo abrir el proyecto."
        detail={error ? describeWaitError(error) : null}
        onRetry={project.retry}
      />
    );
  }

  const confirmed = selection ?? p.connections.filter((e) => e.confirmed).map((e) => e.project_node);
  const existingDemand = p.existing_demand ?? [];
  const replaced = demandSelection ?? existingDemand.filter((d) => d.confirmed).map((d) => d.node);
  const replacedTotal = existingDemand.filter((d) => replaced.includes(d.node)).reduce((a, d) => a + d.demand_lps, 0);
  const projectDemand = Number(p.diagnosis?.summary?.project_demand_lps ?? NaN);
  const running = run?.status === "pendiente" || run?.status === "ejecutando" || execute.isPending;
  const withoutConnection = p.type === "ampliacion" && !p.connections.some((e) => e.confirmed);
  const r = result.data;

  return (
    <div className="flex flex-col gap-4" data-testid="proyecto-auditoria">
      <button type="button" onClick={onBack} className="flex items-center gap-1.5 self-start text-fg-muted hover:text-fg">
        <ArrowLeft className="h-4 w-4" aria-hidden /> Proyectos
      </button>
      <div>
        <h3 className="text-[17px] font-bold">{p.name}</h3>
        <p className="text-[13px] text-fg-muted">
          {p.type === "ampliacion" ? `Ampliación de ${p.existing_network ?? "red existente"}` : "Diseño nuevo"} ·{" "}
          {fmtInt(p.design_population)} hab. · {p.source_crs} · <span className="font-mono">{p.file_name}</span>
        </p>
      </div>

      {p.type === "ampliacion" && (
        <section aria-label="Empalmes" className="flex flex-col gap-2">
          <h3 className="font-bold">Empalmes con la red existente</h3>
          <p className="text-[13px] text-fg-muted" data-testid="radio-empalme">
            Candidatos a {fmtNum(p.connection_radius_m ?? 2, 1)} m o menos de un nodo existente. Revise la distancia de cada
            uno antes de confirmarlo.
          </p>
          {p.connections.length === 0 && <p className="text-fg-muted">No se detectaron nodos cercanos.</p>}
          {p.connections.map((e) => (
            <label key={e.project_node} className="flex min-h-[44px] cursor-pointer items-center gap-3 rounded-md px-2 hover:bg-surface-raised">
              <input type="checkbox" className="h-4 w-4" checked={confirmed.includes(e.project_node)}
                onChange={() => setSelection(confirmed.includes(e.project_node)
                  ? confirmed.filter((x) => x !== e.project_node) : [...confirmed, e.project_node])} />
              <span className="font-mono">{e.project_node}</span> ↔ <span className="font-mono">{e.existing_node}</span>
              <span className="ml-auto metric-value text-fg-muted">{fmtNum(e.distance_m, 2)} m</span>
            </label>
          ))}
          {existingDemand.length > 0 && (
            <div className="flex flex-col gap-1" data-testid="demanda-existente">
              <h4 className="font-bold">Demanda existente que atiende ahora el proyecto</h4>
              <p className="text-[13px] text-fg-muted">
                Nudos de la red existente con demanda dentro del área del proyecto. Marque los que el proyecto reemplaza:
                su demanda no se contará dos veces en la auditoría (la red activa no cambia). Seleccionados:{" "}
                {fmtNum(replacedTotal, 2)} L/s
                {Number.isFinite(projectDemand) ? ` · demanda del proyecto: ${fmtNum(projectDemand, 2)} L/s` : ""}.
              </p>
              {existingDemand.map((d) => (
                <label key={d.node} className="flex min-h-[44px] cursor-pointer items-center gap-3 rounded-md px-2 hover:bg-surface-raised">
                  <input type="checkbox" className="h-4 w-4" checked={replaced.includes(d.node)}
                    onChange={() => setDemandSelection(replaced.includes(d.node)
                      ? replaced.filter((x) => x !== d.node) : [...replaced, d.node])} />
                  <span className="font-mono">{d.node}</span>
                  <span className="ml-auto metric-value text-fg-muted">{fmtNum(d.demand_lps, 2)} L/s</span>
                </label>
              ))}
            </div>
          )}
          {p.connections.length > 0 && (
            <button type="button" className={secondaryButton} disabled={confirm.isPending}
              onClick={() => confirm.mutate(
                { confirmed, ...(existingDemand.length > 0 ? { replaced_demand: replaced } : {}) },
                { onSuccess: () => { setSelection(null); setDemandSelection(null); } },
              )}>
              {existingDemand.length > 0 ? "Confirmar empalmes y demanda reemplazada" : "Confirmar empalmes seleccionados"}
            </button>
          )}
          {confirm.error != null && <Alert>{describeApiError(confirm.error)}</Alert>}
        </section>
      )}

      <button type="button" className={primaryButton} disabled={running || withoutConnection} onClick={() => execute.mutate()}>
        {running ? <BusyInline className="" /> : <Play className="h-4 w-4" aria-hidden />}
        {running ? "Auditando en el motor hidráulico…" : run ? "Volver a auditar" : "Ejecutar auditoría normativa"}
      </button>
      {withoutConnection && <p className="text-[13px] text-fg-muted">Confirme al menos un empalme para auditar la ampliación.</p>}
      {execute.error != null && <Alert>{describeApiError(execute.error)}</Alert>}
      {run?.status === "error" && <Alert>La auditoría falló en el servidor: {run.error}</Alert>}
      {project.waitError && (
        <ErrorWithRetry
          title="No se pudo seguir la auditoría."
          detail={project.waitError}
          onRetry={project.retry}
          buttonText="Volver a consultar"
          track="La auditoría puede seguir corriendo en el servidor; consultar de nuevo no la repite."
        />
      )}

      {r && run?.status === "completado" && (
        <section aria-label="Resultado de la auditoría" data-testid="resultado-auditoria" className="flex flex-col gap-3">
          <div className="flex items-center justify-between gap-2">
            <VerdictBadge v={r.verdict} />
            <span className="text-[13px] text-fg-muted">{fmtDateTime(r.completed_at)}</span>
          </div>
          <p className="text-[15px]">
            {r.summary?.violations ?? 0} incumplimientos · {r.summary?.warnings ?? 0} advertencias ·{" "}
            {Object.keys(r.summary?.rules_not_evaluated ?? {}).length} reglas no evaluadas ·{" "}
            {r.summary?.pending_rules.length ?? 0} parámetros por confirmar
          </p>

          {r.exception && <ExceptionView e={r.exception} />}
          {r.verdict === "RECHAZADO" && r.summary?.exception_allowed && r.signature?.status === "pendiente_firma" && (
            <ExceptionForm pid={id} run={r} />
          )}
          {r.scenarios?.empalme?.existing_users_impact && (
            <ImpactOnExistingView imp={r.scenarios.empalme.existing_users_impact} />
          )}

          <table className="w-full text-left text-[13px]">
            <thead className="text-fg-muted">
              <tr><th className="py-1 font-semibold">Escenario</th><th className="py-1 font-semibold">Estado</th></tr>
            </thead>
            <tbody>
              {Object.entries(r.scenarios ?? {})
                .sort(([a], [b]) => ORDER.indexOf(a) - ORDER.indexOf(b))
                .map(([k, e]) => (
                <tr key={k} className="border-t border-line">
                  <td className="py-1.5">{SCENARIOS[k] ?? k}</td>
                  <td className="py-1.5 text-fg-muted">{e.status === "ejecutado" ? "Ejecutado" : e.status === "no_aplica" ? "No aplica" : `${e.status}: ${e.reason ?? ""}`}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Filtrar hallazgos">
            {(["incumple", "advertencia"] as Severity[]).map((s) => (
              <label key={s} className="flex h-9 cursor-pointer items-center gap-2 rounded-md border border-line-strong px-2 text-[13px]">
                <input type="checkbox" checked={visibleSeverities.includes(s)} onChange={() => toggleSeverity(s)} />
                {s === "incumple" ? "■ Incumple" : "▲ Advertencia"}
              </label>
            ))}
            <select aria-label="Escenario" className={`${field} h-9 w-auto text-[13px]`} value={scenario} onChange={(e) => setScenario(e.target.value)}>
              <option value="">Todos los escenarios</option>
              {Object.entries(SCENARIOS).map(([k, t]) => <option key={k} value={k}>{t}</option>)}
            </select>
          </div>

          {findings.length === 0 ? (
            <p className="text-fg-muted">Sin hallazgos con estos filtros.</p>
          ) : (
            <ul className="max-h-72 overflow-y-auto rounded-md border border-line" data-testid="lista-hallazgos">
              {findings.map((h, i) => (
                <li key={i}>
                  <button type="button" onClick={() => setActiveFinding(h)}
                    className="flex w-full gap-2 border-b border-line px-2 py-2 text-left text-[13px] hover:bg-surface-raised">
                    <span className={h.severity === "incumple" ? "font-bold text-status-alarm" : "font-bold text-status-warning"}>
                      {h.severity === "incumple" ? "■" : "▲"}
                    </span>
                    <span className="min-w-0">
                      <span className="font-mono font-semibold">{h.element_id}</span>{" "}
                      <span className="text-fg-subtle">
                        {SCENARIOS[h.scenario] ?? h.scenario}{h.article ? ` · ${h.article}` : ""}
                        {h.source_type ? ` · ${SOURCE_TYPE_TEXT[h.source_type]}` : ""}
                      </span>
                      <span className="block">{h.message}</span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}

          <button type="button" className={secondaryButton} onClick={async () => {
            setDownloadError(null);
            try { setDownload(await downloadOpinion(id)); } catch (e) { setDownloadError(describeApiError(e)); }
          }}>
            <FileDown className="h-4 w-4" aria-hidden /> Descargar dictamen técnico (PDF)
          </button>
          {downloadError && <Alert>{downloadError}</Alert>}
          {r.signature && (
            <p className="text-[13px]" data-testid="estado-firma-dictamen">
              {r.signature.status === "firmado" && r.signature.signer
                ? `Firmado por ${r.signature.signer.name} (matrícula ${r.signature.signer.license_number}).`
                : <>▲ <b>Pendiente de firma</b>: sin validez técnica hasta que lo firme un ingeniero con matrícula vigente. </>}
              {r.signature.status !== "firmado" && <Link href="/signatures" className="font-semibold underline">Ir a firmar</Link>}
            </p>
          )}
          <p className="break-all text-[13px] text-fg-subtle" data-testid="huella">
            Huella SHA-256 del dictamen: <span className="font-mono">{r.fingerprint_sha256}</span>
            {download && <> · PDF descargado (SHA-256 <span className="font-mono">{download.slice(0, 16)}…</span>)</>}
          </p>
        </section>
      )}

      <details>
        <summary className="cursor-pointer font-semibold">Diagnóstico topológico</summary>
        <div className="mt-2"><DiagnosisView d={p.diagnosis} /></div>
      </details>
    </div>
  );
}

// ─────────────────────────────── Reglas ───────────────────────────────────

function RuleRow({ r, isAdmin }: { r: Rule; isAdmin: boolean }) {
  const update = useUpdateRule();
  const [justification, setJustification] = useState("");
  // F24c: a regulatory requirement is only changed by the administrator, with its justification (it
  // stays in the log)
  const blocked = r.source_type === "normativa" && !isAdmin;
  const [min, setMin] = useState(r.min_value?.toString() ?? "");
  const [max, setMax] = useState(r.max_value?.toString() ?? "");
  const [status, setStatus] = useState(r.confirmation_status);
  const num = (s: string) => (s.trim() === "" ? null : Number(s.replace(",", ".")));
  const changed = num(min) !== r.min_value || num(max) !== r.max_value || status !== r.confirmation_status;
  return (
    <li className="flex flex-col gap-2 border-b border-line py-3" data-testid={`regla-${r.code}`}>
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-semibold">{r.name}</p>
          <p className="text-[13px] text-fg-subtle">
            <span className="font-mono">{r.code}</span> · {r.regulation_reference}{r.article ? ` ${r.article}` : ""} · v{r.version}
          </p>
          {r.source_type && (
            <p className="text-[13px]" data-testid={`tipo-${r.code}`}>
              <span className={r.source_type === "normativa" ? "font-semibold" : "text-fg-muted"}>{SOURCE_TYPE_TEXT[r.source_type]}</span>
              {r.source_type === "normativa" ? " · puede rechazar" : " · solo observación"}
            </p>
          )}
        </div>
        {r.confirmation_status === "confirmado" ? (
          <span className="shrink-0 text-[13px] text-fg-muted">Confirmado</span>
        ) : (
          <span className="shrink-0 text-[13px] font-bold text-status-warning">▲ Pendiente</span>
        )}
      </div>
      <div className="grid grid-cols-[1fr_1fr_1.4fr] gap-2">
        <input aria-label={`${r.code} mínimo`} inputMode="decimal" className={`${field} h-9 metric-value`} placeholder={`mín. ${r.unit}`} disabled={blocked} value={min} onChange={(e) => setMin(e.target.value)} />
        <input aria-label={`${r.code} máximo`} inputMode="decimal" className={`${field} h-9 metric-value`} placeholder={`máx. ${r.unit}`} disabled={blocked} value={max} onChange={(e) => setMax(e.target.value)} />
        <select aria-label={`${r.code} estado`} disabled={blocked} className={`${field} h-9 text-[13px]`} value={status} onChange={(e) => setStatus(e.target.value as Rule["confirmation_status"])}>
          <option value="pendiente_revision_ingeniero">Pendiente</option>
          <option value="confirmado">Confirmado</option>
        </select>
      </div>
      {r.review_notice && (
        <p role="note" className="text-[13px] text-status-warning" data-testid={`aviso-${r.code}`}>
          <span aria-hidden>▲ </span><span className="font-bold">Revisar:</span> {r.review_notice}
        </p>
      )}
      {r.source_type === "normativa" && r.quoted_text && (
        <p className="text-[13px] text-fg-subtle">
          {r.quoted_text}
          {!r.literal_text_checked && <span className="text-status-warning"> ▲ Sin cotejar con el texto literal de la norma.</span>}
        </p>
      )}
      {r.source_type !== "normativa" && r.justification && <p className="text-[13px] text-fg-subtle">{r.justification}</p>}
      {r.note && <p className="text-[13px] text-fg-subtle">{r.note}</p>}
      {blocked && (
        <p className="text-[13px] text-fg-subtle">Requisito normativo: solo el administrador lo cambia, como versión nueva con su justificación.</p>
      )}
      {changed && r.source_type === "normativa" && (
        <input aria-label={`${r.code} justificación del cambio`} className={`${field} h-9 text-[13px]`}
          placeholder="Justificación del cambio (artículo fuente, otra norma u otro país)" value={justification}
          onChange={(e) => setJustification(e.target.value)} />
      )}
      {changed && (
        <button type="button" className={`${secondaryButton} h-9`}
          disabled={update.isPending || (r.source_type === "normativa" && justification.trim().length < 10)}
          onClick={() => update.mutate({
            code: r.code, min_value: num(min), max_value: num(max), confirmation_status: status,
            ...(r.source_type === "normativa" ? { change_justification: justification } : {}),
          })}>
          Guardar
        </button>
      )}
      {update.error != null && <Alert>{describeApiError(update.error)}</Alert>}
    </li>
  );
}

function RulesPanel() {
  const { data, error, isLoading } = useAuditRules();
  const { data: user } = useCurrentUser();
  const isAdmin = user?.role_name === "admin";
  if (isLoading) return <p className="text-fg-muted">Cargando reglas…</p>;
  if (error) return <Alert>{describeApiError(error)}</Alert>;
  return (
    <div className="flex flex-col">
      <EndorsementSummary />
      <p className="text-[13px] text-fg-muted">
        Solo una regla <strong>normativa</strong> (Res. 0330 de 2017, con su artículo) puede rechazar un proyecto; los
        criterios técnicos y operativos producen observaciones. Una regla sin valor no se evalúa. Mientras esté
        <strong> pendiente</strong>, sus incumplimientos solo advierten y no producen rechazo. Confirme los valores con el
        ingeniero civil responsable contra el texto vigente. El ingeniero ajusta los criterios técnicos; los requisitos
        normativos solo los cambia el administrador, con su justificación, como versión nueva sin aval.
      </p>
      <ul data-testid="lista-reglas">{(data ?? []).map((r) => <RuleRow key={`${r.code}-${r.version}`} r={r} isAdmin={isAdmin} />)}</ul>
    </div>
  );
}

// ─────────────────────────────── Panel ────────────────────────────────────

export default function AuditPanel() {
  const [tab, setTab] = useState<"proyectos" | "reglas">("proyectos");
  const [view, setView] = useState<{ type: "lista" } | { type: "nuevo" } | { type: "proyecto"; id: number }>({ type: "lista" });
  const projects = useAuditProjects();
  const clear = useMapAudit((s) => s.clear);

  useEffect(() => () => clear(), [clear]);
  const back = () => { clear(); setView({ type: "lista" }); };

  return (
    <ModulePanel title="Auditoría de proyectos" width={480}>
      <div className="flex flex-col gap-4 text-[15px]">
        <div role="tablist" className="grid grid-cols-2 gap-1 rounded-md bg-surface-base p-1">
          {([["proyectos", "Proyectos"], ["reglas", "Reglas normativas"]] as const).map(([k, t]) => (
            <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
              className={`h-10 rounded-md font-semibold ${tab === k ? "bg-surface-raised text-fg" : "text-fg-muted hover:text-fg"}`}>
              {t}
            </button>
          ))}
        </div>

        {tab === "reglas" ? (
          <RulesPanel />
        ) : view.type === "nuevo" ? (
          <NewProject onBack={back} onCreated={(id) => setView({ type: "proyecto", id })} />
        ) : view.type === "proyecto" ? (
          <ProjectView id={view.id} onBack={back} />
        ) : (
          <div className="flex flex-col gap-3">
            <button type="button" className={primaryButton} onClick={() => setView({ type: "nuevo" })}>
              <Plus className="h-4 w-4" aria-hidden /> Nuevo proyecto
            </button>
            {projects.error ? (
              <Alert>{describeApiError(projects.error)}</Alert>
            ) : projects.data?.length === 0 ? (
              <p className="text-fg-muted">
                Aún no hay proyectos. Cargue el .inp de un diseño nuevo o de una ampliación para evaluarlo contra la norma
                antes de aprobar o financiar su construcción.
              </p>
            ) : (
              <ul className="flex flex-col">
                {(projects.data ?? []).map((p) => (
                  <li key={p.id}>
                    <button type="button" onClick={() => setView({ type: "proyecto", id: p.id })}
                      className="flex min-h-[56px] w-full items-center justify-between gap-3 border-b border-line px-2 text-left hover:bg-surface-raised">
                      <span className="min-w-0">
                        <span className="block truncate font-semibold">{p.name}</span>
                        <span className="text-[13px] text-fg-subtle">
                          {p.type === "ampliacion" ? `Ampliación · ${p.existing_network ?? ""}` : "Diseño nuevo"} · {fmtInt(p.node_count)} nodos
                        </span>
                      </span>
                      <VerdictBadge v={p.verdict} />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
    </ModulePanel>
  );
}
