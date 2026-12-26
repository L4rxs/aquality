// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import { toast } from "sonner";
import { apiClient } from "@/lib/api/client";
import { describeApiError } from "@/lib/api/errors";
import { PROFILE_STATUS, useActivateProfile, useProfilesAdmin, useValidateProfile, type ProfessionalProfile } from "@/hooks/useSignatures";
import { ValidityNotice } from "./ProfessionalProfile";
import { secondaryButton, field } from "./styles";

async function openFile(id: number, which: "certificate" | "signature") {
  const r = await apiClient.get(`/professional-profile/${id}/${which}`, { responseType: "blob" });
  window.open(URL.createObjectURL(r.data as Blob), "_blank", "noopener");
}

/** F27b: deactivate (with a reason) or reactivate a profile; its signed documents are kept. */
function Activation({ p }: { p: ProfessionalProfile }) {
  const activate = useActivateProfile();
  const [reason, setReason] = useState("");
  const isActive = p.is_active !== false;
  return (
    <div className="flex flex-col gap-2">
      {isActive ? (
        <>
          <input aria-label={`Motivo de desactivación del perfil ${p.id}`} className={field} value={reason}
            onChange={(e) => setReason(e.target.value)} placeholder="Motivo de la desactivación" />
          <button type="button" className={secondaryButton} disabled={reason.trim().length < 5 || activate.isPending}
            onClick={() => activate.mutate({ id: p.id, is_active: false, reason }, {
              onSuccess: () => { toast.success("Perfil desactivado: ya no firma ni avala. Quedó en la bitácora."); setReason(""); },
            })}>
            Desactivar perfil
          </button>
        </>
      ) : (
        <button type="button" className={secondaryButton} disabled={activate.isPending}
          onClick={() => activate.mutate({ id: p.id, is_active: true }, { onSuccess: () => toast.success("Perfil reactivado. Quedó en la bitácora.") })}>
          Reactivar perfil
        </button>
      )}
      {activate.error != null && <p role="alert" className="text-[13px] font-bold text-status-alarm">■ {describeApiError(activate.error)}</p>}
    </div>
  );
}

function Row({ p }: { p: ProfessionalProfile }) {
  const validate = useValidateProfile();
  const [reason, setReason] = useState("");
  const decide = (approve: boolean) =>
    validate.mutate({ id: p.id, approve, reason: approve ? undefined : reason }, {
      onSuccess: () => toast.success(approve ? "Perfil validado. Quedó en la bitácora." : "Perfil rechazado. Quedó en la bitácora."),
    });
  return (
    <li className="flex flex-col gap-2 border-t border-line pt-2" data-testid={`perfil-${p.id}`}>
      <p className="text-[15px] font-semibold">{p.full_name} · {p.license_number}</p>
      <p className="text-[13px] text-fg-muted">{p.profession} · usuario {p.username} · {PROFILE_STATUS[p.status]}{p.is_active === false ? " · desactivado" : ""} · certificado hasta {p.certificate_expires_on ?? "—"}</p>
      {p.is_active === false && p.deactivation_reason && <p className="text-[13px] text-fg-muted">Motivo de la desactivación: {p.deactivation_reason}</p>}
      <ValidityNotice profile={p} />
      <div className="flex gap-2">
        <button type="button" className={secondaryButton} onClick={() => openFile(p.id, "certificate")}>Ver certificado</button>
        <button type="button" className={secondaryButton} onClick={() => openFile(p.id, "signature")}>Ver firma</button>
      </div>
      {p.status === "pendiente_validacion" && (
        <div className="flex flex-col gap-2">
          <input aria-label={`Motivo de rechazo del perfil ${p.id}`} className={field} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Motivo (solo si se rechaza)" />
          <div className="flex gap-2">
            <button type="button" className={secondaryButton} onClick={() => decide(true)} disabled={validate.isPending}>Validar perfil</button>
            <button type="button" className={secondaryButton} onClick={() => decide(false)} disabled={validate.isPending || !reason.trim()}>Rechazar</button>
          </div>
        </div>
      )}
      <Activation p={p} />
      {validate.error != null && <p role="alert" className="text-[13px] font-bold text-status-alarm">■ {describeApiError(validate.error)}</p>}
    </li>
  );
}

/** Admin (F27): validates the professional profiles and sees the certificates about to expire. */
export default function ProfilesValidation() {
  const { data, isLoading, error } = useProfilesAdmin(true);
  return (
    <section className="flex flex-col gap-2 border-t border-line pt-3" data-testid="validacion-perfiles">
      <h3 className="text-[15px] font-bold">Validación de perfiles (administrador)</h3>
      {isLoading ? <p className="text-[13px] text-fg-muted">Cargando…</p>
        : error ? <p role="alert" className="text-[13px] text-status-alarm">■ {describeApiError(error)}</p>
        : !data?.profiles.length ? <p className="text-[13px] text-fg-muted">No hay perfiles profesionales cargados.</p>
        : <ul className="flex flex-col gap-2">{data.profiles.map((p) => <Row key={p.id} p={p} />)}</ul>}
    </section>
  );
}
