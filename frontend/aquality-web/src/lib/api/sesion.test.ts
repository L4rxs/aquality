// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// F10a (bloque 5): sesión de F2 — renovación única y compartida del acceso.
import { afterEach, describe, expect, it, vi } from "vitest";
import { apiClient, renovarSesion } from "./client";

afterEach(() => vi.restoreAllMocks());

describe("renovarSesion", () => {
  it("varias llamadas simultáneas comparten una sola petición de refresh", async () => {
    let resolver: (v: unknown) => void = () => undefined;
    const post = vi.spyOn(apiClient, "post").mockImplementation(() => new Promise((r) => (resolver = r)));
    const a = renovarSesion();
    const b = renovarSesion();
    expect(post).toHaveBeenCalledTimes(1);
    expect(post).toHaveBeenCalledWith("/auth/refresh", null, { _sinRenovar: true });
    resolver({ data: {} });
    await expect(Promise.all([a, b])).resolves.toEqual([true, true]);
  });

  it("si el refresh falla devuelve false sin lanzar", async () => {
    vi.spyOn(apiClient, "post").mockRejectedValue(new Error("401"));
    await expect(renovarSesion()).resolves.toBe(false);
  });
});
