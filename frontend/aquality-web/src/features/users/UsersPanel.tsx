// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import { toast } from "sonner";
import ModulePanel from "@/components/layout/ModulePanel";
import { describeApiError } from "@/lib/api/errors";
import { fmtDateTime } from "@/lib/format";
import { can, useCurrentUser } from "@/hooks/useCurrentUser";
import {
  ROLE_NAME,
  useActivateUser,
  useCreateUser,
  useResetPassword,
  useUsers,
  type Role,
  type User,
} from "@/hooks/useUsers";
import { primaryButton, secondaryButton, field, tag } from "@/features/signatures/styles";
import ServiceAccounts from "./ServiceAccounts";

/** Problem of the initial password before sending it (the backend validates it again). */
export function passwordProblem(password: string, username: string, minimum: number): string | null {
  if (!password) return null;
  if (password.length < minimum) return `La contraseña inicial debe tener al menos ${minimum} caracteres.`;
  if (username && password.toLowerCase().includes(username.toLowerCase())) return "La contraseña no puede contener el nombre de usuario.";
  return null;
}

function Create({ roles, minimum }: { roles: Role[]; minimum: number }) {
  const create = useCreateUser();
  const empty = { username: "", email: "", full_name: "", role: "operador" as Role, password: "" };
  const [f, setF] = useState(empty);
  const problem = passwordProblem(f.password, f.username, minimum);
  const send = (e: React.FormEvent) => {
    e.preventDefault();
    create.mutate(f, {
      onSuccess: (u) => {
        toast.success(`Usuario ${u.username} creado. Debe cambiar la contraseña inicial en su primer ingreso.`);
        setF(empty);
      },
    });
  };
  return (
    <form className="flex flex-col gap-2 border-t border-line pt-3" onSubmit={send} aria-label="Crear usuario" data-testid="crear-usuario">
      <h3 className="text-[15px] font-bold">Crear usuario</h3>
      <div>
        <label htmlFor="nu-usuario" className={tag}>Usuario (minúsculas, números, punto o guion)</label>
        <input id="nu-usuario" className={field} autoComplete="off" value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} />
      </div>
      <div>
        <label htmlFor="nu-correo" className={tag}>Correo electrónico</label>
        <input id="nu-correo" type="email" className={field} autoComplete="off" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} />
      </div>
      <div>
        <label htmlFor="nu-nombre" className={tag}>Nombre completo (opcional)</label>
        <input id="nu-nombre" className={field} value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} />
      </div>
      <div>
        <label htmlFor="nu-rol" className={tag}>Rol</label>
        <select id="nu-rol" className={field} value={f.role} onChange={(e) => setF({ ...f, role: e.target.value as Role })}>
          {roles.map((r) => <option key={r} value={r}>{ROLE_NAME[r] ?? r}</option>)}
        </select>
      </div>
      <div>
        <label htmlFor="nu-clave" className={tag}>Contraseña inicial (la persona la cambia al entrar)</label>
        <input id="nu-clave" type="password" autoComplete="new-password" className={field} value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} />
      </div>
      {(problem || create.error != null) && (
        <p role="alert" className="text-[13px] font-bold text-status-alarm">■ {problem ?? describeApiError(create.error)}</p>
      )}
      <button type="submit" className={primaryButton} disabled={!f.username || !f.email || !f.password || !!problem || create.isPending}>
        Crear usuario
      </button>
    </form>
  );
}

