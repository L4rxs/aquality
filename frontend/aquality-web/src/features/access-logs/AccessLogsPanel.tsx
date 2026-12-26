// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import ModulePanel from "@/components/layout/ModulePanel";
import { apiClient } from "@/lib/api/client";
import { describeApiError } from "@/lib/api/errors";
import { fmtDateTime, fmtInt } from "@/lib/format";
import { can, useCurrentUser } from "@/hooks/useCurrentUser";

type Counter = {
  type: "ip" | "usuario";
  value: string;
  failures: number;
  maximum: number;
  is_locked: boolean;
  remaining_seconds: number;
};
/** `ip_visibles` es false si la instalación tiene varias organizaciones: las IP son compartidas. */
type Locks = { max_failures: number; lockout_minutes: number; visible_ips: boolean; counters: Counter[] };
type Event = { id: number; date: string; username: string | null; ip: string | null; action: string; resource: string | null };

const minutes = (s: number) => `${fmtInt(Math.max(1, Math.ceil(s / 60)))} min`;

/**
 * Bloqueos de login (F6, pendiente de F2): un admin ve los contadores de
 * intentos fallidos por IP y por usuario y levanta un bloqueo. Cada
 * desbloqueo queda en bitacora_accesos (login_desbloqueado).
 */
export default function AccessLogsPanel() {
  const { data: user, isLoading: loadingUser } = useCurrentUser();
  const isAdmin = can(user, ["admin"]);
  const qc = useQueryClient();

  const locks = useQuery<Locks>({
    queryKey: ["auth-lockouts"],
    enabled: isAdmin,
    queryFn: async () => (await apiClient.get("/auth/lockouts")).data,
    refetchInterval: 15_000,
  });
  const events = useQuery<{ data: Event[] }>({
    queryKey: ["auth-unlocks"],
    enabled: isAdmin,
    queryFn: async () => (await apiClient.get("/auth/access-logs", { params: { action: "login_desbloqueado", limit: 10 } })).data,
  });
  const unlock = useMutation<unknown, unknown, { type: "ip" | "usuario"; value: string }>({
    mutationFn: async (b) => (await apiClient.post("/auth/lockouts/unlock", b)).data,
    onSuccess: (_d, b) => {
      toast.success(`Desbloqueado: ${b.type === "ip" ? "IP" : "usuario"} ${b.value}. Quedó en la bitácora.`);
      qc.invalidateQueries({ queryKey: ["auth-lockouts"] });
      qc.invalidateQueries({ queryKey: ["auth-unlocks"] });
    },
  });
  const [manual, setManual] = useState<{ type: "ip" | "usuario"; value: string }>({ type: "usuario", value: "" });

  return (
    <ModulePanel title="Accesos y bloqueos de login" width={460}>
      <div className="flex h-full flex-col gap-3 overflow-y-auto pb-4 text-[15px] scrollbar-thin" data-testid="accesos-panel">
        {loadingUser ? (
          <p className="text-[13px] text-fg-muted">Verificando el rol…</p>
        ) : !isAdmin ? (
          <p className="text-[13px] text-fg-muted">Solo el rol admin puede ver y levantar bloqueos de login.</p>
        ) : (
          <>
            <p className="text-[13px] text-fg-muted">
              {locks.data
                ? `Tras ${fmtInt(locks.data.max_failures)} intentos fallidos, la IP o el usuario quedan bloqueados ${fmtInt(locks.data.lockout_minutes)} min. `
                : ""}
              Un ingreso correcto descuenta un fallo de su IP. Detrás de una misma IP (NAT de la alcaldía) varias personas
              comparten el contador.
              {locks.data?.visible_ips === false &&
                " Esta instalación atiende a varias organizaciones: aquí solo se ven las cuentas de la tuya; los bloqueos por IP vencen solos."}
            </p>

            <section className="border-t border-line pt-3">
              <h3 className="mb-2 text-[15px] font-bold">Contadores vigentes</h3>
              {locks.isLoading ? (
                <p className="text-[13px] text-fg-muted">Cargando…</p>
              ) : locks.isError ? (
                <p role="alert" className="rounded-md bg-status-alarm px-3 py-2 text-[13px] font-bold text-surface-base">
                  ■ No se pudieron leer los bloqueos. {describeApiError(locks.error)}
                </p>
              ) : locks.data && locks.data.counters.length === 0 ? (
                <p className="text-[13px] text-fg-muted">No hay intentos fallidos registrados ahora.</p>
              ) : (
                <ul className="flex flex-col gap-1" data-testid="accesos-contadores">
                  {locks.data?.counters.map((c) => (
                    <li key={`${c.type}:${c.value}`} className="flex min-h-11 items-center justify-between gap-2 rounded-md border border-line px-2.5 py-1.5 text-[13px]">
                      <span className="flex min-w-0 flex-col">
                        <span className="truncate">
                          {c.type === "ip" ? "IP" : "Usuario"} <span className="font-mono">{c.value}</span>
                        </span>
                        <span className="text-fg-muted">
                          {c.is_locked ? (
                            <span className="font-bold text-status-alarm">■ Bloqueado · faltan {minutes(c.remaining_seconds)}</span>
                          ) : (
                            `${fmtInt(c.failures)} de ${fmtInt(c.maximum)} fallos · vence en ${minutes(c.remaining_seconds)}`
                          )}
                        </span>
                      </span>
                      <button
                        type="button"
                        disabled={unlock.isPending}
                        onClick={() => unlock.mutate({ type: c.type, value: c.value })}
                        className="min-h-11 shrink-0 rounded-md border border-line-strong px-3 text-[13px] font-semibold hover:bg-surface-raised focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-steel disabled:opacity-50"
                      >
                        Desbloquear
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="border-t border-line pt-3">
              <h3 className="mb-2 text-[15px] font-bold">Desbloquear por IP o usuario</h3>
              <form
                className="flex gap-2"
                onSubmit={(e) => {
                  e.preventDefault();
                  if (manual.value.trim()) unlock.mutate({ type: manual.type, value: manual.value.trim() });
                }}
              >
                <select
                  value={manual.type}
                  aria-label="Tipo"
                  onChange={(e) => setManual({ ...manual, type: e.target.value as "ip" | "usuario" })}
                  className="min-h-11 rounded-md border border-line-strong bg-surface-raised px-2 text-[15px] focus:outline-none focus:ring-2 focus:ring-steel"
                >
                  <option value="usuario">Usuario</option>
                  {locks.data?.visible_ips !== false && <option value="ip">IP</option>}
                </select>
                <input
                  value={manual.value}
                  aria-label="Usuario o IP"
                  onChange={(e) => setManual({ ...manual, value: e.target.value })}
                  className="min-h-11 min-w-0 flex-1 rounded-md border border-line-strong bg-surface-raised px-3 text-[15px] focus:outline-none focus:ring-2 focus:ring-steel"
                />
                <button
                  type="submit"
                  disabled={!manual.value.trim() || unlock.isPending}
                  className="min-h-11 rounded-md bg-fg px-3 text-[15px] font-bold text-surface-base hover:bg-fg/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-steel disabled:opacity-50"
                >
                  Desbloquear
                </button>
              </form>
              {unlock.isError && (
                <p role="alert" className="mt-2 rounded-md bg-status-alarm px-3 py-2 text-[13px] font-bold text-surface-base">
                  ■ {describeApiError(unlock.error)}
                </p>
              )}
            </section>

            <section className="border-t border-line pt-3">
              <h3 className="mb-2 text-[15px] font-bold">Últimos desbloqueos (bitácora)</h3>
              {events.data && events.data.data.length > 0 ? (
                <ul className="flex flex-col gap-1 text-[13px]">
                  {events.data.data.map((ev) => (
                    <li key={ev.id} className="text-fg-muted">
                      {fmtDateTime(ev.date)} · <span className="text-fg">{ev.username ?? "Sin datos"}</span> desbloqueó{" "}
                      <span className="font-mono text-fg">{ev.resource}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-[13px] text-fg-muted">Sin desbloqueos registrados.</p>
              )}
            </section>
          </>
        )}
      </div>
    </ModulePanel>
  );
}
