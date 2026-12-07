// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertCircle, CheckCircle2, FileType, RotateCcw, UploadCloud } from "lucide-react";
import { toast } from "sonner";
import { describeApiError } from "@/lib/api/errors";
import { useInvalidateRedes } from "@/hooks/useRedes";
import {
  cuerpoConfirmacion,
  decisionInicial,
  esperarCarga,
  faltantes,
  useConfirmarImportacion,
  useDescartarImportacion,
  useRedesExistentes,
  useSistemasCoordenadas,
  useSubirModelo,
  type Decision,
  type ImportacionLista,
  type ProgresoAnalisis,
} from "@/hooks/useImportacionRed";
import { useMapStore } from "@/store/mapStore";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import InformePrevioVista from "./InformePrevioVista";
import CoordenadasForm from "./CoordenadasForm";
import { OcupadoEnLinea } from "@/components/estado/Ocupado";

type Paso = "subir" | "revisar" | "cargando" | "listo" | "error";

const selectCls =
  "w-full rounded-md bg-surface-base/20 border border-fg/10 px-3 py-2 text-sm text-fg focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-steel";

/**
 * "Añadir red" (F25): subir → informe previo → confirmar. La red solo se crea
 * (o se reemplaza, si el usuario elige una y escribe su nombre) al confirmar.
 */
