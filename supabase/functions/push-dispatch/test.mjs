// Ensayos de push-dispatch bajo Node >= 22 (type stripping), sin red real.
// Uso: node test.mjs
//
// Cubre: dry-run, webhook, FCM (access token y service account), APNs (.p8),
// idempotencia, auth (usuario/anon/service_role), timeout y errores claros.
// No hay claves reales: las de APNs/FCM se generan en memoria para el test.

import assert from "node:assert/strict";
import { generateKeyPairSync } from "node:crypto";
import { fileURLToPath, pathToFileURL } from "node:url";
import { dirname, join } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const env = new Map([
  ["SUPABASE_URL", "https://stub.supabase.co"],
  ["SUPABASE_ANON_KEY", "anon-test"],
  ["SUPABASE_SERVICE_ROLE_KEY", "service-test"],
  ["PUSH_FCM_ACCESS_TOKEN", "fcm-access-test"],
  ["PUSH_FCM_PROJECT_ID", "proyecto-test"],
  ["PUSH_FCM_ENDPOINT", "https://fcm.test/v1/messages:send"],
  ["PUSH_APNS_KEY_ID", "KEYID12345"],
  ["PUSH_APNS_TEAM_ID", "TEAMID1234"],
  ["PUSH_APNS_TOPIC", "org.lazarillo.test"],
  ["PUSH_APNS_ENDPOINT", "https://apns.test"],
  ["PUSH_WEBHOOK_URL", "https://hooks.test/push"],
  ["PUSH_WEBHOOK_TOKEN", "webhook-token-test"],
  ["PUSH_IDEMPOTENCY_TTL_MS", "60000"],
  ["PUSH_REAL_CHANNEL", "1"],
]);

globalThis.Deno = {
  env: { get: (k) => env.get(k) ?? "" },
  serve: (handler) => { globalThis.__pushHandler = handler; },
};

const calls = [];
let modo = {};
globalThis.fetch = async (url, opts = {}) => {
  const u = String(url);
  const headers = opts.headers ?? {};
  calls.push({ url: u, opts, headers });
  if (u.endsWith("/auth/v1/user")) {
    const auth = String(headers.Authorization ?? headers.authorization ?? "");
    if (auth === "Bearer anon-jwt") {
      return new Response(JSON.stringify({ id: "anon", is_anonymous: true }), {
        status: 200,
      });
    }
    if (auth === "Bearer user-jwt") {
      return new Response(JSON.stringify({ id: "user", is_anonymous: false }), {
        status: 200,
      });
    }
    return new Response("{}", { status: 401 });
  }
  if (u.includes("/rest/v1/elders")) {
    return new Response(
      JSON.stringify(
        modo.sinElder ? [] : [{ family_id: "fam-1", device_user_id: modo.deviceUserId ?? "user" }],
      ),
      { status: 200, headers: { "content-type": "application/json" } },
    );
  }
  if (u.includes("/rest/v1/family_push_tokens")) {
    if ((opts.method ?? "GET") === "DELETE") {
      return new Response(null, { status: 204 });
    }
    if (modo.tabla028Caida) return new Response("{}", { status: 404 });
    return new Response(JSON.stringify(modo.tokens028 ?? []), { status: 200 });
  }
  if (u.includes("/rest/v1/family_members")) {
    if ((opts.method ?? "GET") === "PATCH") {
      return new Response(null, { status: 204 });
    }
    if (u.includes("select=user_id") && modo.miembros028) {
      return new Response(JSON.stringify(modo.miembros028), { status: 200 });
    }
    if (u.includes("select=role")) {
      return new Response(
        JSON.stringify(modo.sinMembresia ? [] : [{ role: modo.rol ?? "admin" }]),
        { status: 200, headers: { "content-type": "application/json" } },
      );
    }
    return new Response(
      JSON.stringify(
        modo.conTokenApns
          ? [
            { apns_push_token: "apns-de-bd" },
            { apns_push_token: "apns-de-bd" },
            { apns_push_token: null },
          ]
          : [],
      ),
      { status: 200, headers: { "content-type": "application/json" } },
    );
  }
  if (
    modo.hang &&
    (u.startsWith("https://hooks.test/") || u.startsWith("https://fcm.test/") ||
      u.startsWith("https://apns.test/"))
  ) {
    return await new Promise((_, reject) => {
      const signal = opts.signal;
      if (!signal) {
        reject(new Error("sin AbortSignal"));
        return;
      }
      signal.addEventListener("abort", () => {
        const e = new Error("aborted");
        e.name = "AbortError";
        reject(e);
      });
    });
  }
  if (u.startsWith("https://hooks.test/")) {
    if (modo.webhookFalla) return new Response("no", { status: 500 });
    return new Response("{}", { status: 200 });
  }
  if (u.startsWith("https://fcm.test/")) {
    if (modo.fcmMuerto) return new Response("no", { status: 404 });
    if (modo.fcmFalla) return new Response("no", { status: 503 });
    return new Response(JSON.stringify({ name: "ok" }), { status: 200 });
  }
  if (u.startsWith("https://apns.test/")) {
    if (modo.apnsFalla) return new Response("no", { status: 410 });
    return new Response("", { status: 200 });
  }
  if (u.startsWith("https://oauth2.test/")) {
    return new Response(
      JSON.stringify({ access_token: "fcm-service-access", expires_in: 3600 }),
      { status: 200 },
    );
  }
  throw new Error(`fetch inesperado: ${u}`);
};

