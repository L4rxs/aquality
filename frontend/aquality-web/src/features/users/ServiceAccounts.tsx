// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import ReauthenticationField from "@/components/auth/ReauthenticationField";
import { field, primaryButton, secondaryButton, tag } from "@/features/signatures/styles";
import {
  useCreateServiceAccount,
  useRevokeServiceAccount,
  useServiceAccounts,
  type ServiceAccount,
} from "@/hooks/useServiceAccounts";
import { describeApiError } from "@/lib/api/errors";
import { fmtDateTime } from "@/lib/format";

/** Stored scope → what it lets the other system do. */
const SCOPE_NAME: Record<string, string> = {
  "telemetria:escribir": "Enviar lecturas de telemetría",
  "herramientas:leer": "Consultar herramientas",
  "herramientas:calcular": "Calcular con herramientas",
};
const VALIDITY = [
  { days: 365, text: "1 año" },
  { days: 90, text: "90 días" },
  { days: 0, text: "Sin vencimiento" },
];
const MIN_REASON = 5;

/** The key, once. It lives in the state of the section and goes away when it is closed. */
function NewKey({ name, token, onClose }: { name: string; token: string; onClose: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => input.current?.focus(), []);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(token);
      toast.success("Clave copiada");
    } catch {
      input.current?.select();
      toast.error("No se pudo copiar. La clave quedó seleccionada: cópiela a mano.");
    }
  };
  return (
    <div className="flex flex-col gap-2 rounded-lg border border-status-warning p-3" data-testid="clave-nueva">
      <p id="cs-aviso" className="text-[13px] font-semibold">
        <span className="text-status-warning">▲</span> Copie ahora la clave de «{name}». No se volverá a mostrar.
      </p>
      <label htmlFor="cs-clave" className={tag}>Clave</label>
      <input id="cs-clave" ref={input} readOnly className={`${field} font-mono text-[13px]`} value={token}
        aria-describedby="cs-aviso" onFocus={(e) => e.target.select()} />
      <button type="button" className={primaryButton} onClick={copy}>Copiar la clave</button>
      <button type="button" className={secondaryButton} onClick={onClose}>Ya la guardé</button>
    </div>
  );
}

function Create() {
  const create = useCreateServiceAccount();
  const [name, setName] = useState("");
  const [days, setDays] = useState(VALIDITY[0].days);
  const [password, setPassword] = useState("");
  const [created, setCreated] = useState<{ name: string; token: string } | null>(null);

  if (created) return <NewKey {...created} onClose={() => setCreated(null)} />;
  const send = (e: React.FormEvent) => {
    e.preventDefault();
    const expiry = days ? new Date(Date.now() + days * 86_400_000).toISOString() : null;
    create.mutate({ name, scopes: ["telemetria:escribir"], expires_at: expiry, password }, {
      onSuccess: (account) => {
        setCreated({ name: account.name, token: account.token });
        setName("");
        create.reset();
      },
      onSettled: () => setPassword(""),
    });
  };
  return (
    <form className="flex flex-col gap-2" onSubmit={send} aria-label="Crear cuenta de servicio" data-testid="crear-cuenta-servicio">
      <div>
        <label htmlFor="cs-nombre" className={tag}>Sistema que va a usar la clave</label>
        <input id="cs-nombre" className={field} autoComplete="off" maxLength={100} placeholder="Por ejemplo: SCADA de la planta"
          value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      <div>
        <label htmlFor="cs-vigencia" className={tag}>Vigencia</label>
        <select id="cs-vigencia" className={field} value={days} onChange={(e) => setDays(Number(e.target.value))}>
          {VALIDITY.map((v) => <option key={v.days} value={v.days}>{v.text}</option>)}
        </select>
      </div>
      <p className="text-[13px] text-fg-muted">
        Este formulario crea claves con alcance de envío de telemetría para su organización (las claves del servidor MCP usan los alcances de herramientas). No inicia sesión de usuario en la plataforma.
      </p>
      <ReauthenticationField id="cs-contrasena" action="crear la clave" value={password} onChange={setPassword}
        error={create.error ?? undefined} />
      <button type="submit" className={primaryButton} disabled={name.trim().length < 3 || !password || create.isPending}>
        {create.isPending ? "Creando…" : "Crear clave"}
      </button>
    </form>
  );
}

