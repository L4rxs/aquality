// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useEffect, useState } from "react";
import AqualityLogo from "@/components/brand/AqualityLogo";
import { cargarConfigEjecucion } from "@/lib/config/runtime";
import { fmtDateTime, fmtNum } from "@/lib/format";

// Plan de visita en el celular de la cuadrilla (F12): solo lectura y sin
// instalar nada. El token viaja en el fragmento de la URL (#t=…), que el
// navegador no envía al servidor; aquí se manda en el cuerpo de una sola
// petición, sin cookies de sesión (credentials: "omit"). No usa el cliente de
// la API ni la sesión, y la página no enlaza a ninguna otra pantalla.

type PuntoPublico = {
  numero: number;
  nodo_id: string;
  lat: number | null;
  lon: number | null;
  acceso: string | null;
  instrumento: string;
  presion_esperada_mca: number | null;
  banda_min_mca: number | null;
  banda_max_mca: number | null;
  sin_simulacion: string | null;
  motivos: string[];
};

type PlanPublico = {
  nombre: string;
  red: string;
  fecha_visita: string;
  hora_local: number;
  notas: string | null;
  estado: string;
  simulacion: { vigente: boolean; motivo: string | null; hora: number };
  enlace_vence_en: string;
  puntos: PuntoPublico[];
};

type Estado =
  | { tipo: "cargando" }
  | { tipo: "error"; mensaje: string }
  | { tipo: "listo"; plan: PlanPublico };

function tokenDeLaUrl(): string | null {
  const hash = typeof window === "undefined" ? "" : window.location.hash.replace(/^#/, "");
  return new URLSearchParams(hash).get("t");
}

export default function VisitaPublica() {
  const [estado, setEstado] = useState<Estado>({ tipo: "cargando" });

  useEffect(() => {
    const token = tokenDeLaUrl();
    let vivo = true;
    const fijar = (e: Estado) => vivo && setEstado(e);
    if (!token) {
      fijar({ tipo: "error", mensaje: "El enlace está incompleto. Pida el enlace del plan a la oficina." });
      return;
    }
    (async () => {
      try {
        const { apiUrl } = await cargarConfigEjecucion();
        const r = await fetch(`${apiUrl}/api/v1/visitas/enlace`, {
          method: "POST",
          credentials: "omit",
          cache: "no-store",
          referrerPolicy: "no-referrer",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ token }),
        });
        if (!r.ok) {
          const cuerpo = await r.json().catch(() => null);
          fijar({
            tipo: "error",
            mensaje: typeof cuerpo?.detail === "string" ? cuerpo.detail : `No se pudo abrir el plan (${r.status}).`,
          });
          return;
        }
        fijar({ tipo: "listo", plan: (await r.json()) as PlanPublico });
      } catch {
        fijar({ tipo: "error", mensaje: "Sin conexión con el servidor. Intente de nuevo con señal." });
      }
    })();
    return () => {
      vivo = false;
    };
  }, []);

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-4 p-4 text-[15px]">
      <header className="flex items-center gap-3">
        <AqualityLogo wordmark={false} size={28} label="AQUALITY" />
        <h1 className="text-[19px] font-bold tracking-[-0.01em]">Plan de visita de campo</h1>
      </header>

      {estado.tipo === "cargando" && (
        <div aria-live="polite">
          <p className="text-[13px] text-fg-muted">Abriendo el plan…</p>
          <div className="mt-1.5 h-0.5 w-full overflow-hidden rounded bg-line">
            <div className="h-full w-1/3 animate-[barra-indeterminada_1.4s_ease-in-out_infinite] bg-fg-muted" />
          </div>
        </div>
      )}

      {estado.tipo === "error" && (
        <p role="alert" className="rounded-md bg-status-alarm px-3 py-2 font-bold text-surface-base" data-testid="visita-error">
          ■ {estado.mensaje}
        </p>
      )}

      {estado.tipo === "listo" && <Plan plan={estado.plan} />}
    </div>
  );
}

function Plan({ plan }: { plan: PlanPublico }) {
  const hora = String(plan.simulacion.hora).padStart(2, "0");
  return (
    <>
      <section className="rounded-lg bg-surface-card p-4" data-testid="visita-publica">
        <h2 className="text-[17px] font-bold">{plan.nombre}</h2>
        <p className="text-fg-muted">
          Red {plan.red} · visita prevista {fmtDateTime(plan.fecha_visita)} · {plan.puntos.length} puntos
        </p>
        {plan.notas && <p className="mt-2">{plan.notas}</p>}
        <p className="mt-2 text-[13px] text-fg-muted">
          Solo lectura. Las lecturas se registran en /campo contra este plan o se entregan a la oficina para
          transcribirlas. Enlace vigente hasta {fmtDateTime(plan.enlace_vence_en)}.
        </p>
        {plan.simulacion.vigente ? (
          <p className="mt-2 text-[13px] text-fg-muted">
            Presión esperada: simulación del modelo a las {hora}:00 con su banda; no es una medición. Anote lo que marque
            el instrumento.
          </p>
        ) : (
          <p className="mt-2 font-bold text-status-warning">▲ {plan.simulacion.motivo ?? "Sin simulación para esa hora"}</p>
        )}
      </section>

      <ol className="flex flex-col gap-3">
        {plan.puntos.map((p) => (
          <li key={p.numero} className="rounded-lg bg-surface-card p-4" data-testid="visita-punto">
            <div className="flex items-baseline justify-between gap-2">
              <h3 className="text-[17px] font-bold">
                {p.numero}. <span className="font-mono">{p.nodo_id}</span>
              </h3>
              <span className="text-[13px] text-fg-muted">{p.instrumento}</span>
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
            <p className="mt-1">{p.acceso ?? <span className="text-fg-muted">Sin indicación de acceso</span>}</p>
            <p className="mt-2 metric-value">
              {p.presion_esperada_mca != null ? (
                <>
                  Presión esperada <strong className="text-[19px]">{fmtNum(p.presion_esperada_mca, 1)} mca</strong>{" "}
                  <span className="text-fg-muted">
                    (banda {fmtNum(p.banda_min_mca ?? 0, 1)}–{fmtNum(p.banda_max_mca ?? 0, 1)} mca)
                  </span>
                </>
              ) : (
                <span className="text-fg-muted">Sin simulación para esa hora</span>
              )}
            </p>
            {p.motivos.length > 0 && (
              <ul className="mt-2 list-disc pl-5 text-[13px] text-fg-muted">
                {p.motivos.map((m, i) => <li key={i}>{m}</li>)}
              </ul>
            )}
          </li>
        ))}
      </ol>
    </>
  );
}
