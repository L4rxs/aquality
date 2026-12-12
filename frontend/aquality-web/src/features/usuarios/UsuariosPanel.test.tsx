// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { describe, expect, it } from "vitest";
import { problemaPassword } from "./UsuariosPanel";

describe("problemaPassword (F27b)", () => {
  it("vacía no muestra error todavía", () => {
    expect(problemaPassword("", "ana", 10)).toBeNull();
  });
  it("exige el largo mínimo que dice el backend", () => {
    expect(problemaPassword("corta", "ana", 10)).toContain("al menos 10");
  });
  it("no puede contener el nombre de usuario", () => {
    expect(problemaPassword("Ana-ficticia-2026", "ana", 10)).toContain("nombre de usuario");
  });
  it("una contraseña larga y distinta pasa", () => {
    expect(problemaPassword("Temporal-Ficticia-9", "ana", 10)).toBeNull();
  });
});
