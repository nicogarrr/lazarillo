// Ensayos de escalation-worker bajo Node >= 22 (type stripping), sin red.
// Uso: node test.mjs
//
// Cubre: flag apagado no reclama, auth solo servidor, claim -> decision
// -> push-dispatch -> complete, voy/llamo detiene sin enviar, CRITICO
// acusado sigue, fallo con backoff y dead-letter, dispatch simulado no
// consume el paso, bucle por lotes con tope, y que ni el texto del aviso
// ni tokens salen en el payload push ni en la respuesta.

import assert from "node:assert/strict";
import { fileURLToPath, pathToFileURL } from "node:url";
import { dirname, join } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const env = new Map([
  ["SUPABASE_URL", "https://stub.supabase.co"],
  ["SUPABASE_ANON_KEY", "anon-test"],
  ["SUPABASE_SERVICE_ROLE_KEY", "service-test"],
  ["PUSH_REAL_CHANNEL", "1"],
]);

globalThis.Deno = {
  env: { get: (k) => env.get(k) ?? "" },
  serve: (handler) => { globalThis.__workerHandler = handler; },
};

const calls = [];
let modo = {};
let claimQueue = [];

function claimed(over = {}) {
  return {
    message_id: 41,
    elder_id: "carmen-a1b2c3",
    alerta_id: "A-0041",
    nivel: "CRITICO",
    accion: "abrir",
    texto: "[Lazarillo SIMULADO] SOS secreto de Carmen en el bano",
    occurred_at: new Date(Date.now() - 6 * 60_000).toISOString(),
    escalation_step: 1,
    acknowledged: false,
    confirmations: [],
    escalation_attempts: 0,
    ...over,
  };
}

globalThis.fetch = async (url, opts = {}) => {
  const u = String(url);
  const body = opts.body ? JSON.parse(opts.body) : null;
  calls.push({ url: u, opts, body });
  if (u.includes("/rpc/lazarillo_claim_due_escalations")) {
    if (modo.claimFalla) return new Response("{}", { status: 500 });
    const rows = claimQueue.length ? claimQueue.shift() : [];
    return new Response(JSON.stringify(rows), { status: 200 });
  }
  if (u.includes("/rpc/lazarillo_complete_escalation")) {
    if (modo.completeFalla) return new Response("{}", { status: 500 });
    return new Response("true", { status: 200 });
  }
  if (u.includes("/rpc/lazarillo_fail_escalation")) {
    const attempts = (body.p_max_attempts ?? 5) && modo.dead
      ? body.p_max_attempts
      : 1;
    return new Response(
      JSON.stringify([{ attempts, dead: modo.dead === true }]),
      { status: 200 },
    );
  }
  if (u.endsWith("/functions/v1/push-dispatch")) {
    if (modo.dispatchRed) throw new Error("red caida");
    if (modo.dispatchHttp) return new Response("{}", { status: modo.dispatchHttp });
    if (modo.dispatchSimulado) {
      return new Response(JSON.stringify({
        ok: true, dry_run: true, flag_off: true,
        deliveries: [{ provider: "fcm", ok: true, planned: true }],
      }), { status: 200 });
    }
    if (modo.dispatchSinEntrega) {
      return new Response(JSON.stringify({
        ok: false, dry_run: false, flag_off: false,
        deliveries: [{ provider: "fcm", ok: false, error: "FCM HTTP 503" }],
      }), { status: 200 });
    }
    return new Response(JSON.stringify({
      ok: true, dry_run: false, flag_off: false,
      deliveries: [{ provider: "fcm", ok: true, status: 200 }],
    }), { status: 200 });
  }
  throw new Error(`fetch inesperado: ${u}`);
};

const worker = await import(pathToFileURL(join(here, "index.ts")).href);
const handler = globalThis.__workerHandler;

let pasadas = 0;
async function caso(nombre, fn) {
  calls.length = 0;
  modo = {};
  claimQueue = [];
  env.set("PUSH_REAL_CHANNEL", "1");
  env.delete("PUSH_DRY_RUN");
  env.delete("ESCALATION_WORKER_SECRET");
  await fn();
  pasadas++;
  console.log(`ok: ${nombre}`);
}

async function run(body = {}, jwt = "service-test") {
  const headers = { "Content-Type": "application/json" };
  if (jwt) headers.Authorization = `Bearer ${jwt}`;
  const res = await handler(new Request("https://fn/escalation-worker", {
    method: "POST",
    headers,
    body: JSON.stringify(body),
  }));
  return { status: res.status, json: await res.json() };
}

