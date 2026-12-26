// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import Link from "next/link";
import React, { useState } from "react";
import { toast } from "sonner";
import { describeApiError } from "@/lib/api/errors";
import { fmtDateTime } from "@/lib/format";
import { useAvalarReglas, useAvalReglas, useRevocarAval, type EstadoAval } from "@/hooks/useSignatures";
import { useUsuarioActual } from "@/hooks/useCurrentUser";
import { botonPrimario, botonSecundario, campo, etiqueta } from "./styles";

/** Una línea con el estado del aval de la versión vigente (se usa también en el panel de reglas). */
export function LineaAval({ estado }: { estado: EstadoAval }) {
  const a = estado.aval;
  return a.avalado ? (
    <p className="text-[13px]" data-testid="estado-aval-reglas">
      Conjunto de reglas <span className="font-mono">{estado.reglas_version}</span> avalado por <b>{a.nombre}</b> (matrícula {a.matricula}) el {a.fecha}.
    </p>
  ) : (
    <p className="rounded-md border border-status-warning px-3 py-2 text-[13px] font-bold text-status-warning" data-testid="estado-aval-reglas">
      ▲ Reglas sin aval profesional: la versión <span className="font-mono">{estado.reglas_version}</span> no la ha avalado
      ningún ingeniero validado. Los dictámenes lo dicen visiblemente.
    </p>
  );
}

/** Resumen del aval para el panel de reglas de auditoría, con enlace a /firma para avalar. */
export function ResumenAval() {
  const { data } = useAvalReglas();
  if (!data) return null;
  return (
    <div className="flex flex-col gap-1 pb-2">
      <LineaAval estado={data} />
      {!data.aval.avalado && <Link href="/signatures" className="text-[13px] underline">Avalar en Firma profesional</Link>}
    </div>
  );
}

type Historial = EstadoAval["historial"][number];

/** Estado de un aval del historial: vigente, de otra versión, revocado o sin efecto (F27b). */
export function textoHistorial(h: Historial): string {
  if (h.revocado_en) return ` · revocado: ${h.motivo_revocacion ?? ""}`;
  if (h.avala === false) return ` · ya no avala (${h.motivo_no_avala ?? "sin efecto"})`;
  return h.vigente ? " · vigente" : " · versión anterior";
}

/** F27b: revocar un aval con motivo (quien lo dio o un admin). Los dictámenes firmados no cambian. */
function RevocarAval({ h }: { h: Historial }) {
  const revocar = useRevocarAval();
  const [motivo, setMotivo] = useState("");
  return (
    <div className="flex flex-col gap-1 pt-1">
      <label htmlFor={`motivo-revocacion-${h.id}`} className={etiqueta}>Motivo de la revocación del aval</label>
      <input id={`motivo-revocacion-${h.id}`} className={campo} value={motivo} onChange={(e) => setMotivo(e.target.value)} />
      {revocar.error != null && <p role="alert" className="text-[13px] font-bold text-status-alarm">■ {describeApiError(revocar.error)}</p>}
      <button type="button" className={botonSecundario} disabled={motivo.trim().length < 5 || revocar.isPending}
        onClick={() => revocar.mutate({ id: h.id, motivo }, {
          onSuccess: () => { toast.success("Aval revocado. Los dictámenes nuevos dirán «reglas sin aval profesional»; los firmados no cambian."); setMotivo(""); },
        })}>
        Revocar aval
      </button>
    </div>
  );
}

/** Aval de la versión vigente del conjunto de reglas (F27): perfil validado + declaración + contraseña. */
export default function AvalReglas({ puedeAvalar }: { puedeAvalar: boolean }) {
  const { data, isLoading, error } = useAvalReglas();
  const avalar = useAvalarReglas();
  const { data: usuario } = useUsuarioActual();
  const [acepta, setAcepta] = useState(false);
  const [password, setPassword] = useState("");
  const enviar = (e: React.FormEvent) => {
    e.preventDefault();
    if (!data) return;
    avalar.mutate({ reglas_version: data.reglas_version, password, acepta_declaracion: acepta }, {
      onSuccess: () => { toast.success("Conjunto de reglas avalado. Quedó en la bitácora."); setPassword(""); setAcepta(false); },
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
            <LineaAval estado={data} />
            {!puedeAvalar ? <p className="text-[13px] text-fg-muted">Para avalar necesita un perfil profesional validado y vigente.</p>
              : (
                <form className="flex flex-col gap-2" onSubmit={enviar} aria-label="Avalar conjunto de reglas">
                  <label className="flex min-h-11 items-start gap-2 text-[13px]">
                    <input type="checkbox" className="mt-1 h-5 w-5" checked={acepta} onChange={(e) => setAcepta(e.target.checked)} />
                    <span><b>Declaración:</b> {data.declaracion}</span>
                  </label>
                  <div>
                    <label htmlFor="clave-aval" className={etiqueta}>Contraseña (reautenticación para avalar)</label>
                    <input id="clave-aval" type="password" autoComplete="current-password" className={campo}
                      value={password} onChange={(e) => setPassword(e.target.value)} />
                  </div>
                  {avalar.error != null && <p role="alert" className="rounded-md bg-status-alarm px-3 py-2 text-[13px] font-bold text-surface-base">■ {describeApiError(avalar.error)}</p>}
                  <button type="submit" className={botonPrimario} disabled={!acepta || !password || avalar.isPending}>Avalar versión {data.reglas_version}</button>
                </form>
              )}
            {data.historial.length > 0 && (
              <ul className="flex flex-col gap-1 text-[13px] text-fg-muted">
                {data.historial.map((h) => (
                  <li key={h.id} data-testid={`aval-${h.id}`}>
                    <span className="font-mono">{h.reglas_version}</span> · {h.nombre} ({h.matricula}) · {fmtDateTime(h.avalado_en)}{textoHistorial(h)}
                    {!h.revocado_en && usuario && (usuario.rol_nombre === "admin" || usuario.id === h.ingeniero_id) && <RevocarAval h={h} />}
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
    </section>
  );
}
