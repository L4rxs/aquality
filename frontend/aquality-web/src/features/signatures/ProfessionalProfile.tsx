// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import { toast } from "sonner";
import { describeApiError } from "@/lib/api/errors";
import { PROFILE_STATUS, useSaveProfile, useMyProfile, type MyProfile, type ProfessionalProfile } from "@/hooks/useSignatures";
import { primaryButton, field, tag } from "./styles";

/** Aviso con doble codificación (DESIGN.md): ■ alarma, ▲ advertencia. */
export function ValidityNotice({ profile }: { profile: ProfessionalProfile }) {
  if (!profile.notice) return null;
  const expired = profile.validity === "vencido" || profile.validity === "sin_certificado";
  return (
    <p role="alert" data-testid="aviso-vigencia"
      className={expired ? "rounded-md bg-status-alarm px-3 py-2 text-[13px] font-bold text-surface-base" : "text-[13px] font-semibold text-status-warning"}>
      {expired ? "■ " : "▲ "}{profile.notice}
    </p>
  );
}

const EMPTY = { full_name: "", profession: "Ingeniero(a) civil", license_number: "", license_issued_on: "", certificate_issued_on: "", certificate_expires_on: "" };

/**
 * Perfil profesional (F27): matrícula COPNIA, certificado de vigencia y firma
 * escaneada. Datos personales (Ley 1581): el titular acepta la finalidad antes
 * de guardar; cualquier cambio vuelve a requerir la validación de un admin.
 */
export default function ProfessionalProfileForm() {
  const { data, isLoading, error } = useMyProfile();
  if (isLoading) return <p className="text-[13px] text-fg-muted">Cargando el perfil…</p>;
  if (error || !data) return <p role="alert" className="text-[13px] text-status-alarm">■ {describeApiError(error)}</p>;
  // La clave reinicia el formulario con los datos guardados cada vez que el perfil cambia
  return <Form key={`${data.profile?.id ?? "nuevo"}-${data.profile?.status ?? ""}-${data.profile?.license_number ?? ""}`} data={data} />;
}

function Form({ data }: { data: MyProfile }) {
  const p = data.profile;
  const save = useSaveProfile();
  const [f, setF] = useState(() =>
    p
      ? {
          full_name: p.full_name, profession: p.profession, license_number: p.license_number,
          license_issued_on: p.license_issued_on, certificate_issued_on: p.certificate_issued_on ?? "",
          certificate_expires_on: p.certificate_expires_on ?? "",
        }
      : EMPTY,
  );
  const [certificate, setCertificate] = useState<File | null>(null);
  const [signature, setSignature] = useState<File | null>(null);
  const [accepted, setAccepted] = useState(false);

  const send = (e: React.FormEvent) => {
    e.preventDefault();
    const fd = new FormData();
    for (const [k, v] of Object.entries(f)) if (v.trim()) fd.append(k, v.trim());
    fd.append("accepts_data_processing", accepted ? "true" : "false");
    if (certificate) fd.append("certificate", certificate);
    if (signature) fd.append("signature", signature);
    save.mutate(fd, {
      onSuccess: () => {
        toast.success("Perfil guardado: queda pendiente de validación por un administrador.");
        setCertificate(null);
        setSignature(null);
        setAccepted(false);
      },
    });
  };
  const set = (k: keyof typeof EMPTY) => (e: React.ChangeEvent<HTMLInputElement>) => setF((x) => ({ ...x, [k]: e.target.value }));

  return (
    <section className="flex flex-col gap-3" data-testid="perfil-profesional">
      <h3 className="text-[15px] font-bold">Perfil profesional</h3>
      {p && (
        <div className="flex flex-col gap-1 text-[13px]" data-testid="estado-perfil">
          <p>
            Estado: <b>{p.status === "rechazado" ? "■ " : p.status === "pendiente_validacion" ? "▲ " : ""}{PROFILE_STATUS[p.status]}</b>
            {p.rejection_reason ? ` · Motivo: ${p.rejection_reason}` : ""}
          </p>
          <p>{p.can_sign ? "Puede firmar dictámenes y reportes." : p.not_signing_reason}</p>
          <ValidityNotice profile={p} />
        </div>
      )}
      <form className="flex flex-col gap-2" onSubmit={send}>
        <div><label htmlFor="pp-nombre" className={tag}>Nombre completo</label>
          <input id="pp-nombre" className={field} value={f.full_name} onChange={set("full_name")} required /></div>
        <div><label htmlFor="pp-profesion" className={tag}>Profesión</label>
          <input id="pp-profesion" className={field} value={f.profession} onChange={set("profession")} required /></div>
        <div className="grid grid-cols-2 gap-2">
          <div><label htmlFor="pp-matricula" className={tag}>Matrícula profesional (COPNIA)</label>
            <input id="pp-matricula" className={field} value={f.license_number} onChange={set("license_number")} required /></div>
          <div><label htmlFor="pp-matricula-exp" className={tag}>Expedición de la matrícula</label>
            <input id="pp-matricula-exp" type="date" className={field} value={f.license_issued_on} onChange={set("license_issued_on")} required /></div>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <div><label htmlFor="pp-cert-exp" className={tag}>Expedición del certificado de vigencia</label>
            <input id="pp-cert-exp" type="date" className={field} value={f.certificate_issued_on} onChange={set("certificate_issued_on")} /></div>
          <div><label htmlFor="pp-cert-vence" className={tag}>Vencimiento del certificado</label>
            <input id="pp-cert-vence" type="date" className={field} value={f.certificate_expires_on} onChange={set("certificate_expires_on")} /></div>
        </div>
        <div><label htmlFor="pp-certificado" className={tag}>Certificado de vigencia (PDF){p?.has_certificate ? " · ya cargado" : ""}</label>
          <input id="pp-certificado" type="file" accept="application/pdf" className={`${field} pt-2`} onChange={(e) => setCertificate(e.target.files?.[0] ?? null)} /></div>
        <div><label htmlFor="pp-firma" className={tag}>Firma manuscrita escaneada (PNG o JPEG){p?.has_signature ? " · ya cargada" : ""}</label>
          <input id="pp-firma" type="file" accept="image/png,image/jpeg" className={`${field} pt-2`} onChange={(e) => setSignature(e.target.files?.[0] ?? null)} /></div>
        <p className="text-[13px] text-fg-muted">
          La vigencia de la matrícula puede consultarse en el COPNIA (copnia.gov.co); Aquality no la consulta automáticamente.
        </p>
        <details className="text-[13px]">
          <summary className="cursor-pointer font-semibold">Finalidad y tratamiento de datos (Ley 1581 de 2012)</summary>
          <p className="mt-1 text-fg-muted" data-testid="finalidad">{data.purpose}</p>
        </details>
        <label className="flex min-h-11 items-center gap-2 text-[13px]">
          <input id="pp-acepto" type="checkbox" className="h-5 w-5" checked={accepted} onChange={(e) => setAccepted(e.target.checked)} />
          Acepto la finalidad y el tratamiento de mis datos personales descritos arriba.
        </label>
        {save.error != null && <p role="alert" className="rounded-md bg-status-alarm px-3 py-2 text-[13px] font-bold text-surface-base">■ {describeApiError(save.error)}</p>}
        <button type="submit" className={primaryButton} disabled={save.isPending || !accepted}>Guardar perfil profesional</button>
      </form>
    </section>
  );
}
