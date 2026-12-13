// Ensayos de retention-worker bajo Node >= 22 (type stripping), sin red.
// Uso: node test.mjs
//
// Cubre: flags apagados no llaman a nada, auth solo servidor, dry-run
// cuenta sin borrar, vaciado feliz (Storage DELETE + confirmar), objeto
// ya ausente, fallo de Storage registra intento y no confirma, purga de
// retencion con conteos, y que ni rutas ni ids salen en la respuesta.

import assert from "node:assert/strict";
import { fileURLToPath, pathToFileURL } from "node:url";
import { dirname, join } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const env = new Map([
  ["SUPABASE_URL", "https://stub.supabase.co"],
  ["SUPABASE_ANON_KEY", "anon-test"],
  ["SUPABASE_SERVICE_ROLE_KEY", "service-test"],
]);

globalThis.Deno = {
  env: { get: (k) => env.get(k) ?? "" },
  serve: (handler) => { globalThis.__workerHandler = handler; },
};

const calls = [];
let modo = {};
let orphans = [];

const orphan = (path) => ({
  bucket: "contact-photos",
  path,
  elder_id: "carmen-a1b2c3",
  reason: "contact_deleted",
  queued_at: "2026-12-13T00:00:00Z",
});

globalThis.fetch = async (url, opts = {}) => {
  const u = String(url);
  const body = opts.body ? JSON.parse(opts.body) : null;
  calls.push({ url: u, opts, body });
  if (u.includes("/rpc/lazarillo_photo_orphans")) {
    if (modo.listaFalla) return new Response("{}", { status: 500 });
    return new Response(JSON.stringify(orphans), { status: 200 });
  }
  if (u.includes("/storage/v1/object/")) {
    if (modo.storageRed) throw new Error("red caida");
    if (modo.storageHttp) return new Response("{}", { status: modo.storageHttp });
    const presentes = modo.presentes ?? body.prefixes;
    return new Response(
      JSON.stringify(presentes.map((name) => ({ name }))),
      { status: 200 },
    );
  }
  if (u.includes("/rpc/lazarillo_photo_orphan_done")) {
    return new Response("true", { status: 200 });
  }
  if (u.includes("/rpc/lazarillo_photo_orphan_failed")) {
    return new Response("true", { status: 200 });
  }
  if (u.includes("/rpc/lazarillo_retention_purge")) {
    if (modo.purgaFalla) return new Response("{}", { status: 500 });
    return new Response(JSON.stringify({
      dry_run: body.p_dry_run,
      limit: body.p_limit,
      truncated: false,
      counts: { alert_messages: 3, band_events: 10, push_tokens: 1 },
    }), { status: 200 });
  }
  throw new Error(`fetch inesperado: ${u}`);
};

await import(pathToFileURL(join(here, "index.ts")).href);
const handler = globalThis.__workerHandler;

let pasadas = 0;
async function caso(nombre, fn) {
  calls.length = 0;
  modo = {};
  orphans = [];
  env.delete("PHOTO_ORPHAN_DRAIN");
  env.delete("DATA_RETENTION_ENABLED");
  env.delete("RETENTION_DRY_RUN");
  env.delete("RETENTION_WORKER_SECRET");
  await fn();
  pasadas++;
  console.log(`ok: ${nombre}`);
}

async function run(body = {}, jwt = "service-test") {
  const headers = { "Content-Type": "application/json" };
  if (jwt) headers.Authorization = `Bearer ${jwt}`;
  const res = await handler(new Request("https://fn/retention-worker", {
    method: "POST",
    headers,
    body: JSON.stringify(body),
  }));
  return { status: res.status, json: await res.json() };
}

const rpcCalls = (fn) => calls.filter((c) => c.url.includes(`/rpc/${fn}`));

await caso("flags apagados: flag_off y ninguna llamada", async () => {
  const { status, json } = await run();
  assert.equal(status, 200);
  assert.equal(json.flag_off, true);
  assert.equal(calls.length, 0);
});

await caso("auth: anon y sin token no pasan", async () => {
  env.set("PHOTO_ORPHAN_DRAIN", "1");
  assert.equal((await run({}, "anon-test")).status, 401);
  assert.equal((await run({}, "")).status, 401);
  assert.equal(calls.length, 0);
});

await caso("secreto de worker propio vale como auth", async () => {
  env.set("PHOTO_ORPHAN_DRAIN", "1");
  env.set("RETENTION_WORKER_SECRET", "secreto-cron");
  const { status } = await run({}, "secreto-cron");
  assert.equal(status, 200);
});

