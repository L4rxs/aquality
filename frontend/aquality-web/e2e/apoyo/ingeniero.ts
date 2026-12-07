// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { randomBytes } from "node:crypto";
import zlib from "node:zlib";
import { expect, request, type APIRequestContext } from "@playwright/test";

// ─────────────────────────────────────────────────────────────────────────────
// F24b · cuentas de prueba REPETIBLES para las E2E de firma y aval (F27, F27b).
//
// Cada corrida crea su propio ingeniero ficticio (usuario, contraseña y matrícula
// únicos). Así las E2E se pueden correr las veces que se quiera sobre la misma
// base sin limpiar nada: un aval revocado o un documento firmado son inmutables
// y quedan como historia de un ingeniero que no se vuelve a usar.
// Solo hace falta la cuenta admin local (E2E_ADMIN_USER / E2E_ADMIN_PASSWORD).
// ─────────────────────────────────────────────────────────────────────────────

export const API = process.env.E2E_API_URL ?? "http://localhost:8000";
export type Cuenta = { usuario: string; clave: string };

export const aleatoria = () => `Fict-${randomBytes(12).toString("base64url")}`;
/** Sufijo único por corrida (tiempo + azar), apto para usuario y matrícula. */
export const sufijoCorrida = () => `${Date.now().toString(36)}${randomBytes(2).toString("hex")}`;
export const fecha = (dias: number) => new Date(Date.now() + dias * 86_400_000).toISOString().slice(0, 10);

/** Contexto de API con la sesión (cookies) de la cuenta. */
export async function sesionApi(cuenta: Cuenta): Promise<APIRequestContext> {
  const ctx = await request.newContext({ baseURL: API });
  const r = await ctx.post("/api/v1/auth/login", { form: { username: cuenta.usuario, password: cuenta.clave } });
  expect(r.status(), `login de ${cuenta.usuario}: ${await r.text()}`).toBe(200);
  return ctx;
}

export type IngenieroFicticio = Cuenta & { id: number; matricula: string; nombre: string };

/** El admin crea un ingeniero ficticio y este cambia su contraseña inicial (por la API). */
export async function crearIngenieroFicticio(admin: Cuenta): Promise<IngenieroFicticio> {
  const sufijo = sufijoCorrida();
  const usuario = `e2e_ing_${sufijo}`;
  const inicial = aleatoria();
  const adm = await sesionApi(admin);
  const r = await adm.post("/api/v1/usuarios", {
    data: {
      username: usuario, email: `${usuario}@prueba.invalid`, nombre_completo: "Ingeniera Ficticia E2E",
      rol: "ingeniero", password: inicial,
    },
  });
  expect(r.status(), await r.text()).toBe(201);
  const id = (await r.json()).id as number;
  await adm.dispose();

  const clave = aleatoria();
  const ing = await sesionApi({ usuario, clave: inicial });
  const c = await ing.post("/api/v1/auth/cambiar-password", { data: { current_password: inicial, new_password: clave } });
  expect(c.status(), await c.text()).toBe(200);
  await ing.dispose();
  return { usuario, clave, id, matricula: `PRUEBA-E2E-${sufijo.toUpperCase()}`, nombre: "Ingeniera Ficticia E2E" };
}

/** PNG válido de 2×2 px (firma escaneada ficticia). */
export function pngFicticio(): Buffer {
  const crc = (b: Buffer) => {
    let c = ~0;
    for (const x of b) { c ^= x; for (let k = 0; k < 8; k++) c = (c >>> 1) ^ (0xedb88320 & -(c & 1)); }
    return ~c >>> 0;
  };
  const bloque = (tipo: string, datos: Buffer) => {
    const t = Buffer.concat([Buffer.from(tipo), datos]);
    const len = Buffer.alloc(4); len.writeUInt32BE(datos.length);
    const c = Buffer.alloc(4); c.writeUInt32BE(crc(t));
    return Buffer.concat([len, t, c]);
  };
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(2, 0); ihdr.writeUInt32BE(2, 4); ihdr[8] = 8; ihdr[9] = 0;
  const filas = Buffer.from([0, 0, 255, 0, 255, 0]);
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    bloque("IHDR", ihdr), bloque("IDAT", zlib.deflateSync(filas)), bloque("IEND", Buffer.alloc(0)),
  ]);
}

export const certificadoFicticio = () => Buffer.from("%PDF-1.4\n% certificado FICTICIO\n%%EOF\n");

/** Ingeniero ficticio con perfil profesional validado por el admin (listo para firmar o avalar). */
export async function ingenieroConPerfilValidado(admin: Cuenta): Promise<IngenieroFicticio> {
  const ing = await crearIngenieroFicticio(admin);
  const api = await sesionApi(ing);
  const r = await api.put("/api/v1/perfil-profesional", {
    multipart: {
      nombre_completo: ing.nombre, profesion: "Ingeniera civil (dato de prueba)", matricula: ing.matricula,
      matricula_expedida: fecha(-3650), certificado_expedido: fecha(-5), certificado_vence: fecha(180),
      acepto_tratamiento: "true",
      certificado: { name: "certificado_ficticio.pdf", mimeType: "application/pdf", buffer: certificadoFicticio() },
      firma: { name: "firma_ficticia.png", mimeType: "image/png", buffer: pngFicticio() },
    },
  });
  expect(r.status(), await r.text()).toBe(200);
  const perfilId = (await r.json()).id as number;
  await api.dispose();
  const adm = await sesionApi(admin);
  const v = await adm.post(`/api/v1/perfil-profesional/${perfilId}/validacion`, { data: { aprobar: true } });
  expect(v.status(), await v.text()).toBe(200);
  await adm.dispose();
  return ing;
}
