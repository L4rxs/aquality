// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import { toast } from "sonner";
import { describeApiError } from "@/lib/api/errors";
import { fmtDateTime } from "@/lib/format";
import {
  ESTADO_DOCUMENTO,
  TIPO_DOCUMENTO,
  descargarDocumento,
  useAnularDocumento,
  useDocumentos,
  useFirmarDocumento,
  type Documento,
} from "@/hooks/useSignatures";
import { botonPrimario, botonSecundario, campo, etiqueta } from "./styles";

const MARCA: Record<Documento["estado"], string> = { pendiente_firma: "▲ ", firmado: "", anulado: "■ " };

function Firmar({ doc, declaracion, puedeFirmar }: { doc: Documento; declaracion: string; puedeFirmar: boolean }) {
  const firmar = useFirmarDocumento();
  const [acepta, setAcepta] = useState(false);
  const [password, setPassword] = useState("");
  const enviar = (e: React.FormEvent) => {
    e.preventDefault();
    firmar.mutate({ id: doc.id, password, acepta_declaracion: acepta }, {
      onSuccess: () => { toast.success("Documento firmado. Quedó en la bitácora."); setPassword(""); },
    });
  };
  if (!puedeFirmar) return <p className="text-[13px] text-fg-muted">Para firmar necesita un perfil profesional validado y vigente.</p>;
  return (
    <form className="flex flex-col gap-2" onSubmit={enviar} aria-label={`Firmar documento ${doc.id}`}>
      <p className="text-[13px] text-fg-muted">Revise el PDF antes de firmar.</p>
      <label className="flex min-h-11 items-start gap-2 text-[13px]">
        <input type="checkbox" className="mt-1 h-5 w-5" checked={acepta} onChange={(e) => setAcepta(e.target.checked)} />
        <span><b>Declaración de responsabilidad:</b> {declaracion}</span>
      </label>
      <div>
        <label htmlFor={`clave-${doc.id}`} className={etiqueta}>Contraseña (reautenticación para firmar)</label>
        <input id={`clave-${doc.id}`} type="password" autoComplete="current-password" className={campo}
          value={password} onChange={(e) => setPassword(e.target.value)} />
      </div>
      {firmar.error != null && <p role="alert" className="rounded-md bg-status-alarm px-3 py-2 text-[13px] font-bold text-surface-base">■ {describeApiError(firmar.error)}</p>}
      <button type="submit" className={botonPrimario} disabled={!acepta || !password || firmar.isPending}>Firmar documento</button>
    </form>
  );
}

function Anular({ doc }: { doc: Documento }) {
  const anular = useAnularDocumento();
  const [motivo, setMotivo] = useState("");
  return (
    <div className="flex flex-col gap-2">
      <label htmlFor={`motivo-${doc.id}`} className={etiqueta}>Motivo de la anulación</label>
      <input id={`motivo-${doc.id}`} className={campo} value={motivo} onChange={(e) => setMotivo(e.target.value)} />
      {anular.error != null && <p role="alert" className="text-[13px] font-bold text-status-alarm">■ {describeApiError(anular.error)}</p>}
      <button type="button" className={botonSecundario} disabled={motivo.trim().length < 5 || anular.isPending}
        onClick={() => anular.mutate({ id: doc.id, motivo }, {
          onSuccess: (r) => toast.success(`Documento anulado. Lo reemplaza el documento n.º ${r.reemplazo.id}, pendiente de firma.`),
        })}>
        Anular y reemplazar
      </button>
    </div>
  );
}

function Fila({ doc, declaracion, puedeFirmar }: { doc: Documento; declaracion: string; puedeFirmar: boolean }) {
  return (
    <li className="flex flex-col gap-2 border-t border-line pt-2" data-testid={`documento-${doc.id}`}>
      <p className="text-[15px] font-semibold">{doc.titulo}</p>
      <p className="text-[13px]" data-testid="estado-documento">
        <b>{MARCA[doc.estado]}{ESTADO_DOCUMENTO[doc.estado]}</b> · {TIPO_DOCUMENTO[doc.tipo]} · <span className="font-mono" data-testid="id-visible">{doc.id_visible ?? `n.º ${doc.id}`}</span> · {fmtDateTime(doc.creado_en)}
      </p>
      {doc.reglas_version && (
        <p className="text-[13px] text-fg-muted">
          Reglas {doc.reglas_version}{doc.aval_reglas?.avalado ? " · avaladas" : doc.estado === "firmado" ? " · ▲ sin aval profesional" : ""}
        </p>
      )}
      {doc.firmante && (
        <p className="text-[13px]">Firmó {doc.firmante.nombre} · matrícula {doc.firmante.matricula} · {fmtDateTime(doc.firmado_en)}</p>
      )}
      {doc.huella_firma && <p className="break-all font-mono text-[12px] text-fg-muted" data-testid="huella-firma">{doc.huella_firma}</p>}
      {doc.motivo_anulacion && <p className="text-[13px]">Motivo: {doc.motivo_anulacion} · reemplazado por el n.º {doc.reemplazado_por}</p>}
      {doc.reemplaza_a && <p className="text-[13px] text-fg-muted">Reemplaza al documento n.º {doc.reemplaza_a}</p>}
      <button type="button" className={botonSecundario} onClick={() => descargarDocumento(doc.id).catch((e) => toast.error(describeApiError(e)))}>
        Descargar PDF
      </button>
      {doc.estado === "pendiente_firma" && <Firmar doc={doc} declaracion={declaracion} puedeFirmar={puedeFirmar} />}
      {doc.estado === "firmado" && <Anular doc={doc} />}
    </li>
  );
}

/** Documentos firmables (F27): pendientes de firma, firmados y anulados. */
export default function DocumentosFirma({ puedeFirmar }: { puedeFirmar: boolean }) {
  const { data, isLoading, error } = useDocumentos(true);
  return (
    <section className="flex flex-col gap-2 border-t border-line pt-3" data-testid="documentos-firma">
      <h3 className="text-[15px] font-bold">Documentos para firmar</h3>
      <p className="text-[13px] text-fg-muted">Un documento firmado no se modifica: para corregirlo se anula con motivo y se emite uno nuevo.</p>
      {isLoading ? <p className="text-[13px] text-fg-muted">Cargando…</p>
        : error ? <p role="alert" className="text-[13px] text-status-alarm">■ {describeApiError(error)}</p>
        : !data?.documentos.length ? <p className="text-[13px] text-fg-muted">No hay documentos firmables todavía.</p>
        : <ul className="flex flex-col gap-2">{data.documentos.map((d) => <Fila key={d.id} doc={d} declaracion={data.declaraciones?.[d.tipo] ?? data.declaracion} puedeFirmar={puedeFirmar} />)}</ul>}
    </section>
  );
}