await caso("dry-run: lista huerfanos y cuenta purga sin borrar", async () => {
  env.set("PHOTO_ORPHAN_DRAIN", "1");
  env.set("DATA_RETENTION_ENABLED", "1");
  env.set("RETENTION_DRY_RUN", "1");
  orphans = [orphan("carmen-a1b2c3/foto-1.jpg")];
  const { json } = await run();
  assert.equal(json.dry_run, true);
  assert.equal(json.orphans_listed, 1);
  assert.equal(json.orphans_deleted, 0);
  assert.equal(calls.filter((c) => c.url.includes("/storage/")).length, 0);
  assert.equal(rpcCalls("lazarillo_retention_purge")[0].body.p_dry_run, true);
  assert.equal(json.retention.alert_messages, 3);
});

await caso("vaciado feliz: Storage DELETE por bucket y confirmar", async () => {
  env.set("PHOTO_ORPHAN_DRAIN", "1");
  orphans = [orphan("carmen-a1b2c3/foto-1.jpg"), orphan("carmen-a1b2c3/foto-2.jpg")];
  const { json } = await run();
  assert.equal(json.orphans_deleted, 2);
  const del = calls.filter((c) => c.url.includes("/storage/v1/object/contact-photos"));
  assert.equal(del.length, 1);
  assert.equal(del[0].opts.method, "DELETE");
  assert.deepEqual(del[0].body.prefixes, [
    "carmen-a1b2c3/foto-1.jpg",
    "carmen-a1b2c3/foto-2.jpg",
  ]);
  assert.equal(rpcCalls("lazarillo_photo_orphan_done").length, 2);
  assert.equal(json.retention, null);
});

await caso("objeto ya ausente: already_gone y se confirma igual", async () => {
  env.set("PHOTO_ORPHAN_DRAIN", "1");
  orphans = [orphan("carmen-a1b2c3/foto-1.jpg")];
  modo.presentes = [];
  const { json } = await run();
  assert.equal(json.orphans_deleted, 0);
  assert.equal(json.orphans_already_gone, 1);
  assert.equal(rpcCalls("lazarillo_photo_orphan_done").length, 1);
});

await caso("fallo de Storage: registra intento, no confirma", async () => {
  env.set("PHOTO_ORPHAN_DRAIN", "1");
  orphans = [orphan("carmen-a1b2c3/foto-1.jpg")];
  modo.storageHttp = 500;
  const { json } = await run();
  assert.equal(json.orphans_failed, 1);
  assert.equal(rpcCalls("lazarillo_photo_orphan_done").length, 0);
  const failed = rpcCalls("lazarillo_photo_orphan_failed");
  assert.equal(failed.length, 1);
  assert.equal(failed[0].body.p_error, "storage_http_500");
});

await caso("limite de lote: truncated y solo borra el lote", async () => {
  env.set("PHOTO_ORPHAN_DRAIN", "1");
  orphans = [orphan("a/1.jpg"), orphan("a/2.jpg"), orphan("a/3.jpg")];
  const { json } = await run({ orphan_limit: 2 });
  assert.equal(json.orphans_listed, 3);
  assert.equal(json.orphans_deleted, 2);
  assert.equal(json.orphans_truncated, true);
});

await caso("solo retencion: purga sin tocar huerfanos", async () => {
  env.set("DATA_RETENTION_ENABLED", "1");
  const { json } = await run();
  assert.equal(json.flag_off, false);
  assert.equal(rpcCalls("lazarillo_photo_orphans").length, 0);
  assert.equal(rpcCalls("lazarillo_retention_purge")[0].body.p_dry_run, false);
  assert.deepEqual(json.retention, {
    alert_messages: 3,
    band_events: 10,
    push_tokens: 1,
  });
});

await caso("fallo de lista o purga: 502 y ok=false", async () => {
  env.set("PHOTO_ORPHAN_DRAIN", "1");
  modo.listaFalla = true;
  const a = await run();
  assert.equal(a.status, 502);
  assert.equal(a.json.ok, false);
  env.delete("PHOTO_ORPHAN_DRAIN");
  env.set("DATA_RETENTION_ENABLED", "1");
  modo = { purgaFalla: true };
  const b = await run();
  assert.equal(b.status, 502);
  assert.equal(b.json.retention, null);
});

await caso("la respuesta no lleva rutas ni ids", async () => {
  env.set("PHOTO_ORPHAN_DRAIN", "1");
  env.set("DATA_RETENTION_ENABLED", "1");
  orphans = [orphan("carmen-a1b2c3/foto-secreta.jpg")];
  const { json } = await run();
  const texto = JSON.stringify(json);
  assert.ok(!texto.includes("carmen"));
  assert.ok(!texto.includes("foto-secreta"));
});

console.log(`TODOS LOS ENSAYOS retention-worker OK (${pasadas})`);
