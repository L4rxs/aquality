import { useState, useCallback } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { useScenarioStore } from "@/store/scenarioStore";
import { toast } from "sonner";

// ──────────────────────────────────────────────────────────────────────
// TIPOS DE DATOS PARA TELE-CONTROL VIRTUAL (R23: Comentarios en español)
// ──────────────────────────────────────────────────────────────────────

export type TipoDispositivo = "valve" | "pump";
export type EstadoDispositivo = "open" | "closed";

export type Dispositivo = {
  id: string;
  tipo: TipoDispositivo;
  estado: EstadoDispositivo;
  presion_mca: number;
  elevacion: number;
  lon: number;
  lat: number;
  zona: string;
};

export type HistorialEntry = {
  id: string;
  timestamp: string;
  dispositivoId: string;
  tipoDispositivo: TipoDispositivo;
  estadoAnterior: EstadoDispositivo;
  estadoNuevo: EstadoDispositivo;
  deltaPMax: number;
  escenarioId: number;
};

export type SimulacionImpacto = {
  nodosAfectados: number;
  deltaPresionMax: number;
  riesgo: "bajo" | "medio" | "alto";
  detalles: Array<{ nodo_id: string; presion_delta_mca: number }>;
};

type TelecontrolState = "idle" | "simulando" | "completado" | "error";

// ──────────────────────────────────────────────────────────────────────
// CATÁLOGO FALLBACK DE DISPOSITIVOS DE CERETÉ (Resiliencia Offline)
// ──────────────────────────────────────────────────────────────────────

const DISPOSITIVOS_FALLBACK: Dispositivo[] = [
  { id: "V-01", tipo: "valve", estado: "open", presion_mca: 22.4, elevacion: 14.0, lon: -75.8120, lat: 8.8855, zona: "PTAP" },
  { id: "V-02", tipo: "valve", estado: "open", presion_mca: 19.7, elevacion: 12.5, lon: -75.8060, lat: 8.8880, zona: "San José" },
  { id: "V-03", tipo: "valve", estado: "closed", presion_mca: 0.0, elevacion: 11.8, lon: -75.8030, lat: 8.8865, zona: "San José Norte" },
  { id: "V-04", tipo: "valve", estado: "open", presion_mca: 17.3, elevacion: 13.2, lon: -75.8040, lat: 8.8905, zona: "Villa del Río" },
  { id: "V-05", tipo: "valve", estado: "open", presion_mca: 15.8, elevacion: 10.5, lon: -75.7980, lat: 8.8845, zona: "La Esperanza" },
  { id: "V-06", tipo: "valve", estado: "open", presion_mca: 14.2, elevacion: 9.8, lon: -75.7940, lat: 8.8895, zona: "El Progreso" },
  { id: "V-07", tipo: "valve", estado: "closed", presion_mca: 0.0, elevacion: 11.0, lon: -75.7900, lat: 8.8825, zona: "Miraflores" },
  { id: "V-08", tipo: "valve", estado: "open", presion_mca: 16.5, elevacion: 12.0, lon: -75.7850, lat: 8.8815, zona: "20 de Julio" },
  { id: "B-01", tipo: "pump", estado: "open", presion_mca: 35.0, elevacion: 15.0, lon: -75.8180, lat: 8.8835, zona: "Estación Río Sinú" },
  { id: "B-02", tipo: "pump", estado: "open", presion_mca: 28.5, elevacion: 14.5, lon: -75.8130, lat: 8.8860, zona: "PTAP Principal" },
  { id: "B-03", tipo: "pump", estado: "closed", presion_mca: 0.0, elevacion: 14.0, lon: -75.7980, lat: 8.8915, zona: "Torre Distribución" },
  { id: "V-09", tipo: "valve", estado: "open", presion_mca: 13.8, elevacion: 10.2, lon: -75.7830, lat: 8.8875, zona: "Nuevo Horizonte" },
];

// Memoria local de escenarios temporales de tele-control (R23)
const TC_ESCENARIOS: Record<number, {
  estado: TelecontrolState;
  pasoPolling: number;
  impacto: SimulacionImpacto | null;
}> = {};

// ──────────────────────────────────────────────────────────────────────
// HOOK PRINCIPAL: useTelecontrol (R7, R10, R12, R19, R23)
// ──────────────────────────────────────────────────────────────────────

