// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useEffect, useState } from "react";
import { Loader2, ServerCrash } from "lucide-react";
import { apiClient, renovarSesion, RENOVAR_CADA_MS } from "@/lib/api/client";
import { describeApiError, isUnauthorized } from "@/lib/api/errors";
import { DEMO_MODE } from "@/lib/demo";
import CambioPasswordInicial from "./CambioPasswordInicial";

type Estado = "verificando" | "autenticado" | "cambiar_password" | "sin_conexion";

function irALogin() {
  const next = encodeURIComponent(window.location.pathname + window.location.search);
  window.location.replace(`/login?next=${next}`);
}

/**
 * Bloquea las rutas de la plataforma hasta confirmar con el backend
 * (GET /auth/me) que hay una sesión válida. Sin sesión → /login.
 * Si la API no responde, se muestra el error en vez de abrir la plataforma.
 *
 * Con la sesión abierta renueva el acceso (30 min) cada 25 min y al volver a
 * la pestaña, para que las teselas del mapa (/tiles, que exigen sesión y no
 * pasan por apiClient) nunca se pidan con un acceso vencido.
 *
 * Única excepción: NEXT_PUBLIC_DEMO_MODE=true (sin backend, con marca de
 * agua "datos simulados" visible en la barra superior).
 */
export default function AuthGuard({ children }: { children: React.ReactNode }) {
  const [estado, setEstado] = useState<Estado>(DEMO_MODE ? "autenticado" : "verificando");
  const [error, setError] = useState<string | null>(null);
  const [intento, setIntento] = useState(0);

  useEffect(() => {
    if (DEMO_MODE) return;
    let vivo = true;
    apiClient
      .get<{ debe_cambiar_password?: boolean }>("/auth/me")
      // F27b: con la contraseña inicial de un admin, primero se cambia
      .then((r) => vivo && setEstado(r.data?.debe_cambiar_password ? "cambiar_password" : "autenticado"))
      .catch((err) => {
        if (!vivo) return;
        if (isUnauthorized(err)) {
          irALogin();
          return;
        }
        setError(describeApiError(err));
        setEstado("sin_conexion");
      });

    const onUnauthorized = () => irALogin();
    window.addEventListener("aq-unauthorized", onUnauthorized);
    return () => {
      vivo = false;
      window.removeEventListener("aq-unauthorized", onUnauthorized);
    };
  }, [intento]);

  useEffect(() => {
    if (DEMO_MODE || estado !== "autenticado") return;
    let ultima = Date.now();
    const renovar = () => {
      ultima = Date.now();
      renovarSesion().then((ok) => {
        if (!ok) irALogin();
      });
    };
    const intervalo = window.setInterval(renovar, RENOVAR_CADA_MS);
    // Los temporizadores se congelan con la pestaña en segundo plano: al
    // volver, si ya pasó el plazo, se renueva de inmediato.
    const alVolver = () => {
      if (document.visibilityState === "visible" && Date.now() - ultima >= RENOVAR_CADA_MS) renovar();
    };
    document.addEventListener("visibilitychange", alVolver);
    return () => {
      window.clearInterval(intervalo);
      document.removeEventListener("visibilitychange", alVolver);
    };
  }, [estado]);

  if (estado === "autenticado") return <>{children}</>;
  if (estado === "cambiar_password")
    return <CambioPasswordInicial alCambiar={() => { setEstado("verificando"); setIntento((n) => n + 1); }} />;

  return (
    <div className="flex h-screen w-screen items-center justify-center bg-surface-base text-fg">
      {estado === "verificando" ? (
        <div className="flex items-center gap-2 text-sm text-fg-muted" role="status">
          <Loader2 className="h-4 w-4 animate-spin" />
          Verificando sesión…
        </div>
      ) : (
        <div className="flex max-w-md flex-col items-center gap-3 text-center" role="alert">
          <ServerCrash className="h-8 w-8 text-status-alarm" />
          <p className="text-sm font-semibold">No fue posible verificar la sesión</p>
          <p className="text-xs text-fg-muted">{error}</p>
          <button
            type="button"
            onClick={() => {
              setEstado("verificando");
              setIntento((n) => n + 1);
            }}
            className="rounded-md border border-line-strong px-3 py-1.5 text-xs hover:bg-fg/5"
          >
            Reintentar
          </button>
        </div>
      )}
    </div>
  );
}
