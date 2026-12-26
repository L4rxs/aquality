// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useState, useCallback, useMemo } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { traerTodasLasPaginas } from "@/lib/api/paginate";
import { describeApiError } from "@/lib/api/errors";
import { toast } from "sonner";
import { fmtDateTime } from "@/lib/format";

// ──────────────────────────────────────────────────────────────────────
// TELE-CONTROL VIRTUAL — datos 100 % reales (Semana 1, auditoría R4)
//
// Dispositivos: válvulas y bombas de GET /red/tuberias?tipo=valve,pump
//   (en EPANET son ENLACES, no nodos). Su estado inicial sale del .inp.
// Operación: flujo SCADA del backend con simulación previa en Celery:
//   POST /scada/control/valvula/{id}  → comando 'pendiente_simulacion'
//   GET  /scada/control/comandos/{id} → 'simulacion_exitosa' | 'rechazado'
//                                       | 'simulacion_fallida'
//   POST /comandos/{id}/aprobar       → 'ejecutado'
//   POST /comandos/{id}/rechazar      → 'rechazado'
// Si algo falla se muestra el error: NUNCA se inventan resultados.
// ──────────────────────────────────────────────────────────────────────

export type TipoDispositivo = "valve" | "pump";
export type EstadoDispositivo = "open" | "closed";

export type Dispositivo = {
  id: string;
  tipo: TipoDispositivo;
  /** Estado operativo: último comando ejecutado o, si no hay, estado inicial del .inp */
  estado: EstadoDispositivo;
  /** Origen del estado mostrado */
  fuenteEstado: "modelo" | "comando";
  diametro_mm: number | null;
  /** Tramo hidráulico: nodo inicial → nodo final */
  zona: string;
  lon: number | null;
  lat: number | null;
};

export type HistorialEntry = {
  id: string;
  comandoId: number;
  timestamp: string;
  dispositivoId: string;
  tipoDispositivo: TipoDispositivo | null;
  estadoSolicitado: EstadoDispositivo;
  estadoComando: string;
  deltaPMax: number | null;
};

export type SimulacionImpacto = {
  /** `null`: la simulación no dio el dato (nunca 0 supuesto). */
  nodosAfectados: number | null;
  nodosCriticos: number | null;
  deltaPresionMax: number | null;
  riesgo: "bajo" | "medio" | "alto" | "desconocido";
  detalles: Array<{ nodo_id: string; presion_delta_mca: number }>;
};

type TelecontrolState = "idle" | "simulando" | "completado" | "error";

type ComandoApi = {
  id: number;
  valvula_id: string;
  estado_solicitado: EstadoDispositivo;
  estado: string;
  riesgo_alto: boolean;
  nodos_afectados: number | null;
  delta_max_negativo: number | null;
  simulacion_previa: {
    nodos_criticos?: number;
    delta_min_mca?: number;
    top_criticos?: Array<{ nodo_id: string; delta_mca: number }>;
    error?: string;
  } | null;
  motivo_rechazo: string | null;
  creado_en: string | null;
  ejecutado_en: string | null;
};

const ESTADOS_FINALES_SIMULACION = new Set(["simulacion_exitosa", "rechazado", "simulacion_fallida"]);

function impactoDesdeComando(cmd: ComandoApi): SimulacionImpacto {
  const sim = cmd.simulacion_previa ?? {};
  const deltaMin = sim.delta_min_mca ?? cmd.delta_max_negativo;
  const deltaAbs = deltaMin == null ? null : Math.abs(Math.min(0, deltaMin));
  return {
    nodosAfectados: cmd.nodos_afectados ?? null,
    nodosCriticos: sim.nodos_criticos ?? null,
    deltaPresionMax: deltaAbs == null ? null : Number(deltaAbs.toFixed(2)),
    riesgo: cmd.riesgo_alto ? "alto" : deltaAbs == null ? "desconocido" : deltaAbs > 5 ? "medio" : "bajo",
    detalles: (sim.top_criticos ?? []).map((d) => ({
      nodo_id: d.nodo_id,
      presion_delta_mca: d.delta_mca,
    })),
  };
}

