// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import TopBar from "@/components/layout/TopBar";
import { useOverviewDashboard, useSimulationSeries } from "@/hooks/useOverviewDashboard";
import { useActiveAlerts } from "@/hooks/useActiveAlerts";
import GroupedAlerts from "./components/GroupedAlerts";
import { useAnomalies } from "@/hooks/useAnomalies";
import { useWaterBalance } from "@/hooks/useWaterBalance";
import { useNetworkCode, useNetworks } from "@/hooks/useNetworks";
import { useTimeline } from "@/hooks/useTimeline";
import Link from "next/link";
import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import AlarmQueue from "./components/AlarmQueue";
import { NetworkVariables, SectorLosses } from "./components/NetworkVariables";
import { TwinStatus, ShiftActions } from "./components/TwinStatus";
import EventTape from "./components/EventTape";
import { asApiError } from "@/lib/api/errors";

// Loading block with the shape of the content that is about to appear.
function SkeletonPanel({ className = "" }: { className?: string }) {
  return <div className={`esqueleto rounded-lg ${className}`} aria-hidden />;
}

/**
 * Operations centre: the first thing the operator sees when the shift starts. Reading order: what
 * to attend to (alarm queue), how the network is (variables and sectors), whether the twin can be
 * trusted (status) and what happened today (tape).
 */
export default function OverviewDashboard() {
  const networkId = useActiveNetworkId();
  const { isPending: networksPending, isError: networksError, refetch: refetchNetworks } = useNetworks();
  const { data, isLoading, error, refetch } = useOverviewDashboard(networkId);
  // E0e: a role without this module was told to check its connection
  const forbidden = asApiError(error).response?.status === 403;
  const { data: anomalies } = useAnomalies(networkId);
  const networkCode = useNetworkCode(networkId);
  const { data: balance } = useWaterBalance(networkCode);
  const { data: events } = useTimeline(networkId);
  const { data: series } = useSimulationSeries(networkId);
  const { data: alerts, isLoading: loadingAlerts } = useActiveAlerts(networkId);

  return (
    <div className="flex h-screen w-full flex-col overflow-y-auto bg-surface-base text-[15px] text-fg">
      <TopBar floating={false} requireNetwork />

      {isLoading || (networkId === null && networksPending) ? (
        <main className="flex flex-1 flex-wrap gap-3.5 p-3.5 lg:px-5" aria-busy="true" aria-label="Cargando el centro de operaciones">
          <SkeletonPanel className="min-h-[420px] flex-[1.25_1_460px]" />
          <SkeletonPanel className="min-h-[420px] flex-[1_1_420px]" />
          <SkeletonPanel className="min-h-[420px] flex-[0.8_1_300px]" />
        </main>
      ) : networkId === null && !networksError ? (
        <main className="flex flex-1 items-center justify-center p-6">
          <div className="max-w-md rounded-lg bg-surface-card p-6">
            <h1 className="text-lg font-bold">Aún no hay redes cargadas</h1>
            <p className="mt-1.5 text-fg-muted">Añada la primera red hidráulica para ver aquí su estado.</p>
            <Link
              href="/add-network"
              className="mt-4 inline-flex h-11 items-center rounded-md bg-fg px-4 font-bold text-surface-base transition-colors hover:bg-fg/90"
            >
              Añadir red hidráulica
            </Link>
          </div>
        </main>
      ) : forbidden ? (
        <main className="flex flex-1 items-center justify-center p-6">
          <div className="max-w-md rounded-lg bg-surface-card p-6">
            <h1 className="text-lg font-bold">Su rol no tiene acceso a los indicadores de la red</h1>
            <p className="mt-1.5 text-fg-muted">
              El centro de operaciones es para administración, gerencia e ingeniería. Desde el mapa puede consultar la
              red, revisar un cierre y registrar mediciones.
            </p>
            <Link
              href="/map"
              className="mt-4 inline-flex h-11 items-center rounded-md bg-fg px-4 font-bold text-surface-base transition-colors hover:bg-fg/90"
            >
              Ir al mapa
            </Link>
          </div>
        </main>
      ) : networkId === null || !data ? (
        <main className="flex flex-1 items-center justify-center p-6">
          <div className="max-w-md rounded-lg bg-surface-card p-6">
            <h1 className="text-lg font-bold">No se pudo cargar el estado de la red</h1>
            <p className="mt-1.5 text-fg-muted">
              El servidor no respondió. Revisa la conexión y vuelve a intentarlo.
            </p>
            <button
              type="button"
              onClick={() => void (networkId === null ? refetchNetworks() : refetch())}
              className="mt-4 h-11 rounded-md bg-fg px-4 font-bold text-surface-base transition-colors hover:bg-fg/90"
            >
              Reintentar
            </button>
          </div>
        </main>
      ) : (
        <main className="entrada-suave flex flex-1 flex-col gap-3.5 p-3.5 lg:px-5">
          {data.no_data && (
            <p className="rounded-md border border-status-warning px-4 py-2.5 text-status-warning">
              <span aria-hidden>▲ </span>
              Esta red aún no tiene balance hídrico: el IANC y las pérdidas por sector dicen «Sin datos».
            </p>
          )}

          <div className="flex flex-1 flex-wrap items-stretch gap-3.5">
            <div className="flex min-w-0 flex-[1.25_1_460px] flex-col gap-3.5">
              <GroupedAlerts alerts={alerts} networkId={networkId} loading={loadingAlerts} />
              <div className="flex min-h-0 flex-1 flex-col [&>section]:flex-1">
                <AlarmQueue anomalies={anomalies ?? []} networkId={networkId} />
              </div>
            </div>

            <div className="flex min-w-0 flex-[1_1_420px] flex-col gap-3.5">
              <NetworkVariables data={data} series={series} />
              <SectorLosses sectors={balance?.sectors} nrwLimitPct={data.nrw_limit_pct} />
            </div>

            <div className="flex min-w-0 flex-[0.8_1_300px] flex-col gap-3.5">
              <TwinStatus data={data} />
              <ShiftActions />
            </div>
          </div>
        </main>
      )}

      <EventTape anomalies={anomalies ?? []} events={events ?? []} />
    </div>
  );
}