const rpcCalls = (fn) => calls.filter((c) => c.url.includes(`/rpc/${fn}`));
const dispatchCalls = () =>
  calls.filter((c) => c.url.endsWith("/functions/v1/push-dispatch"));

await caso("flag apagado: no reclama ni envia", async () => {
  env.set("PUSH_REAL_CHANNEL", "0");
  claimQueue = [[claimed()]];
  const r = await run();
  assert.equal(r.status, 200);
  assert.equal(r.json.flag_off, true);
  assert.equal(r.json.claimed, 0);
  assert.equal(calls.length, 0, "sin flag no debe tocar la BD");
});

await caso("dry-run: tampoco reclama", async () => {
  env.set("PUSH_DRY_RUN", "1");
  claimQueue = [[claimed()]];
  const r = await run();
  assert.equal(r.json.dry_run, true);
  assert.equal(calls.length, 0);
});

await caso("solo servidor: JWT de usuario y anon reciben 401", async () => {
  assert.equal((await run({}, "user-jwt")).status, 401);
  assert.equal((await run({}, null)).status, 401);
  assert.equal(calls.length, 0);
});

await caso("secreto de worker alternativo autoriza sin service_role", async () => {
  env.set("ESCALATION_WORKER_SECRET", "cron-secret-test");
  claimQueue = [[]];
  const r = await run({}, "cron-secret-test");
  assert.equal(r.status, 200);
  assert.equal(r.json.claimed, 0);
});

await caso("CRITICO vencido: envia paso y completa con siguiente vencimiento", async () => {
  // Paso 1 ya ejecutado, aviso de hace 6 min: toca renotify (2 min) y
  // el siguiente (call_chain, 5 min) ya vencio: suelo de 2 min entre
  // pasos ejecutados, no salen todos en el mismo segundo.
  claimQueue = [[claimed()]];
  const r = await run();
  assert.equal(r.json.claimed, 1);
  assert.equal(r.json.dispatched, 1);
  const d = dispatchCalls();
  assert.equal(d.length, 1);
  assert.equal(d[0].body.action, "escalar");
  assert.equal(d[0].body.level, "CRITICO");
  assert.equal(d[0].body.idempotency_key, "esc:41:1:0");
  assert.match(d[0].body.text, /Sigue sin confirmar/);
  assert.ok(!JSON.stringify(d[0].body).includes("secreto"),
    "el texto del aviso no viaja en el push");
  assert.ok(!JSON.stringify(d[0].body).includes("Carmen"),
    "el nombre del mayor no viaja en el push");
  const c = rpcCalls("lazarillo_complete_escalation");
  assert.equal(c.length, 1);
  assert.equal(c[0].body.p_next_step, 2);
  assert.equal(c[0].body.p_next_in_minutes, 2);
  assert.ok(!JSON.stringify(r.json).includes("41"),
    "la respuesta es solo conteos");
});

await caso("voy confirmado: detiene sin enviar", async () => {
  claimQueue = [[claimed({ confirmations: ["voy"] })]];
  const r = await run();
  assert.equal(r.json.stopped, 1);
  assert.equal(dispatchCalls().length, 0);
  assert.equal(rpcCalls("lazarillo_complete_escalation")[0].body.p_next_in_minutes, null);
});

await caso("CRITICO acusado sin voy/llamo sigue escalando", async () => {
  claimQueue = [[claimed({ acknowledged: true })]];
  const r = await run();
  assert.equal(r.json.dispatched, 1);
});

await caso("AVISO acusado se detiene", async () => {
  claimQueue = [[claimed({
    nivel: "AVISO", escalation_step: 1, acknowledged: true,
    occurred_at: new Date(Date.now() - 20 * 60_000).toISOString(),
  })]];
  const r = await run();
  assert.equal(r.json.stopped, 1);
  assert.equal(dispatchCalls().length, 0);
});

await caso("no_puedo adelanta el paso aunque no toque por reloj", async () => {
  claimQueue = [[claimed({
    escalation_step: 1, confirmations: ["no_puedo"],
    occurred_at: new Date(Date.now() - 3 * 60_000).toISOString(),
  })]];
  const r = await run();
  assert.equal(r.json.dispatched, 1);
  assert.match(dispatchCalls()[0].body.text, /Sigue sin confirmar/);
});