function Row({ u, yo, minimum }: { u: User; yo: number | undefined; minimum: number }) {
  const activate = useActivateUser();
  const reset = useResetPassword();
  const [temporary, setTemporary] = useState("");
  const problem = passwordProblem(temporary, u.username, minimum);
  return (
    <li className="flex flex-col gap-2 border-t border-line pt-2" data-testid={`usuario-${u.username}`}>
      <p className="text-[15px] font-semibold">{u.username}{u.full_name ? ` · ${u.full_name}` : ""}</p>
      <p className="text-[13px] text-fg-muted" data-testid="estado-usuario">
        {ROLE_NAME[u.role] ?? u.role} · {u.is_active ? "Activo" : `Desactivado el ${fmtDateTime(u.deactivated_at)}`}
        {u.must_change_password ? " · debe cambiar la contraseña inicial" : ""}
        {u.profile_id ? ` · perfil profesional ${u.profile_status}${u.profile_active === false ? " (desactivado)" : ""}` : ""}
        {" · último ingreso "}{u.last_login ? fmtDateTime(u.last_login) : "nunca"}
      </p>
      {u.id !== yo && (
        <div className="flex flex-wrap gap-2">
          <button type="button" className={secondaryButton} disabled={activate.isPending}
            onClick={() => {
              // F24c: deactivating closes their sessions; it is confirmed first (reactivating does
              // not need it)
              if (u.is_active && !window.confirm(
                `¿Desactivar a ${u.username}?\n\nNo podrá entrar y sus sesiones abiertas se cerrarán. ` +
                "No se borra nada: sus documentos firmados y la bitácora se conservan, y se puede reactivar."
              )) return;
              activate.mutate({ id: u.id, is_active: !u.is_active }, {
              onSuccess: (r) => toast.success(r.is_active
                ? `Usuario ${u.username} reactivado. Quedó en la bitácora.`
                : `Usuario ${u.username} desactivado: no puede entrar y sus sesiones se cerraron. Sus documentos firmados se conservan.`),
              });
            }}>
            {u.is_active ? "Desactivar usuario" : "Reactivar usuario"}
          </button>
        </div>
      )}
      {u.id !== yo && u.is_active && (
        <details className="text-[13px]">
          <summary className="cursor-pointer">Poner una contraseña temporal</summary>
          <div className="flex flex-col gap-2 pt-2">
            <input aria-label={`Contraseña temporal de ${u.username}`} type="password" autoComplete="new-password" className={field}
              value={temporary} onChange={(e) => setTemporary(e.target.value)} />
            {problem && <p role="alert" className="font-bold text-status-alarm">■ {problem}</p>}
            <button type="button" className={secondaryButton} disabled={!temporary || !!problem || reset.isPending}
              onClick={() => reset.mutate({ id: u.id, password: temporary }, {
                onSuccess: () => { toast.success(`Contraseña temporal puesta: ${u.username} la cambia al entrar.`); setTemporary(""); },
              })}>
              Guardar contraseña temporal
            </button>
          </div>
        </details>
      )}
      {(activate.error ?? reset.error) != null && (
        <p role="alert" className="text-[13px] font-bold text-status-alarm">■ {describeApiError(activate.error ?? reset.error)}</p>
      )}
    </li>
  );
}

/**
 * /users (F27b, D-F11-11 and D-F11-13): the admin creates users with a role and an initial
 * password, deactivates and reactivates them. Deactivating deletes nothing: signed documents,
 * endorsements and log are kept. Below, the keys of other systems (E0c).
 */
export default function UsersPanel() {
  const { data: user, isLoading: loadingUser } = useCurrentUser();
  const isAdmin = can(user, ["admin"]);
  const { data, isLoading, error } = useUsers(isAdmin);
  return (
    <ModulePanel title="Usuarios" width={480}>
      <div className="flex h-full flex-col gap-3 overflow-y-auto pb-4 text-[15px] scrollbar-thin" data-testid="usuarios-panel">
        {loadingUser ? <p className="text-[13px] text-fg-muted">Verificando el rol…</p>
          : !isAdmin ? <p className="text-[13px] text-fg-muted">Solo el rol admin gestiona usuarios.</p>
          : isLoading ? <p className="text-[13px] text-fg-muted">Cargando…</p>
          : error ? <p role="alert" className="text-[13px] text-status-alarm">■ {describeApiError(error)}</p>
          : data && (
            <>
              <p className="text-[13px] text-fg-muted">
                Desactivar no borra nada: los documentos firmados, los avales y la bitácora se conservan, y la persona no puede
                entrar. Los perfiles profesionales se desactivan en Firma → Validación de perfiles.
              </p>
              <Create roles={data.roles} minimum={data.min_password} />
              <section className="flex flex-col gap-2 border-t border-line pt-3">
                <h3 className="text-[15px] font-bold">Usuarios de la instalación</h3>
                <ul className="flex flex-col gap-2">
                  {data.users.map((u) => <Row key={u.id} u={u} yo={user?.id} minimum={data.min_password} />)}
                </ul>
              </section>
              <ServiceAccounts />
            </>
          )}
      </div>
    </ModulePanel>
  );
}
