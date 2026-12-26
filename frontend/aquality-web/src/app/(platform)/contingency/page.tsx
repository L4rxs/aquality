// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import ModulePanel from "@/components/layout/ModulePanel";
import ErrorWithRetry from "@/components/ErrorWithRetry";
import ProgressBar from "@/components/status/ProgressBar";
import FailureForm from "@/features/contingency/FailureForm";
import ContingencyResults from "@/features/contingency/ContingencyResults";
import ContingencyMapOverlay from "@/features/contingency/ContingencyMapOverlay";
import { useContingency } from "@/hooks/useContingency";
import { useRequiredNetwork } from "@/hooks/useRequiredNetwork";
import { useCurrentUser } from "@/hooks/useCurrentUser";

/** Contingency mode (E0m): what happens if a pump, an intake, a tank or a pipe fails. */
export default function ContingencyPage() {
  const { network, networkId } = useRequiredNetwork();
  const { data: user } = useCurrentUser();
  const c = useContingency(networkId);

  return (
    <>
      <ModulePanel title="Contingencias" width={440}>
        <div className="flex flex-col gap-4">
          <p className="text-xs text-fg-muted">
            Red: <span className="font-bold text-fg">{network?.name ?? "Sin red seleccionada"}</span>
          </p>
          {c.elementsError ? (
            <p role="alert" className="text-xs text-status-alarm">
              ■ No se pudieron cargar los elementos de la red. {c.elementsError}
            </p>
          ) : (
            <FailureForm
              key={networkId ?? "none"}
              networkId={networkId}
              elements={c.elements}
              loading={c.elementsLoading}
              busy={c.busy}
              canRun={user?.role_name !== "gerencia"}
              onSimulate={c.simulate}
            />
          )}
          {c.error && (
            <ErrorWithRetry title="No se pudo simular la falla." detail={c.error} onRetry={c.retry} />
          )}
          {c.busy && <ProgressBar title="Simulación de la falla" progress={c.progress} />}
          {c.result && <ContingencyResults result={c.result} />}
        </div>
      </ModulePanel>
      <ContingencyMapOverlay result={c.result} networkId={networkId} />
    </>
  );
}
