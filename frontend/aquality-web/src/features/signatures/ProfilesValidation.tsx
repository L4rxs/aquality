// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import { toast } from "sonner";
import { apiClient } from "@/lib/api/client";
import { describeApiError } from "@/lib/api/errors";
import { ESTADO_PERFIL, useActivarPerfil, usePerfilesAdmin, useValidarPerfil, type PerfilProfesional } from "@/hooks/useSignatures";
import { AvisoVigencia } from "./ProfessionalProfile";
import { botonSecundario, campo } from "./styles";

async function abrirArchivo(id: number, cual: "certificado" | "firma") {
  const r = await apiClient.get(`/perfil-profesional/${id}/${cual}`, { responseType: "blob" });
  window.open(URL.createObjectURL(r.data as Blob), "_blank", "noopener");
}

/** F27b: desactivar (con motivo) o reactivar un perfil; sus documentos firmados se conservan. */
function Activacion({ p }: { p: PerfilProfesional }) {
  const activar = useActivarPerfil();
  const [motivo, setMotivo] = useState("");
  const activo = p.activo !== false;
  return (
    <div className="flex flex-col gap-2">
      {activo ? (
        <>
          <input aria-label={`Motivo de desactivación del perfil ${p.id}`} className={campo} value={motivo}
            onChange={(e) => setMotivo(e.target.value)} placeholder="Motivo de la desactivación" />
          <button type="button" className={botonSecundario} disabled={motivo.trim().length < 5 || activar.isPending}
            onClick={() => activar.mutate({ id: p.id, activo: false, motivo }, {
              onSuccess: () => { toast.success("Perfil desactivado: ya no firma ni avala. Quedó en la bitácora."); setMotivo(""); },
            })}>
            Desactivar perfil
          </button>
        </>
      ) : (
        <button type="button" className={botonSecundario} disabled={activar.isPending}
          onClick={() => activar.mutate({ id: p.id, activo: true }, { onSuccess: () => toast.success("Perfil reactivado. Quedó en la bitácora.") })}>
          Reactivar perfil
        </button>
      )}
      {activar.error != null && <p role="alert" className="text-[13px] font-bold text-status-alarm">■ {describeApiError(activar.error)}</p>}
    </div>
  );
}

function Fila({ p }: { p: PerfilProfesional }) {
  const validar = useValidarPerfil();
  const [motivo, setMotivo] = useState("");
  const decidir = (aprobar: boolean) =>
    validar.mutate({ id: p.id, aprobar, motivo: aprobar ? undefined : motivo }, {
      onSuccess: () => toast.success(aprobar ? "Perfil validado. Quedó en la bitácora." : "Perfil rechazado. Quedó en la bitácora."),
    });
  return (
    <li className="flex flex-col gap-2 border-t border-line pt-2" data-testid={`perfil-${p.id}`}>
      <p className="text-[15px] font-semibold">{p.nombre_completo} · {p.matricula}</p>
      <p className="text-[13px] text-fg-muted">{p.profesion} · usuario {p.username} · {ESTADO_PERFIL[p.estado]}{p.activo === false ? " · desactivado" : ""} · certificado hasta {p.certificado_vence ?? "—"}</p>
      {p.activo === false && p.motivo_desactivacion && <p className="text-[13px] text-fg-muted">Motivo de la desactivación: {p.motivo_desactivacion}</p>}
      <AvisoVigencia perfil={p} />
      <div className="flex gap-2">
        <button type="button" className={botonSecundario} onClick={() => abrirArchivo(p.id, "certificado")}>Ver certificado</button>
        <button type="button" className={botonSecundario} onClick={() => abrirArchivo(p.id, "firma")}>Ver firma</button>
      </div>
      {p.estado === "pendiente_validacion" && (
        <div className="flex flex-col gap-2">
          <input aria-label={`Motivo de rechazo del perfil ${p.id}`} className={campo} value={motivo} onChange={(e) => setMotivo(e.target.value)} placeholder="Motivo (solo si se rechaza)" />
          <div className="flex gap-2">
            <button type="button" className={botonSecundario} onClick={() => decidir(true)} disabled={validar.isPending}>Validar perfil</button>
            <button type="button" className={botonSecundario} onClick={() => decidir(false)} disabled={validar.isPending || !motivo.trim()}>Rechazar</button>
          </div>
        </div>
      )}
      <Activacion p={p} />
      {validar.error != null && <p role="alert" className="text-[13px] font-bold text-status-alarm">■ {describeApiError(validar.error)}</p>}
    </li>
  );
}

/** Admin (F27): valida los perfiles profesionales y ve los certificados que vencen. */
export default function ValidacionPerfiles() {
  const { data, isLoading, error } = usePerfilesAdmin(true);
  return (
    <section className="flex flex-col gap-2 border-t border-line pt-3" data-testid="validacion-perfiles">
      <h3 className="text-[15px] font-bold">Validación de perfiles (administrador)</h3>
      {isLoading ? <p className="text-[13px] text-fg-muted">Cargando…</p>
        : error ? <p role="alert" className="text-[13px] text-status-alarm">■ {describeApiError(error)}</p>
        : !data?.perfiles.length ? <p className="text-[13px] text-fg-muted">No hay perfiles profesionales cargados.</p>
        : <ul className="flex flex-col gap-2">{data.perfiles.map((p) => <Fila key={p.id} p={p} />)}</ul>}
    </section>
  );
}
