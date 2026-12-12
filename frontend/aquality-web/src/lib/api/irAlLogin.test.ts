// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// F24c (D-M2-3): un 401 lleva al login una sola vez, aunque avisen varios.
import { afterEach, describe, expect, it, vi } from "vitest";
import { _reiniciarNavegacionAlLogin, irAlLogin } from "./client";

vi.mock("@/lib/config/runtime", () => ({ cargarConfigEjecucion: async () => ({ apiUrl: "http://api.prueba" }) }));

const original = window.location;

function simularUbicacion(pathname: string, search = "") {
  const replace = vi.fn();
  Object.defineProperty(window, "location", { configurable: true, value: { pathname, search, replace } });
  return replace;
}

afterEach(() => {
  Object.defineProperty(window, "location", { configurable: true, value: original });
  _reiniciarNavegacionAlLogin();
});

describe("irAlLogin", () => {
  it("navega una sola vez con el destino en next", () => {
    const replace = simularUbicacion("/overview", "?red=9");
    irAlLogin();
    irAlLogin();
    irAlLogin();
    expect(replace).toHaveBeenCalledTimes(1);
    expect(replace).toHaveBeenCalledWith("/login?next=%2Foverview%3Fred%3D9");
  });

  it("no navega si ya está en el login", () => {
    const replace = simularUbicacion("/login", "?next=%2Fmapa");
    irAlLogin();
    expect(replace).not.toHaveBeenCalled();
  });
});
