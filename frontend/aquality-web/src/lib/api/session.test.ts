// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// F10a (bloque 5): sesión de F2 — renovación única y compartida del acceso.
import { afterEach, describe, expect, it, vi } from "vitest";
import { renewSession } from "./client";

vi.mock("@/lib/config/runtime", () => ({ loadExecutionConfig: async () => ({ apiUrl: "http://api.prueba" }) }));

afterEach(() => vi.unstubAllGlobals());

describe("renewSession", () => {
  it("varias llamadas simultáneas comparten una sola petición de refresh", async () => {
    let resolver: (v: Response) => void = () => undefined;
    const fakeFetch = vi.fn(() => new Promise<Response>((r) => (resolver = r)));
    vi.stubGlobal("fetch", fakeFetch);
    const a = renewSession();
    const b = renewSession();
    await vi.waitFor(() => expect(fakeFetch).toHaveBeenCalledTimes(1));
    resolver(new Response(null, { status: 200 }));
    await expect(Promise.all([a, b])).resolves.toEqual([true, true]);
    expect(fakeFetch).toHaveBeenCalledTimes(1);
  });

  it("usa keepalive con credenciales: una navegación no aborta la rotación del refresh (F24b)", async () => {
    const fakeFetch = vi.fn<typeof fetch>(async () => new Response(null, { status: 200 }));
    vi.stubGlobal("fetch", fakeFetch);
    await expect(renewSession()).resolves.toBe(true);
    expect(fakeFetch).toHaveBeenCalledWith("http://api.prueba/api/v1/auth/refresh", {
      method: "POST",
      credentials: "include",
      keepalive: true,
    });
  });

  it("si el refresh responde 401 o falla la red devuelve false sin lanzar", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(null, { status: 401 })));
    await expect(renewSession()).resolves.toBe(false);
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("sin red"); }));
    await expect(renewSession()).resolves.toBe(false);
  });
});
