// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import ts from "typescript";
import { describe, expect, it } from "vitest";

// E0i4 (ADR 0018): every identifier of the frontend is in English — variables, functions, types,
// props and the keys read from the API or from the tiles — and so are files and folders. The
// Spanish words come from the same glossary the Python guards use. Texts, test ids and the values
// the API stores are strings, not identifiers: they are not looked at.

const WEB = path.resolve(__dirname, "../..");
const GLOSSARY = path.resolve(WEB, "../../docs/arquitectura/GLOSARIO_CODIGO_INGLES.md");

// Justified exceptions. States, types, roles and rule scenarios are values the API stores and
// sends in Spanish; here they are keys of the tables that give them a label or a colour.
const STORED_VALUES = (
  "advertencia alerta alto analitica anulado aprobado auditoria bajo bajo_minimo bomba calibrado_facturacion " +
  "calibrado_solo_facturacion caudal caudal_nocturno_alto cierre cloro cloro_alto cloro_bajo con_caida confianza " +
  "criterio_operativo criterio_tecnico demanda_anomala desconocido despreciable " +
  "desviacion_telemetria dictamen_auditoria diseno edad_alta ejecutando empalme " +
  "empeora_bajo_minimo estatico firmado fuente gerencia ia_sobre_simulacion ia_telemetria incendio " +
  "incumple ingeniero medio menor normativa operacion operador orden_registrada patron_atipico pendiente_aprobacion " +
  "pendiente_firma pendiente_simulacion pendiente_validacion presion presion_alta presion_baja " +
  "rechazado reporte_regulatorio requiere_revision residuo_persistente rotura_probable significativa simulacion " +
  "simulacion_exitosa simulacion_fallida simulado sin_cambio sin_conexion sin_servicio telemetria " +
  "topologia tuberia validado validado_campo valvula ya_bajo_minimo"
).split(" ");
// Ids of map sources, layers, slots and icons: internal strings that the E2E and `localStorage` use
const MAP_IDS = (
  "elementos embalse flecha flujo fuentes herramientas hidrante medidor nodos resultados simbolos " +
  "tanque tuberias valvulas"
).split(" ");
const ALLOWED = new Set([...STORED_VALUES, ...MAP_IDS]);
// Environment variables keep their names (they are set in the CI and in the user's PC)
const ENVIRONMENT = /^(E2E|VIDEO)_[A-Z_]+$/;
// Reads what the browser stored before E0i4, with the keys it had
const LEGACY_READERS = ["src/lib/legacyStores.ts", "src/lib/legacyStores.test.ts"];
// Checks the address printed in the QR codes already delivered, whose answer keeps its keys forever
const PRINTED_ANSWER = {
  file: "e2e/signature.spec.ts",
  keys: ["valido", "estado", "huella_firma", "firmante", "nombre", "matricula"],
};

const plain = (s: string) => s.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

const TERMS = new Set(
  [...readFileSync(GLOSSARY, "utf8").matchAll(/^\| ([a-z_]+) \| ([a-z ]+) \|$/gm)]
    .filter(([, spanish, english]) => spanish !== english)
    .flatMap(([, spanish]) => ["", "s", "es"].map((ending) => spanish + ending))
);
const LONGEST = Math.max(...[...TERMS].map((t) => t.split("_").length));

function isSpanish(name: string): boolean {
  const words = (name.match(/[A-ZÁÉÍÓÚÑ]?[a-záéíóúñü]+|[A-ZÁÉÍÓÚÑ]+(?![a-z])/g) ?? []).map(plain);
  return words.some((_, i) =>
    Array.from({ length: LONGEST }, (_, n) => words.slice(i, i + n + 1).join("_")).some((w) => TERMS.has(w))
  );
}

/** The exceptions are only keys: a variable, a function or a type with that name does not pass. */
function isAllowed(node: ts.Identifier, file: string): boolean {
  const { parent } = node;
  const isKey =
    (ts.isPropertyAssignment(parent) || ts.isPropertySignature(parent) || ts.isPropertyAccessExpression(parent)) &&
    parent.name === node;
  const isPrinted = file === PRINTED_ANSWER.file && PRINTED_ANSWER.keys.includes(node.text);
  return ENVIRONMENT.test(node.text) || (isKey && (ALLOWED.has(node.text) || isPrinted));
}

function spanishIdentifiers(file: string, code: string): string[] {
  const kind = file.endsWith("x") ? ts.ScriptKind.TSX : ts.ScriptKind.TS;
  const found = new Set<string>();
  const visit = (node: ts.Node) => {
    if (ts.isIdentifier(node) && isSpanish(node.text) && !isAllowed(node, file)) found.add(node.text);
    ts.forEachChild(node, visit);
  };
  visit(ts.createSourceFile(file, code, ts.ScriptTarget.Latest, true, kind));
  return [...found].sort();
}

const files = ["src", "e2e", "video"].flatMap((folder) =>
  readdirSync(path.join(WEB, folder), { recursive: true, encoding: "utf8" })
    .filter((f) => /\.tsx?$/.test(f))
    .map((f) => path.posix.join(folder, f.replaceAll(path.sep, "/")))
);

describe("frontend identifiers are in English", () => {
  it("in every file", () => {
    const checked = files.filter((f) => !LEGACY_READERS.includes(f));
    const found = checked.map((f) => [f, spanishIdentifiers(f, readFileSync(path.join(WEB, f), "utf8"))] as const);
    expect(Object.fromEntries(found.filter(([, names]) => names.length > 0))).toEqual({});
  });

  it("also the names of files and folders, which are the addresses of the pages", () => {
    expect(files.filter((f) => f.split("/").some((part) => isSpanish(part)))).toEqual([]);
  });

  it("without exceptions that are no longer needed", () => {
    const code = files.map((f) => readFileSync(path.join(WEB, f), "utf8")).filter((c) => !c.includes("STORED_VALUES"));
    expect([...ALLOWED].filter((name) => !code.some((c) => new RegExp(`\\b${name}\\b`).test(c)))).toEqual([]);
    expect(LEGACY_READERS.every((f) => files.includes(f))).toBe(true);
    const printed = readFileSync(path.join(WEB, PRINTED_ANSWER.file), "utf8");
    expect(PRINTED_ANSWER.keys.filter((key) => !new RegExp(`\\b${key}:`).test(printed))).toEqual([]);
  });

  it("and a Spanish name does not pass", () => {
    const code = 'const presión = datos.presion_mca; type Red = { nombre: string }; f({ estado: "aprobado" });';
    expect(spanishIdentifiers("a.ts", code)).toEqual(["datos", "estado", "nombre", "presion_mca", "presión"]);
    expect(spanishIdentifiers("a.tsx", '<Panel ancho={1} title="Presión de la red" />')).toEqual(["ancho"]);
    expect(spanishIdentifiers("a.ts", "const presion = 1; const label = { presion: 2 };")).toEqual(["presion"]);
    expect(spanishIdentifiers("a.ts", "const label = { presion: 2 };")).toEqual([]);
    expect(isSpanish("anadir-red")).toBe(true);
  });
});
