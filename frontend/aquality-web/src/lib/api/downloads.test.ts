// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// F11: las descargas usan el nombre del servidor, con el identificador visible no secuencial.
import { describe, expect, it } from "vitest";
import { nombreDeDescarga } from "./downloads";

describe("nombreDeDescarga", () => {
  it("toma el nombre del Content-Disposition", () => {
    expect(nombreDeDescarga('attachment; filename="dictamen_AUD-1A2B3C4D5E6F.pdf"', "x.pdf")).toBe(
      "dictamen_AUD-1A2B3C4D5E6F.pdf",
    );
    expect(nombreDeDescarga("attachment; filename=reporte_REP-ABC.pdf", "x.pdf")).toBe("reporte_REP-ABC.pdf");
  });

  it("usa el respaldo si no hay encabezado o nombre", () => {
    expect(nombreDeDescarga(undefined, "dictamen_auditoria_7.pdf")).toBe("dictamen_auditoria_7.pdf");
    expect(nombreDeDescarga("attachment", "r.pdf")).toBe("r.pdf");
  });

  it("nunca devuelve una ruta", () => {
    expect(nombreDeDescarga('attachment; filename="../../etc/passwd"', "r.pdf")).toBe("passwd");
    expect(nombreDeDescarga('attachment; filename=".."', "r.pdf")).toBe("r.pdf");
  });
});
