// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import ModulePanel from "@/components/layout/ModulePanel";
import { useMyProfile } from "@/hooks/useSignatures";
import { can, useCurrentUser } from "@/hooks/useCurrentUser";
import RuleEndorsement from "./RuleEndorsement";
import SignatureDocuments from "./SignatureDocuments";
import ProfessionalProfileForm from "./ProfessionalProfile";
import ProfilesValidation from "./ProfilesValidation";

export const RESPONSIBILITY_TEXT =
  "Los cálculos los realiza Aquality con base en el modelo cargado y las reglas configuradas. La responsabilidad técnica del dictamen o del reporte corresponde al ingeniero que lo firma con su matrícula profesional.";

/** /signatures (F27): professional profile, documents pending signature and endorsement of rules. */
export default function SignaturePanel() {
  const { data: user, isLoading } = useCurrentUser();
  const isEnabled = can(user, ["admin", "ingeniero"]);
  const { data: profile } = useMyProfile(isEnabled);
  return (
    <ModulePanel title="Firma profesional" width={520}>
      <div className="flex h-full flex-col gap-4 overflow-y-auto pb-4 text-[15px] scrollbar-thin" data-testid="firma-panel">
        {isLoading ? <p className="text-[13px] text-fg-muted">Verificando el rol…</p>
          : !isEnabled ? <p className="text-[13px] text-fg-muted">Solo los roles ingeniero y admin firman documentos.</p>
          : (
            <>
              <p className="text-[13px] text-fg-muted" data-testid="texto-responsabilidad">{RESPONSIBILITY_TEXT}</p>
              <ProfessionalProfileForm />
              <SignatureDocuments canSign={!!profile?.profile?.can_sign} />
              <RuleEndorsement canEndorse={!!profile?.profile?.can_sign} />
              {can(user, ["admin"]) && <ProfilesValidation />}
            </>
          )}
      </div>
    </ModulePanel>
  );
}