export default function AnadirRedPanel() {
  const [paso, setPaso] = useState<Paso>("subir");
  const [arrastrando, setArrastrando] = useState(false);
  const [importacion, setImportacion] = useState<ImportacionLista | null>(null);
  const [progreso, setProgreso] = useState<ProgresoAnalisis | null>(null);
  const [decision, setDecision] = useState<Decision | null>(null);
  const [mensaje, setMensaje] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  const router = useRouter();
  const invalidarRedes = useInvalidateRedes();
  const setNetworkId = useMapStore((s) => s.setNetworkId);

  const subir = useSubirModelo();
  const confirmar = useConfirmarImportacion();
  const descartar = useDescartarImportacion();
  const revisando = paso === "revisar";
  const { data: redes = [] } = useRedesExistentes(revisando);
  const { data: sistemas = [] } = useSistemasCoordenadas(revisando);

  const informe = importacion?.informe ?? null;
  const falta = informe && decision ? faltantes(informe, decision, redes) : [];
  const cambiar = (parcial: Partial<Decision>) => setDecision((d) => (d ? { ...d, ...parcial } : d));

  const reiniciar = () => {
    setPaso("subir");
    setImportacion(null);
    setProgreso(null);
    setDecision(null);
    setMensaje("");
    if (inputRef.current) inputRef.current.value = "";
  };

  const analizar = (archivo: File) => {
    if (!archivo.name.toLowerCase().endsWith(".inp")) {
      toast.error("Formato inválido", { description: "Solo se aceptan modelos de EPANET (.inp)." });
      return;
    }
    setProgreso(null);
    subir.mutate({ archivo, alProgresar: setProgreso }, {
      onSuccess: (imp) => {
        setImportacion(imp);
        setDecision(decisionInicial(imp.informe));
        setPaso("revisar");
      },
      onError: (err) => toast.error("No se pudo analizar el archivo", { description: describeApiError(err) }),
    });
  };

  const descartarImportacion = () => {
    if (importacion) descartar.mutate(importacion.id);
    reiniciar();
  };

  const confirmarImportacion = () => {
    if (!importacion || !decision || !informe || falta.length > 0) return;
    confirmar.mutate(
      { id: importacion.id, cuerpo: cuerpoConfirmacion(informe, decision) },
      {
        onSuccess: async (res) => {
          setPaso("cargando");
          setMensaje("Importando la red y ejecutando la simulación inicial…");
          try {
            const resultado = await esperarCarga(res.task_id, (p) => setMensaje(`Procesando la red… ${p} %`));
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            const stats = (resultado as any)?.import_stats;
            const resumen = stats
              ? `Red "${decision.nombre}" cargada: ${stats.nodos ?? "?"} nodos y ${stats.tuberias ?? "?"} tuberías.`
              : `Red "${decision.nombre}" cargada.`;
            setMensaje(resumen);
            setPaso("listo");
            toast.success(res.reemplazo ? "Red reemplazada" : "Red añadida", { description: resumen });
            await invalidarRedes();
            setNetworkId(res.red_id);
            if (!decision.sinMapa) router.push("/mapa");
          } catch (err) {
            setMensaje(err instanceof Error ? err.message : String(err));
            setPaso("error");
          }
        },
        onError: (err) => toast.error("No se pudo confirmar la importación", { description: describeApiError(err) }),
      }
    );
  };

  const redElegida = redes.find((r) => r.id === decision?.reemplazarId) ?? null;

  return (
    <div className="flex w-full h-full p-6 md:p-12 items-start justify-center overflow-y-auto">
      <Card className="w-full max-w-3xl bg-surface-raised border-fg/10 text-fg mt-6">
        <CardHeader>
          <CardTitle className="text-2xl text-steel">Añadir red</CardTitle>
          <CardDescription className="text-fg-muted">
            {paso === "subir"
              ? "Suba un modelo de EPANET (.inp). Antes de crear la red verá un informe previo del archivo."
              : "Revise el informe previo y confirme. La red se crea solo al confirmar."}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-6">
          {paso === "subir" && (
            <div
              className={`relative flex flex-col items-center justify-center p-8 border-2 border-dashed rounded-lg transition-all ${
                arrastrando ? "border-steel bg-steel/10" : "border-fg/20 bg-fg/5"
              }`}
              onDragOver={(e) => {
                e.preventDefault();
                setArrastrando(true);
              }}
              onDragLeave={(e) => {
                e.preventDefault();
                setArrastrando(false);
              }}
              onDrop={(e) => {
                e.preventDefault();
                setArrastrando(false);
                const f = e.dataTransfer.files?.[0];
                if (f) analizar(f);
              }}
            >
              <input
                type="file"
                accept=".inp"
                data-testid="archivo-inp"
                aria-label="Archivo del modelo EPANET (.inp)"
                className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
                disabled={subir.isPending}
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) analizar(f);
                }}
                ref={inputRef}
              />
              {subir.isPending ? (
                <>
                  <OcupadoEnLinea className="mb-4 w-10 text-fg-muted" />
                  <p className="text-sm text-fg-muted" role="status" aria-live="polite" data-testid="progreso-analisis">
                    {progreso ? `${progreso.mensaje}… ${progreso.porcentaje} %` : "Subiendo y poniendo en cola el análisis…"}
                  </p>
                  <p className="mt-2 text-xs text-fg-subtle">
                    Una red grande puede tardar más de un minuto: puede seguir esperando aquí.
                  </p>
                </>
              ) : (
                <>
                  <UploadCloud className={`h-12 w-12 mb-4 ${arrastrando ? "text-steel" : "text-fg-muted"}`} />
                  <h3 className="text-lg font-semibold text-fg mb-1">Arrastre su archivo .inp aquí</h3>
                  <p className="text-sm text-fg-muted text-center">o haga clic para elegirlo.</p>
                  <div className="mt-4 text-xs text-fg-muted bg-fg/5 px-3 py-1 rounded-full">
                    EPANET .inp · UTF-8, Latin-1 o Windows-1252 · máx. 50 MB
                  </div>
                </>
              )}
            </div>
          )}

          {revisando && informe && decision && importacion && (
            <>
              <div className="flex items-center gap-3 text-sm text-fg-muted">
                <FileType className="h-5 w-5 text-fg" /> {informe.archivo.nombre}
              </div>
              <InformePrevioVista informe={informe} />
              <CoordenadasForm informe={informe} decision={decision} sistemas={sistemas} cambiar={cambiar} />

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
                      value={decision.nombre}
                      onChange={(e) => cambiar({ nombre: e.target.value })}
                    />
                    <p id="nombreRed-largo" className="text-xs text-fg-muted">
                      {decision.nombre.length}/100 caracteres
                      {informe.diagnostico.problemas.some((p) => p.codigo === "NOMBRE_RECORTADO")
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
                      value={decision.departamento}
                      onChange={(e) => cambiar({ departamento: e.target.value })}
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="poblacion" className="text-fg-muted">
                      Población servida (Art. 61) *
                    </Label>
                    <Input
                      id="poblacion"
                      inputMode="numeric"
                      value={decision.poblacion}
                      disabled={decision.poblacionDesconocida}
                      onChange={(e) => cambiar({ poblacion: e.target.value.replace(/\D/g, "") })}
                      placeholder="Ej.: 98000"
                    />
                    <label className="flex items-center gap-2 text-xs text-fg-muted cursor-pointer">
                      <input
                        type="checkbox"
                        checked={decision.poblacionDesconocida}
                        onChange={(e) => cambiar({ poblacionDesconocida: e.target.checked })}
                      />
                      No se conoce (la presión mínima del Art. 61 quedará “no evaluada”)
                    </label>
                  </div>
                  <div className="space-y-2">
                    <span className="text-sm text-fg-muted">Tipo de red</span>
                    <label className="flex items-center gap-2 text-sm text-fg cursor-pointer">
                      <input
                        type="checkbox"
                        checked={decision.esDemostracion}
                        onChange={(e) => cambiar({ esDemostracion: e.target.checked })}
                      />
                      Red de demostración (no es el modelo del operador)
                    </label>
                    {informe.sugerir_demostracion && (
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
                  value={decision.reemplazarId ?? ""}
                  onChange={(e) =>
                    cambiar({ reemplazarId: e.target.value ? Number(e.target.value) : null, confirmacionTexto: "" })
                  }
                >
                  <option value="">No, crear una red nueva</option>
                  {redes.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.nombre} · {r.nodos.toLocaleString("es-CO")} nodos{r.es_demostracion ? " · demostración" : ""}
                    </option>
                  ))}
                </select>
                {redElegida && (
                  <div className="space-y-1">
                    <Label htmlFor="confirmacion" className="text-xs text-status-alarm">
                      Escriba <strong>{redElegida.nombre}</strong> para confirmar el reemplazo (se guarda respaldo del
                      .inp anterior)
                    </Label>
                    <Input
                      id="confirmacion"
                      value={decision.confirmacionTexto}
                      onChange={(e) => cambiar({ confirmacionTexto: e.target.value })}
                    />
                  </div>
                )}
              </section>

              {falta.length > 0 && (
                <ul className="text-xs text-status-alarm space-y-0.5" data-testid="faltantes">
                  {falta.map((f) => (
                    <li key={f}>• {f}</li>
                  ))}
                </ul>
              )}

              <div className="flex justify-end gap-3">
                <Button variant="ghost" onClick={descartarImportacion} disabled={confirmar.isPending}>
                  Descartar
                </Button>
                <Button
                  onClick={confirmarImportacion}
                  disabled={falta.length > 0 || confirmar.isPending}
                  className="bg-steel hover:bg-steel text-surface-base"
                >
                  {confirmar.isPending
                    ? "Confirmando…"
                    : decision.reemplazarId != null
                      ? "Reemplazar red"
                      : "Confirmar y crear la red"}
                </Button>
              </div>
            </>
          )}

          {(paso === "cargando" || paso === "listo" || paso === "error") && (
            <div
              data-testid="estado-carga"
              className={`p-4 rounded-lg flex items-start gap-3 ${
                paso === "error"
                  ? "bg-status-alarm/10 border border-status-alarm/30 text-status-alarm"
                  : "bg-fg/10 border border-line-strong text-fg"
              }`}
            >
              {paso === "cargando" ? (
                <OcupadoEnLinea className="mt-0.5 w-10 text-fg-muted" />
              ) : paso === "listo" ? (
                <CheckCircle2 className="h-5 w-5 mt-0.5" />
              ) : (
                <AlertCircle className="h-5 w-5 mt-0.5" />
              )}
              <div className="flex-1">
                <h4 className="font-semibold">
                  {paso === "cargando" ? "Cargando la red" : paso === "listo" ? "Red lista" : "La carga falló"}
                </h4>
                <p className="text-sm opacity-90 mt-1">{mensaje}</p>
              </div>
              {paso !== "cargando" && (
                <Button variant="ghost" onClick={reiniciar}>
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
