// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import { KeyRound } from "lucide-react";
import { apiClient } from "@/lib/api/client";
import { describeApiError } from "@/lib/api/errors";

const field =
  "h-11 w-full rounded-md border border-line-strong bg-surface-raised px-3 text-[15px] text-fg " +
  "focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-steel";
const tag = "mb-1 block text-[13px] font-semibold text-fg-muted";
export const MIN_PASSWORD = 10;

/**
 * F27b (D-F11-11): the account was created by an admin with an initial password. It is changed
 * before using the platform; the backend enforces it too (403 in the rest of the API until it is
 * changed).
 */
export default function InitialPasswordChange({ onChange }: { onChange: () => void }) {
  const [current, setCurrent] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [repeated, setRepeated] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const problem =
    newPassword && newPassword.length < MIN_PASSWORD ? `La contraseña nueva debe tener al menos ${MIN_PASSWORD} caracteres.`
    : repeated && newPassword !== repeated ? "Las contraseñas nuevas no coinciden."
    : newPassword && newPassword === current ? "La contraseña nueva debe ser distinta de la inicial."
    : null;

  const send = async (e: React.FormEvent) => {
    e.preventDefault();
    if (problem) return;
    setSending(true);
    setError(null);
    try {
      await apiClient.post("/auth/change-password", { current_password: current, new_password: newPassword });
      onChange();
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="flex h-screen w-screen items-center justify-center bg-surface-base p-4 text-fg">
      <form onSubmit={send} className="flex w-full max-w-sm flex-col gap-3" aria-label="Cambiar la contraseña inicial" data-testid="cambio-password-inicial">
        <h1 className="flex items-center gap-2 text-lg font-bold"><KeyRound className="h-5 w-5" aria-hidden /> Cambie su contraseña inicial</h1>
        <p className="text-[13px] text-fg-muted">
          Un administrador creó su cuenta con una contraseña temporal. Elija una propia de al menos {MIN_PASSWORD} caracteres
          para continuar.
        </p>
        <div>
          <label htmlFor="cpi-actual" className={tag}>Contraseña inicial</label>
          <input id="cpi-actual" type="password" autoComplete="current-password" className={field} value={current} onChange={(e) => setCurrent(e.target.value)} />
        </div>
        <div>
          <label htmlFor="cpi-nueva" className={tag}>Contraseña nueva</label>
          <input id="cpi-nueva" type="password" autoComplete="new-password" className={field} value={newPassword} onChange={(e) => setNewPassword(e.target.value)} />
        </div>
        <div>
          <label htmlFor="cpi-repetida" className={tag}>Repita la contraseña nueva</label>
          <input id="cpi-repetida" type="password" autoComplete="new-password" className={field} value={repeated} onChange={(e) => setRepeated(e.target.value)} />
        </div>
        {(problem || error) && <p role="alert" className="text-[13px] font-bold text-status-alarm">■ {problem ?? error}</p>}
        <button type="submit" disabled={!current || !newPassword || newPassword !== repeated || !!problem || sending}
          className="flex h-11 items-center justify-center rounded-md bg-fg font-bold text-surface-base disabled:opacity-50">
          Cambiar contraseña y continuar
        </button>
      </form>
    </div>
  );
}
