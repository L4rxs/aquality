// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { randomBytes } from "node:crypto";
import zlib from "node:zlib";
import { expect, request, type APIRequestContext } from "@playwright/test";

// ─────────────────────────────────────────────────────────────────────────────
// F24b · REPEATABLE test accounts for the signature and endorsement E2E (F27, F27b).
//
// Each run creates its own fictitious engineer (unique username, password and licence). This way
// the E2E can run as many times as wanted over the same database without cleaning anything: a
// revoked endorsement or a signed document are immutable and stay as history of an engineer that is
// not used again. Only the local admin account is needed (E2E_ADMIN_USER / E2E_ADMIN_PASSWORD).
// ─────────────────────────────────────────────────────────────────────────────

export const API = process.env.E2E_API_URL ?? "http://localhost:8000";
export type Account = { user: string; key: string };

export const random = () => `Fict-${randomBytes(12).toString("base64url")}`;
/** Unique suffix per run (time + randomness), valid for username and licence. */
export const runSuffix = () => `${Date.now().toString(36)}${randomBytes(2).toString("hex")}`;
export const date = (days: number) => new Date(Date.now() + days * 86_400_000).toISOString().slice(0, 10);

/** API context with the session (cookies) of the account. */
export async function sessionApi(account: Account): Promise<APIRequestContext> {
  const ctx = await request.newContext({ baseURL: API });
  const r = await ctx.post("/api/v1/auth/login", { form: { username: account.user, password: account.key } });
  expect(r.status(), `login de ${account.user}: ${await r.text()}`).toBe(200);
  return ctx;
}

export type FakeEngineer = Account & { id: number; license_number: string; name: string };

/** The admin creates a fictitious engineer, who changes their initial password (through the API). */
export async function createFakeEngineer(admin: Account): Promise<FakeEngineer> {
  const suffix = runSuffix();
  const user = `e2e_ing_${suffix}`;
  const isInitial = random();
  const adm = await sessionApi(admin);
  const r = await adm.post("/api/v1/users", {
    data: {
      username: user, email: `${user}@prueba.invalid`, full_name: "Ingeniera Ficticia E2E",
      role: "ingeniero", password: isInitial,
    },
  });
  expect(r.status(), await r.text()).toBe(201);
  const id = (await r.json()).id as number;
  await adm.dispose();

  const key = random();
  const ing = await sessionApi({ user, key: isInitial });
  const c = await ing.post("/api/v1/auth/change-password", { data: { current_password: isInitial, new_password: key } });
  expect(c.status(), await c.text()).toBe(200);
  await ing.dispose();
  return { user, key, id, license_number: `PRUEBA-E2E-${suffix.toUpperCase()}`, name: "Ingeniera Ficticia E2E" };
}

/** Valid 2×2 px PNG (fictitious scanned signature). */
export function fakePng(): Buffer {
  const crc = (b: Buffer) => {
    let c = ~0;
    for (const x of b) { c ^= x; for (let k = 0; k < 8; k++) c = (c >>> 1) ^ (0xedb88320 & -(c & 1)); }
    return ~c >>> 0;
  };
  const block = (type: string, data: Buffer) => {
    const t = Buffer.concat([Buffer.from(type), data]);
    const len = Buffer.alloc(4); len.writeUInt32BE(data.length);
    const c = Buffer.alloc(4); c.writeUInt32BE(crc(t));
    return Buffer.concat([len, t, c]);
  };
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(2, 0); ihdr.writeUInt32BE(2, 4); ihdr[8] = 8; ihdr[9] = 0;
  const rows = Buffer.from([0, 0, 255, 0, 255, 0]);
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    block("IHDR", ihdr), block("IDAT", zlib.deflateSync(rows)), block("IEND", Buffer.alloc(0)),
  ]);
}

export const fakeCertificate = () => Buffer.from("%PDF-1.4\n% certificado FICTICIO\n%%EOF\n");

/**
 * Fictitious engineer with a professional profile validated by the admin (ready to sign or
 * endorse).
 */
export async function engineerWithValidatedProfile(admin: Account): Promise<FakeEngineer> {
  const ing = await createFakeEngineer(admin);
  const api = await sessionApi(ing);
  const r = await api.put("/api/v1/professional-profile", {
    multipart: {
      full_name: ing.name, profession: "Ingeniera civil (dato de prueba)", license_number: ing.license_number,
      license_issued_on: date(-3650), certificate_issued_on: date(-5), certificate_expires_on: date(180),
      accepts_data_processing: "true",
      certificate: { name: "certificado_ficticio.pdf", mimeType: "application/pdf", buffer: fakeCertificate() },
      signature: { name: "firma_ficticia.png", mimeType: "image/png", buffer: fakePng() },
    },
  });
  expect(r.status(), await r.text()).toBe(200);
  const profileId = (await r.json()).id as number;
  await api.dispose();
  const adm = await sessionApi(admin);
  const v = await adm.post(`/api/v1/professional-profile/${profileId}/validation`, { data: { approve: true } });
  expect(v.status(), await v.text()).toBe(200);
  await adm.dispose();
  return ing;
}
