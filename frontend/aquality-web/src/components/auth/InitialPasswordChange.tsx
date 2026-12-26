// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import { KeyRound } from "lucide-react";
import { apiClient } from "@/lib/api/client";
import { describeApiError } from "@/lib/api/errors";

const campo =
  "h-11 w-full rounded-md border border-line-strong bg-surface-raised px-3 text-[15px] text-fg " +
  "focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-steel";
const etiqueta = "mb-1 block text-[13px] font-semibold text-fg-muted";
export const MIN_PASSWORD = 10;

/**
 * F27b (D-F11-11): la cuenta la creó un admin con una contraseña inicial. Antes
 * de usar la plataforma se cambia; el backend lo exige igual (403 en el resto
 * de la API hasta cambiarla).
 */
export default function CambioPasswordInicial({ alCambiar }: { alCambiar: () => void }) {
  const [actual, setActual] = useState("");
  const [nueva, setNueva] = useState("");
  const [repetida, setRepetida] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const problema =
    nueva && nueva.length < MIN_PASSWORD ? `La contraseña nueva debe tener al menos ${MIN_PASSWORD} caracteres.`
    : repetida && nueva !== repetida ? "Las contraseñas nuevas no coinciden."
    : nueva && nueva === actual ? "La contraseña nueva debe ser distinta de la inicial."
    : null;

  const enviar = async (e: React.FormEvent) => {
    e.preventDefault();
    if (problema) return;
    setEnviando(true);
    setError(null);
    try {
      await apiClient.post("/auth/cambiar-password", { current_password: actual, new_password: nueva });
      alCambiar();
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setEnviando(false);
    }
  };

  return (
    <div className="flex h-screen w-screen items-center justify-center bg-surface-base p-4 text-fg">
      <form onSubmit={enviar} className="flex w-full max-w-sm flex-col gap-3" aria-label="Cambiar la contraseña inicial" data-testid="cambio-password-inicial">
        <h1 className="flex items-center gap-2 text-lg font-bold"><KeyRound className="h-5 w-5" aria-hidden /> Cambie su contraseña inicial</h1>
        <p className="text-[13px] text-fg-muted">
          Un administrador creó su cuenta con una contraseña temporal. Elija una propia de al menos {MIN_PASSWORD} caracteres
          para continuar.
        </p>
        <div>
          <label htmlFor="cpi-actual" className={etiqueta}>Contraseña inicial</label>
          <input id="cpi-actual" type="password" autoComplete="current-password" className={campo} value={actual} onChange={(e) => setActual(e.target.value)} />
        </div>
        <div>
          <label htmlFor="cpi-nueva" className={etiqueta}>Contraseña nueva</label>
          <input id="cpi-nueva" type="password" autoComplete="new-password" className={campo} value={nueva} onChange={(e) => setNueva(e.target.value)} />
        </div>
        <div>
          <label htmlFor="cpi-repetida" className={etiqueta}>Repita la contraseña nueva</label>
          <input id="cpi-repetida" type="password" autoComplete="new-password" className={campo} value={repetida} onChange={(e) => setRepetida(e.target.value)} />
        </div>
        {(problema || error) && <p role="alert" className="text-[13px] font-bold text-status-alarm">■ {problema ?? error}</p>}
        <button type="submit" disabled={!actual || !nueva || nueva !== repetida || !!problema || enviando}
          className="flex h-11 items-center justify-center rounded-md bg-fg font-bold text-surface-base disabled:opacity-50">
          Cambiar contraseña y continuar
        </button>
      </form>
    </div>
  );
}
