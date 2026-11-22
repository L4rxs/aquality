import { useState, useEffect } from "react";
import { toast } from "sonner";
import { apiClient } from "@/lib/api/client";
import { describeApiError } from "@/lib/api/errors";
import { useMapStore } from "@/store/mapStore";
import {
  findIsolationValves,
  simulateShutdown,
  classifyShutdownImpact,
  VirtualValve,
  AffectedNode,
  ShutdownMetrics,
} from "@/lib/watermain/shutdownAnalysis";

export function useShutdownAnalysis(pipeId: string | null) {
  // Red activa (mismo criterio que la TopBar: sin selección → red 1)
  const selectedNetworkId = useMapStore((st) => st.selectedNetworkId);
  const municipioId = selectedNetworkId ?? 1;
  const [loadError, setLoadError] = useState<string | null>(null);
  const [inpContent, setInpContent] = useState<string | null>(null);
  const [tuberiasGeoJSON, setTuberiasGeoJSON] = useState<unknown>(null);
  const [nodosGeoJSON, setNodosGeoJSON] = useState<unknown>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);

  const [valves, setValves] = useState<VirtualValve[]>([]);
  const [affectedNodes, setAffectedNodes] = useState<AffectedNode[]>([]);
  const [metrics, setMetrics] = useState<ShutdownMetrics | null>(null);
  const [isSimulating, setIsSimulating] = useState<boolean>(false);

  // 1. Modelo .inp ACTIVO de la red (GET /red/{id}/export-inp) + capas GIS reales.
  //    Sin catálogos de contingencia: si algo falla se informa el error.
  useEffect(() => {
    let vivo = true;
    async function loadAssets() {
      setIsLoading(true);
      setLoadError(null);
      setInpContent(null);
      setTuberiasGeoJSON(null);
      setNodosGeoJSON(null);
      try {
        const [inpRes, tuberiasRes, nodosRes] = await Promise.all([
          apiClient.get<string>(`/red/${municipioId}/export-inp`, { responseType: "text" }),
          apiClient.get("/red/tuberias", { params: { municipio_id: municipioId, limit: 1000 } }),
          apiClient.get("/red/nodos", { params: { municipio_id: municipioId, limit: 1000 } }),
        ]);
        if (!vivo) return;
        setInpContent(inpRes.data);
        setTuberiasGeoJSON(tuberiasRes.data);
        setNodosGeoJSON(nodosRes.data);
      } catch (err) {
        if (!vivo) return;
        setLoadError(describeApiError(err));
      } finally {
        if (vivo) setIsLoading(false);
      }
    }

    loadAssets();
    return () => {
      vivo = false;
    };
  }, [municipioId]);

  // 2. Ejecutar análisis instantáneo al cambiar la tubería burst (R23)
  useEffect(() => {
    if (!pipeId || !tuberiasGeoJSON || !nodosGeoJSON || !inpContent) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setValves([]);
       
      setAffectedNodes([]);
       
      setMetrics(null);
      setMetrics(null);
      return;
    }

    async function runAnalysis() {
      setIsSimulating(true);
      try {
        // 2.1 Encontrar las válvulas virtuales
        const virtualValves = findIsolationValves(pipeId!, tuberiasGeoJSON, nodosGeoJSON);
        setValves(virtualValves);

        // 2.2 Simular en epanet-js WASM local (retorna resultados basales y modificados)
        // Envolver en setTimeout para permitir que cargue la animación spinner en UI
        setTimeout(async () => {
          try {
            const t0 = performance.now();
            const results = await simulateShutdown(pipeId!, inpContent!);
            const ms = Math.round(performance.now() - t0);

            // 2.3 Clasificar impacto y generar métricas
            const { affectedNodes: classified, metrics: calcMetrics } = classifyShutdownImpact(
              results.base,
              results.post,
              nodosGeoJSON
            );

            setAffectedNodes(classified);
            setMetrics(calcMetrics);
            setIsSimulating(false);
            
            toast.success(`Simulación local completada en ${ms} ms para ${pipeId}`);
          } catch (simError) {
            setIsSimulating(false);
            setValves([]);
            setAffectedNodes([]);
            setMetrics(null);
            toast.error("Error en la ejecución del motor EPANET local (WASM).", {
              description: describeApiError(simError),
            });
          }
        }, 100);

      } catch (err) {
        setIsSimulating(false);
        toast.error("Ocurrió un error al estimar el impacto del corte.", {
          description: describeApiError(err),
        });
      }
    }

    runAnalysis();
  }, [pipeId, inpContent, tuberiasGeoJSON, nodosGeoJSON]);

  return {
    isLoading,
    loadError,
    isSimulating,
    valves,
    affectedNodes,
    metrics,
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    tuberias: (tuberiasGeoJSON as any)?.features?.map((f: any) => ({
      id: f.properties?.id,
      nodo_inicio_id: f.properties?.nodo_inicio_id,
      nodo_fin_id: f.properties?.nodo_fin_id,
      diametro_mm: f.properties?.diametro_mm,
      longitud_m: f.properties?.longitud_m,
    })) ?? [],
    tuberiasGeoJSON,
    nodosGeoJSON,
    setValves, // Permitir confirmar checkboxes en el panel
  };
}