await caso("ultimo paso: guia 112 a una persona y escalado terminado", async () => {
  claimQueue = [[claimed({
    escalation_step: 3,
    occurred_at: new Date(Date.now() - 12 * 60_000).toISOString(),
  })]];
  const r = await run();
  assert.equal(r.json.dispatched, 1);
  assert.match(dispatchCalls()[0].body.text, /llama tu al 112/);
  assert.equal(rpcCalls("lazarillo_complete_escalation")[0].body.p_next_in_minutes, null);
});

await caso("fallo de entrega: fail con backoff, no completa", async () => {
  modo.dispatchSinEntrega = true;
  claimQueue = [[claimed({ escalation_attempts: 2 })]];
  const r = await run();
  assert.equal(r.json.failed, 1);
  assert.equal(r.json.dispatched, 0);
  assert.equal(rpcCalls("lazarillo_complete_escalation").length, 0);
  const f = rpcCalls("lazarillo_fail_escalation")[0];
  assert.equal(f.body.p_error, "dispatch_no_delivery");
  assert.equal(f.body.p_retry_in_minutes, 5, "intento 2 -> backoff 5 min");
  assert.equal(dispatchCalls()[0].body.idempotency_key, "esc:41:1:2",
    "la clave incluye el intento: el reintento no queda deduplicado");
});

await caso("dispatch simulado no consume el paso", async () => {
  modo.dispatchSimulado = true;
  claimQueue = [[claimed()]];
  const r = await run();
  assert.equal(r.json.failed, 1);
  assert.equal(rpcCalls("lazarillo_fail_escalation")[0].body.p_error,
    "dispatch_flag_off");
  assert.equal(rpcCalls("lazarillo_complete_escalation").length, 0);
});

await caso("error HTTP y de red de dispatch van a fail con codigo", async () => {
  modo.dispatchHttp = 503;
  claimQueue = [[claimed()]];
  await run();
  assert.equal(rpcCalls("lazarillo_fail_escalation")[0].body.p_error,
    "dispatch_http_503");
  calls.length = 0;
  modo = { dispatchRed: true };
  claimQueue = [[claimed()]];
  const r = await run();
  assert.equal(r.json.failed, 1);
  assert.equal(rpcCalls("lazarillo_fail_escalation")[0].body.p_error,
    "dispatch_network");
});

await caso("dead-letter se cuenta cuando la BD lo marca", async () => {
  modo.dispatchSinEntrega = true;
  modo.dead = true;
  claimQueue = [[claimed({ escalation_attempts: 4 })]];
  const r = await run();
  assert.equal(r.json.dead, 1);
  assert.equal(rpcCalls("lazarillo_fail_escalation")[0].body.p_retry_in_minutes, 15);
});

await caso("bucle por lotes hasta vaciar, con tope", async () => {
  const lote = (id) => [claimed({ message_id: id, alerta_id: `A-${id}` })];
  claimQueue = [lote(1), lote(2), lote(3)];
  const r = await run({ limit: 1, max_batches: 2 });
  assert.equal(r.json.batches, 2);
  assert.equal(r.json.claimed, 2);
  assert.equal(r.json.truncated, true);
  claimQueue = [lote(4), []];
  const r2 = await run({ limit: 1, max_batches: 5 });
  assert.equal(r2.json.claimed, 1);
  assert.equal(r2.json.truncated, false);
});

await caso("claim caido: 502 sin enviar nada", async () => {
  modo.claimFalla = true;
  const r = await run();
  assert.equal(r.status, 502);
  assert.equal(r.json.ok, false);
  assert.equal(dispatchCalls().length, 0);
});

await caso("complete caido tras enviar cuenta error, no reenvia", async () => {
  modo.completeFalla = true;
  claimQueue = [[claimed()]];
  const r = await run();
  assert.equal(r.json.errors, 1);
  assert.equal(r.json.dispatched, 0);
  assert.equal(dispatchCalls().length, 1);
});

await caso("backoff y textos puros", async () => {
  assert.deepEqual([0, 1, 2, 3, 4, 9].map(worker.backoffMinutes),
    [1, 2, 5, 10, 15, 15]);
  assert.match(worker.textForAction("emergency_guidance", "CRITICO"), /112/);
  assert.ok(!worker.textForAction("notify_family", "AVISO").includes("112"));
});

console.log(`escalation-worker: ${pasadas}/${pasadas} OK`);