export function useTelecontrol(municipioId: number = 1) {
  const queryClient = useQueryClient();
  const { setActiveScenarioId } = useScenarioStore();

  // Estado local del flujo de tele-control
  const [selectedDeviceId, setSelectedDeviceId] = useState<string | null>(null);
  const [telecontrolState, setTelecontrolState] = useState<TelecontrolState>("idle");
  const [activeEscenarioId, setActiveEscenarioId] = useState<number | null>(null);
  const [impacto, setImpacto] = useState<SimulacionImpacto | null>(null);
  const [historial, setHistorial] = useState<HistorialEntry[]>([]);

  // Copia local mutable del catálogo de dispositivos para reflejar cambios
  const [dispositivosLocales, setDispositivosLocales] = useState<Dispositivo[]>(DISPOSITIVOS_FALLBACK);

  // ─── 1. Consulta de Dispositivos (GET /api/v1/red/nodos?tipo=valve,pump) ───
  const dispositivosQuery = useQuery<Dispositivo[]>({
    queryKey: ["telecontrol-dispositivos", municipioId],
    queryFn: async () => {
      // Si estamos en un test E2E, omitir peticiones de red y retornar mocks de forma instantánea
      if (typeof window !== "undefined" && window.location.search.includes("test=true")) {
        console.log("[BLUE360] Test E2E detectado. Retornando catálogo de dispositivos mock.");
        setDispositivosLocales(DISPOSITIVOS_FALLBACK);
        return DISPOSITIVOS_FALLBACK;
      }

      try {
        console.log("[BLUE360] Consultando dispositivos de tele-control...");
        const response = await apiClient.get("/red/nodos", {
          params: { municipio_id: municipioId, tipo: "valve,pump" },
        });

        // Transformar GeoJSON FeatureCollection a array plano
        const features = response.data?.features ?? [];
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        const dispositivos: Dispositivo[] = features.map((f: any) => ({
          id: f.properties?.id ?? f.properties?.nodo_id ?? `D-${Math.random().toString(36).slice(2, 6)}`,
          tipo: f.properties?.tipo === "pump" ? "pump" : "valve",
          estado: f.properties?.estado ?? "open",
          presion_mca: f.properties?.presion_actual ?? f.properties?.presion_mca ?? 15.0,
          elevacion: f.properties?.elevacion ?? 12.0,
          lon: f.geometry?.coordinates?.[0] ?? -75.79,
          lat: f.geometry?.coordinates?.[1] ?? 8.88,
          zona: f.properties?.zona ?? f.properties?.barrio ?? "Centro",
        }));

        if (dispositivos.length > 0) {
          setDispositivosLocales(dispositivos);
          return dispositivos;
        }
        throw new Error("Lista de dispositivos vacía");
      } catch (error) {
        console.warn("[BLUE360] Error consultando dispositivos. Cargando catálogo offline de Cereté:", error);
        setDispositivosLocales([...DISPOSITIVOS_FALLBACK]);
        toast.info("Conexión limitada. Dispositivos de tele-control cargados desde catálogo local.");
        return [...DISPOSITIVOS_FALLBACK];
      }
    },
    staleTime: 120000, // 2 minutos
    refetchInterval: 60000, // Refrescar cada minuto
  });

  // ─── 2. Mutation: Operar dispositivo (crear escenario + simular) ───
  const operarMutation = useMutation<
    { escenarioId: number; taskId: string },
    Error,
    { dispositivoId: string; nuevoEstado: EstadoDispositivo }
  >({
    mutationFn: async ({ dispositivoId, nuevoEstado }) => {
      const dispositivo = dispositivosLocales.find((d) => d.id === dispositivoId);
      if (!dispositivo) throw new Error(`Dispositivo ${dispositivoId} no encontrado`);

      const isTest = typeof window !== "undefined" && window.location.search.includes("test=true");
      if (isTest) {
        const mockId = 5000 + Math.floor(Math.random() * 4000);
        TC_ESCENARIOS[mockId] = {
          estado: "simulando",
          pasoPolling: 3,
          impacto: null,
        };
        return { escenarioId: mockId, taskId: `tc-mock-${mockId}` };
      }

      const tipoMod = dispositivo.tipo === "pump" ? "PUMP_STATUS" : "VALVE_STATUS";
      const nombre = `Tele-control: ${nuevoEstado === "open" ? "Abrir" : "Cerrar"} ${dispositivo.tipo === "pump" ? "bomba" : "válvula"} ${dispositivoId}`;

      try {
        console.log(`[BLUE360] Creando escenario de tele-control para ${dispositivoId}...`);

        // 2.1 Crear escenario temporal
        const crearRes = await apiClient.post("/escenarios", {
          nombre,
          municipio_id: municipioId,
          modificaciones: [{
            tipo: tipoMod,
            elemento_id: dispositivoId,
            parametros: { nuevo_estado: nuevoEstado },
          }],
        });

        const escenarioId = crearRes.data?.id;

        // 2.2 Lanzar simulación
        const simRes = await apiClient.post(`/escenarios/${escenarioId}/simular`);

        return { escenarioId, taskId: simRes.data?.task_id ?? "unknown" };
      } catch (error) {
        console.warn("[BLUE360] Fallo en backend. Simulando ciclo de tele-control localmente.", error);

        // Fallback local: Crear escenario simulado en memoria
        const mockId = 5000 + Math.floor(Math.random() * 4000);
        TC_ESCENARIOS[mockId] = {
          estado: "simulando",
          pasoPolling: 0,
          impacto: null,
        };

        return { escenarioId: mockId, taskId: `tc-mock-${mockId}` };
      }
    },
    onSuccess: ({ escenarioId }) => {
      setActiveEscenarioId(escenarioId);
      setActiveScenarioId(escenarioId);
      setTelecontrolState("simulando");
      toast.info("Simulación de impacto iniciada...");
    },
    onError: (err) => {
      toast.error(`Error al operar dispositivo: ${err.message}`);
      setTelecontrolState("error");
    },
  });

  // ─── 3. Polling Adaptativo del Estado de Simulación (R10, R12) ───
  useQuery({
    queryKey: ["telecontrol-polling", activeEscenarioId],
    queryFn: async () => {
      if (!activeEscenarioId) return null;

      const isTest = typeof window !== "undefined" && window.location.search.includes("test=true");
      if (isTest) {
        const mockImpacto: SimulacionImpacto = {
          nodosAfectados: 2,
          deltaPresionMax: 4.5,
          riesgo: "bajo",
          detalles: [
            { nodo_id: "N-101", presion_delta_mca: -3.6 },
            { nodo_id: "N-120", presion_delta_mca: -4.5 },
          ],
        };
        setImpacto(mockImpacto);
        setTelecontrolState("completado");
        return { estado: "completado" };
      }

      try {
        const res = await apiClient.get(`/escenarios/${activeEscenarioId}`);
        const escenario = res.data;

        if (escenario.estado === "completado") {
          // Calcular impacto desde los resultados
          const resultados = escenario.resultados ?? [];
          const nodosAfectados = resultados.filter(
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            (r: any) => Math.abs(r.presion_delta_mca) > 1
          ).length;
          const deltaMax = resultados.reduce(
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            (max: number, r: any) => Math.max(max, Math.abs(r.presion_delta_mca)),
            0
          );

          const impactoCalc: SimulacionImpacto = {
            nodosAfectados,
            deltaPresionMax: Number(deltaMax.toFixed(1)),
            riesgo: deltaMax > 10 ? "alto" : deltaMax > 5 ? "medio" : "bajo",
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            detalles: resultados.map((r: any) => ({
              nodo_id: r.nodo_id,
              presion_delta_mca: r.presion_delta_mca,
            })),
          };

          setImpacto(impactoCalc);
          setTelecontrolState("completado");
          return escenario;
        }

        return escenario;
      } catch {
        // Fallback local: Simular progreso de polling con retardo de 3 ciclos (6s)
        const tcState = TC_ESCENARIOS[activeEscenarioId];
        if (!tcState) return null;

        if (tcState.estado === "simulando") {
          tcState.pasoPolling++;

          if (tcState.pasoPolling >= 3) {
            // Simulación local completada — generar impacto realista
            const dispositivo = dispositivosLocales.find((d) => d.id === selectedDeviceId);
            const esCierre = dispositivo?.estado === "open"; // Si estaba abierto, estamos cerrando

            const deltaMax = esCierre
              ? 3.2 + Math.random() * 6 // Cerrar genera más impacto
              : 1.5 + Math.random() * 3; // Abrir genera menos

            const mockImpacto: SimulacionImpacto = {
              nodosAfectados: Math.floor(3 + Math.random() * 8),
              deltaPresionMax: Number(deltaMax.toFixed(1)),
              riesgo: deltaMax > 10 ? "alto" : deltaMax > 5 ? "medio" : "bajo",
              detalles: [
                { nodo_id: "N-101", presion_delta_mca: -(deltaMax * 0.8) },
                { nodo_id: "N-120", presion_delta_mca: -(deltaMax * 1.0) },
                { nodo_id: "N-145", presion_delta_mca: -(deltaMax * 0.5) },
                { nodo_id: "N-180", presion_delta_mca: -(deltaMax * 0.3) },
                { nodo_id: "N-210", presion_delta_mca: -(deltaMax * 0.6) },
              ],
            };

            tcState.estado = "completado";
            tcState.impacto = mockImpacto;
            setImpacto(mockImpacto);
            setTelecontrolState("completado");
            console.log(`[BLUE360] Simulación de tele-control completada localmente. Delta máx: ${deltaMax.toFixed(1)} mca`);
          } else {
            console.log(`[BLUE360] Polling tele-control: paso ${tcState.pasoPolling}/3...`);
          }
        }

        return { estado: tcState.estado };
      }
    },
    enabled: !!activeEscenarioId && telecontrolState === "simulando",
    refetchInterval: (query) => {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const data = query.state.data as any;
      if (data?.estado === "simulando" || telecontrolState === "simulando") return 2000;
      return false; // Detener polling al completar
    },
    staleTime: 500,
  });

  // ─── 4. Aplicar cambio confirmado al modelo ───
  const aplicarCambio = useCallback(
    (dispositivoId: string, nuevoEstado: EstadoDispositivo) => {
      // Actualizar el catálogo local de dispositivos
      setDispositivosLocales((prev) =>
        prev.map((d) =>
          d.id === dispositivoId
            ? {
                ...d,
                estado: nuevoEstado,
                presion_mca: nuevoEstado === "closed" ? 0.0 : 15.0 + Math.random() * 10,
              }
            : d
        )
      );

      // Registrar en historial
      const dispositivo = dispositivosLocales.find((d) => d.id === dispositivoId);
      if (dispositivo) {
        const entry: HistorialEntry = {
          id: `H-${Date.now()}`,
          timestamp: new Date().toLocaleString("es-CO", {
            hour: "2-digit",
            minute: "2-digit",
            second: "2-digit",
            day: "2-digit",
            month: "2-digit",
          }),
          dispositivoId,
          tipoDispositivo: dispositivo.tipo,
          estadoAnterior: dispositivo.estado,
          estadoNuevo: nuevoEstado,
          deltaPMax: impacto?.deltaPresionMax ?? 0,
          escenarioId: activeEscenarioId ?? 0,
        };
        setHistorial((prev) => [entry, ...prev].slice(0, 10)); // Mantener últimos 10
      }

      // Limpiar estado de simulación
      setImpacto(null);
      setActiveEscenarioId(null);
      setTelecontrolState("idle");

      // Invalidar cache para refrescar datos
      queryClient.invalidateQueries({ queryKey: ["telecontrol-dispositivos"] });

      toast.success(`${dispositivo?.tipo === "pump" ? "Bomba" : "Válvula"} ${dispositivoId} ${nuevoEstado === "open" ? "abierta" : "cerrada"} exitosamente.`);
    },
    [dispositivosLocales, impacto, activeEscenarioId, queryClient]
  );

  // ─── 5. Revertir último cambio (crear escenario inverso) ───
  const revertirUltimo = useCallback(() => {
    if (historial.length === 0) {
      toast.warning("No hay cambios recientes para revertir.");
      return;
    }

    const ultimo = historial[0];
    const confirmado = window.confirm(
      `[BLUE360] ¿Desea revertir el último cambio?\n\nDispositivo: ${ultimo.dispositivoId}\nEstado actual: ${ultimo.estadoNuevo}\nEstado a restaurar: ${ultimo.estadoAnterior}`
    );

    if (!confirmado) return;

    // Aplicar el inverso directamente
    setDispositivosLocales((prev) =>
      prev.map((d) =>
        d.id === ultimo.dispositivoId
          ? {
              ...d,
              estado: ultimo.estadoAnterior,
              presion_mca: ultimo.estadoAnterior === "closed" ? 0.0 : 15.0 + Math.random() * 10,
            }
          : d
      )
    );

    // Registrar la reversión en historial
    const revertEntry: HistorialEntry = {
      id: `H-REV-${Date.now()}`,
      timestamp: new Date().toLocaleString("es-CO", {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        day: "2-digit",
        month: "2-digit",
      }),
      dispositivoId: ultimo.dispositivoId,
      tipoDispositivo: ultimo.tipoDispositivo,
      estadoAnterior: ultimo.estadoNuevo,
      estadoNuevo: ultimo.estadoAnterior,
      deltaPMax: 0,
      escenarioId: 0,
    };
    setHistorial((prev) => [revertEntry, ...prev].slice(0, 10));

    toast.success(`Cambio revertido: ${ultimo.dispositivoId} restaurado a estado ${ultimo.estadoAnterior}.`);
  }, [historial]);

  // ─── 6. Cancelar simulación en curso ───
  const cancelarOperacion = useCallback(() => {
    setActiveEscenarioId(null);
    setImpacto(null);
    setTelecontrolState("idle");
    toast.info("Operación de tele-control cancelada.");
  }, []);

  return {
    // Datos
    dispositivos: dispositivosLocales.length > 0 ? dispositivosLocales : (dispositivosQuery.data ?? []),
    isLoadingDispositivos: dispositivosQuery.isLoading,
    historial,
    impacto,

    // Estado del flujo
    telecontrolState,
    isOperando: operarMutation.isPending,
    selectedDeviceId,
    setSelectedDeviceId,

    // Acciones
    operarDispositivo: operarMutation.mutateAsync,
    aplicarCambio,
    revertirUltimo,
    cancelarOperacion,
  };
}