const pushModule = await import(pathToFileURL(join(here, "index.ts")).href);
const handler = globalThis.__pushHandler;

const BASE = {
  alert_id: "A-0001",
  elder_id: "carmen-a1b2c3",
  action: "escalar",
  level: "AVISO",
  title: "Aviso de Lazarillo",
  text: "Carmen necesita ayuda",
  occurred_at: "2026-12-09T12:00:00Z",
};

function req(body, jwt = "user-jwt", extraHeaders = {}) {
  const headers = { "Content-Type": "application/json", ...extraHeaders };
  if (jwt) headers.Authorization = `Bearer ${jwt}`;
  return new Request("https://fn/push-dispatch", {
    method: "POST",
    headers,
    body: JSON.stringify(body),
  });
}

function reset() {
  modo = {};
  calls.length = 0;
  pushModule.resetPushDispatchForTests();
}

const providerCalls = () =>
  calls.filter((c) =>
    !c.url.endsWith("/auth/v1/user") && !c.url.includes("/rest/v1/")
  );

const ok = (msg) => console.log(`ok: ${msg}`);
let n = 0;

// 1. Dry-run: no toca red, devuelve planificado.
reset();
env.set("PUSH_DRY_RUN", "1");
let r = await handler(req({
  ...BASE,
  idempotency_key: "dry-1",
  targets: [{ provider: "webhook" }, { provider: "fcm", token: "dev-token" }],
}));
let j = await r.json();
assert.equal(r.status, 200);
assert.equal(j.dry_run, true);
assert.equal(j.ok, true);
assert.deepEqual(j.deliveries.map((d) => d.provider), ["webhook"]);
assert.ok(j.deliveries.every((d) => d.planned === true));
assert.equal(providerCalls().length, 0);
n++; ok("1. dry-run no llama a FCM/APNs/webhook (targets de usuario ignorados)");
env.delete("PUSH_DRY_RUN");

// 2. Webhook real (fetch simulado) con token.
reset();
r = await handler(req({
  ...BASE,
  idempotency_key: "wh-1",
  targets: [{ provider: "webhook" }],
}));
j = await r.json();
assert.equal(r.status, 200);
assert.equal(j.ok, true);
assert.equal(providerCalls().length, 1);
assert.equal(providerCalls()[0].url, "https://hooks.test/push");
assert.equal(String(providerCalls()[0].headers.Authorization), "Bearer webhook-token-test");
assert.ok(String(providerCalls()[0].opts.body).includes('"alert_id":"A-0001"'));
n++; ok("2. webhook: POST HTTPS con Bearer y cuerpo del contrato");

// 3. Idempotencia: misma clave, una sola llamada y deduplicated.
reset();
const idemBody = {
  ...BASE,
  idempotency_key: "idem-1",
  targets: [{ provider: "webhook" }],
};
r = await handler(req(idemBody));
assert.equal(r.status, 200);
r = await handler(req(idemBody));
j = await r.json();
assert.equal(providerCalls().length, 1, "la segunda vez no vuelve a enviar");
assert.equal(j.deduplicated, true);
n++; ok("3. idempotencia: misma clave, un solo envio");

// 4. Sin Authorization -> 401 sin red.
reset();
r = await handler(new Request("https://fn/push-dispatch", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ ...BASE, targets: [{ provider: "webhook" }] }),
}));
assert.equal(r.status, 401);
assert.equal(calls.length, 0);
n++; ok("4. sin sesion: 401 sin llamadas");

