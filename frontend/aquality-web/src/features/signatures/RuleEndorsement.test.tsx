// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { EndorsementLine, historyText } from "./RuleEndorsement";

afterEach(cleanup);

const base = { rules_version: "R-0123456789ab", statement: "Declaro…", history: [] };

describe("EndorsementLine (F27)", () => {
  it("sin aval avisa con ▲ que las reglas no tienen aval profesional", () => {
    render(<EndorsementLine status={{ ...base, endorsement: { is_endorsed: false, rules_version: base.rules_version } }} />);
    const t = screen.getByTestId("estado-aval-reglas").textContent ?? "";
    expect(t).toContain("▲ Reglas sin aval profesional");
    expect(t).toContain("R-0123456789ab");
  });

  it("con aval nombra al ingeniero, su matrícula y la fecha (datos ficticios)", () => {
    render(
      <EndorsementLine
        status={{
          ...base,
          endorsement: { is_endorsed: true, rules_version: base.rules_version, endorsement_id: 1, name: "Ingeniera Ficticia", license_number: "PRUEBA-1-FICT", date: "2026-12-05" },
        }}
      />,
    );
    const t = screen.getByTestId("estado-aval-reglas").textContent ?? "";
    expect(t).toContain("avalado por Ingeniera Ficticia (matrícula PRUEBA-1-FICT) el 2026-12-05");
    expect(t).not.toContain("sin aval");
  });
});

describe("historyText (F27b)", () => {
  const h = { id: 1, rules_version: "R-0123456789ab", name: "Ingeniera Ficticia", license_number: "PRUEBA-1-FICT", endorsed_at: null, is_current: true };
  it("un aval revocado dice el motivo", () => {
    expect(historyText({ ...h, revoked_at: "2026-12-06T10:00:00Z", revocation_reason: "Revisión del art. 71", endorses: false })).toBe(" · revocado: Revisión del art. 71");
  });
  it("un aval de un perfil desactivado ya no avala", () => {
    expect(historyText({ ...h, endorses: false, not_endorsing_reason: "perfil desactivado" })).toBe(" · ya no avala (perfil desactivado)");
  });
  it("vigente o de una versión anterior", () => {
    expect(historyText({ ...h, endorses: true })).toBe(" · vigente");
    expect(historyText({ ...h, endorses: true, is_current: false })).toBe(" · versión anterior");
  });
});
