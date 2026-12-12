// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import { toast } from "sonner";
import ModulePanel from "@/components/layout/ModulePanel";
import { describeApiError } from "@/lib/api/errors";
import { fmtDateTime } from "@/lib/format";
import { puede, useUsuarioActual } from "@/hooks/useUsuarioActual";
import {
  NOMBRE_ROL,
  useActivarUsuario,
  useCrearUsuario,
  useRestablecerPassword,
  useUsuarios,
  type Rol,
  type Usuario,
} from "@/hooks/useUsuarios";
import { botonPrimario, botonSecundario, campo, etiqueta } from "@/features/firma/estilos";

/** Problema de la contraseña inicial antes de enviarla (el backend vuelve a validarla). */
export function problemaPassword(password: string, username: string, minimo: number): string | null {
  if (!password) return null;
  if (password.length < minimo) return `La contraseña inicial debe tener al menos ${minimo} caracteres.`;
  if (username && password.toLowerCase().includes(username.toLowerCase())) return "La contraseña no puede contener el nombre de usuario.";
  return null;
}

function Crear({ roles, minimo }: { roles: Rol[]; minimo: number }) {
  const crear = useCrearUsuario();
  const vacio = { username: "", email: "", nombre_completo: "", rol: "operador" as Rol, password: "" };
  const [f, setF] = useState(vacio);
  const problema = problemaPassword(f.password, f.username, minimo);
  const enviar = (e: React.FormEvent) => {
    e.preventDefault();
    crear.mutate(f, {
      onSuccess: (u) => {
        toast.success(`Usuario ${u.username} creado. Debe cambiar la contraseña inicial en su primer ingreso.`);
        setF(vacio);
      },
    });
  };
  return (
    <form className="flex flex-col gap-2 border-t border-line pt-3" onSubmit={enviar} aria-label="Crear usuario" data-testid="crear-usuario">
      <h3 className="text-[15px] font-bold">Crear usuario</h3>
      <div>
        <label htmlFor="nu-usuario" className={etiqueta}>Usuario (minúsculas, números, punto o guion)</label>
        <input id="nu-usuario" className={campo} autoComplete="off" value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} />
      </div>
      <div>
        <label htmlFor="nu-correo" className={etiqueta}>Correo electrónico</label>
        <input id="nu-correo" type="email" className={campo} autoComplete="off" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} />
      </div>
      <div>
        <label htmlFor="nu-nombre" className={etiqueta}>Nombre completo (opcional)</label>
        <input id="nu-nombre" className={campo} value={f.nombre_completo} onChange={(e) => setF({ ...f, nombre_completo: e.target.value })} />
      </div>
      <div>
        <label htmlFor="nu-rol" className={etiqueta}>Rol</label>
        <select id="nu-rol" className={campo} value={f.rol} onChange={(e) => setF({ ...f, rol: e.target.value as Rol })}>
          {roles.map((r) => <option key={r} value={r}>{NOMBRE_ROL[r] ?? r}</option>)}
        </select>
      </div>
      <div>
        <label htmlFor="nu-clave" className={etiqueta}>Contraseña inicial (la persona la cambia al entrar)</label>
        <input id="nu-clave" type="password" autoComplete="new-password" className={campo} value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} />
      </div>
      {(problema || crear.error != null) && (
        <p role="alert" className="text-[13px] font-bold text-status-alarm">■ {problema ?? describeApiError(crear.error)}</p>
      )}
      <button type="submit" className={botonPrimario} disabled={!f.username || !f.email || !f.password || !!problema || crear.isPending}>
        Crear usuario
      </button>
    </form>
  );
}

