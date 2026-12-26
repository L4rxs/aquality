// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// F11: the downloads use the name from the server, with the non-sequential visible identifier.
import { describe, expect, it } from "vitest";
import { downloadName } from "./downloads";

describe("downloadName", () => {
  it("toma el nombre del Content-Disposition", () => {
    expect(downloadName('attachment; filename="dictamen_AUD-1A2B3C4D5E6F.pdf"', "x.pdf")).toBe(
      "dictamen_AUD-1A2B3C4D5E6F.pdf",
    );
    expect(downloadName("attachment; filename=reporte_REP-ABC.pdf", "x.pdf")).toBe("reporte_REP-ABC.pdf");
  });

  it("usa el respaldo si no hay encabezado o nombre", () => {
    expect(downloadName(undefined, "dictamen_auditoria_7.pdf")).toBe("dictamen_auditoria_7.pdf");
    expect(downloadName("attachment", "r.pdf")).toBe("r.pdf");
  });

  it("nunca devuelve una ruta", () => {
    expect(downloadName('attachment; filename="../../etc/passwd"', "r.pdf")).toBe("passwd");
    expect(downloadName('attachment; filename=".."', "r.pdf")).toBe("r.pdf");
  });
});
