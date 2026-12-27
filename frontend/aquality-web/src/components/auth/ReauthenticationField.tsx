// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import { field, tag } from "@/features/signatures/styles";
import { describeApiError } from "@/lib/api/errors";

type ReauthenticationFieldProps = {
  id: string;
  /** What the password authorizes, after "reautenticación para": "firmar", "aprobar la orden"… */
  action: string;
  value: string;
  onChange: (password: string) => void;
  /** Error of the request that carried the password. A 403 or a 429 leaves the session open. */
  error?: unknown;
  testId?: string;
};

/** The single place where a password is asked again before a sensitive action (E0a). */
export default function ReauthenticationField({ id, action, value, onChange, error, testId }: ReauthenticationFieldProps) {
  const errorId = `${id}-error`;
  return (
    <div className="flex flex-col gap-2">
      <div>
        <label htmlFor={id} className={tag}>Contraseña (reautenticación para {action})</label>
        <input
          id={id}
          type="password"
          autoComplete="current-password"
          required
          maxLength={200}
          className={field}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          aria-invalid={error != null}
          aria-describedby={error != null ? errorId : undefined}
          data-testid={testId}
        />
      </div>
      {error != null && (
        <p id={errorId} role="alert" className="rounded-md bg-status-alarm px-3 py-2 text-[13px] font-bold text-surface-base">
          ■ {describeApiError(error)}
        </p>
      )}
    </div>
  );
}
