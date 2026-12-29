// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState, useSyncExternalStore } from "react";
import { useRouter } from "next/navigation";
import { apiClient } from "@/lib/api/client";
import { asApiError } from "@/lib/api/errors";
import AqualityLogo from "@/components/brand/AqualityLogo";
import { internalDestination } from "@/lib/internalDestination";

// Real capabilities of the product (see PRODUCT.md), with the engine behind each one.
const CAPABILITIES = [
  { name: "Simulación en el navegador", engine: "EPANET" },
  { name: "Pronóstico de demanda a 24 horas", engine: "StatsForecast" },
  { name: "Detección de anomalías", engine: "STUMPY" },
];

// Planes of the logo, enlarged and almost invisible as the background of the brand panel.
function LogoBackdrop() {
  return (
    <svg
      viewBox="0 0 120 124"
      aria-hidden
      className="pointer-events-none absolute -top-[8%] -right-[38%] h-[120%] w-auto fill-fg"
    >
      <polygon points="60,8 12,110 34,110 60,50" fillOpacity={0.05} />
      <polygon points="60,8 108,110 86,110 60,50" fillOpacity={0.028} />
      <polygon points="60,58 47,89 60,94" fillOpacity={0.085} />
      <polygon points="60,58 60,94 73,89" fillOpacity={0.05} />
      <polygon points="47,89 51,107 60,94" fillOpacity={0.07} />
      <polygon points="51,107 60,117 60,94" fillOpacity={0.045} />
      <polygon points="60,117 69,107 60,94" fillOpacity={0.025} />
      <polygon points="69,107 73,89 60,94" fillOpacity={0.038} />
    </svg>
  );
}

// 429 from the login: the IP or the username reached 10 failed attempts. Retry-After brings the
// seconds left before trying again.
function lockMessage(retryAfter: unknown): string {
  const seconds = Number(retryAfter);
  const wait =
    Number.isFinite(seconds) && seconds > 0
      ? ` Intenta de nuevo en ${Math.ceil(seconds / 60)} min.`
      : " Intenta de nuevo más tarde.";
  return (
    "Demasiados intentos fallidos. Por seguridad, el ingreso quedó bloqueado temporalmente." +
    wait +
    " Si no recuerdas tu contraseña, escríbele al administrador de tu red."
  );
}

const subscribeToNothing = () => () => {};

