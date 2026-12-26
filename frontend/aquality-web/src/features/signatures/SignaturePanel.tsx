// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import ModulePanel from "@/components/layout/ModulePanel";
import { useMiPerfil } from "@/hooks/useSignatures";
import { puede, useUsuarioActual } from "@/hooks/useCurrentUser";
import AvalReglas from "./RuleEndorsement";
import DocumentosFirma from "./SignatureDocuments";
import PerfilProfesionalForm from "./ProfessionalProfile";
import ValidacionPerfiles from "./ProfilesValidation";

export const TEXTO_RESPONSABILIDAD =
  "Los cálculos los realiza Aquality con base en el modelo cargado y las reglas configuradas. La responsabilidad técnica del dictamen o del reporte corresponde al ingeniero que lo firma con su matrícula profesional.";

/** /firma (F27): perfil profesional, documentos pendientes de firma y aval de reglas. */
export default function FirmaPanel() {
  const { data: usuario, isLoading } = useUsuarioActual();
  const habilitado = puede(usuario, ["admin", "ingeniero"]);
  const { data: perfil } = useMiPerfil(habilitado);
  return (
    <ModulePanel title="Firma profesional" width={520}>
      <div className="flex h-full flex-col gap-4 overflow-y-auto pb-4 text-[15px] scrollbar-thin" data-testid="firma-panel">
        {isLoading ? <p className="text-[13px] text-fg-muted">Verificando el rol…</p>
          : !habilitado ? <p className="text-[13px] text-fg-muted">Solo los roles ingeniero y admin firman documentos.</p>
          : (
            <>
              <p className="text-[13px] text-fg-muted" data-testid="texto-responsabilidad">{TEXTO_RESPONSABILIDAD}</p>
              <PerfilProfesionalForm />
              <DocumentosFirma puedeFirmar={!!perfil?.perfil?.puede_firmar} />
              <AvalReglas puedeAvalar={!!perfil?.perfil?.puede_firmar} />
              {puede(usuario, ["admin"]) && <ValidacionPerfiles />}
            </>
          )}
      </div>
    </ModulePanel>
  );
}
