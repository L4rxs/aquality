// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// F24c (D-M2-3): a 401 takes the user to the login only once, even if several report it.
import { afterEach, describe, expect, it, vi } from "vitest";
import { _restartNavigationToLogin, goToLogin } from "./client";

vi.mock("@/lib/config/runtime", () => ({ loadExecutionConfig: async () => ({ apiUrl: "http://api.prueba" }) }));

const original = window.location;

function simulateLocation(pathname: string, search = "") {
  const replace = vi.fn();
  Object.defineProperty(window, "location", { configurable: true, value: { pathname, search, replace } });
  return replace;
}

afterEach(() => {
  Object.defineProperty(window, "location", { configurable: true, value: original });
  _restartNavigationToLogin();
});

describe("goToLogin", () => {
  it("navega una sola vez con el destino en next", () => {
    const replace = simulateLocation("/overview", "?red=9");
    goToLogin();
    goToLogin();
    goToLogin();
    expect(replace).toHaveBeenCalledTimes(1);
    expect(replace).toHaveBeenCalledWith("/login?next=%2Foverview%3Fred%3D9");
  });

  it("no navega si ya está en el login", () => {
    const replace = simulateLocation("/login", "?next=%2Fmapa");
    goToLogin();
    expect(replace).not.toHaveBeenCalled();
  });
});
