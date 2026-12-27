// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useState, useCallback, useMemo } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { fetchAllPages } from "@/lib/api/paginate";
import { describeApiError } from "@/lib/api/errors";
import { toast } from "sonner";
import { fmtDateTime } from "@/lib/format";

// ──────────────────────────────────────────────────────────────────────
// VIRTUAL REMOTE CONTROL — 100 % real data (Week 1, R4 audit)
//
// Devices: valves and pumps from GET /network-elements/pipes?type=valve,pump
//   (in EPANET they are LINKS, not nodes). Their initial status comes from the .inp.
// Operation: SCADA flow of the backend with a prior simulation in Celery:
//   POST /scada/control/valves/{id}  → command 'pendiente_simulacion'
//   GET  /scada/control/commands/{id} → 'simulacion_exitosa' | 'rechazado'
//                                       | 'simulacion_fallida'
//   POST /scada/control/commands/{id}/approve → 'orden_registrada' (with the password)
//   POST /scada/control/commands/{id}/reject  → 'rechazado'
// If something fails the error is shown: results are NEVER invented.
// ──────────────────────────────────────────────────────────────────────

export type DeviceType = "valve" | "pump";
export type DeviceStatus = "open" | "closed";

export type Device = {
  id: string;
  type: DeviceType;
  /** Operating status: last recorded order or, if there is none, initial status of the .inp */
  status: DeviceStatus;
  /** Origin of the status shown */
  statusSource: "modelo" | "comando";
  diameter_mm: number | null;
  /** Hydraulic stretch: start node → end node */
  zone: string;
  lon: number | null;
  lat: number | null;
};

export type HistoryEntry = {
  id: string;
  commandId: number;
  timestamp: string;
  deviceId: string;
  typeOfDevice: DeviceType | null;
  requestedStatus: DeviceStatus;
  commandStatus: string;
  deltaPMax: number | null;
};

export type SimulationImpact = {
  /** `null`: the simulation did not give the value (never an assumed 0). */
  affectedNodes: number | null;
  criticalNodes: number | null;
  maxPressureDelta: number | null;
  risk: "bajo" | "medio" | "alto" | "desconocido";
  details: Array<{ node_id: string; pressure_delta_mwc: number }>;
};

/** Order whose simulation ended: the one `approval` approves, whatever device is selected on screen. */
export type SimulatedOrder = { deviceId: string; requestedStatus: DeviceStatus };

type RemoteControlState = "idle" | "simulando" | "completado" | "error";

type ApiCommand = {
  id: number;
  valve_id: string;
  requested_status: DeviceStatus;
  status: string;
  is_high_risk: boolean;
  affected_nodes: number | null;
  max_negative_delta: number | null;
  prior_simulation: {
    critical_nodes?: number;
    min_delta_mwc?: number;
    top_critical?: Array<{ node_id: string; delta_mwc: number }>;
    error?: string;
  } | null;
  rejection_reason: string | null;
  created_at: string | null;
  recorded_at: string | null;
};

const FINAL_SIMULATION_STATUSES = new Set(["simulacion_exitosa", "rechazado", "simulacion_fallida"]);

function impactFromCommand(cmd: ApiCommand): SimulationImpact {
  const sim = cmd.prior_simulation ?? {};
  const deltaMin = sim.min_delta_mwc ?? cmd.max_negative_delta;
  const deltaAbs = deltaMin == null ? null : Math.abs(Math.min(0, deltaMin));
  return {
    affectedNodes: cmd.affected_nodes ?? null,
    criticalNodes: sim.critical_nodes ?? null,
    maxPressureDelta: deltaAbs == null ? null : Number(deltaAbs.toFixed(2)),
    risk: cmd.is_high_risk ? "alto" : deltaAbs == null ? "desconocido" : deltaAbs > 5 ? "medio" : "bajo",
    details: (sim.top_critical ?? []).map((d) => ({
      node_id: d.node_id,
      pressure_delta_mwc: d.delta_mwc,
    })),
  };
}

/** Properties of each feature of GET /network-elements/pipes used by this screen. */
type LinkProperties = {
  id: string | number;
  type: string;
  initial_status?: DeviceStatus | null;
  diameter_mm?: number | null;
  start_node_id?: string | null;
  end_node_id?: string | null;
};

function firstCoordinate(geometry: GeoJSON.Geometry | null): [number, number] | null {
  const coords = geometry?.type === "LineString" ? geometry.coordinates : null;
  if (coords?.[0] && coords[0].length >= 2) {
    return [Number(coords[0][0]), Number(coords[0][1])];
  }
  return null;
}

