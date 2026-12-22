// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import ModulePanel from "@/components/layout/ModulePanel";
import { apiClient } from "@/lib/api/client";
import { describeApiError } from "@/lib/api/errors";
import { fmtDateTime, fmtInt } from "@/lib/format";
import { puede, useUsuarioActual } from "@/hooks/useUsuarioActual";

type Contador = {
  tipo: "ip" | "usuario";
  valor: string;
  fallos: number;
  maximo: number;
  bloqueado: boolean;
  segundos_restantes: number;
};
/** `ip_visibles` es false si la instalación tiene varias organizaciones: las IP son compartidas. */
type Bloqueos = { maximo_fallos: number; bloqueo_minutos: number; ip_visibles: boolean; contadores: Contador[] };
type Evento = { id: number; fecha: string; username: string | null; ip: string | null; accion: string; recurso: string | null };

const minutos = (s: number) => `${fmtInt(Math.max(1, Math.ceil(s / 60)))} min`;

/**
 * Bloqueos de login (F6, pendiente de F2): un admin ve los contadores de
 * intentos fallidos por IP y por usuario y levanta un bloqueo. Cada
 * desbloqueo queda en bitacora_accesos (login_desbloqueado).
 */
export default function AccesosPanel() {
  const { data: usuario, isLoading: cargandoUsuario } = useUsuarioActual();
  const esAdmin = puede(usuario, ["admin"]);
  const qc = useQueryClient();

  const bloqueos = useQuery<Bloqueos>({
    queryKey: ["auth-bloqueos"],
    enabled: esAdmin,
    queryFn: async () => (await apiClient.get("/auth/bloqueos")).data,
    refetchInterval: 15_000,
  });
  const eventos = useQuery<{ datos: Evento[] }>({
    queryKey: ["auth-accesos-desbloqueos"],
    enabled: esAdmin,
    queryFn: async () => (await apiClient.get("/auth/accesos", { params: { accion: "login_desbloqueado", limite: 10 } })).data,
  });
  const desbloquear = useMutation<unknown, unknown, { tipo: "ip" | "usuario"; valor: string }>({
    mutationFn: async (b) => (await apiClient.post("/auth/bloqueos/desbloquear", b)).data,
    onSuccess: (_d, b) => {
      toast.success(`Desbloqueado: ${b.tipo === "ip" ? "IP" : "usuario"} ${b.valor}. Quedó en la bitácora.`);
      qc.invalidateQueries({ queryKey: ["auth-bloqueos"] });
      qc.invalidateQueries({ queryKey: ["auth-accesos-desbloqueos"] });
    },
  });
  const [manual, setManual] = useState<{ tipo: "ip" | "usuario"; valor: string }>({ tipo: "usuario", valor: "" });

  return (
    <ModulePanel title="Accesos y bloqueos de login" width={460}>
      <div className="flex h-full flex-col gap-3 overflow-y-auto pb-4 text-[15px] scrollbar-thin" data-testid="accesos-panel">
        {cargandoUsuario ? (
          <p className="text-[13px] text-fg-muted">Verificando el rol…</p>
        ) : !esAdmin ? (
          <p className="text-[13px] text-fg-muted">Solo el rol admin puede ver y levantar bloqueos de login.</p>
        ) : (
          <>
            <p className="text-[13px] text-fg-muted">
              {bloqueos.data
                ? `Tras ${fmtInt(bloqueos.data.maximo_fallos)} intentos fallidos, la IP o el usuario quedan bloqueados ${fmtInt(bloqueos.data.bloqueo_minutos)} min. `
                : ""}
              Un ingreso correcto descuenta un fallo de su IP. Detrás de una misma IP (NAT de la alcaldía) varias personas
              comparten el contador.
              {bloqueos.data?.ip_visibles === false &&
                " Esta instalación atiende a varias organizaciones: aquí solo se ven las cuentas de la tuya; los bloqueos por IP vencen solos."}
            </p>

            <section className="border-t border-line pt-3">
              <h3 className="mb-2 text-[15px] font-bold">Contadores vigentes</h3>
              {bloqueos.isLoading ? (
                <p className="text-[13px] text-fg-muted">Cargando…</p>
              ) : bloqueos.isError ? (
                <p role="alert" className="rounded-md bg-status-alarm px-3 py-2 text-[13px] font-bold text-surface-base">
                  ■ No se pudieron leer los bloqueos. {describeApiError(bloqueos.error)}
                </p>
              ) : bloqueos.data && bloqueos.data.contadores.length === 0 ? (
                <p className="text-[13px] text-fg-muted">No hay intentos fallidos registrados ahora.</p>
              ) : (
                <ul className="flex flex-col gap-1" data-testid="accesos-contadores">
                  {bloqueos.data?.contadores.map((c) => (
                    <li key={`${c.tipo}:${c.valor}`} className="flex min-h-11 items-center justify-between gap-2 rounded-md border border-line px-2.5 py-1.5 text-[13px]">
                      <span className="flex min-w-0 flex-col">
                        <span className="truncate">
                          {c.tipo === "ip" ? "IP" : "Usuario"} <span className="font-mono">{c.valor}</span>
                        </span>
                        <span className="text-fg-muted">
                          {c.bloqueado ? (
                            <span className="font-bold text-status-alarm">■ Bloqueado · faltan {minutos(c.segundos_restantes)}</span>
                          ) : (
                            `${fmtInt(c.fallos)} de ${fmtInt(c.maximo)} fallos · vence en ${minutos(c.segundos_restantes)}`
                          )}
                        </span>
                      </span>
                      <button
                        type="button"
                        disabled={desbloquear.isPending}
                        onClick={() => desbloquear.mutate({ tipo: c.tipo, valor: c.valor })}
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
                  if (manual.valor.trim()) desbloquear.mutate({ tipo: manual.tipo, valor: manual.valor.trim() });
                }}
              >
                <select
                  value={manual.tipo}
                  aria-label="Tipo"
                  onChange={(e) => setManual({ ...manual, tipo: e.target.value as "ip" | "usuario" })}
                  className="min-h-11 rounded-md border border-line-strong bg-surface-raised px-2 text-[15px] focus:outline-none focus:ring-2 focus:ring-steel"
                >
                  <option value="usuario">Usuario</option>
                  {bloqueos.data?.ip_visibles !== false && <option value="ip">IP</option>}
                </select>
                <input
                  value={manual.valor}
                  aria-label="Usuario o IP"
                  onChange={(e) => setManual({ ...manual, valor: e.target.value })}
                  className="min-h-11 min-w-0 flex-1 rounded-md border border-line-strong bg-surface-raised px-3 text-[15px] focus:outline-none focus:ring-2 focus:ring-steel"
                />
                <button
                  type="submit"
                  disabled={!manual.valor.trim() || desbloquear.isPending}
                  className="min-h-11 rounded-md bg-fg px-3 text-[15px] font-bold text-surface-base hover:bg-fg/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-steel disabled:opacity-50"
                >
                  Desbloquear
                </button>
              </form>
              {desbloquear.isError && (
                <p role="alert" className="mt-2 rounded-md bg-status-alarm px-3 py-2 text-[13px] font-bold text-surface-base">
                  ■ {describeApiError(desbloquear.error)}
                </p>
              )}
            </section>

            <section className="border-t border-line pt-3">
              <h3 className="mb-2 text-[15px] font-bold">Últimos desbloqueos (bitácora)</h3>
              {eventos.data && eventos.data.datos.length > 0 ? (
                <ul className="flex flex-col gap-1 text-[13px]">
                  {eventos.data.datos.map((ev) => (
                    <li key={ev.id} className="text-fg-muted">
                      {fmtDateTime(ev.fecha)} · <span className="text-fg">{ev.username ?? "Sin datos"}</span> desbloqueó{" "}
                      <span className="font-mono text-fg">{ev.recurso}</span>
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
