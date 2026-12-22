// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import TopBar from "@/components/layout/TopBar";
import { useOverviewDashboard, useSeriesSimulacion } from "@/hooks/useOverviewDashboard";
import { useAlertasActivas } from "@/hooks/useAlertasActivas";
import AlertasAgrupadas from "./components/AlertasAgrupadas";
import { useAnomalias } from "@/hooks/useAnomalias";
import { useBalanceHidrico } from "@/hooks/useBalanceHidrico";
import { useCodigoRed, useRedes } from "@/hooks/useRedes";
import { useTimeline } from "@/hooks/useTimeline";
import Link from "next/link";
import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import AlarmQueue from "./components/AlarmQueue";
import { NetworkVariables, SectorLosses } from "./components/NetworkVariables";
import { TwinStatus, ShiftActions } from "./components/TwinStatus";
import EventTape from "./components/EventTape";

// Bloque de carga con la forma del contenido que va a aparecer.
function SkeletonPanel({ className = "" }: { className?: string }) {
  return <div className={`esqueleto rounded-lg ${className}`} aria-hidden />;
}

/**
 * Centro de operaciones: lo primero que ve el operador al empezar el turno.
 * Orden de lectura: qué atender (cola de alarmas), cómo está la red (variables
 * y sectores), si se puede confiar en el gemelo (estado) y qué pasó hoy (cinta).
 */
export default function OverviewDashboard() {
  const networkId = useActiveNetworkId();
  const { isPending: networksPending, isError: networksError, refetch: refetchNetworks } = useRedes();
  const { data, isLoading, refetch } = useOverviewDashboard(networkId);
  const { data: anomalias } = useAnomalias(networkId);
  const redCodigo = useCodigoRed(networkId);
  const { data: balance } = useBalanceHidrico(redCodigo);
  const { data: eventos } = useTimeline(networkId);
  const { data: series } = useSeriesSimulacion(networkId);
  const { data: alertas, isLoading: cargandoAlertas } = useAlertasActivas(networkId);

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
              href="/anadir-red"
              className="mt-4 inline-flex h-11 items-center rounded-md bg-fg px-4 font-bold text-surface-base transition-colors hover:bg-fg/90"
            >
              Añadir red hidráulica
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
          {data.sin_datos && (
            <p className="rounded-md border border-status-warning px-4 py-2.5 text-status-warning">
              <span aria-hidden>▲ </span>
              Esta red aún no tiene resultados. Importa mediciones o ejecuta una simulación para poblar el tablero.
            </p>
          )}

          <div className="flex flex-1 flex-wrap items-stretch gap-3.5">
            <div className="flex min-w-0 flex-[1.25_1_460px] flex-col gap-3.5">
              <AlertasAgrupadas alertas={alertas} networkId={networkId} cargando={cargandoAlertas} />
              <div className="flex min-h-0 flex-1 flex-col [&>section]:flex-1">
                <AlarmQueue anomalias={anomalias ?? []} networkId={networkId} />
              </div>
            </div>

            <div className="flex min-w-0 flex-[1_1_420px] flex-col gap-3.5">
              <NetworkVariables data={data} series={series} />
              <SectorLosses sectores={balance?.sectores} />
            </div>

            <div className="flex min-w-0 flex-[0.8_1_300px] flex-col gap-3.5">
              <TwinStatus data={data} />
              <ShiftActions />
            </div>
          </div>
        </main>
      )}

      <EventTape anomalias={anomalias ?? []} eventos={eventos ?? []} />
    </div>
  );
}
