// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import Link from "next/link";
import React, { useState } from "react";
import { toast } from "sonner";
import ReauthenticationField from "@/components/auth/ReauthenticationField";
import { describeApiError } from "@/lib/api/errors";
import { fmtDateTime } from "@/lib/format";
import { useEndorseRules, useRuleEndorsement, useRevokeEndorsement, type EndorsementStatus } from "@/hooks/useSignatures";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { primaryButton, secondaryButton, field, tag } from "./styles";

/** One line with the endorsement status of the current version (also used in the rules panel). */
export function EndorsementLine({ status }: { status: EndorsementStatus }) {
  const a = status.endorsement;
  return a.is_endorsed ? (
    <p className="text-[13px]" data-testid="estado-aval-reglas">
      Conjunto de reglas <span className="font-mono">{status.rules_version}</span> avalado por <b>{a.name}</b> (matrícula {a.license_number}) el {a.date}.
    </p>
  ) : (
    <p className="rounded-md border border-status-warning px-3 py-2 text-[13px] font-bold text-status-warning" data-testid="estado-aval-reglas">
      ▲ Reglas sin aval profesional: la versión <span className="font-mono">{status.rules_version}</span> no la ha avalado
      ningún ingeniero validado. Los dictámenes lo dicen visiblemente.
    </p>
  );
}

/** Summary of the endorsement for the audit rules panel, with a link to /signatures to endorse. */
export function EndorsementSummary() {
  const { data } = useRuleEndorsement();
  if (!data) return null;
  return (
    <div className="flex flex-col gap-1 pb-2">
      <EndorsementLine status={data} />
      {!data.endorsement.is_endorsed && <Link href="/signatures" className="text-[13px] underline">Avalar en Firma profesional</Link>}
    </div>
  );
}

type History = EndorsementStatus["history"][number];

/**
 * Status of an endorsement in the history: current, of another version, revoked or without effect
 * (F27b).
 */
export function historyText(h: History): string {
  if (h.revoked_at) return ` · revocado: ${h.revocation_reason ?? ""}`;
  if (h.endorses === false) return ` · ya no avala (${h.not_endorsing_reason ?? "sin efecto"})`;
  return h.is_current ? " · vigente" : " · versión anterior";
}

/**
 * F27b: revoke an endorsement with a reason and the password again (whoever gave it or an admin). The signed opinions do
 * not change.
 */
function RevokeEndorsement({ h }: { h: History }) {
  const revoke = useRevokeEndorsement();
  const [reason, setReason] = useState("");
  const [password, setPassword] = useState("");
  const ready = reason.trim().length >= 5 && password.length > 0;
  const send = (e: React.FormEvent) => {
    e.preventDefault();
    if (!ready || revoke.isPending) return;
    revoke.mutate({ id: h.id, reason, password }, {
      onSuccess: () => { toast.success("Aval revocado. Los dictámenes nuevos dirán «reglas sin aval profesional»; los firmados no cambian."); setReason(""); setPassword(""); },
    });
  };
  return (
    <form className="flex flex-col gap-1 pt-1" onSubmit={send} aria-label={`Revocar el aval ${h.id}`}>
      <label htmlFor={`motivo-revocacion-${h.id}`} className={tag}>Motivo de la revocación del aval</label>
      <input id={`motivo-revocacion-${h.id}`} className={field} value={reason} onChange={(e) => setReason(e.target.value)} />
      <ReauthenticationField
        id={`clave-revocacion-${h.id}`}
        action="revocar el aval"
        value={password}
        onChange={setPassword}
        error={revoke.error}
      />
      <button type="submit" className={secondaryButton} disabled={!ready || revoke.isPending}>
        Revocar aval
      </button>
    </form>
  );
}

/**
 * Endorsement of the current version of the rule set (F27): validated profile + statement +
 * password.
 */
export default function RuleEndorsement({ canEndorse }: { canEndorse: boolean }) {
  const { data, isLoading, error } = useRuleEndorsement();
  const endorse = useEndorseRules();
  const { data: user } = useCurrentUser();
  const [accepts, setAccepts] = useState(false);
  const [password, setPassword] = useState("");
  const send = (e: React.FormEvent) => {
    e.preventDefault();
    if (!data) return;
    endorse.mutate({ rules_version: data.rules_version, password, accepts_statement: accepts }, {
      onSuccess: () => { toast.success("Conjunto de reglas avalado. Quedó en la bitácora."); setPassword(""); setAccepts(false); },
    });
  };
  return (
    <section className="flex flex-col gap-2 border-t border-line pt-3" data-testid="aval-reglas">
      <h3 className="text-[15px] font-bold">Aval del conjunto de reglas</h3>
      <p className="text-[13px] text-fg-muted">
        El aval es de una versión: cambiar cualquier regla crea una versión nueva sin aval. Revise los valores y su fuente en
        Auditoría → Reglas normativas antes de avalar.
      </p>
      {isLoading ? <p className="text-[13px] text-fg-muted">Cargando…</p>
        : error ? <p role="alert" className="text-[13px] text-status-alarm">■ {describeApiError(error)}</p>
        : data && (
          <>
            <EndorsementLine status={data} />
            {!canEndorse ? <p className="text-[13px] text-fg-muted">Para avalar necesita un perfil profesional validado y vigente.</p>
              : (
                <form className="flex flex-col gap-2" onSubmit={send} aria-label="Avalar conjunto de reglas">
                  <label className="flex min-h-11 items-start gap-2 text-[13px]">
                    <input type="checkbox" className="mt-1 h-5 w-5" checked={accepts} onChange={(e) => setAccepts(e.target.checked)} />
                    <span><b>Declaración:</b> {data.statement}</span>
                  </label>
                  <ReauthenticationField id="clave-aval" action="avalar" value={password} onChange={setPassword} error={endorse.error} />
                  <button type="submit" className={primaryButton} disabled={!accepts || !password || endorse.isPending}>Avalar versión {data.rules_version}</button>
                </form>
              )}
            {data.history.length > 0 && (
              <ul className="flex flex-col gap-1 text-[13px] text-fg-muted">
                {data.history.map((h) => (
                  <li key={h.id} data-testid={`aval-${h.id}`}>
                    <span className="font-mono">{h.rules_version}</span> · {h.name} ({h.license_number}) · {fmtDateTime(h.endorsed_at)}{historyText(h)}
                    {!h.revoked_at && user && (user.role_name === "admin" || user.id === h.engineer_id) && <RevokeEndorsement h={h} />}
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
    </section>
  );
}