function Fila({ u, yo, minimo }: { u: Usuario; yo: number | undefined; minimo: number }) {
  const activar = useActivarUsuario();
  const restablecer = useRestablecerPassword();
  const [temporal, setTemporal] = useState("");
  const problema = problemaPassword(temporal, u.username, minimo);
  return (
    <li className="flex flex-col gap-2 border-t border-line pt-2" data-testid={`usuario-${u.username}`}>
      <p className="text-[15px] font-semibold">{u.username}{u.nombre_completo ? ` · ${u.nombre_completo}` : ""}</p>
      <p className="text-[13px] text-fg-muted" data-testid="estado-usuario">
        {NOMBRE_ROL[u.rol] ?? u.rol} · {u.activo ? "Activo" : `Desactivado el ${fmtDateTime(u.desactivado_en)}`}
        {u.debe_cambiar_password ? " · debe cambiar la contraseña inicial" : ""}
        {u.perfil_id ? ` · perfil profesional ${u.perfil_estado}${u.perfil_activo === false ? " (desactivado)" : ""}` : ""}
        {" · último ingreso "}{u.ultimo_login ? fmtDateTime(u.ultimo_login) : "nunca"}
      </p>
      {u.id !== yo && (
        <div className="flex flex-wrap gap-2">
          <button type="button" className={botonSecundario} disabled={activar.isPending}
            onClick={() => {
              // F24c: desactivar cierra sus sesiones; se confirma antes (reactivar no lo necesita)
              if (u.activo && !window.confirm(
                `¿Desactivar a ${u.username}?\n\nNo podrá entrar y sus sesiones abiertas se cerrarán. ` +
                "No se borra nada: sus documentos firmados y la bitácora se conservan, y se puede reactivar."
              )) return;
              activar.mutate({ id: u.id, activo: !u.activo }, {
              onSuccess: (r) => toast.success(r.activo
                ? `Usuario ${u.username} reactivado. Quedó en la bitácora.`
                : `Usuario ${u.username} desactivado: no puede entrar y sus sesiones se cerraron. Sus documentos firmados se conservan.`),
              });
            }}>
            {u.activo ? "Desactivar usuario" : "Reactivar usuario"}
          </button>
        </div>
      )}
      {u.id !== yo && u.activo && (
        <details className="text-[13px]">
          <summary className="cursor-pointer">Poner una contraseña temporal</summary>
          <div className="flex flex-col gap-2 pt-2">
            <input aria-label={`Contraseña temporal de ${u.username}`} type="password" autoComplete="new-password" className={campo}
              value={temporal} onChange={(e) => setTemporal(e.target.value)} />
            {problema && <p role="alert" className="font-bold text-status-alarm">■ {problema}</p>}
            <button type="button" className={botonSecundario} disabled={!temporal || !!problema || restablecer.isPending}
              onClick={() => restablecer.mutate({ id: u.id, password: temporal }, {
                onSuccess: () => { toast.success(`Contraseña temporal puesta: ${u.username} la cambia al entrar.`); setTemporal(""); },
              })}>
              Guardar contraseña temporal
            </button>
          </div>
        </details>
      )}
      {(activar.error ?? restablecer.error) != null && (
        <p role="alert" className="text-[13px] font-bold text-status-alarm">■ {describeApiError(activar.error ?? restablecer.error)}</p>
      )}
    </li>
  );
}

/**
 * /usuarios (F27b, D-F11-11 y D-F11-13): el admin crea usuarios con rol y
 * contraseña inicial, los desactiva y los reactiva. Desactivar no borra nada:
 * documentos firmados, avales y bitácora se conservan.
 */
export default function UsuariosPanel() {
  const { data: usuario, isLoading: cargandoUsuario } = useUsuarioActual();
  const esAdmin = puede(usuario, ["admin"]);
  const { data, isLoading, error } = useUsuarios(esAdmin);
  return (
    <ModulePanel title="Usuarios" width={480}>
      <div className="flex h-full flex-col gap-3 overflow-y-auto pb-4 text-[15px] scrollbar-thin" data-testid="usuarios-panel">
        {cargandoUsuario ? <p className="text-[13px] text-fg-muted">Verificando el rol…</p>
          : !esAdmin ? <p className="text-[13px] text-fg-muted">Solo el rol admin gestiona usuarios.</p>
          : isLoading ? <p className="text-[13px] text-fg-muted">Cargando…</p>
          : error ? <p role="alert" className="text-[13px] text-status-alarm">■ {describeApiError(error)}</p>
          : data && (
            <>
              <p className="text-[13px] text-fg-muted">
                Desactivar no borra nada: los documentos firmados, los avales y la bitácora se conservan, y la persona no puede
                entrar. Los perfiles profesionales se desactivan en Firma → Validación de perfiles.
              </p>
              <Crear roles={data.roles} minimo={data.min_password} />
              <section className="flex flex-col gap-2 border-t border-line pt-3">
                <h3 className="text-[15px] font-bold">Usuarios de la instalación</h3>
                <ul className="flex flex-col gap-2">
                  {data.usuarios.map((u) => <Fila key={u.id} u={u} yo={usuario?.id} minimo={data.min_password} />)}
                </ul>
              </section>
            </>
          )}
      </div>
    </ModulePanel>
  );
}
