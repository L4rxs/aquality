// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import RuleEndorsement, { EndorsementLine, historyText } from "./RuleEndorsement";
import { apiClient } from "@/lib/api/client";
import { createWrapper, errorHttp } from "@/test/utilities";

vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn(), post: vi.fn() } }));
vi.mock("@/hooks/useCurrentUser", () => ({ useCurrentUser: () => ({ data: { id: 1, role_name: "admin" } }) }));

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

describe("Revocación del aval (E0a)", () => {
  it("pide motivo y contraseña, y con la contraseña errada muestra el mensaje", async () => {
    vi.mocked(apiClient.get).mockResolvedValue({
      data: {
        ...base,
        endorsement: { is_endorsed: true, rules_version: base.rules_version, name: "Ingeniera Ficticia", license_number: "PRUEBA-1-FICT", date: "2026-12-05" },
        history: [{ id: 3, engineer_id: 9, rules_version: base.rules_version, name: "Ingeniera Ficticia", license_number: "PRUEBA-1-FICT", endorsed_at: null, is_current: true, endorses: true }],
      },
    });
    const post = vi.mocked(apiClient.post);
    post.mockRejectedValueOnce(errorHttp(403, "Contraseña incorrecta: no se registró la revocación del aval"));
    const { Wrapper } = createWrapper();
    render(<RuleEndorsement canEndorse={false} />, { wrapper: Wrapper });
    const button = await screen.findByRole<HTMLButtonElement>("button", { name: "Revocar aval" });
    fireEvent.change(screen.getByLabelText("Motivo de la revocación del aval"), { target: { value: "Motivo ficticio" } });
    expect(button.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Contraseña (reautenticación para revocar el aval)"), { target: { value: "errada" } });
    expect(button.disabled).toBe(false);
    fireEvent.click(button);
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("no se registró la revocación del aval"));
    expect(post).toHaveBeenCalledWith("/signatures/rules/endorsement/3/revoke", { reason: "Motivo ficticio", password: "errada" });
  });
});
