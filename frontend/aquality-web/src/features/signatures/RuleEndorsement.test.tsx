// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { LineaAval, textoHistorial } from "./RuleEndorsement";

afterEach(cleanup);

const base = { reglas_version: "R-0123456789ab", declaracion: "Declaro…", historial: [] };

describe("LineaAval (F27)", () => {
  it("sin aval avisa con ▲ que las reglas no tienen aval profesional", () => {
    render(<LineaAval estado={{ ...base, aval: { avalado: false, reglas_version: base.reglas_version } }} />);
    const t = screen.getByTestId("estado-aval-reglas").textContent ?? "";
    expect(t).toContain("▲ Reglas sin aval profesional");
    expect(t).toContain("R-0123456789ab");
  });

  it("con aval nombra al ingeniero, su matrícula y la fecha (datos ficticios)", () => {
    render(
      <LineaAval
        estado={{
          ...base,
          aval: { avalado: true, reglas_version: base.reglas_version, aval_id: 1, nombre: "Ingeniera Ficticia", matricula: "PRUEBA-1-FICT", fecha: "2026-12-05" },
        }}
      />,
    );
    const t = screen.getByTestId("estado-aval-reglas").textContent ?? "";
    expect(t).toContain("avalado por Ingeniera Ficticia (matrícula PRUEBA-1-FICT) el 2026-12-05");
    expect(t).not.toContain("sin aval");
  });
});

describe("textoHistorial (F27b)", () => {
  const h = { id: 1, reglas_version: "R-0123456789ab", nombre: "Ingeniera Ficticia", matricula: "PRUEBA-1-FICT", avalado_en: null, vigente: true };
  it("un aval revocado dice el motivo", () => {
    expect(textoHistorial({ ...h, revocado_en: "2026-12-06T10:00:00Z", motivo_revocacion: "Revisión del art. 71", avala: false })).toBe(" · revocado: Revisión del art. 71");
  });
  it("un aval de un perfil desactivado ya no avala", () => {
    expect(textoHistorial({ ...h, avala: false, motivo_no_avala: "perfil desactivado" })).toBe(" · ya no avala (perfil desactivado)");
  });
  it("vigente o de una versión anterior", () => {
    expect(textoHistorial({ ...h, avala: true })).toBe(" · vigente");
    expect(textoHistorial({ ...h, avala: true, vigente: false })).toBe(" · versión anterior");
  });
});
