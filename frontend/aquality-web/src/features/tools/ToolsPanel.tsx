// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import ModulePanel from "@/components/layout/ModulePanel";
import { field, primaryButton, secondaryButton, tag } from "@/features/signatures/styles";
import { can, useCurrentUser } from "@/hooks/useCurrentUser";
import {
  useAgentLedger,
  useToolsCatalog,
  useVerifyAgentLedger,
  type AgentLedgerEvent,
  type ToolDetail,
} from "@/hooks/useTools";
import { describeApiError } from "@/lib/api/errors";
import { fmtDateTime, fmtInt } from "@/lib/format";

const PAGE_SIZE = 20;

const MODE_LABELS: Record<string, string> = {
  "sincrona": "Síncrona",
  "tarea": "Tarea en segundo plano",
};

const SCOPE_LABELS: Record<string, string> = {
  "herramientas:leer": "Lectura (herramientas:leer)",
  "herramientas:calcular": "Cálculo (herramientas:calcular)",
};

const EVENT_LABELS: Record<string, string> = {
  "llamada_herramienta": "Llamada de herramienta",
  "error": "Error",
  "pregunta": "Pregunta",
  "respuesta": "Respuesta",
  "aprobacion": "Aprobación",
  "rechazo": "Rechazo",
};

function ToolCard({ tool }: { tool: ToolDetail }) {
  return (
    <li
      className="flex flex-col gap-2 rounded-lg border border-line bg-surface-elevated/40 p-3"
      data-testid={`tool-card-${tool.name}`}
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div className="flex flex-wrap items-baseline gap-2">
          <h4 className="font-mono text-[15px] font-bold text-fg">{tool.name}</h4>
          <span className="rounded border border-line px-1.5 py-0.5 font-mono text-[12px] text-fg-muted">
            v{tool.version}
          </span>
        </div>
        <div className="flex flex-wrap gap-1.5 text-[12px] text-fg-muted">
          <span className="rounded border border-line px-2 py-0.5">Nivel {tool.level}</span>
          <span className="rounded border border-line px-2 py-0.5">
            {MODE_LABELS[tool.mode] ?? tool.mode}
          </span>
          <span className="rounded border border-line px-2 py-0.5">
            {tool.read_only ? "Solo lectura" : "Requiere aprobación"}
          </span>
        </div>
      </div>

      <p className="text-[14px] font-medium text-fg">{tool.title}</p>
      <p className="text-[13px] text-fg-muted">{tool.description}</p>

      <dl className="grid grid-cols-1 gap-1 text-[13px] text-fg-muted sm:grid-cols-2">
        <div>
          <dt className="inline font-semibold text-fg">Alcance: </dt>
          <dd className="inline">{SCOPE_LABELS[tool.scope] ?? tool.scope}</dd>
        </div>
        <div>
          <dt className="inline font-semibold text-fg">Tope de salida: </dt>
          <dd className="inline">{fmtInt(tool.max_output_bytes)} bytes</dd>
        </div>
      </dl>

      <div className="flex flex-col gap-1.5 pt-1">
        <details className="rounded border border-line">
          <summary className="flex min-h-[44px] cursor-pointer items-center px-3 text-[13px] font-semibold text-fg">
            Esquema de entrada ({tool.name})
          </summary>
          <pre className="max-h-64 overflow-auto border-t border-line bg-surface p-3 font-mono text-[12px] text-fg-muted">
            {JSON.stringify(tool.input_schema, null, 2)}
          </pre>
        </details>
        <details className="rounded border border-line">
          <summary className="flex min-h-[44px] cursor-pointer items-center px-3 text-[13px] font-semibold text-fg">
            Esquema de salida ({tool.name})
          </summary>
          <pre className="max-h-64 overflow-auto border-t border-line bg-surface p-3 font-mono text-[12px] text-fg-muted">
            {JSON.stringify(tool.output_schema, null, 2)}
          </pre>
        </details>
      </div>
    </li>
  );
}

