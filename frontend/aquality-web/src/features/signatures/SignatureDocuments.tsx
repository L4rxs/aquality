// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import { toast } from "sonner";
import { describeApiError } from "@/lib/api/errors";
import { fmtDateTime } from "@/lib/format";
import {
  DOCUMENT_STATUS,
  DOCUMENT_TYPE,
  downloadDocument,
  useVoidDocument,
  useDocuments,
  useSignDocument,
  type Document,
} from "@/hooks/useSignatures";
import { primaryButton, secondaryButton, field, tag } from "./styles";

const MARK: Record<Document["status"], string> = { pendiente_firma: "▲ ", firmado: "", anulado: "■ " };

function Sign({ doc, statement, canSign }: { doc: Document; statement: string; canSign: boolean }) {
  const sign = useSignDocument();
  const [accepts, setAccepts] = useState(false);
  const [password, setPassword] = useState("");
  const send = (e: React.FormEvent) => {
    e.preventDefault();
    sign.mutate({ id: doc.id, password, accepts_statement: accepts }, {
      onSuccess: () => { toast.success("Documento firmado. Quedó en la bitácora."); setPassword(""); },
    });
  };
  if (!canSign) return <p className="text-[13px] text-fg-muted">Para firmar necesita un perfil profesional validado y vigente.</p>;
  return (
    <form className="flex flex-col gap-2" onSubmit={send} aria-label={`Firmar documento ${doc.id}`}>
      <p className="text-[13px] text-fg-muted">Revise el PDF antes de firmar.</p>
      <label className="flex min-h-11 items-start gap-2 text-[13px]">
        <input type="checkbox" className="mt-1 h-5 w-5" checked={accepts} onChange={(e) => setAccepts(e.target.checked)} />
        <span><b>Declaración de responsabilidad:</b> {statement}</span>
      </label>
      <div>
        <label htmlFor={`clave-${doc.id}`} className={tag}>Contraseña (reautenticación para firmar)</label>
        <input id={`clave-${doc.id}`} type="password" autoComplete="current-password" className={field}
          value={password} onChange={(e) => setPassword(e.target.value)} />
      </div>
      {sign.error != null && <p role="alert" className="rounded-md bg-status-alarm px-3 py-2 text-[13px] font-bold text-surface-base">■ {describeApiError(sign.error)}</p>}
      <button type="submit" className={primaryButton} disabled={!accepts || !password || sign.isPending}>Firmar documento</button>
    </form>
  );
}

function Void({ doc }: { doc: Document }) {
  const voidDocument = useVoidDocument();
  const [reason, setReason] = useState("");
  return (
    <div className="flex flex-col gap-2">
      <label htmlFor={`motivo-${doc.id}`} className={tag}>Motivo de la anulación</label>
      <input id={`motivo-${doc.id}`} className={field} value={reason} onChange={(e) => setReason(e.target.value)} />
      {voidDocument.error != null && <p role="alert" className="text-[13px] font-bold text-status-alarm">■ {describeApiError(voidDocument.error)}</p>}
      <button type="button" className={secondaryButton} disabled={reason.trim().length < 5 || voidDocument.isPending}
        onClick={() => voidDocument.mutate({ id: doc.id, reason }, {
          onSuccess: (r) => toast.success(`Documento anulado. Lo reemplaza el documento n.º ${r.replacement.id}, pendiente de firma.`),
        })}>
        Anular y reemplazar
      </button>
    </div>
  );
}

function Row({ doc, statement, canSign }: { doc: Document; statement: string; canSign: boolean }) {
  return (
    <li className="flex flex-col gap-2 border-t border-line pt-2" data-testid={`documento-${doc.id}`}>
      <p className="text-[15px] font-semibold">{doc.title}</p>
      <p className="text-[13px]" data-testid="estado-documento">
        <b>{MARK[doc.status]}{DOCUMENT_STATUS[doc.status]}</b> · {DOCUMENT_TYPE[doc.type]} · <span className="font-mono" data-testid="id-visible">{doc.public_id ?? `n.º ${doc.id}`}</span> · {fmtDateTime(doc.created_at)}
      </p>
      {doc.rules_version && (
        <p className="text-[13px] text-fg-muted">
          Reglas {doc.rules_version}{doc.rule_endorsement?.is_endorsed ? " · avaladas" : doc.status === "firmado" ? " · ▲ sin aval profesional" : ""}
        </p>
      )}
      {doc.signer && (
        <p className="text-[13px]">Firmó {doc.signer.name} · matrícula {doc.signer.license_number} · {fmtDateTime(doc.signed_at)}</p>
      )}
      {doc.signature_hash && <p className="break-all font-mono text-[12px] text-fg-muted" data-testid="huella-firma">{doc.signature_hash}</p>}
      {doc.void_reason && <p className="text-[13px]">Motivo: {doc.void_reason} · reemplazado por el n.º {doc.replaced_by_id}</p>}
      {doc.replaces_id && <p className="text-[13px] text-fg-muted">Reemplaza al documento n.º {doc.replaces_id}</p>}
      <button type="button" className={secondaryButton} onClick={() => downloadDocument(doc.id).catch((e) => toast.error(describeApiError(e)))}>
        Descargar PDF
      </button>
      {doc.status === "pendiente_firma" && <Sign doc={doc} statement={statement} canSign={canSign} />}
      {doc.status === "firmado" && <Void doc={doc} />}
    </li>
  );
}

/** Documentos firmables (F27): pendientes de firma, firmados y anulados. */
export default function SignatureDocuments({ canSign }: { canSign: boolean }) {
  const { data, isLoading, error } = useDocuments(true);
  return (
    <section className="flex flex-col gap-2 border-t border-line pt-3" data-testid="documentos-firma">
      <h3 className="text-[15px] font-bold">Documentos para firmar</h3>
      <p className="text-[13px] text-fg-muted">Un documento firmado no se modifica: para corregirlo se anula con motivo y se emite uno nuevo.</p>
      {isLoading ? <p className="text-[13px] text-fg-muted">Cargando…</p>
        : error ? <p role="alert" className="text-[13px] text-status-alarm">■ {describeApiError(error)}</p>
        : !data?.documents.length ? <p className="text-[13px] text-fg-muted">No hay documentos firmables todavía.</p>
        : <ul className="flex flex-col gap-2">{data.documents.map((d) => <Row key={d.id} doc={d} statement={data.statements?.[d.type] ?? data.statement} canSign={canSign} />)}</ul>}
    </section>
  );
}