// 5. Sesion anonima -> 401.
reset();
r = await handler(req({
  ...BASE,
  idempotency_key: "anon-1",
  targets: [{ provider: "webhook" }],
}, "anon-jwt"));
assert.equal(r.status, 401);
assert.equal(providerCalls().length, 0, "solo se comprueba auth/v1/user");
n++; ok("5. sesion anonima: 401");

// 6. service_role aceptada para triggers de servidor.
reset();
r = await handler(req({
  ...BASE,
  idempotency_key: "service-1",
  targets: [{ provider: "webhook" }],
}, "service-test"));
j = await r.json();
assert.equal(r.status, 200);
assert.equal(j.ok, true);
assert.equal(providerCalls().length, 1, "no llama a auth/v1/user y si al webhook");
n++; ok("6. service_role: aceptada sin auth/v1/user");

// 7. FCM HTTP v1 con access token de corta duracion.
reset();
r = await handler(req({
  ...BASE,
  idempotency_key: "fcm-1",
  targets: [{ provider: "fcm", token: "dev-token" }],
}, "service-test"));
j = await r.json();
assert.equal(r.status, 200);
assert.equal(j.ok, true);
assert.equal(providerCalls().length, 1);
assert.equal(providerCalls()[0].url, "https://fcm.test/v1/messages:send");
assert.equal(String(providerCalls()[0].headers.Authorization), "Bearer fcm-access-test");
const fcmBody = JSON.parse(String(providerCalls()[0].opts.body));
assert.equal(fcmBody.message.token, "dev-token");
assert.equal(fcmBody.message.data.alert_id, "A-0001");
assert.ok(fcmBody.message.notification.body.includes("Carmen"));
n++; ok("7. FCM: endpoint v1, Bearer y mensaje normalizado");

// 8. APNs token-based con clave P-256 generada en memoria.
reset();
const ec = generateKeyPairSync("ec", { namedCurve: "P-256" });
env.set("PUSH_APNS_PRIVATE_KEY", ec.privateKey.export({ type: "pkcs8", format: "pem" }).toString());
r = await handler(req({
  ...BASE,
  idempotency_key: "apns-1",
  targets: [{ provider: "apns", token: "dev-apns-token" }],
}, "service-test"));
j = await r.json();
assert.equal(r.status, 200);
assert.equal(j.ok, true);
assert.equal(providerCalls().length, 1);
assert.equal(providerCalls()[0].url, "https://apns.test/3/device/dev-apns-token");
const apnsAuth = String(providerCalls()[0].headers.authorization ?? providerCalls()[0].headers.Authorization);
assert.ok(apnsAuth.startsWith("bearer "), "APNs usa bearer");
assert.equal(apnsAuth.split(".").length, 3, "JWT de APNs con 3 partes");
assert.equal(String(providerCalls()[0].headers["apns-topic"]), "org.lazarillo.test");
const apnsBody = JSON.parse(String(providerCalls()[0].opts.body));
assert.equal(apnsBody.aps.alert.body, "Carmen necesita ayuda");
n++; ok("8. APNs: JWT ES256, topic y payload aps");

// 9. FCM con service account: firma RS256 y canje OAuth simulado.
reset();
env.delete("PUSH_FCM_ACCESS_TOKEN");
env.set("PUSH_FCM_TOKEN_ENDPOINT", "https://oauth2.test/token");
const rsa = generateKeyPairSync("rsa", { modulusLength: 2048 });
env.set("PUSH_FCM_SERVICE_ACCOUNT_JSON", JSON.stringify({
  client_email: "push@test.iam.gserviceaccount.com",
  private_key: rsa.privateKey.export({ type: "pkcs8", format: "pem" }).toString(),
}));
r = await handler(req({
  ...BASE,
  idempotency_key: "fcm-sa-1",
  targets: [{ provider: "fcm", token: "dev-token-sa" }],
}, "service-test"));
j = await r.json();
assert.equal(r.status, 200);
assert.equal(j.ok, true);
assert.equal(providerCalls().length, 2, "token + envio");
assert.ok(providerCalls()[0].url.startsWith("https://oauth2.test/"));
const tokenForm = String(providerCalls()[0].opts.body);
assert.ok(tokenForm.includes("grant_type=urn%3Aietf%3Aparams%3Aoauth%3Agrant-type%3Ajwt-bearer"));
const assertion = decodeURIComponent(tokenForm.split("assertion=")[1]);
assert.equal(assertion.split(".").length, 3, "assertion JWT RS256");
assert.equal(String(providerCalls()[1].headers.Authorization), "Bearer fcm-service-access");
n++; ok("9. FCM service account: JWT RS256 + canje OAuth");
env.set("PUSH_FCM_ACCESS_TOKEN", "fcm-access-test");
env.delete("PUSH_FCM_SERVICE_ACCOUNT_JSON");
env.delete("PUSH_FCM_TOKEN_ENDPOINT");

