// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import ModulePanel from "@/components/layout/ModulePanel";
import ErrorConReintento from "@/components/ErrorConReintento";
import BarraProgreso from "@/components/estado/BarraProgreso";
import FailureForm from "@/features/contingency/FailureForm";
import ContingencyResults from "@/features/contingency/ContingencyResults";
import ContingencyMapOverlay from "@/features/contingency/ContingencyMapOverlay";
import { useContingency } from "@/hooks/useContingency";
import { useRedObligatoria } from "@/hooks/useRedObligatoria";
import { useUsuarioActual } from "@/hooks/useUsuarioActual";

/** Contingency mode (E0m): what happens if a pump, an intake, a tank or a pipe fails. */
export default function ContingencyPage() {
  const { red, redId } = useRedObligatoria();
  const { data: user } = useUsuarioActual();
  const c = useContingency(redId);

  return (
    <>
      <ModulePanel title="Contingencias" width={440}>
        <div className="flex flex-col gap-4">
          <p className="text-xs text-fg-muted">
            Red: <span className="font-bold text-fg">{red?.nombre ?? "Sin red seleccionada"}</span>
          </p>
          {c.elementsError ? (
            <p role="alert" className="text-xs text-status-alarm">
              ■ No se pudieron cargar los elementos de la red. {c.elementsError}
            </p>
          ) : (
            <FailureForm
              key={redId ?? "none"}
              networkId={redId}
              elements={c.elements}
              loading={c.elementsLoading}
              busy={c.busy}
              canRun={user?.rol_nombre !== "gerencia"}
              onSimulate={c.simulate}
            />
          )}
          {c.error && (
            <ErrorConReintento titulo="No se pudo simular la falla." detalle={c.error} onReintentar={c.retry} />
          )}
          {c.busy && <BarraProgreso titulo="Simulación de la falla" progreso={c.progress} />}
          {c.result && <ContingencyResults result={c.result} />}
        </div>
      </ModulePanel>
      <ContingencyMapOverlay result={c.result} networkId={redId} />
    </>
  );
}