function Revoke({ account, onClose }: { account: ServiceAccount; onClose: () => void }) {
  const revoke = useRevokeServiceAccount();
  const [reason, setReason] = useState("");
  const [password, setPassword] = useState("");
  const send = (e: React.FormEvent) => {
    e.preventDefault();
    revoke.mutate({ id: account.id, reason, password }, {
      onSuccess: () => {
        toast.success(`Clave de ${account.name} revocada: ya no puede enviar datos.`);
        onClose();
      },
      onError: () => setPassword(""),
    });
  };
  return (
    <form className="flex flex-col gap-2" onSubmit={send} aria-label={`Revocar la clave de ${account.name}`}>
      <p className="text-[13px] text-fg-muted">El sistema deja de poder conectarse de inmediato. No se puede reactivar: habría que crear otra clave.</p>
      <div>
        <label htmlFor={`cs-motivo-${account.id}`} className={tag}>Motivo (mínimo {MIN_REASON} caracteres)</label>
        <input id={`cs-motivo-${account.id}`} className={field} autoFocus autoComplete="off" maxLength={500}
          value={reason} onChange={(e) => setReason(e.target.value)} />
      </div>
      <ReauthenticationField id={`cs-revocar-${account.id}`} action="revocar la clave" value={password} onChange={setPassword}
        error={revoke.error ?? undefined} />
      <div className="flex flex-wrap gap-2">
        <button type="submit" className={secondaryButton}
          disabled={reason.trim().length < MIN_REASON || !password || revoke.isPending}>
          {revoke.isPending ? "Revocando…" : "Revocar definitivamente"}
        </button>
        <button type="button" className={secondaryButton} onClick={onClose}>Cancelar</button>
      </div>
    </form>
  );
}

function statusText(a: ServiceAccount): string {
  if (a.status === "revocada") return `Revocada el ${fmtDateTime(a.revoked_at)} por ${a.revoked_by ?? "Sin datos"}: ${a.revocation_reason}`;
  if (a.status === "vencida") return `Venció el ${fmtDateTime(a.expires_at)}`;
  return a.expires_at ? `Vigente hasta el ${fmtDateTime(a.expires_at)}` : "Vigente, sin vencimiento";
}

function Row({ account }: { account: ServiceAccount }) {
  const [revoking, setRevoking] = useState(false);
  return (
    <li className="flex flex-col gap-2 border-t border-line pt-2" data-testid={`cuenta-servicio-${account.id}`}>
      <p className="text-[15px] font-semibold">{account.name}</p>
      <p className="text-[13px] text-fg-muted">
        {statusText(account)} · {account.scopes.map((s) => SCOPE_NAME[s] ?? s).join(", ")} · clave{" "}
        <span className="font-mono">{account.token_prefix}…</span> · creada por {account.created_by ?? "Sin datos"} el{" "}
        {fmtDateTime(account.created_at)} · último uso: {account.last_used_at ? fmtDateTime(account.last_used_at) : "nunca"}
      </p>
      {account.status !== "revocada" && (revoking
        ? <Revoke account={account} onClose={() => setRevoking(false)} />
        : (
          <button type="button" className={`${secondaryButton} self-start`} aria-label={`Revocar la clave de ${account.name}`}
            onClick={() => setRevoking(true)}>
            Revocar
          </button>
        ))}
    </li>
  );
}

/** Keys for other systems, in /users (E0c, G-E0-08). The panel only shows it to an admin. */
export default function ServiceAccounts() {
  const { data, isLoading, error } = useServiceAccounts(true);
  return (
    <section className="flex flex-col gap-3 border-t border-line pt-3" aria-labelledby="cs-titulo" data-testid="cuentas-servicio">
      <h3 id="cs-titulo" className="text-[15px] font-bold">Claves para otros sistemas</h3>
      <p className="text-[13px] text-fg-muted">
        Una clave deja que otro sistema, como un SCADA, envíe datos sin usar la cuenta de una persona. Cree una por sistema.
      </p>
      <Create />
      {isLoading ? <p className="text-[13px] text-fg-muted">Cargando las claves…</p>
        : error ? <p role="alert" className="text-[13px] font-bold text-status-alarm">■ {describeApiError(error)}</p>
        : !data?.length ? <p className="text-[13px] text-fg-muted">Todavía no hay claves creadas.</p>
        : <ul className="flex flex-col gap-2">{data.map((a) => <Row key={a.id} account={a} />)}</ul>}
    </section>
  );
}
