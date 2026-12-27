// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import ReauthenticationField from "@/components/auth/ReauthenticationField";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { primaryButton, secondaryButton } from "@/features/signatures/styles";
import type { SimulatedOrder, SimulationImpact } from "@/hooks/useRemoteControl";
import { NO_DATA } from "@/lib/format";

export type OrderApproval = {
  approve: (password: string) => void;
  isPending: boolean;
  error: unknown;
  reset: () => void;
};

type ApproveOrderDialogProps = {
  order: SimulatedOrder;
  impact: SimulationImpact;
  approval: OrderApproval;
  onClose: () => void;
};

/**
 * Approval of a simulated order: what is approved, its impact and the password again (E0a). An error
 * leaves the dialog open; on success the order stops being active and the dialog goes with it.
 */
export default function ApproveOrderDialog({ order, impact, approval, onClose }: ApproveOrderDialogProps) {
  const [password, setPassword] = useState("");
  const close = () => {
    approval.reset();
    onClose();
  };
  const send = (e: React.FormEvent) => {
    e.preventDefault();
    if (password && !approval.isPending) approval.approve(password);
  };
  return (
    <Dialog open onOpenChange={(open) => { if (!open) close(); }}>
      <DialogContent showCloseButton={false} data-testid="aprobar-orden">
        <DialogTitle>
          {order.requestedStatus === "open" ? "Abrir" : "Cerrar"} {order.deviceId}
        </DialogTitle>
        <DialogDescription>
          La orden queda registrada con su usuario. Es telecontrol virtual: no actúa sobre equipos físicos.
        </DialogDescription>
        <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 text-[13px] tabular-nums">
          <dt>Nodos afectados</dt>
          <dd className="text-right">{impact.affectedNodes ?? NO_DATA}</dd>
          <dt>Delta máximo de presión</dt>
          <dd className="text-right">{impact.maxPressureDelta != null ? `${impact.maxPressureDelta} mca` : NO_DATA}</dd>
          <dt>Riesgo</dt>
          <dd className="text-right">{impact.risk === "desconocido" ? NO_DATA : impact.risk}</dd>
        </dl>
        <form className="flex flex-col gap-3" onSubmit={send} aria-label={`Aprobar la orden de ${order.deviceId}`}>
          <ReauthenticationField
            id="clave-orden"
            action="aprobar la orden"
            value={password}
            onChange={setPassword}
            error={approval.error}
            testId="orden-password"
          />
          <button type="submit" className={primaryButton} disabled={!password || approval.isPending}>
            {approval.isPending ? "Registrando…" : "Aprobar y registrar orden"}
          </button>
          <button type="button" className={secondaryButton} onClick={close}>Volver</button>
        </form>
      </DialogContent>
    </Dialog>
  );
}
