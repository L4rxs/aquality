// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ServiceAccounts from "./ServiceAccounts";
import { apiClient } from "@/lib/api/client";
import { createWrapper, errorHttp } from "@/test/utilities";

vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn(), post: vi.fn() } }));
const get = vi.mocked(apiClient.get);
const post = vi.mocked(apiClient.post);

const KEY = `aqs_${"x".repeat(43)}`;
const ACCOUNT = {
  id: 7, name: "SCADA de la planta", scopes: ["telemetria:escribir"], token_prefix: "aqs_xxxxxxxx", status: "vigente",
  created_at: "2026-12-27T15:00:00Z", created_by: "ana", expires_at: null, last_used_at: null,
  revoked_at: null, revoked_by: null, revocation_reason: null,
};

const type = (label: RegExp, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });

function open(accounts: unknown[] = []) {
  get.mockResolvedValue({ data: { accounts } });
  const { queryClient, Wrapper } = createWrapper();
  render(<Wrapper><ServiceAccounts /></Wrapper>);
  return queryClient;
}

describe("ServiceAccounts (E0c)", () => {
  beforeEach(() => vi.clearAllMocks());
  afterEach(cleanup);

  it("dice que no hay claves cuando la lista está vacía", async () => {
    open();
    expect(await screen.findByText("Todavía no hay claves creadas.")).toBeTruthy();
  });

  it("muestra la clave una sola vez y no la deja en la memoria de la aplicación", async () => {
    const queryClient = open();
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    post.mockResolvedValue({ data: { ...ACCOUNT, token: KEY } });
    const button = screen.getByRole<HTMLButtonElement>("button", { name: "Crear clave" });
    expect(button.disabled).toBe(true);
    type(/Sistema que va a usar/, "SCADA de la planta");
    type(/Contraseña/, "clave-ficticia");
    fireEvent.click(button);

    const shown = await screen.findByLabelText<HTMLInputElement>("Clave");
    expect(shown.value).toBe(KEY);
    expect(shown.readOnly).toBe(true);
    expect(screen.getByText(/No se volverá a mostrar/)).toBeTruthy();
    const [url, body] = post.mock.calls[0] as [string, { scopes: string[]; expires_at: string }];
    expect(url).toBe("/service-accounts");
    expect(body.scopes).toEqual(["telemetria:escribir"]);
    const days = (Date.parse(body.expires_at) - Date.now()) / 86_400_000;
    expect(Math.round(days)).toBe(365);

    fireEvent.click(screen.getByRole("button", { name: "Copiar la clave" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(KEY));
    fireEvent.click(screen.getByRole("button", { name: "Ya la guardé" }));
    expect(screen.queryByDisplayValue(KEY)).toBeNull();
    expect(screen.getByLabelText<HTMLInputElement>(/Contraseña/).value).toBe("");
    const kept = JSON.stringify([
      queryClient.getQueryCache().getAll().map((q) => q.state),
      queryClient.getMutationCache().getAll().map((m) => m.state),
      { ...localStorage }, { ...sessionStorage },
    ]);
    expect(kept).not.toContain(KEY);
    expect(kept).not.toContain("clave-ficticia");
  });

  it("con la contraseña equivocada conserva el nombre y muestra el mensaje de la API", async () => {
    open();
    post.mockRejectedValue(errorHttp(403, "Contraseña incorrecta: no se registró la cuenta de servicio"));
    type(/Sistema que va a usar/, "SCADA de la planta");
    type(/Contraseña/, "otra");
    fireEvent.click(screen.getByRole("button", { name: "Crear clave" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Contraseña incorrecta");
    expect(screen.getByLabelText<HTMLInputElement>(/Sistema que va a usar/).value).toBe("SCADA de la planta");
  });

  it("revoca con motivo y contraseña", async () => {
    open([ACCOUNT]);
    post.mockResolvedValue({ data: { ...ACCOUNT, status: "revocada" } });
    fireEvent.click(await screen.findByRole("button", { name: "Revocar la clave de SCADA de la planta" }));
    const form = within(screen.getByRole("form", { name: /Revocar la clave/ }));
    const confirm = form.getByRole<HTMLButtonElement>("button", { name: "Revocar definitivamente" });
    fireEvent.change(form.getByLabelText(/Motivo/), { target: { value: " no " } });
    fireEvent.change(form.getByLabelText(/Contraseña/), { target: { value: "clave-ficticia" } });
    expect(confirm.disabled).toBe(true);
    fireEvent.change(form.getByLabelText(/Motivo/), { target: { value: "Cambio de proveedor" } });
    fireEvent.click(confirm);
    await waitFor(() => expect(post).toHaveBeenCalledWith("/service-accounts/7/revocation", {
      reason: "Cambio de proveedor", password: "clave-ficticia",
    }));
  });

  it("una clave revocada dice quién, cuándo y por qué, y no ofrece revocar", async () => {
    open([{ ...ACCOUNT, status: "revocada", revoked_at: "2026-12-28T15:00:00Z", revoked_by: "luis", revocation_reason: "Equipo retirado" }]);
    expect(await screen.findByText(/por luis: Equipo retirado/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Revocar la clave/ })).toBeNull();
  });
});
