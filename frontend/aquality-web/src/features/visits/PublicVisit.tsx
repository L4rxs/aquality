// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useEffect, useState } from "react";
import AqualityLogo from "@/components/brand/AqualityLogo";
import { loadExecutionConfig } from "@/lib/config/runtime";
import { fmtDateTime, fmtNum } from "@/lib/format";

// Plan de visita en el celular de la cuadrilla (F12): solo lectura y sin
// instalar nada. El token viaja en el fragmento de la URL (#t=…), que el
// navegador no envía al servidor; aquí se manda en el cuerpo de una sola
// petición, sin cookies de sesión (credentials: "omit"). No usa el cliente de
// la API ni la sesión, y la página no enlaza a ninguna otra pantalla.

type PublicPoint = {
  number: number;
  node_id: string;
  lat: number | null;
  lon: number | null;
  access: string | null;
  instrument: string;
  expected_pressure_mwc: number | null;
  band_min_mwc: number | null;
  band_max_mwc: number | null;
  without_simulation: string | null;
  reasons: string[];
};

type PublicPlan = {
  name: string;
  network: string;
  visit_date: string;
  local_hour: number;
  notes: string | null;
  status: string;
  simulation: { is_current: boolean; reason: string | null; hour: number };
  link_expires_at: string;
  points: PublicPoint[];
};

type Status =
  | { type: "cargando" }
  | { type: "error"; message: string }
  | { type: "listo"; plan: PublicPlan };

function tokenFromUrl(): string | null {
  const hash = typeof window === "undefined" ? "" : window.location.hash.replace(/^#/, "");
  return new URLSearchParams(hash).get("t");
}

export default function PublicVisit() {
  const [status, setStatus] = useState<Status>({ type: "cargando" });

  useEffect(() => {
    const token = tokenFromUrl();
    let live = true;
    const set = (e: Status) => live && setStatus(e);
    if (!token) {
      set({ type: "error", message: "El enlace está incompleto. Pida el enlace del plan a la oficina." });
      return;
    }
    (async () => {
      try {
        const { apiUrl } = await loadExecutionConfig();
        const r = await fetch(`${apiUrl}/api/v1/visits/link`, {
          method: "POST",
          credentials: "omit",
          cache: "no-store",
          referrerPolicy: "no-referrer",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ token }),
        });
        if (!r.ok) {
          const body = await r.json().catch(() => null);
          set({
            type: "error",
            message: typeof body?.detail === "string" ? body.detail : `No se pudo abrir el plan (${r.status}).`,
          });
          return;
        }
        set({ type: "listo", plan: (await r.json()) as PublicPlan });
      } catch {
        set({ type: "error", message: "Sin conexión con el servidor. Intente de nuevo con señal." });
      }
    })();
    return () => {
      live = false;
    };
  }, []);

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-4 p-4 text-[15px]">
      <header className="flex items-center gap-3">
        <AqualityLogo wordmark={false} size={28} label="AQUALITY" />
        <h1 className="text-[19px] font-bold tracking-[-0.01em]">Plan de visita de campo</h1>
      </header>

      {status.type === "cargando" && (
        <div aria-live="polite">
          <p className="text-[13px] text-fg-muted">Abriendo el plan…</p>
          <div className="mt-1.5 h-0.5 w-full overflow-hidden rounded bg-line">
            <div className="h-full w-1/3 animate-[barra-indeterminada_1.4s_ease-in-out_infinite] bg-fg-muted" />
          </div>
        </div>
      )}

      {status.type === "error" && (
        <p role="alert" className="rounded-md bg-status-alarm px-3 py-2 font-bold text-surface-base" data-testid="visita-error">
          ■ {status.message}
        </p>
      )}

      {status.type === "listo" && <Plan plan={status.plan} />}
    </div>
  );
}

function Plan({ plan }: { plan: PublicPlan }) {
  const hour = String(plan.simulation.hour).padStart(2, "0");
  return (
    <>
      <section className="rounded-lg bg-surface-card p-4" data-testid="visita-publica">
        <h2 className="text-[17px] font-bold">{plan.name}</h2>
        <p className="text-fg-muted">
          Red {plan.network} · visita prevista {fmtDateTime(plan.visit_date)} · {plan.points.length} puntos
        </p>
        {plan.notes && <p className="mt-2">{plan.notes}</p>}
        <p className="mt-2 text-[13px] text-fg-muted">
          Solo lectura. Las lecturas se registran en /campo contra este plan o se entregan a la oficina para
          transcribirlas. Enlace vigente hasta {fmtDateTime(plan.link_expires_at)}.
        </p>
        {plan.simulation.is_current ? (
          <p className="mt-2 text-[13px] text-fg-muted">
            Presión esperada: simulación del modelo a las {hour}:00 con su banda; no es una medición. Anote lo que marque
            el instrumento.
          </p>
        ) : (
          <p className="mt-2 font-bold text-status-warning">▲ {plan.simulation.reason ?? "Sin simulación para esa hora"}</p>
        )}
      </section>

      <ol className="flex flex-col gap-3">
        {plan.points.map((p) => (
          <li key={p.number} className="rounded-lg bg-surface-card p-4" data-testid="visita-punto">
            <div className="flex items-baseline justify-between gap-2">
              <h3 className="text-[17px] font-bold">
                {p.number}. <span className="font-mono">{p.node_id}</span>
              </h3>
              <span className="text-[13px] text-fg-muted">{p.instrument}</span>
            </div>
            {p.lat != null && p.lon != null ? (
              <a
                href={`geo:${p.lat},${p.lon}?q=${p.lat},${p.lon}`}
                className="mt-1 inline-flex min-h-[44px] items-center font-mono text-steel underline"
              >
                {p.lat.toFixed(6)}, {p.lon.toFixed(6)}
              </a>
            ) : (
              <p className="mt-1 text-fg-muted">Sin ubicación</p>
            )}
            <p className="mt-1">{p.access ?? <span className="text-fg-muted">Sin indicación de acceso</span>}</p>
            <p className="mt-2 metric-value">
              {p.expected_pressure_mwc != null ? (
                <>
                  Presión esperada <strong className="text-[19px]">{fmtNum(p.expected_pressure_mwc, 1)} mca</strong>{" "}
                  <span className="text-fg-muted">
                    (banda {fmtNum(p.band_min_mwc, 1)}–{fmtNum(p.band_max_mwc, 1)} mca)
                  </span>
                </>
              ) : (
                <span className="text-fg-muted">Sin simulación para esa hora</span>
              )}
            </p>
            {p.reasons.length > 0 && (
              <ul className="mt-2 list-disc pl-5 text-[13px] text-fg-muted">
                {p.reasons.map((m, i) => <li key={i}>{m}</li>)}
              </ul>
            )}
          </li>
        ))}
      </ol>
    </>
  );
}