export function useRemoteControl(networkId: number | null, networkCode: string | null) {
  const queryClient = useQueryClient();

  const [selectedDeviceId, setSelectedDeviceId] = useState<string | null>(null);
  const [remoteControlState, setRemoteControlState] = useState<RemoteControlState>("idle");
  const [activeCommand, setActiveCommand] = useState<number | null>(null);
  const [impact, setImpact] = useState<SimulationImpact | null>(null);
  const [simulatedOrder, setSimulatedOrder] = useState<SimulatedOrder | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // ─── 1. Real controllable links (valves and pumps) ───
  const linksQuery = useQuery({
    queryKey: ["remote-control-links", networkId],
    enabled: networkId != null,
    queryFn: async () => {
      // Every page: without a cap of 1 000 valves and pumps (F25)
      const features = await fetchAllPages<LinkProperties>("/network-elements/pipes", {
        network_id: networkId,
        type: "valve,pump",
      });
      return features.map((f): Omit<Device, "status" | "statusSource"> & { initialStatus: DeviceStatus | null } => {
        const p = f.properties;
        const coord = firstCoordinate(f.geometry);
        return {
          id: String(p.id),
          type: p.type === "pump" ? "pump" : "valve",
          initialStatus: p.initial_status ?? null,
          diameter_mm: p.diameter_mm ?? null,
          zone: `${p.start_node_id ?? "?"} → ${p.end_node_id ?? "?"}`,
          lon: coord?.[0] ?? null,
          lat: coord?.[1] ?? null,
        };
      });
    },
    staleTime: 120000,
  });

  // ─── 2. Persisted SCADA commands (real history) ───
  const commandsQuery = useQuery<ApiCommand[]>({
    queryKey: ["remote-control-commands", networkCode],
    enabled: !!networkCode,
    queryFn: async () => {
      const { data } = await apiClient.get<ApiCommand[]>("/scada/control/commands", {
        params: { network_code: networkCode },
      });
      return data;
    },
    staleTime: 15000,
  });

  const devices: Device[] = useMemo(() => {
    const links = linksQuery.data ?? [];
    const commands = commandsQuery.data ?? [];
    // Last RECORDED order per device (the list comes DESC by date)
    const lastRecorded = new Map<string, DeviceStatus>();
    for (const c of commands) {
      if (c.status === "orden_registrada" && !lastRecorded.has(c.valve_id)) {
        lastRecorded.set(c.valve_id, c.requested_status);
      }
    }
    return links
      .filter((e) => e.initialStatus != null || lastRecorded.has(e.id))
      .map((e) => {
        const recorded = lastRecorded.get(e.id);
        return {
          id: e.id,
          type: e.type,
          status: (recorded ?? e.initialStatus) as DeviceStatus,
          statusSource: recorded ? "comando" : "modelo",
          diameter_mm: e.diameter_mm,
          zone: e.zone,
          lon: e.lon,
          lat: e.lat,
        };
      });
  }, [linksQuery.data, commandsQuery.data]);

  const history: HistoryEntry[] = useMemo(() => {
    const types = new Map((linksQuery.data ?? []).map((e) => [e.id, e.type as DeviceType]));
    return (commandsQuery.data ?? []).slice(0, 10).map((c) => ({
      id: `CMD-${c.id}`,
      commandId: c.id,
      timestamp: c.created_at
        ? fmtDateTime(c.created_at)
        : "—",
      deviceId: c.valve_id,
      typeOfDevice: types.get(c.valve_id) ?? null,
      requestedStatus: c.requested_status,
      commandStatus: c.status,
      deltaPMax: c.max_negative_delta,
    }));
  }, [commandsQuery.data, linksQuery.data]);

  const fail = useCallback((err: unknown, context: string) => {
    const msg = describeApiError(err);
    setErrorMessage(`${context}: ${msg}`);
    setRemoteControlState("error");
    toast.error(context, { description: msg });
  }, []);

  // ─── 3. Request an operation (creates command + prior simulation) ───
  const operateMutation = useMutation<
    number,
    unknown,
    { deviceId: string; newStatus: DeviceStatus }
  >({
    mutationFn: async ({ deviceId, newStatus }) => {
      if (!networkCode) throw new Error("No hay una red seleccionada");
      const { data } = await apiClient.post<{ command_id?: number }>(
        `/scada/control/valves/${encodeURIComponent(deviceId)}`,
        { status: newStatus, confirm: true, network_code: networkCode }
      );
      if (typeof data?.command_id !== "number") {
        throw new Error("El backend no devolvió un comando_id");
      }
      return data.command_id;
    },
    onMutate: () => {
      setErrorMessage(null);
      setImpact(null);
      setSimulatedOrder(null);
    },
    onSuccess: (commandId) => {
      setActiveCommand(commandId);
      setRemoteControlState("simulando");
      queryClient.invalidateQueries({ queryKey: ["remote-control-commands"] });
    },
    onError: (err) => fail(err, "No se pudo solicitar la operación"),
  });

  // ─── 4. Polling of the command until the prior simulation ends ───
  useQuery({
    queryKey: ["remote-control-command", activeCommand],
    enabled: activeCommand != null && remoteControlState === "simulando",
    queryFn: async () => {
      try {
        const { data } = await apiClient.get<ApiCommand>(`/scada/control/commands/${activeCommand}`);
        if (!FINAL_SIMULATION_STATUSES.has(data.status)) return data;

        if (data.status === "simulacion_fallida") {
          const detail = data.prior_simulation?.error ?? data.rejection_reason ?? "sin detalle";
          setErrorMessage(`La simulación previa falló en el servidor: ${detail}`);
          setRemoteControlState("error");
        } else {
          setImpact(impactFromCommand(data));
          setSimulatedOrder({ deviceId: data.valve_id, requestedStatus: data.requested_status });
          setRemoteControlState("completado");
        }
        queryClient.invalidateQueries({ queryKey: ["remote-control-commands"] });
        return data;
      } catch (err) {
        fail(err, "No se pudo consultar el resultado de la simulación");
        return null;
      }
    },
    refetchInterval: 2000,
    staleTime: 0,
  });

  const clear = useCallback(() => {
    setActiveCommand(null);
    setImpact(null);
    setSimulatedOrder(null);
    setErrorMessage(null);
    setRemoteControlState("idle");
  }, []);

  // ─── 5. Approve the simulated order, with the password again (E0a) ───
  // The error stays in the mutation: the dialog shows it and the simulated order is not lost.
  const approveMutation = useMutation<{ valve_id: string; requested_status: DeviceStatus }, unknown, string>({
    mutationFn: async (password) =>
      (await apiClient.post(`/scada/control/commands/${activeCommand}/approve`, { password })).data,
    onSuccess: (order) => {
      toast.success(
        `Orden registrada: ${order.valve_id} → ${order.requested_status === "open" ? "abierto" : "cerrado"}`,
        { description: "Telecontrol virtual: queda registrada en el gemelo, no actúa sobre equipos físicos." }
      );
      clear();
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["remote-control-commands"] }),
  });

  // ─── 6. Cancel: rejects the command in the backend (it is audited) ───
  const cancelOperation = useCallback(async () => {
    const id = activeCommand;
    clear();
    if (id == null) return;
    try {
      await apiClient.post(`/scada/control/commands/${id}/reject`, {
        reason: "Cancelado por el operador desde Telecontrol",
      });
      queryClient.invalidateQueries({ queryKey: ["remote-control-commands"] });
      toast.info("Operación cancelada y registrada como rechazada.");
    } catch (err) {
      // If it was already in a final status (e.g. rejected by risk) it is not a real error
      toast.info("Operación cancelada.", { description: describeApiError(err) });
    }
  }, [activeCommand, clear, queryClient]);

  // ─── 6b. F24c (D-M2-10): cancel from the list a command that did not finish ───
  // (e.g. "SIMULANDO" without a worker). It asks for confirmation; it is rejected and audited.
  const cancelCommand = useCallback(
    async (id: number, device: string) => {
      if (!window.confirm(`¿Cancelar la orden de ${device}?\n\nQuedará rechazada en el registro.`)) return;
      try {
        await apiClient.post(`/scada/control/commands/${id}/reject`, {
          reason: "Cancelada por el operador desde la lista de comandos",
        });
        toast.info("Orden cancelada y registrada como rechazada.");
      } catch (err) {
        fail(err, "No se pudo cancelar la orden");
      } finally {
        queryClient.invalidateQueries({ queryKey: ["remote-control-commands"] });
      }
    },
    [queryClient, fail]
  );

  // ─── 7. Revert the last recorded one = new inverse command with simulation ───
  const revertLast = useCallback(() => {
    const last = (commandsQuery.data ?? []).find((c) => c.status === "orden_registrada");
    if (!last) {
      toast.warning("No hay órdenes registradas para revertir.");
      return;
    }
    const inverse: DeviceStatus = last.requested_status === "open" ? "closed" : "open";
    if (!window.confirm(
      `¿Revertir ${last.valve_id} a "${inverse === "open" ? "abierto" : "cerrado"}"?\n\n` +
      "Se creará un comando inverso con su propia simulación previa."
    )) return;
    setSelectedDeviceId(last.valve_id);
    operateMutation.mutate({ deviceId: last.valve_id, newStatus: inverse });
  }, [commandsQuery.data, operateMutation]);

  const loadError = linksQuery.error
    ? describeApiError(linksQuery.error)
    : commandsQuery.error
    ? describeApiError(commandsQuery.error)
    : null;

  return {
    devices,
    isLoadingDevices: linksQuery.isLoading,
    loadError,
    history,
    impact,
    errorMessage,

    remoteControlState,
    isOperating: operateMutation.isPending,
    selectedDeviceId,
    setSelectedDeviceId,

    operateDevice: operateMutation.mutate,
    simulatedOrder,
    approval: {
      approve: approveMutation.mutate,
      isPending: approveMutation.isPending,
      error: approveMutation.error,
      reset: approveMutation.reset,
    },
    revertLast,
    cancelOperation,
    cancelCommand,
  };
}
