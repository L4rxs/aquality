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

// F24c (D-M2-3): a single navigation to the login even if both the interceptor and the guard report
// it
const redirectToLogin = goToLogin;

/**
 * Blocks the platform routes until the backend confirms (GET /auth/me) that there is a valid
 * session. Without a session → /login. If the API does not answer, the error is shown instead of
 * opening the platform.
 *
 * With the session open it renews the access (30 min) every 25 min and when the user comes back to
 * the tab, so the map tiles (/tiles, which require a session and do not go through apiClient) are
 * never requested with an expired access.
 *
 * Only exception: NEXT_PUBLIC_DEMO_MODE=true (without backend, with the "datos simulados" watermark
 * visible in the top bar).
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
      // F27b: with the initial password set by an admin, it is changed first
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
    // Timers freeze while the tab is in the background: on coming back, if the period has already
    // passed, the session is renewed at once.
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