/** Propiedades de cada feature de GET /red/tuberias que usa esta pantalla. */
type LinkProperties = {
  id: string | number;
  tipo: string;
  estado_inicial?: EstadoDispositivo | null;
  diametro_mm?: number | null;
  nodo_inicio_id?: string | null;
  nodo_fin_id?: string | null;
};

function primeraCoordenada(geometry: GeoJSON.Geometry | null): [number, number] | null {
  const coords = geometry?.type === "LineString" ? geometry.coordinates : null;
  if (coords?.[0] && coords[0].length >= 2) {
    return [Number(coords[0][0]), Number(coords[0][1])];
  }
  return null;
}

export function useTelecontrol(redId: number | null, redCodigo: string | null) {
  const queryClient = useQueryClient();

  const [selectedDeviceId, setSelectedDeviceId] = useState<string | null>(null);
  const [telecontrolState, setTelecontrolState] = useState<TelecontrolState>("idle");
  const [comandoActivo, setComandoActivo] = useState<number | null>(null);
  const [impacto, setImpacto] = useState<SimulacionImpacto | null>(null);
  const [errorMensaje, setErrorMensaje] = useState<string | null>(null);

  // ─── 1. Enlaces controlables reales (válvulas y bombas) ───
  const enlacesQuery = useQuery({
    queryKey: ["telecontrol-enlaces", redId],
    enabled: redId != null,
    queryFn: async () => {
      // Todas las páginas: sin tope de 1 000 válvulas y bombas (F25)
      const features = await traerTodasLasPaginas<LinkProperties>("/red/tuberias", {
        red_id: redId,
        tipo: "valve,pump",
      });
      return features.map((f): Omit<Dispositivo, "estado" | "fuenteEstado"> & { estadoInicial: EstadoDispositivo | null } => {
        const p = f.properties;
        const coord = primeraCoordenada(f.geometry);
        return {
          id: String(p.id),
          tipo: p.tipo === "pump" ? "pump" : "valve",
          estadoInicial: p.estado_inicial ?? null,
          diametro_mm: p.diametro_mm ?? null,
          zona: `${p.nodo_inicio_id ?? "?"} → ${p.nodo_fin_id ?? "?"}`,
          lon: coord?.[0] ?? null,
          lat: coord?.[1] ?? null,
        };
      });
    },
    staleTime: 120000,
  });

  // ─── 2. Comandos SCADA persistidos (historial real) ───
  const comandosQuery = useQuery<ComandoApi[]>({
    queryKey: ["telecontrol-comandos", redCodigo],
    enabled: !!redCodigo,
    queryFn: async () => {
      const { data } = await apiClient.get<{ comandos: ComandoApi[] }>("/scada/control/comandos", {
        params: { red_codigo: redCodigo },
      });
      return data?.comandos ?? [];
    },
    staleTime: 15000,
  });

  const dispositivos: Dispositivo[] = useMemo(() => {
    const enlaces = enlacesQuery.data ?? [];
    const comandos = comandosQuery.data ?? [];
    // Último comando EJECUTADO por dispositivo (lista viene DESC por fecha)
    const ultimoEjecutado = new Map<string, EstadoDispositivo>();
    for (const c of comandos) {
      if (c.estado === "ejecutado" && !ultimoEjecutado.has(c.valvula_id)) {
        ultimoEjecutado.set(c.valvula_id, c.estado_solicitado);
      }
    }
    return enlaces
      .filter((e) => e.estadoInicial != null || ultimoEjecutado.has(e.id))
      .map((e) => {
        const ejecutado = ultimoEjecutado.get(e.id);
        return {
          id: e.id,
          tipo: e.tipo,
          estado: (ejecutado ?? e.estadoInicial) as EstadoDispositivo,
          fuenteEstado: ejecutado ? "comando" : "modelo",
          diametro_mm: e.diametro_mm,
          zona: e.zona,
          lon: e.lon,
          lat: e.lat,
        };
      });
  }, [enlacesQuery.data, comandosQuery.data]);

  const historial: HistorialEntry[] = useMemo(() => {
    const tipos = new Map((enlacesQuery.data ?? []).map((e) => [e.id, e.tipo as TipoDispositivo]));
    return (comandosQuery.data ?? []).slice(0, 10).map((c) => ({
      id: `CMD-${c.id}`,
      comandoId: c.id,
      timestamp: c.creado_en
        ? fmtDateTime(c.creado_en)
        : "—",
      dispositivoId: c.valvula_id,
      tipoDispositivo: tipos.get(c.valvula_id) ?? null,
      estadoSolicitado: c.estado_solicitado,
      estadoComando: c.estado,
      deltaPMax: c.delta_max_negativo,
    }));
  }, [comandosQuery.data, enlacesQuery.data]);

  const fallar = useCallback((err: unknown, contexto: string) => {
    const msg = describeApiError(err);
    setErrorMensaje(`${contexto}: ${msg}`);
    setTelecontrolState("error");
    toast.error(contexto, { description: msg });
  }, []);

  // ─── 3. Solicitar operación (crea comando + simulación previa) ───
  const operarMutation = useMutation<
    number,
    unknown,
    { dispositivoId: string; nuevoEstado: EstadoDispositivo }
  >({
    mutationFn: async ({ dispositivoId, nuevoEstado }) => {
      if (!redCodigo) throw new Error("No hay una red seleccionada");
      const { data } = await apiClient.post<{ comando_id?: number }>(
        `/scada/control/valvula/${encodeURIComponent(dispositivoId)}`,
        { estado: nuevoEstado, confirmar: true, red_codigo: redCodigo }
      );
      if (typeof data?.comando_id !== "number") {
        throw new Error("El backend no devolvió un comando_id");
      }
      return data.comando_id;
    },
    onMutate: () => {
      setErrorMensaje(null);
      setImpacto(null);
    },
    onSuccess: (comandoId) => {
      setComandoActivo(comandoId);
      setTelecontrolState("simulando");
      queryClient.invalidateQueries({ queryKey: ["telecontrol-comandos"] });
    },
    onError: (err) => fallar(err, "No se pudo solicitar la operación"),
  });

  // ─── 4. Polling del comando hasta que termine la simulación previa ───
  useQuery({
    queryKey: ["telecontrol-comando", comandoActivo],
    enabled: comandoActivo != null && telecontrolState === "simulando",
    queryFn: async () => {
      try {
        const { data } = await apiClient.get<ComandoApi>(`/scada/control/comandos/${comandoActivo}`);
        if (!ESTADOS_FINALES_SIMULACION.has(data.estado)) return data;

        if (data.estado === "simulacion_fallida") {
          const detalle = data.simulacion_previa?.error ?? data.motivo_rechazo ?? "sin detalle";
          setErrorMensaje(`La simulación previa falló en el servidor: ${detalle}`);
          setTelecontrolState("error");
        } else {
          setImpacto(impactoDesdeComando(data));
          setTelecontrolState("completado");
        }
        queryClient.invalidateQueries({ queryKey: ["telecontrol-comandos"] });
        return data;
      } catch (err) {
        fallar(err, "No se pudo consultar el resultado de la simulación");
        return null;
      }
    },
    refetchInterval: 2000,
    staleTime: 0,
  });

  const limpiar = useCallback(() => {
    setComandoActivo(null);
    setImpacto(null);
    setErrorMensaje(null);
    setTelecontrolState("idle");
  }, []);

  // ─── 5. Aprobar el comando simulado ───
  const aplicarCambio = useCallback(
    async (dispositivoId: string, nuevoEstado: EstadoDispositivo) => {
      if (comandoActivo == null) return;
      try {
        await apiClient.post(`/scada/control/comandos/${comandoActivo}/aprobar`);
        toast.success(
          `Comando registrado: ${dispositivoId} → ${nuevoEstado === "open" ? "abierto" : "cerrado"}`,
          { description: "Telecontrol virtual: queda registrado en el gemelo, no actúa sobre equipos físicos." }
        );
        limpiar();
        queryClient.invalidateQueries({ queryKey: ["telecontrol-comandos"] });
      } catch (err) {
        fallar(err, "No se pudo aprobar el comando");
      }
    },
    [comandoActivo, limpiar, queryClient, fallar]
  );

  // ─── 6. Cancelar: rechaza el comando en el backend (queda auditado) ───
  const cancelarOperacion = useCallback(async () => {
    const id = comandoActivo;
    limpiar();
    if (id == null) return;
    try {
      await apiClient.post(`/scada/control/comandos/${id}/rechazar`, {
        motivo: "Cancelado por el operador desde Telecontrol",
      });
      queryClient.invalidateQueries({ queryKey: ["telecontrol-comandos"] });
      toast.info("Operación cancelada y registrada como rechazada.");
    } catch (err) {
      // Si ya estaba en estado final (p. ej. rechazado por riesgo) no es un error real
      toast.info("Operación cancelada.", { description: describeApiError(err) });
    }
  }, [comandoActivo, limpiar, queryClient]);

  // ─── 6b. F24c (D-M2-10): cancelar desde la lista una orden que no terminó ───
  // (p. ej. "SIMULANDO" sin worker). Pide confirmación; queda rechazada y auditada.
  const cancelarComando = useCallback(
    async (id: number, dispositivo: string) => {
      if (!window.confirm(`¿Cancelar la orden de ${dispositivo}?\n\nQuedará rechazada en el registro y no se ejecutará.`)) return;
      try {
        await apiClient.post(`/scada/control/comandos/${id}/rechazar`, {
          motivo: "Cancelada por el operador desde la lista de comandos",
        });
        toast.info("Orden cancelada y registrada como rechazada.");
      } catch (err) {
        fallar(err, "No se pudo cancelar la orden");
      } finally {
        queryClient.invalidateQueries({ queryKey: ["telecontrol-comandos"] });
      }
    },
    [queryClient, fallar]
  );

  // ─── 7. Revertir último ejecutado = nuevo comando inverso con simulación ───
  const revertirUltimo = useCallback(() => {
    const ultimo = (comandosQuery.data ?? []).find((c) => c.estado === "ejecutado");
    if (!ultimo) {
      toast.warning("No hay comandos ejecutados para revertir.");
      return;
    }
    const inverso: EstadoDispositivo = ultimo.estado_solicitado === "open" ? "closed" : "open";
    if (!window.confirm(
      `¿Revertir ${ultimo.valvula_id} a "${inverso === "open" ? "abierto" : "cerrado"}"?\n\n` +
      "Se creará un comando inverso con su propia simulación previa."
    )) return;
    setSelectedDeviceId(ultimo.valvula_id);
    operarMutation.mutate({ dispositivoId: ultimo.valvula_id, nuevoEstado: inverso });
  }, [comandosQuery.data, operarMutation]);

  const errorCarga = enlacesQuery.error
    ? describeApiError(enlacesQuery.error)
    : comandosQuery.error
    ? describeApiError(comandosQuery.error)
    : null;

  return {
    dispositivos,
    isLoadingDispositivos: enlacesQuery.isLoading,
    errorCarga,
    historial,
    impacto,
    errorMensaje,

    telecontrolState,
    isOperando: operarMutation.isPending,
    selectedDeviceId,
    setSelectedDeviceId,

    operarDispositivo: operarMutation.mutate,
    aplicarCambio,
    revertirUltimo,
    cancelarOperacion,
    cancelarComando,
  };
}