function LedgerRow({ event }: { event: AgentLedgerEvent }) {
  const duration = typeof event.detail?.duration_ms === "number" ? `${event.detail.duration_ms} ms` : "Sin datos";
  const errorCode = typeof event.detail?.error_code === "string" ? event.detail.error_code : null;
  return (
    <tr className="border-t border-line align-top text-[13px]">
      <td className="py-2 pr-3 font-mono text-fg">#{event.chain_position}</td>
      <td className="py-2 pr-3 whitespace-nowrap text-fg-muted">{fmtDateTime(event.created_at)}</td>
      <td className="py-2 pr-3 text-fg">
        <div className="font-mono">{event.tool_name ?? "Sin datos"}</div>
        <div className="text-[12px] text-fg-muted">{EVENT_LABELS[event.event_type] ?? event.event_type}</div>
      </td>
      <td className="py-2 pr-3 whitespace-nowrap">
        {event.is_error ? (
          <span className="font-semibold text-status-alarm">
            ■ Error{errorCode ? ` (${errorCode})` : ""}
          </span>
        ) : (
          <span className="text-fg">Correcto</span>
        )}
      </td>
      <td className="py-2 pr-3 font-mono text-[12px] text-fg-muted">{event.execution_id.slice(0, 8)}…</td>
      <td className="py-2 text-right whitespace-nowrap text-fg-muted">{duration}</td>
    </tr>
  );
}

/**
 * /tools (E2b, G-E2-08): deterministic tools catalog for admin and engineer,
 * plus immutable chained agent ledger and integrity verifier for admin only.
 */
