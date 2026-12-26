// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { describe, expect, it } from "vitest";
import { passwordProblem } from "./UsersPanel";

describe("passwordProblem (F27b)", () => {
  it("vacía no muestra error todavía", () => {
    expect(passwordProblem("", "ana", 10)).toBeNull();
  });
  it("exige el largo mínimo que dice el backend", () => {
    expect(passwordProblem("corta", "ana", 10)).toContain("al menos 10");
  });
  it("no puede contener el nombre de usuario", () => {
    expect(passwordProblem("Ana-ficticia-2026", "ana", 10)).toContain("nombre de usuario");
  });
  it("una contraseña larga y distinta pasa", () => {
    expect(passwordProblem("Temporal-Ficticia-9", "ana", 10)).toBeNull();
  });
});