export default function LoginPage() {
  const router = useRouter();
  const [loading, setLoading] = useState(false);
  const [success, setSuccess] = useState(false);
  // F24c (D-M2-4): empty; it used to come with "admin" written (a hint for brute force and
  // "admin<usuario>")
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  // F24c (D-M2-3): true only in the hydrated client. The E2E tests wait for
  // `form[data-hydrated="true"]` before typing: what was typed before hydration was lost.
  const hydrated = useSyncExternalStore(
    subscribeToNothing,
    () => true,
    () => false
  );

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!username.trim() || !password) {
      setError("Ingresa usuario y contraseña.");
      return;
    }
    setLoading(true);
    setError("");
    try {
      // OAuth2 password flow: the API answers 200 and sets the httpOnly cookie `access_token` (the
      // browser attaches it to the next requests).
      const body = new URLSearchParams();
      body.append("username", username.trim());
      body.append("password", password);
      await apiClient.post("/auth/login", body, {
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
      });
      setSuccess(true);
      if (typeof window !== "undefined") {
        window.dispatchEvent(new CustomEvent("aq-authorized"));
      }
      // Back to the protected route that asked for the login (internal routes only)
      const next = new URLSearchParams(window.location.search).get("next");
      const destination = internalDestination(next);
      setTimeout(() => {
        router.push(destination);
      }, 500);
    } catch (e) {
      const err = asApiError(e);
      // The interceptor turns 401s into { message: "401_UNAUTHORIZED" }.
      const unauthorized =
        err.message === "401_UNAUTHORIZED" || err.response?.status === 401;
      if (err.response?.status === 429) {
        // Temporary lockout after too many failed attempts (F2)
        setError(lockMessage(err.response.headers?.["retry-after"]));
      } else {
        setError(
          unauthorized
            ? "Credenciales incorrectas. Verifica usuario y contraseña."
            : "No se pudo conectar con el servidor. Intenta de nuevo."
        );
      }
    } finally {
      setLoading(false);
    }
  };

  const fieldClass =
    "h-[52px] w-full rounded-md border border-line-strong bg-surface-base px-3.5 text-base text-fg outline-none transition-shadow placeholder:text-fg-subtle focus-visible:border-steel focus-visible:ring-2 focus-visible:ring-steel disabled:opacity-60";

  return (
    <div className="flex h-screen w-full flex-col overflow-y-auto bg-surface-base text-base text-fg lg:flex-row">

      {/* ── BRAND PANEL ── */}
      <section className="relative flex min-h-[420px] flex-col justify-between gap-10 overflow-hidden px-8 py-10 lg:min-h-0 lg:flex-[1.25] lg:px-14 lg:py-11">
        <LogoBackdrop />

        <AqualityLogo href="/login" size={44} className="relative gap-3.5 self-start" wordmarkClassName="text-2xl" />

        <div className="relative max-w-[560px]">
          <h1 className="text-4xl leading-[1.08] font-bold tracking-[-0.02em] text-balance xl:text-[46px]">
            El gemelo digital de tu red de acueducto.
          </h1>
          <p className="mt-4 max-w-[46ch] text-lg text-fg-muted">
            Simulación hidráulica, pronóstico de demanda y alarmas sobre un mismo mapa.
          </p>
          <ul className="mt-8 border-t border-line">
            {CAPABILITIES.map((c) => (
              <li key={c.engine} className="flex items-baseline justify-between gap-4 border-b border-line py-3.5">
                <span className="font-semibold">{c.name}</span>
                <span className="text-fg-muted">{c.engine}</span>
              </li>
            ))}
          </ul>
        </div>

        <p className="relative text-sm text-fg-subtle">v1.0 · AQUALITY Platform</p>
      </section>

      {/* ── FORM ── */}
      <section className="flex flex-1 items-center justify-center border-t border-line bg-surface-card px-6 py-11 lg:border-t-0 lg:border-l">
        <form onSubmit={handleLogin} noValidate data-hydrated={hydrated ? "true" : "false"} className="flex w-full max-w-[400px] flex-col gap-5">
          <div>
            <h2 className="text-3xl font-bold tracking-[-0.01em]">Iniciar sesión</h2>
            <p className="mt-1.5 text-fg-muted">Ingresa con la cuenta de tu empresa de acueducto.</p>
          </div>

          <div className="flex flex-col gap-2">
            <label htmlFor="login-usuario" className="font-semibold">Usuario</label>
            <input
              id="login-usuario"
              type="text"
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="nombre.apellido"
              disabled={loading || success}
              aria-invalid={error ? true : undefined}
              className={fieldClass}
            />
          </div>

          <div className="flex flex-col gap-2">
            <label htmlFor="login-contrasena" className="font-semibold">Contraseña</label>
            {/* F24d (D-M2b-7): "Mostrar" comes after the field in the DOM and on screen (inside the
                field, on the right), so the focus order is username → password → Mostrar →
                Ingresar. */}
            <div className="relative">
              <input
                id="login-contrasena"
                type={showPassword ? "text" : "password"}
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Tu contraseña"
                disabled={loading || success}
                aria-invalid={error ? true : undefined}
                className={`${fieldClass} pr-24`}
              />
              <button
                type="button"
                onClick={() => setShowPassword((v) => !v)}
                aria-pressed={showPassword}
                aria-controls="login-contrasena"
                className="absolute right-1 top-1/2 h-11 -translate-y-1/2 rounded-sm px-3 text-[15px] text-steel hover:underline focus-visible:outline-2 focus-visible:outline-steel"
              >
                {showPassword ? "Ocultar" : "Mostrar"}
              </button>
            </div>
          </div>

          {error && (
            <p role="alert" className="rounded-md bg-status-alarm px-3.5 py-3 font-bold text-surface-base">
              <span aria-hidden>■ </span>
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={loading || success}
            className="h-14 rounded-md bg-fg text-[17px] font-bold text-surface-base transition-colors hover:bg-fg/90 disabled:cursor-not-allowed disabled:opacity-70"
          >
            {loading ? "Ingresando…" : success ? "Conectado" : "Ingresar"}
          </button>

          <div className="flex items-center gap-3 text-sm text-fg-subtle" aria-hidden>
            <span className="h-px flex-1 bg-line" />
            o
            <span className="h-px flex-1 bg-line" />
          </div>

          <a
            href="#"
            className="flex h-[52px] items-center justify-center rounded-md border border-line-strong font-semibold text-fg transition-colors hover:border-fg-subtle"
          >
            Ingresar con SSO empresarial
          </a>

          <p className="mt-1 text-sm text-fg-subtle">
            ¿No puedes ingresar? Escríbele al administrador de tu red.
          </p>
        </form>
      </section>
    </div>
  );
}
