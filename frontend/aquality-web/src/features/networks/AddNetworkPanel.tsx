// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertCircle, CheckCircle2, FileType, RotateCcw, UploadCloud } from "lucide-react";
import { toast } from "sonner";
import { describeApiError } from "@/lib/api/errors";
import { useInvalidateNetworks } from "@/hooks/useNetworks";
import {
  confirmationBody,
  initialDecision,
  waitLoad,
  missing,
  useConfirmImport,
  useDiscardImport,
  useExistingNetworks,
  useCoordinateSystems,
  useUploadModel,
  type Decision,
  type ReadyImport,
  type AnalysisProgress,
} from "@/hooks/useNetworkImport";
import { useMapStore } from "@/store/mapStore";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import PreliminaryReportView from "./PreliminaryReportView";
import CoordinateForm from "./CoordinatesForm";
import { BusyInline } from "@/components/status/Busy";

type Step = "subir" | "revisar" | "cargando" | "listo" | "error";

const selectCls =
  "w-full rounded-md bg-surface-base/20 border border-fg/10 px-3 py-2 text-sm text-fg focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-steel";

/**
 * "Añadir red" (F25): upload → preliminary report → confirm. The network is only created (or
 * replaced, if the user chooses one and types its name) on confirmation.
 */
export default function AddNetworkPanel() {
  const [step, setStep] = useState<Step>("subir");
  const [dragging, setDragging] = useState(false);
  const [runImport, setImport] = useState<ReadyImport | null>(null);
  const [progress, setProgress] = useState<AnalysisProgress | null>(null);
  const [decision, setDecision] = useState<Decision | null>(null);
  const [message, setMessage] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  const router = useRouter();
  const invalidateNetworks = useInvalidateNetworks();
  const setNetworkId = useMapStore((s) => s.setNetworkId);

  const upload = useUploadModel();
  const confirm = useConfirmImport();
  const discard = useDiscardImport();
  const reviewing = step === "revisar";
  const { data: networks = [] } = useExistingNetworks(reviewing);
  const { data: systems = [] } = useCoordinateSystems(reviewing);

  const report = runImport?.report ?? null;
  const pendingItems = report && decision ? missing(report, decision, networks) : [];
  const change = (partial: Partial<Decision>) => setDecision((d) => (d ? { ...d, ...partial } : d));

  const restart = () => {
    setStep("subir");
    setImport(null);
    setProgress(null);
    setDecision(null);
    setMessage("");
    if (inputRef.current) inputRef.current.value = "";
  };

  const runAnalysis = (file: File) => {
    if (!file.name.toLowerCase().endsWith(".inp")) {
      toast.error("Formato inválido", { description: "Solo se aceptan modelos de EPANET (.inp)." });
      return;
    }
    setProgress(null);
    upload.mutate({ file, onProgress: setProgress }, {
      onSuccess: (imp) => {
        setImport(imp);
        setDecision(initialDecision(imp.report));
        setStep("revisar");
      },
      onError: (err) => toast.error("No se pudo analizar el archivo", { description: describeApiError(err) }),
    });
  };

  const discardImport = () => {
    if (runImport) discard.mutate(runImport.id);
    restart();
  };

  const confirmImport = () => {
    if (!runImport || !decision || !report || pendingItems.length > 0) return;
    confirm.mutate(
      { id: runImport.id, body: confirmationBody(report, decision) },
      {
        onSuccess: async (res) => {
          setStep("cargando");
          setMessage("Importando la red y ejecutando la simulación inicial…");
          try {
            const result = await waitLoad(res.task_id, (p) => setMessage(`Procesando la red… ${p} %`));
            const stats = result?.import_stats;
            const summary = stats
              ? `Red "${decision.name}" cargada: ${stats.nodes ?? "?"} nodos y ${stats.pipes ?? "?"} tuberías.`
              : `Red "${decision.name}" cargada.`;
            setMessage(summary);
            setStep("listo");
            toast.success(res.replacement ? "Red reemplazada" : "Red añadida", { description: summary });
            await invalidateNetworks();
            setNetworkId(res.network_id);
            if (!decision.noMap) router.push("/map");
          } catch (err) {
            setMessage(err instanceof Error ? err.message : String(err));
            setStep("error");
          }
        },
        onError: (err) => toast.error("No se pudo confirmar la importación", { description: describeApiError(err) }),
      }
    );
  };

  const chosenNetwork = networks.find((r) => r.id === decision?.replaceId) ?? null;

  return (
    <div className="flex w-full h-full p-6 md:p-12 items-start justify-center overflow-y-auto">
      <Card className="w-full max-w-3xl bg-surface-raised border-fg/10 text-fg mt-6">
        <CardHeader>
          <CardTitle className="text-2xl text-steel">Añadir red</CardTitle>
          <CardDescription className="text-fg-muted">
            {step === "subir"
              ? "Suba un modelo de EPANET (.inp). Antes de crear la red verá un informe previo del archivo."
              : "Revise el informe previo y confirme. La red se crea solo al confirmar."}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-6">
          {step === "subir" && (
            <div
              className={`relative flex flex-col items-center justify-center p-8 border-2 border-dashed rounded-lg transition-all ${
                dragging ? "border-steel bg-steel/10" : "border-fg/20 bg-fg/5"
              }`}
              onDragOver={(e) => {
                e.preventDefault();
                setDragging(true);
              }}
              onDragLeave={(e) => {
                e.preventDefault();
                setDragging(false);
              }}
              onDrop={(e) => {
                e.preventDefault();
                setDragging(false);
                const f = e.dataTransfer.files?.[0];
                if (f) runAnalysis(f);
              }}
            >
              <input
                type="file"
                accept=".inp"
                data-testid="archivo-inp"
                aria-label="Archivo del modelo EPANET (.inp)"
                className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
                disabled={upload.isPending}
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) runAnalysis(f);
                }}
                ref={inputRef}
              />
              {upload.isPending ? (
                <>
                  <BusyInline className="mb-4 w-10 text-fg-muted" />
                  <p className="text-sm text-fg-muted" role="status" aria-live="polite" data-testid="progreso-analisis">
                    {progress ? `${progress.message}… ${progress.percentage} %` : "Subiendo y poniendo en cola el análisis…"}
                  </p>
                  <p className="mt-2 text-xs text-fg-subtle">
                    Una red grande puede tardar más de un minuto: puede seguir esperando aquí.
                  </p>
                </>
              ) : (
                <>
                  <UploadCloud className={`h-12 w-12 mb-4 ${dragging ? "text-steel" : "text-fg-muted"}`} />
                  <h3 className="text-lg font-semibold text-fg mb-1">Arrastre su archivo .inp aquí</h3>
                  <p className="text-sm text-fg-muted text-center">o haga clic para elegirlo.</p>
                  <div className="mt-4 text-xs text-fg-muted bg-fg/5 px-3 py-1 rounded-full">
                    EPANET .inp · UTF-8, Latin-1 o Windows-1252 · máx. 50 MB
                  </div>
                </>
              )}
            </div>
          )}

          {reviewing && report && decision && runImport && (
            <>
              <div className="flex items-center gap-3 text-sm text-fg-muted">
                <FileType className="h-5 w-5 text-fg" /> {report.file.name}
              </div>
              <PreliminaryReportView report={report} />
              <CoordinateForm report={report} decision={decision} systems={systems} change={change} />

              <section className="p-3 rounded-lg border border-fg/10 bg-surface-base/20 space-y-4" data-testid="datos-red">
                <h4 className="text-sm font-semibold text-fg">Datos de la red</h4>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div className="space-y-2">
                    <Label htmlFor="nombreRed" className="text-fg-muted">
                      Nombre *
                    </Label>
                    <Input
                      id="nombreRed"
                      maxLength={100}
                      aria-describedby="nombreRed-largo"
                      value={decision.name}
                      onChange={(e) => change({ name: e.target.value })}
                    />
                    <p id="nombreRed-largo" className="text-xs text-fg-muted">
                      {decision.name.length}/100 caracteres
                      {report.diagnosis.problems.some((p) => p.code === "NOMBRE_RECORTADO")
                        ? " · el nombre del modelo era más largo y se recortó: revíselo"
                        : ""}
                    </p>
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="departamento" className="text-fg-muted">
                      Departamento
                    </Label>
                    <Input
                      id="departamento"
                      value={decision.department}
                      onChange={(e) => change({ department: e.target.value })}
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="poblacion" className="text-fg-muted">
                      Población servida (Art. 61) *
                    </Label>
                    <Input
                      id="poblacion"
                      inputMode="numeric"
                      value={decision.population}
                      disabled={decision.unknownPopulation}
                      onChange={(e) => change({ population: e.target.value.replace(/\D/g, "") })}
                      placeholder="Ej.: 98000"
                    />
                    <label className="flex items-center gap-2 text-xs text-fg-muted cursor-pointer">
                      <input
                        type="checkbox"
                        checked={decision.unknownPopulation}
                        onChange={(e) => change({ unknownPopulation: e.target.checked })}
                      />
                      No se conoce (la presión mínima del Art. 61 quedará “no evaluada”)
                    </label>
                  </div>
                  <div className="space-y-2">
                    <span className="text-sm text-fg-muted">Tipo de red</span>
                    <label className="flex items-center gap-2 text-sm text-fg cursor-pointer">
                      <input
                        type="checkbox"
                        checked={decision.isDemo}
                        onChange={(e) => change({ isDemo: e.target.checked })}
                      />
                      Red de demostración (no es el modelo del operador)
                    </label>
                    {report.suggest_demo && (
                      <p className="text-xs text-fg-muted" data-testid="sugerencia-demostracion">
                        Propuesta porque el título del modelo dice “demostración”. Desmárquela si no lo es.
                      </p>
                    )}
                  </div>
                </div>
              </section>

              <section className="p-3 rounded-lg border border-status-alarm/20 bg-status-alarm/5 space-y-3">
                <h4 className="text-sm font-semibold text-fg">¿Reemplazar una red existente?</h4>
                <p className="text-xs text-fg-muted">
                  Por defecto se crea una red nueva; si el nombre coincide con otra, se le agrega un sufijo. Reemplazar
                  solo ocurre si elige aquí la red y escribe su nombre.
                </p>
                <select
                  className={selectCls}
                  aria-label="Red a reemplazar"
                  value={decision.replaceId ?? ""}
                  onChange={(e) =>
                    change({ replaceId: e.target.value ? Number(e.target.value) : null, confirmationText: "" })
                  }
                >
                  <option value="">No, crear una red nueva</option>
                  {networks.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.name} · {r.nodes.toLocaleString("es-CO")} nodos{r.is_demo ? " · demostración" : ""}
                    </option>
                  ))}
                </select>
                {chosenNetwork && (
                  <div className="space-y-1">
                    <Label htmlFor="confirmacion" className="text-xs text-status-alarm">
                      Escriba <strong>{chosenNetwork.name}</strong> para confirmar el reemplazo (se guarda respaldo del
                      .inp anterior)
                    </Label>
                    <Input
                      id="confirmacion"
                      value={decision.confirmationText}
                      onChange={(e) => change({ confirmationText: e.target.value })}
                    />
                  </div>
                )}
              </section>

              {pendingItems.length > 0 && (
                <ul className="text-xs text-status-alarm space-y-0.5" data-testid="faltantes">
                  {pendingItems.map((f) => (
                    <li key={f}>• {f}</li>
                  ))}
                </ul>
              )}

              <div className="flex justify-end gap-3">
                <Button variant="ghost" onClick={discardImport} disabled={confirm.isPending}>
                  Descartar
                </Button>
                <Button
                  onClick={confirmImport}
                  disabled={pendingItems.length > 0 || confirm.isPending}
                  className="bg-steel hover:bg-steel text-surface-base"
                >
                  {confirm.isPending
                    ? "Confirmando…"
                    : decision.replaceId != null
                      ? "Reemplazar red"
                      : "Confirmar y crear la red"}
                </Button>
              </div>
            </>
          )}

          {(step === "cargando" || step === "listo" || step === "error") && (
            <div
              data-testid="estado-carga"
              className={`p-4 rounded-lg flex items-start gap-3 ${
                step === "error"
                  ? "bg-status-alarm/10 border border-status-alarm/30 text-status-alarm"
                  : "bg-fg/10 border border-line-strong text-fg"
              }`}
            >
              {step === "cargando" ? (
                <BusyInline className="mt-0.5 w-10 text-fg-muted" />
              ) : step === "listo" ? (
                <CheckCircle2 className="h-5 w-5 mt-0.5" />
              ) : (
                <AlertCircle className="h-5 w-5 mt-0.5" />
              )}
              <div className="flex-1">
                <h4 className="font-semibold">
                  {step === "cargando" ? "Cargando la red" : step === "listo" ? "Red lista" : "La carga falló"}
                </h4>
                <p className="text-sm opacity-90 mt-1">{message}</p>
              </div>
              {step !== "cargando" && (
                <Button variant="ghost" onClick={restart}>
                  <RotateCcw className="h-4 w-4 mr-2" /> Añadir otra
                </Button>
              )}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
