// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState, useRef } from "react";
import { useRouter } from "next/navigation";
import { UploadCloud, FileType, CheckCircle2, AlertCircle, X, RotateCcw } from "lucide-react";
import { EsperaVencida, PLAZOS_MS, REINTENTOS_TRANSITORIOS, describirErrorEspera, esErrorTransitorio } from "@/lib/tareas/espera";
import { apiClient } from "@/lib/api/client";
import { useInvalidateRedes } from "@/hooks/useRedes";
import { useMapStore } from "@/store/mapStore";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { toast } from "sonner";

export default function AnadirRedPanel() {
  const [file, setFile] = useState<File | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  
  const [nombreRed, setNombreRed] = useState("");
  const [codigoRed, setCodigoRed] = useState("");
  const [activarIa, setActivarIa] = useState(true);
  const [reemplazar, setReemplazar] = useState(false);
  
  const [isUploading, setIsUploading] = useState(false);
  const [uploadStatus, setUploadStatus] = useState<"idle" | "success" | "error">("idle");
  const [statusMessage, setStatusMessage] = useState("");
  
  const fileInputRef = useRef<HTMLInputElement>(null);
  const router = useRouter();
  const invalidateRedes = useInvalidateRedes();
  const setNetworkId = useMapStore((s) => s.setNetworkId);

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      const droppedFile = e.dataTransfer.files[0];
      validateAndSetFile(droppedFile);
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      validateAndSetFile(e.target.files[0]);
    }
  };

  const validateAndSetFile = (selectedFile: File) => {
    if (!selectedFile.name.toLowerCase().endsWith(".inp")) {
      toast.error("Formato inválido", { description: "Solo se permiten archivos de EPANET (.inp)" });
      return;
    }
    setFile(selectedFile);
    setUploadStatus("idle");
    
    if (!nombreRed) {
      const baseName = selectedFile.name.replace(/\.inp$/i, "");
      setNombreRed(baseName.charAt(0).toUpperCase() + baseName.slice(1));
    }
  };

  const resetForm = () => {
    setFile(null);
    setNombreRed("");
    setCodigoRed("");
    setActivarIa(true);
    setReemplazar(false);
    setUploadStatus("idle");
    setStatusMessage("");
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const pollTaskUntilDone = async (taskId: string) => {
    // El POST solo encola el pipeline; el resultado real llega al completar la tarea.
    // Paso 0 de F10a: plazo acotado y tolerancia solo a errores transitorios
    // (502/503/504, red); si persisten, se muestra el error y se puede reintentar.
    const maxAttempts = Math.ceil(PLAZOS_MS.red / 3000);
    let fallosSeguidos = 0;
    for (let i = 0; i < maxAttempts; i++) {
      await new Promise((r) => setTimeout(r, 3000));
      let data;
      try {
        data = (await apiClient.get(`/tareas/${taskId}`)).data;
        fallosSeguidos = 0;
      } catch (err) {
        if (esErrorTransitorio(err) && ++fallosSeguidos <= REINTENTOS_TRANSITORIOS) continue;
        throw new Error(describirErrorEspera(err));
      }
      const state: string = data.estado_db || data.state || "PENDING";

      if (typeof data.progress === "number" && data.progress > 0) {
        setStatusMessage(`Procesando red... ${data.progress}%`);
      }

      if (state === "COMPLETED" || state === "SUCCESS") {
        return data.result;
      }
      if (state === "FAILED" || state === "FAILURE") {
        throw new Error(data.error || "El pipeline de importación falló en el servidor.");
      }
    }
    throw new EsperaVencida(PLAZOS_MS.red);
  };

  const handleUpload = async () => {
    if (!file || !nombreRed.trim()) {
      toast.error("Faltan datos", { description: "Por favor adjunta el archivo .inp y especifica el nombre de la red." });
      return;
    }

    setIsUploading(true);
    setUploadStatus("idle");
    setStatusMessage("Validando archivo e iniciando despliegue...");

    try {
      const formData = new FormData();
      formData.append("nombre_red", nombreRed.trim());
      if (codigoRed.trim()) formData.append("codigo_red", codigoRed.trim());
      formData.append("activar_ia", activarIa.toString());
      formData.append("reemplazar", reemplazar.toString());
      formData.append("file", file);

      const response = await apiClient.post("/redes/upload-inp", formData, {
        headers: { "Content-Type": "multipart/form-data" }
      });

      setStatusMessage("Archivo recibido. Importando red y ejecutando simulación inicial...");
      const result = await pollTaskUntilDone(response.data.task_id);
      const stats = result?.import_stats;
      const nuevoMunicipioId: number | null = stats?.municipio_id ?? null;
      const summary = stats
        ? `Red desplegada: ${stats.nodos ?? "?"} nodos y ${stats.tuberias ?? "?"} tuberías importados.`
        : "Red procesada y desplegada exitosamente.";

      setUploadStatus("success");
      setStatusMessage(summary);
      toast.success("Red Añadida", { description: summary });

      // La red nueva debe aparecer y centrarse en el mapa sin recarga manual.
      await invalidateRedes();
      if (nuevoMunicipioId) {
        setNetworkId(nuevoMunicipioId);
        router.push("/mapa");
      }
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    } catch (error: any) {
      setUploadStatus("error");
      let errorMsg = "Error desconocido al procesar el archivo INP.";
      const detail = error.response?.data?.detail;
      if (error?.message === "401_UNAUTHORIZED" || error?.response?.status === 401) {
        errorMsg = "Sesión requerida: inicia sesión con un usuario autorizado (admin o ingeniero) y vuelve a intentarlo.";
      } else if (typeof detail === "string" && detail) {
        errorMsg = detail;
      } else if (Array.isArray(detail) && detail.length > 0) {
        errorMsg = detail.map((d) => d.msg || JSON.stringify(d)).join("; ");
      } else if (typeof error?.message === "string" && error.message && error.message !== "401_UNAUTHORIZED") {
        errorMsg = error.message;
      }
      setStatusMessage(errorMsg);
      toast.error("Fallo al añadir red", { description: errorMsg });
    } finally {
      setIsUploading(false);
    }
  };

  return (
    <div className="flex w-full h-full p-6 md:p-12 items-start justify-center overflow-y-auto">
      <Card className="w-full max-w-2xl bg-surface-raised border-fg/10 text-fg mt-12">
        <CardHeader>
          <CardTitle className="text-2xl text-steel">Añadir Nueva Red</CardTitle>
          <CardDescription className="text-fg-muted">
            Sube un archivo de red EPANET (.inp) para instanciar un nuevo Gemelo Digital.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-6">
          
          <div 
            className={`
              relative flex flex-col items-center justify-center p-8 border-2 border-dashed rounded-lg transition-all
              ${isDragging ? "border-steel bg-steel/10" : "border-fg/20 bg-fg/5"}
              ${file ? "border-line-strong bg-fg/5" : ""}
            `}
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
          >
            <input 
              type="file" 
              accept=".inp" 
              className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
              onChange={handleFileChange}
              ref={fileInputRef}
            />
            
            {!file ? (
              <>
                <UploadCloud className={`h-12 w-12 mb-4 ${isDragging ? "text-steel" : "text-fg-muted"}`} />
                <h3 className="text-lg font-semibold text-fg mb-1">
                  Arrastra tu archivo .inp aquí
                </h3>
                <p className="text-sm text-fg-muted text-center">
                  o haz clic para explorar en tu computadora.
                </p>
                <div className="mt-4 text-xs text-fg/40 bg-fg/5 px-3 py-1 rounded-full">
                  Solo formatos EPANET (.inp) max 50MB
                </div>
              </>
            ) : (
              <div className="flex flex-col items-center z-10 pointer-events-none">
                <FileType className="h-12 w-12 text-fg mb-4" />
                <h3 className="text-lg font-semibold text-fg mb-1">{file.name}</h3>
                <p className="text-sm text-fg-muted">{(file.size / 1024 / 1024).toFixed(2)} MB</p>
                <Button 
                  variant="outline" 
                  size="sm" 
                  className="mt-4 pointer-events-auto border-status-alarm/30 text-status-alarm hover:bg-status-alarm/10"
                  onClick={(e) => {
                    e.stopPropagation();
                    setFile(null);
                    setUploadStatus("idle");
                    if (fileInputRef.current) fileInputRef.current.value = "";
                  }}
                >
                  <X className="h-4 w-4 mr-2" /> Remover
                </Button>
              </div>
            )}
          </div>

          <div className="space-y-4 pt-4 border-t border-fg/10">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="space-y-2">
                <Label htmlFor="nombreRed" className="text-fg-muted">Nombre de la Red *</Label>
                <Input 
                  id="nombreRed" 
                  value={nombreRed} 
                  onChange={(e) => setNombreRed(e.target.value)} 
                  placeholder="Ej: Red Norte" 
                  className="bg-surface-base/20 border-fg/10 focus-visible:ring-steel"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="codigoRed" className="text-fg-muted">Código interno (opcional)</Label>
                <Input 
                  id="codigoRed" 
                  value={codigoRed} 
                  onChange={(e) => setCodigoRed(e.target.value)} 
                  placeholder="Ej: mza_001" 
                  className="bg-surface-base/20 border-fg/10 focus-visible:ring-steel"
                />
              </div>
            </div>

            <div className="flex flex-col gap-4 pt-2">
              <div className="flex items-center justify-between p-3 rounded-lg border border-fg/10 bg-surface-base/20">
                <div className="space-y-0.5">
                  <Label className="text-sm font-semibold text-fg">Preparar IA</Label>
                  <p className="text-xs text-fg-muted">Ejecuta simulaciones previas para calentar los modelos de predicción y escenarios.</p>
                </div>
                <Switch checked={activarIa} onCheckedChange={setActivarIa} />
              </div>
              
              <div className="flex items-center justify-between p-3 rounded-lg border border-status-alarm/20 bg-status-alarm/5">
                <div className="space-y-0.5">
                  <Label className="text-sm font-semibold text-status-alarm">Forzar Reemplazo</Label>
                  <p className="text-xs text-status-alarm/70">Sobrescribe el gemelo si el código ya existe. Se creará un backup automático.</p>
                </div>
                <Switch checked={reemplazar} onCheckedChange={setReemplazar} />
              </div>
            </div>
          </div>

          {uploadStatus !== "idle" && (
            <div className={`p-4 rounded-lg flex items-start gap-3 ${
              uploadStatus === "success" ? "bg-fg/10 border border-line-strong text-fg" :
              "bg-status-alarm/10 border border-status-alarm/30 text-status-alarm"
            }`}>
              {uploadStatus === "success" ? <CheckCircle2 className="h-5 w-5 mt-0.5" /> : <AlertCircle className="h-5 w-5 mt-0.5" />}
              <div className="flex-1">
                <h4 className="font-semibold">{uploadStatus === "success" ? "¡Éxito!" : "Error en el Despliegue"}</h4>
                <p className="text-sm opacity-90 mt-1">{statusMessage}</p>
              </div>
            </div>
          )}

          <div className="flex justify-end gap-3 pt-4">
            <Button variant="ghost" onClick={resetForm} disabled={isUploading} className="text-fg-muted hover:text-fg">
              <RotateCcw className="h-4 w-4 mr-2" /> Limpiar
            </Button>
            <Button 
              onClick={handleUpload} 
              disabled={isUploading || !file || !nombreRed.trim()} 
              className="bg-steel hover:bg-steel text-surface-base"
            >
              {isUploading ? "Procesando..." : "Desplegar Red"}
            </Button>
          </div>
          
        </CardContent>
      </Card>
    </div>
  );
}
