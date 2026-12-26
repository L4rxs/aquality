// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import { toast } from "sonner";
import { describeApiError } from "@/lib/api/errors";
import { ESTADO_PERFIL, useGuardarPerfil, useMiPerfil, type MiPerfil, type PerfilProfesional } from "@/hooks/useSignatures";
import { botonPrimario, campo, etiqueta } from "./styles";

/** Aviso con doble codificación (DESIGN.md): ■ alarma, ▲ advertencia. */
export function AvisoVigencia({ perfil }: { perfil: PerfilProfesional }) {
  if (!perfil.aviso) return null;
  const vencido = perfil.vigencia === "vencido" || perfil.vigencia === "sin_certificado";
  return (
    <p role="alert" data-testid="aviso-vigencia"
      className={vencido ? "rounded-md bg-status-alarm px-3 py-2 text-[13px] font-bold text-surface-base" : "text-[13px] font-semibold text-status-warning"}>
      {vencido ? "■ " : "▲ "}{perfil.aviso}
    </p>
  );
}

const VACIO = { nombre_completo: "", profesion: "Ingeniero(a) civil", matricula: "", matricula_expedida: "", certificado_expedido: "", certificado_vence: "" };

/**
 * Perfil profesional (F27): matrícula COPNIA, certificado de vigencia y firma
 * escaneada. Datos personales (Ley 1581): el titular acepta la finalidad antes
 * de guardar; cualquier cambio vuelve a requerir la validación de un admin.
 */
export default function PerfilProfesionalForm() {
  const { data, isLoading, error } = useMiPerfil();
  if (isLoading) return <p className="text-[13px] text-fg-muted">Cargando el perfil…</p>;
  if (error || !data) return <p role="alert" className="text-[13px] text-status-alarm">■ {describeApiError(error)}</p>;
  // La clave reinicia el formulario con los datos guardados cada vez que el perfil cambia
  return <Formulario key={`${data.perfil?.id ?? "nuevo"}-${data.perfil?.estado ?? ""}-${data.perfil?.matricula ?? ""}`} data={data} />;
}

function Formulario({ data }: { data: MiPerfil }) {
  const p = data.perfil;
  const guardar = useGuardarPerfil();
  const [f, setF] = useState(() =>
    p
      ? {
          nombre_completo: p.nombre_completo, profesion: p.profesion, matricula: p.matricula,
          matricula_expedida: p.matricula_expedida, certificado_expedido: p.certificado_expedido ?? "",
          certificado_vence: p.certificado_vence ?? "",
        }
      : VACIO,
  );
  const [certificado, setCertificado] = useState<File | null>(null);
  const [firma, setFirma] = useState<File | null>(null);
  const [acepto, setAcepto] = useState(false);

  const enviar = (e: React.FormEvent) => {
    e.preventDefault();
    const fd = new FormData();
    for (const [k, v] of Object.entries(f)) if (v.trim()) fd.append(k, v.trim());
    fd.append("acepto_tratamiento", acepto ? "true" : "false");
    if (certificado) fd.append("certificado", certificado);
    if (firma) fd.append("firma", firma);
    guardar.mutate(fd, {
      onSuccess: () => {
        toast.success("Perfil guardado: queda pendiente de validación por un administrador.");
        setCertificado(null);
        setFirma(null);
        setAcepto(false);
      },
    });
  };
  const set = (k: keyof typeof VACIO) => (e: React.ChangeEvent<HTMLInputElement>) => setF((x) => ({ ...x, [k]: e.target.value }));

  return (
    <section className="flex flex-col gap-3" data-testid="perfil-profesional">
      <h3 className="text-[15px] font-bold">Perfil profesional</h3>
      {p && (
        <div className="flex flex-col gap-1 text-[13px]" data-testid="estado-perfil">
          <p>
            Estado: <b>{p.estado === "rechazado" ? "■ " : p.estado === "pendiente_validacion" ? "▲ " : ""}{ESTADO_PERFIL[p.estado]}</b>
            {p.motivo_rechazo ? ` · Motivo: ${p.motivo_rechazo}` : ""}
          </p>
          <p>{p.puede_firmar ? "Puede firmar dictámenes y reportes." : p.motivo_no_firma}</p>
          <AvisoVigencia perfil={p} />
        </div>
      )}
      <form className="flex flex-col gap-2" onSubmit={enviar}>
        <div><label htmlFor="pp-nombre" className={etiqueta}>Nombre completo</label>
          <input id="pp-nombre" className={campo} value={f.nombre_completo} onChange={set("nombre_completo")} required /></div>
        <div><label htmlFor="pp-profesion" className={etiqueta}>Profesión</label>
          <input id="pp-profesion" className={campo} value={f.profesion} onChange={set("profesion")} required /></div>
        <div className="grid grid-cols-2 gap-2">
          <div><label htmlFor="pp-matricula" className={etiqueta}>Matrícula profesional (COPNIA)</label>
            <input id="pp-matricula" className={campo} value={f.matricula} onChange={set("matricula")} required /></div>
          <div><label htmlFor="pp-matricula-exp" className={etiqueta}>Expedición de la matrícula</label>
            <input id="pp-matricula-exp" type="date" className={campo} value={f.matricula_expedida} onChange={set("matricula_expedida")} required /></div>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <div><label htmlFor="pp-cert-exp" className={etiqueta}>Expedición del certificado de vigencia</label>
            <input id="pp-cert-exp" type="date" className={campo} value={f.certificado_expedido} onChange={set("certificado_expedido")} /></div>
          <div><label htmlFor="pp-cert-vence" className={etiqueta}>Vencimiento del certificado</label>
            <input id="pp-cert-vence" type="date" className={campo} value={f.certificado_vence} onChange={set("certificado_vence")} /></div>
        </div>
        <div><label htmlFor="pp-certificado" className={etiqueta}>Certificado de vigencia (PDF){p?.tiene_certificado ? " · ya cargado" : ""}</label>
          <input id="pp-certificado" type="file" accept="application/pdf" className={`${campo} pt-2`} onChange={(e) => setCertificado(e.target.files?.[0] ?? null)} /></div>
        <div><label htmlFor="pp-firma" className={etiqueta}>Firma manuscrita escaneada (PNG o JPEG){p?.tiene_firma ? " · ya cargada" : ""}</label>
          <input id="pp-firma" type="file" accept="image/png,image/jpeg" className={`${campo} pt-2`} onChange={(e) => setFirma(e.target.files?.[0] ?? null)} /></div>
        <p className="text-[13px] text-fg-muted">
          La vigencia de la matrícula puede consultarse en el COPNIA (copnia.gov.co); Aquality no la consulta automáticamente.
        </p>
        <details className="text-[13px]">
          <summary className="cursor-pointer font-semibold">Finalidad y tratamiento de datos (Ley 1581 de 2012)</summary>
          <p className="mt-1 text-fg-muted" data-testid="finalidad">{data.finalidad}</p>
        </details>
        <label className="flex min-h-11 items-center gap-2 text-[13px]">
          <input id="pp-acepto" type="checkbox" className="h-5 w-5" checked={acepto} onChange={(e) => setAcepto(e.target.checked)} />
          Acepto la finalidad y el tratamiento de mis datos personales descritos arriba.
        </label>
        {guardar.error != null && <p role="alert" className="rounded-md bg-status-alarm px-3 py-2 text-[13px] font-bold text-surface-base">■ {describeApiError(guardar.error)}</p>}
        <button type="submit" className={botonPrimario} disabled={guardar.isPending || !acepto}>Guardar perfil profesional</button>
      </form>
    </section>
  );
}