// 10. Timeout: el adaptador no se queda colgado y devuelve error claro.
reset();
modo.hang = true;
env.set("PUSH_TIMEOUT_MS", "100");
r = await handler(req({
  ...BASE,
  idempotency_key: "timeout-1",
  targets: [{ provider: "webhook" }],
}));
j = await r.json();
assert.equal(r.status, 200);
assert.equal(j.ok, false);
assert.equal(j.deliveries[0].error, "timeout de envio");
n++; ok("10. timeout: error claro sin colgar la funcion");
env.delete("PUSH_TIMEOUT_MS");

// 11. Proveedor sin configurar: error claro con el nombre de la variable.
reset();
const oldHook = env.get("PUSH_WEBHOOK_URL");
env.delete("PUSH_WEBHOOK_URL");
r = await handler(req({
  ...BASE,
  idempotency_key: "noconf-1",
  targets: [{ provider: "webhook" }],
}, "service-test"));
j = await r.json();
assert.equal(j.ok, false);
assert.ok(j.deliveries[0].error.includes("PUSH_WEBHOOK_URL"));
n++; ok("11. webhook sin configurar: error claro");
env.set("PUSH_WEBHOOK_URL", oldHook);

// 12. Sin targets y sin webhook -> 400.
reset();
env.delete("PUSH_WEBHOOK_URL");
r = await handler(req({ ...BASE, idempotency_key: "notarget-1" }));
assert.equal(r.status, 400);
env.set("PUSH_WEBHOOK_URL", oldHook);
n++; ok("12. sin targets ni webhook: 400");

// 13. Target invalido -> 400.
reset();
r = await handler(req({
  ...BASE,
  idempotency_key: "badtarget-1",
  targets: [{ provider: "sms", token: "x" }],
}, "service-test"));
assert.equal(r.status, 400);
n++; ok("13. target desconocido: 400");

// 14. La respuesta no filtra tokens ni claves.
reset();
r = await handler(req({
  ...BASE,
  idempotency_key: "nofuga-1",
  targets: [
    { provider: "webhook" },
    { provider: "fcm", token: "token-que-no-debe-salir" },
    { provider: "apns", token: "apns-que-no-debe-salir" },
  ],
}, "service-test"));
const raw = await r.text();
assert.ok(!raw.includes("webhook-token-test"));
assert.ok(!raw.includes("token-que-no-debe-salir"));
assert.ok(!raw.includes("apns-que-no-debe-salir"));
assert.ok(!raw.includes("fcm-access-test"));
n++; ok("14. la respuesta no filtra tokens ni claves");

// 15. Usuario de la familia: destinos desde la BD, nunca del payload.
reset();
modo.conTokenApns = true;
r = await handler(req({
  ...BASE,
  idempotency_key: "bd-1",
  targets: [
    { provider: "apns", token: "apns-ajeno" },
    { provider: "fcm", token: "fcm-ajeno" },
  ],
}));
j = await r.json();
assert.equal(r.status, 200);
assert.equal(j.ok, true);
assert.deepEqual(j.deliveries.map((d) => d.provider), ["apns"]);
assert.equal(providerCalls().length, 1);
assert.equal(providerCalls()[0].url, "https://apns.test/3/device/apns-de-bd");
assert.ok(
  !calls.some((c) =>
    c.url.includes("ajeno") || String(c.opts.body ?? "").includes("ajeno")
  ),
  "ningun token del payload sale por la red",
);
n++; ok("15. usuario de la familia: tokens desde la BD, payload ignorado");

// 16. Usuario autenticado pero ajeno a la familia -> 403 sin enviar.
reset();
modo.sinMembresia = true;
modo.deviceUserId = "otro-device";
r = await handler(req({
  ...BASE,
  idempotency_key: "ajeno-1",
  targets: [{ provider: "webhook" }],
}));
j = await r.json();
assert.equal(r.status, 403);
assert.equal(j.error, "sin acceso a este mayor");
assert.equal(providerCalls().length, 0);
n++; ok("16. usuario ajeno a la familia: 403 sin envios");

