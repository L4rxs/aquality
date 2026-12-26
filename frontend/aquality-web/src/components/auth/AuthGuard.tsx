// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import BrandLoader from "@/components/brand/BrandLoader";
import React, { useEffect, useState } from "react";
import { ServerCrash } from "lucide-react";
import { apiClient, goToLogin, renewSession, RENEW_EVERY_MS } from "@/lib/api/client";
import { describeApiError, isUnauthorized } from "@/lib/api/errors";
import { DEMO_MODE } from "@/lib/demo";
import InitialPasswordChange from "./InitialPasswordChange";

type Status = "verificando" | "autenticado" | "cambiar_password" | "sin_conexion";

// F24c (D-M2-3): una sola navegación al login aunque avisen el interceptor y el guardián
const redirectToLogin = goToLogin;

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
  const [status, setStatus] = useState<Status>(DEMO_MODE ? "autenticado" : "verificando");
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (DEMO_MODE) return;
    let live = true;
    apiClient
      .get<{ must_change_password?: boolean }>("/auth/me")
      // F27b: con la contraseña inicial de un admin, primero se cambia
      .then((r) => live && setStatus(r.data?.must_change_password ? "cambiar_password" : "autenticado"))
      .catch((err) => {
        if (!live) return;
        if (isUnauthorized(err)) {
          redirectToLogin();
          return;
        }
        setError(describeApiError(err));
        setStatus("sin_conexion");
      });

    const onUnauthorized = () => redirectToLogin();
    window.addEventListener("aq-unauthorized", onUnauthorized);
    return () => {
      live = false;
      window.removeEventListener("aq-unauthorized", onUnauthorized);
    };
  }, [attempt]);

  useEffect(() => {
    if (DEMO_MODE || status !== "autenticado") return;
    let lastOne = Date.now();
    const renew = () => {
      lastOne = Date.now();
      renewSession().then((ok) => {
        if (!ok) redirectToLogin();
      });
    };
    const interval = window.setInterval(renew, RENEW_EVERY_MS);
    // Los temporizadores se congelan con la pestaña en segundo plano: al
    // volver, si ya pasó el plazo, se renueva de inmediato.
    const onReturn = () => {
      if (document.visibilityState === "visible" && Date.now() - lastOne >= RENEW_EVERY_MS) renew();
    };
    document.addEventListener("visibilitychange", onReturn);
    return () => {
      window.clearInterval(interval);
      document.removeEventListener("visibilitychange", onReturn);
    };
  }, [status]);

  if (status === "autenticado") return <>{children}</>;
  if (status === "cambiar_password")
    return <InitialPasswordChange onChange={() => { setStatus("verificando"); setAttempt((n) => n + 1); }} />;

  return (
    <div className="flex h-screen w-screen items-center justify-center bg-surface-base text-fg">
      {status === "verificando" ? (
        <BrandLoader text="Verificando sesión…" />
      ) : (
        <div className="flex max-w-md flex-col items-center gap-3 text-center" role="alert">
          <ServerCrash className="h-8 w-8 text-status-alarm" />
          <p className="text-sm font-semibold">No fue posible verificar la sesión</p>
          <p className="text-xs text-fg-muted">{error}</p>
          <button
            type="button"
            onClick={() => {
              setStatus("verificando");
              setAttempt((n) => n + 1);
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