export default function ToolsPanel() {
  const { data: user, isLoading: loadingUser } = useCurrentUser();
  const canViewCatalog = can(user, ["admin", "ingeniero"]);
  const isAdmin = can(user, ["admin"]);

  const [toolFilter, setToolFilter] = useState("");
  const [onlyErrors, setOnlyErrors] = useState(false);
  const [offset, setOffset] = useState(0);

  const catalog = useToolsCatalog(canViewCatalog);
  const ledger = useAgentLedger(isAdmin, {
    tool_name: toolFilter || undefined,
    is_error: onlyErrors ? true : undefined,
    limit: PAGE_SIZE,
    offset,
  });
  const verify = useVerifyAgentLedger();

  const totalEvents = ledger.data?.total ?? 0;
  const hasPrev = offset > 0;
  const hasNext = offset + PAGE_SIZE < totalEvents;

  return (
    <ModulePanel title="Herramientas MCP y registro" width={760}>
      <div
        className="flex h-full flex-col gap-5 overflow-y-auto pb-6 text-[15px] scrollbar-thin"
        data-testid="tools-panel"
      >
        {loadingUser ? (
          <p className="text-[13px] text-fg-muted">Verificando el rol…</p>
        ) : !canViewCatalog ? (
          <p className="text-[13px] text-fg-muted" data-testid="tools-no-permission">
            Solo los roles administrador e ingeniero pueden consultar el catálogo de herramientas.
          </p>
        ) : (
          <>
            <section className="flex flex-col gap-3" aria-labelledby="tools-catalog-heading">
              <div>
                <h3 id="tools-catalog-heading" className="text-[16px] font-bold text-fg">
                  Catálogo de herramientas deterministas
                </h3>
                <p className="text-[13px] text-fg-muted">
                  Herramientas de solo lectura y cálculo expuestas únicamente en la red interna por el servidor MCP.
                </p>
              </div>

              {catalog.isLoading ? (
                <p className="text-[13px] text-fg-muted">Cargando el catálogo de herramientas…</p>
              ) : catalog.error ? (
                <p role="alert" className="text-[13px] font-bold text-status-alarm">
                  ■ {describeApiError(catalog.error)}
                </p>
              ) : !catalog.data?.length ? (
                <p className="text-[13px] text-fg-muted">No hay herramientas registradas en el catálogo.</p>
              ) : (
                <ul className="flex flex-col gap-3" data-testid="tools-catalog-list">
                  {catalog.data.map((tool) => (
                    <ToolCard key={tool.name} tool={tool} />
                  ))}
                </ul>
              )}
            </section>

            {isAdmin && (
              <section
                className="flex flex-col gap-3 border-t border-line pt-4"
                aria-labelledby="agent-ledger-heading"
                data-testid="agent-ledger-section"
              >
                <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <h3 id="agent-ledger-heading" className="text-[16px] font-bold text-fg">
                      Registro encadenado de agentes
                    </h3>
                    <p className="text-[13px] text-fg-muted">
                      Eventos inmutables de su organización (solo huellas SHA-256, sin textos de preguntas ni datos personales).
                    </p>
                  </div>
                  <button
                    type="button"
                    className={`${primaryButton} min-h-[44px] shrink-0`}
                    onClick={() => verify.mutate()}
                    disabled={verify.isPending}
                    data-testid="verify-chain-button"
                  >
                    {verify.isPending ? "Verificando cadena…" : "Verificar cadena"}
                  </button>
                </div>

                {verify.error ? (
                  <p role="alert" className="rounded-lg border border-status-alarm p-3 text-[13px] font-bold text-status-alarm">
                    ■ {describeApiError(verify.error)}
                  </p>
                ) : null}

                {verify.data ? (
                  <div
                    role="status"
                    className={`rounded-lg border p-3 text-[13px] ${
                      verify.data.ok ? "border-line text-fg" : "border-status-alarm text-status-alarm"
                    }`}
                    data-testid="verify-chain-result"
                  >
                    {verify.data.ok ? (
                      <p className="font-semibold">
                        Cadena íntegra: {fmtInt(verify.data.rows)} eventos verificados
                        {verify.data.head_position !== null
                          ? ` · última posición #${verify.data.head_position}`
                          : " · sin eventos todavía"}
                        .
                      </p>
                    ) : (
                      <div className="flex flex-col gap-1">
                        <p className="font-bold">
                          ■ Se encontraron {fmtInt(verify.data.issues.length)} hallazgo(s) en la cadena:
                        </p>
                        <ul className="list-disc pl-5">
                          {verify.data.issues.map((issue, idx) => (
                            <li key={`${issue.chain_position ?? "none"}-${idx}`}>{issue.problem}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                    <p className="mt-1 text-[12px] text-fg-muted">
                      Verificado el {fmtDateTime(verify.data.verified_at)}.
                    </p>
                  </div>
                ) : null}

                <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
                  <div className="flex-1">
                    <label htmlFor="ledger-tool-filter" className={tag}>
                      Filtrar por herramienta
                    </label>
                    <select
                      id="ledger-tool-filter"
                      className={`${field} min-h-[44px]`}
                      value={toolFilter}
                      onChange={(e) => {
                        setToolFilter(e.target.value);
                        setOffset(0);
                      }}
                    >
                      <option value="">Todas las herramientas</option>
                      {(catalog.data ?? []).map((tool) => (
                        <option key={tool.name} value={tool.name}>
                          {tool.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <label className="flex min-h-[44px] cursor-pointer items-center gap-2 text-[13px] text-fg">
                    <input
                      type="checkbox"
                      checked={onlyErrors}
                      onChange={(e) => {
                        setOnlyErrors(e.target.checked);
                        setOffset(0);
                      }}
                    />
                    Solo errores
                  </label>
                </div>

                {ledger.isLoading ? (
                  <p className="text-[13px] text-fg-muted">Cargando eventos del registro…</p>
                ) : ledger.error ? (
                  <p role="alert" className="text-[13px] font-bold text-status-alarm">
                    ■ {describeApiError(ledger.error)}
                  </p>
                ) : !ledger.data?.items.length ? (
                  <p className="text-[13px] text-fg-muted" data-testid="agent-ledger-empty">
                    Todavía no hay eventos en el registro de agentes.
                  </p>
                ) : (
                  <>
                    <div className="overflow-x-auto rounded-lg border border-line">
                      <table className="w-full border-collapse text-left" aria-label="Eventos del registro de agentes">
                        <thead>
                          <tr className="bg-surface-elevated/60 text-[12px] font-semibold text-fg-muted">
                            <th scope="col" className="px-3 py-2">Pos.</th>
                            <th scope="col" className="px-3 py-2">Fecha</th>
                            <th scope="col" className="px-3 py-2">Herramienta / Evento</th>
                            <th scope="col" className="px-3 py-2">Estado</th>
                            <th scope="col" className="px-3 py-2">Ejecución</th>
                            <th scope="col" className="px-3 py-2 text-right">Duración</th>
                          </tr>
                        </thead>
                        <tbody className="px-3">
                          {ledger.data.items.map((ev) => (
                            <LedgerRow key={ev.id} event={ev} />
                          ))}
                        </tbody>
                      </table>
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-2 text-[13px] text-fg-muted">
                      <span>
                        Mostrando {fmtInt(offset + 1)}–{fmtInt(Math.min(offset + PAGE_SIZE, totalEvents))} de{" "}
                        {fmtInt(totalEvents)} eventos
                      </span>
                      <div className="flex gap-2">
                        <button
                          type="button"
                          className={`${secondaryButton} min-h-[44px]`}
                          disabled={!hasPrev}
                          onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                        >
                          Anterior
                        </button>
                        <button
                          type="button"
                          className={`${secondaryButton} min-h-[44px]`}
                          disabled={!hasNext}
                          onClick={() => setOffset(offset + PAGE_SIZE)}
                        >
                          Siguiente
                        </button>
                      </div>
                    </div>
                  </>
                )}
              </section>
            )}
          </>
        )}
      </div>
    </ModulePanel>
  );
}