// 17. Mayor inexistente con JWT de usuario -> 403 (mismo mensaje, sin oraculo).
reset();
modo.sinElder = true;
r = await handler(req({ ...BASE, idempotency_key: "noelder-1" }));
j = await r.json();
assert.equal(r.status, 403);
assert.equal(j.error, "sin acceso a este mayor");
assert.equal(providerCalls().length, 0);
n++; ok("17. mayor inexistente (usuario): 403 sin oraculo de ids");

// 18. Mayor inexistente con service_role -> 404.
reset();
modo.sinElder = true;
r = await handler(req({
  ...BASE,
  idempotency_key: "noelder-2",
  targets: [{ provider: "webhook" }],
}, "service-test"));
assert.equal(r.status, 404);
assert.equal(providerCalls().length, 0);
n++; ok("18. mayor inexistente (service_role): 404");

// 19. Targets del payload ignorados para usuarios: solo el webhook del servidor.
reset();
r = await handler(req({
  ...BASE,
  idempotency_key: "ignora-1",
  targets: [{ provider: "fcm", token: "fcm-ajeno" }],
}));
j = await r.json();
assert.equal(r.status, 200);
assert.deepEqual(j.deliveries.map((d) => d.provider), ["webhook"]);
assert.equal(providerCalls().length, 1);
assert.equal(providerCalls()[0].url, "https://hooks.test/push");
assert.ok(
  !providerCalls().some((c) =>
    c.url.includes("fcm.test") || String(c.opts.body ?? "").includes("fcm-ajeno")
  ),
  "el token FCM del payload nunca se usa",
);
n++; ok("19. targets del payload ignorados para usuarios (solo webhook servidor)");

// 20. Flag del canal real apagado: nada sale, channel=simulado.
reset();
env.set("PUSH_REAL_CHANNEL", "0");
r = await handler(req({
  ...BASE,
  idempotency_key: "flag-1",
  targets: [{ provider: "webhook" }],
}, "service-test"));
j = await r.json();
assert.equal(r.status, 200);
assert.equal(j.dry_run, true);
assert.equal(j.channel, "simulado");
assert.equal(j.flag_off, true);
assert.equal(providerCalls().length, 0);
env.set("PUSH_REAL_CHANNEL", "1");
n++; ok("20. flag canal real apagado: dry_run simulado, cero envios");

// 21. Un viewer de la familia NO dispara avisos (CRITICO falso / estafa):
// ni es el device del mayor ni admin.
reset();
modo.rol = "viewer";
modo.deviceUserId = "otro-device";
r = await handler(req({ ...BASE, idempotency_key: "viewer-1" }));
assert.equal(r.status, 403);
assert.equal(providerCalls().length, 0);
n++; ok("21a. viewer no dispara avisos: 403, cero envios");

// 21b. Admin si puede (rol admin, sin ser device).
reset();
modo.rol = "admin";
modo.deviceUserId = "otro-device";
r = await handler(req({ ...BASE, idempotency_key: "admin-1" }));
assert.equal(r.status, 200);
n++; ok("21b. admin de la familia puede disparar el aviso de prueba");

// 22. Nivel/accion fuera del enum cerrado -> 400 sin enviar.
reset();
r = await handler(req({ ...BASE, idempotency_key: "nivel-1", level: "URGENTISIMO" }));
assert.equal(r.status, 400);
assert.equal(providerCalls().length, 0);
r = await handler(req({ ...BASE, idempotency_key: "accion-1", action: "llamar_112" }));
assert.equal(r.status, 400);
assert.equal(providerCalls().length, 0);
n++; ok("22. level/action fuera de enum: 400, cero envios");

// 23. data minimizada: claves reservadas y valores enormes no salen.
reset();
r = await handler(req({
  ...BASE,
  idempotency_key: "data-1",
  data: { elder_id: "otro", token: "secreto", nota: "x".repeat(500), "Clave Mala": "y" },
}));
assert.equal(r.status, 200);
{
  const body = String(providerCalls()[0].opts.body);
  assert.ok(!body.includes("secreto"), "data.token no sale");
  assert.ok(!body.includes("Clave Mala"), "clave insegura no sale");
  assert.ok(!body.includes("x".repeat(201)), "valor de data recortado a 200");
  assert.ok(body.includes('"elder_id":"carmen-a1b2c3"'), "elder_id real, no el de data");
}
n++; ok("23. data minimizada antes de salir al webhook");

// 24. Rate limit por llamante+mayor: el envio 11 en un minuto da 429.
reset();
for (let i = 0; i < 10; i++) {
  r = await handler(req({ ...BASE, idempotency_key: `rate-${i}` }));
  assert.equal(r.status, 200, `envio ${i + 1} dentro del limite`);
}
r = await handler(req({ ...BASE, idempotency_key: "rate-10" }));
assert.equal(r.status, 429);
n++; ok("24. rate limit: 10/min por llamante+mayor, el 11 da 429");


// 25. Tokens de la 028 (FCM + APNs) unidos al APNs heredado sin duplicar.
reset();
modo.miembros028 = [
  { user_id: "u1", apns_push_token: "aabbccdd" },
  { user_id: "u2", apns_push_token: null },
];
modo.tokens028 = [
  { provider: "fcm", token: "fcm-token-u2" },
  { provider: "apns", token: "aabbccdd" },
  { provider: "apns", token: "eeff0011" },
];
r = await handler(req({ ...BASE, idempotency_key: "tokens028-1" }, "service-test"));
j = await r.json();
assert.equal(r.status, 200);
assert.deepEqual(j.deliveries.map((d) => d.provider), ["apns", "fcm", "apns"],
  "heredado + FCM 028 + APNs 028, el duplicado una sola vez");
assert.equal(providerCalls().length, 3, "con destinos no cae al webhook");
assert.ok(calls.some((c) => c.url.includes("family_push_tokens") &&
  c.url.includes("user_id=in.(u1,u2)")), "tokens solo de miembros de la familia");
n++; ok("25. destinos 028 FCM/APNs + heredado, sin duplicados ni webhook");

// 26. Sin la 028 aplicada la tabla falla: se sigue con heredado/webhook.
reset();
modo.tabla028Caida = true;
modo.miembros028 = [{ user_id: "u1", apns_push_token: "aabbccdd" }];
r = await handler(req({ ...BASE, idempotency_key: "sin028-1" }, "service-test"));
j = await r.json();
assert.equal(r.status, 200);
assert.deepEqual(j.deliveries.map((d) => d.provider), ["apns"]);
reset();
modo.tabla028Caida = true;
modo.miembros028 = [{ user_id: "u1", apns_push_token: null }];
r = await handler(req({ ...BASE, idempotency_key: "sin028-2" }, "service-test"));
j = await r.json();
assert.equal(r.status, 200);
assert.deepEqual(j.deliveries.map((d) => d.provider), ["webhook"],
  "sin tokens y sin tabla queda el webhook, no un 503");
n++; ok("26. tabla 028 ausente degrada a heredado/webhook");

// 27. Tokens muertos (FCM 404, APNs 410) se podan de la BD.
reset();
modo.fcmMuerto = true;
modo.apnsFalla = true; // el mock APNs responde 410
modo.miembros028 = [{ user_id: "u1", apns_push_token: "aabbccdd" }];
modo.tokens028 = [{ provider: "fcm", token: "fcm-muerto" }];
r = await handler(req({ ...BASE, idempotency_key: "poda-1" }, "service-test"));
j = await r.json();
assert.equal(r.status, 200);
assert.equal(j.ok, false);
assert.equal(j.pruned_tokens, 2);
assert.equal(calls.filter((c) => c.url.includes("family_push_tokens") &&
  c.opts.method === "DELETE").length, 2);
assert.equal(calls.filter((c) => c.url.includes("family_members") &&
  c.opts.method === "PATCH").length, 1, "la columna heredada se limpia");
n++; ok("27. poda de tokens muertos FCM 404 / APNs 410");

// 28. Un target del payload muerto NO toca la BD.
reset();
modo.fcmMuerto = true;
r = await handler(req({
  ...BASE,
  idempotency_key: "poda-2",
  targets: [{ provider: "fcm", token: "dev-token" }],
}, "service-test"));
j = await r.json();
assert.equal(j.pruned_tokens, 0);
assert.equal(calls.filter((c) => c.opts.method === "DELETE").length, 0);
n++; ok("28. target del payload no se poda de la BD");

console.log(`TODOS LOS ENSAYOS DE push-dispatch OK (${n})`);
