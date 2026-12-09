// push-dispatch - envio de notificaciones con adaptadores enchufables.
//
// Adaptadores (se activan por variables de entorno, nunca con claves en repo):
//   * FCM HTTP v1 (service account JSON o access token de corta duracion)
//   * APNs token-based (clave .p8, key id, team id, topic)
//   * Webhook HTTPS (URL y token opcionales)
//
// Contrato POST (JSON):
//   {
//     "idempotency_key": "opcional; si falta se deriva de elder/alerta/accion/fecha",
//     "alert_id": "A-0001",
//     "elder_id": "carmen-a1b2c3",
//     "action": "escalar",
//     "level": "AVISO",
//     "title": "Aviso de Lazarillo",
//     "text": "Texto para la familia",
//     "occurred_at": "2026-12-09T12:00:00Z",
//     "targets": [
//       {"provider":"fcm","token":"<token del dispositivo>"},
//       {"provider":"apns","token":"<token del dispositivo>"},
//       {"provider":"webhook"}
//     ],
//     "dry_run": false
//   }
//
// Respuesta:
//   {
//     "ok": true,
//     "dry_run": false,
//     "deduplicated": false,
//     "deliveries": [
//       {"provider":"webhook","ok":true,"status":200}
//     ]
//   }
//
// Idempotencia en memoria del aislado (TTL configurable). No es una garantia
// distribuida: dos instancias pueden repetir un envio. Para reintentos del
// movil, usar la misma idempotency_key; para un envio nuevo, usar otra.
//
// Seguridad: exige JWT de usuario real o la service_role (para triggers de
// servidor). No registra tokens, claves ni el cuerpo de la peticion.

import {
  bearer,
  CORS,
  env,
  errRes,
  jsonRes,
  supabaseEnv,
  verifyUser,
} from "../_shared/auth.ts";

type ProviderName = "fcm" | "apns" | "webhook";

interface PushTarget {
  provider: ProviderName;
  token?: string;
}

interface PushBody {
  idempotency_key?: string;
  alert_id?: string;
  elder_id?: string;
  action?: string;
  level?: string;
  title?: string;
  text?: string;
  occurred_at?: string;
  data?: Record<string, string>;
  targets?: PushTarget[];
  dry_run?: boolean;
}

interface Delivery {
  provider: ProviderName;
  ok: boolean;
  status?: number;
  error?: string;
  planned?: boolean;
}

interface PushResponse {
  ok: boolean;
  dry_run: boolean;
  deduplicated: boolean;
  deliveries: Delivery[];
}

interface Message {
  alertId: string;
  elderId: string;
  action: string;
  level: string;
  title: string;
  text: string;
  occurredAt: string;
  data: Record<string, string>;
}

class PushConfigError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "PushConfigError";
  }
}

class PushTimeoutError extends Error {
  constructor() {
    super("timeout de envio");
    this.name = "PushTimeoutError";
  }
}

const idempotencyCache = new Map<
  string,
  { expiresAt: number; body: PushResponse }
>();
let fcmToken = "";
let fcmTokenExpMs = 0;
let apnsJwt = "";
let apnsJwtExpMs = 0;

function timeoutMs(): number {
  const n = Number(env("PUSH_TIMEOUT_MS"));
  return Number.isFinite(n) && n >= 100 ? n : 8000;
}

function idempotencyTtlMs(): number {
  const n = Number(env("PUSH_IDEMPOTENCY_TTL_MS"));
  return Number.isFinite(n) && n >= 1000
    ? Math.min(n, 3600_000)
    : 600_000;
}

function truthy(value: string): boolean {
  return ["1", "true", "yes", "on"].includes(value.toLowerCase());
}

function sameSecret(a: string, b: string): boolean {
  if (!a || !b || a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) {
    diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  }
  return diff === 0;
}

function clip(s: string, max: number): string {
  return s.length <= max ? s : `${s.slice(0, max - 1)}…`;
}

async function fetchTimeout(
  url: string,
  init: RequestInit,
  ms: number,
): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), Math.max(1, ms));
  try {
    return await fetch(url, { ...init, signal: controller.signal });
  } catch (e) {
    if ((e as { name?: string })?.name === "AbortError") {
      throw new PushTimeoutError();
    }
    throw e;
  } finally {
    clearTimeout(timer);
  }
}

function b64url(bytes: Uint8Array): string {
  let bin = "";
  for (let i = 0; i < bytes.length; i += 0x8000) {
    bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  }
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function b64urlText(text: string): string {
  return b64url(new TextEncoder().encode(text));
}

function pemToBytes(pem: string): Uint8Array {
  const clean = pem
    .replace(/\\n/g, "\n")
    .replace(/-----BEGIN [^-]+-----/g, "")
    .replace(/-----END [^-]+-----/g, "")
    .replace(/\s+/g, "");
  const bin = atob(clean);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

async function fcmAccessToken(timeout: number): Promise<string> {
  const pinned = env("PUSH_FCM_ACCESS_TOKEN");
  if (pinned) return pinned;
  const now = Date.now();
  if (fcmToken && now < fcmTokenExpMs) return fcmToken;

  const raw = env("PUSH_FCM_SERVICE_ACCOUNT_JSON");
  if (!raw) {
    throw new PushConfigError(
      "FCM sin configurar: define PUSH_FCM_ACCESS_TOKEN o PUSH_FCM_SERVICE_ACCOUNT_JSON",
    );
  }
  let sa: { client_email?: string; private_key?: string };
  try {
    sa = JSON.parse(raw);
  } catch {
    throw new PushConfigError("PUSH_FCM_SERVICE_ACCOUNT_JSON no es JSON valido");
  }
  if (!sa.client_email || !sa.private_key) {
    throw new PushConfigError(
      "PUSH_FCM_SERVICE_ACCOUNT_JSON sin client_email/private_key",
    );
  }
  const iat = Math.floor(now / 1000);
  const header = b64urlText(JSON.stringify({ alg: "RS256", typ: "JWT" }));
  const claims = b64urlText(JSON.stringify({
    iss: sa.client_email,
    scope: "https://www.googleapis.com/auth/firebase.messaging",
    aud: "https://oauth2.googleapis.com/token",
    iat,
    exp: iat + 3600,
  }));
  const key = await crypto.subtle.importKey(
    "pkcs8",
    pemToBytes(sa.private_key),
    { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" },
    false,
    ["sign"],
  );
  const signature = await crypto.subtle.sign(
    "RSASSA-PKCS1-v1_5",
    key,
    new TextEncoder().encode(`${header}.${claims}`),
  );
  const assertion = `${header}.${claims}.${b64url(new Uint8Array(signature))}`;
  const tokenUrl = env("PUSH_FCM_TOKEN_ENDPOINT") ||
    "https://oauth2.googleapis.com/token";
  const res = await fetchTimeout(tokenUrl, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      grant_type: "urn:ietf:params:oauth:grant-type:jwt-bearer",
      assertion,
    }).toString(),
  }, timeout);
  if (!res.ok) {
    throw new PushConfigError(`FCM OAuth HTTP ${res.status}`);
  }
  const data = await res.json() as { access_token?: string; expires_in?: number };
  if (!data.access_token) {
    throw new PushConfigError("FCM OAuth sin access_token");
  }
  fcmToken = data.access_token;
  const expires = Number(data.expires_in ?? 3600);
  fcmTokenExpMs = now + Math.max(expires - 60, 60) * 1000;
  return fcmToken;
}

async function sendFcm(
  target: PushTarget,
  message: Message,
  timeout: number,
): Promise<Delivery> {
  const project = env("PUSH_FCM_PROJECT_ID");
  if (!project) {
    throw new PushConfigError("FCM sin configurar: falta PUSH_FCM_PROJECT_ID");
  }
  if (!target.token) {
    throw new PushConfigError("target FCM sin token");
  }
  const access = await fcmAccessToken(timeout);
  const endpoint = env("PUSH_FCM_ENDPOINT") ||
    `https://fcm.googleapis.com/v1/projects/${project}/messages:send`;
  const body = {
    message: {
      token: target.token,
      notification: {
        title: clip(message.title, 200),
        body: clip(message.text, 3500),
      },
      data: {
        ...message.data,
        alert_id: message.alertId,
        elder_id: message.elderId,
        action: message.action,
        level: message.level,
        occurred_at: message.occurredAt,
      },
    },
  };
  const res = await fetchTimeout(endpoint, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${access}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
  }, timeout);
  return {
    provider: "fcm",
    ok: res.ok,
    status: res.status,
    ...(res.ok ? {} : { error: `FCM HTTP ${res.status}` }),
  };
}

async function apnsJwtToken(): Promise<string> {
  const now = Date.now();
  if (apnsJwt && now < apnsJwtExpMs) return apnsJwt;
  const keyId = env("PUSH_APNS_KEY_ID");
  const teamId = env("PUSH_APNS_TEAM_ID");
  const privateKey = env("PUSH_APNS_PRIVATE_KEY");
  if (!keyId || !teamId || !privateKey) {
    throw new PushConfigError(
      "APNs sin configurar: define PUSH_APNS_KEY_ID, PUSH_APNS_TEAM_ID y PUSH_APNS_PRIVATE_KEY",
    );
  }
  const iat = Math.floor(now / 1000);
  const header = b64urlText(JSON.stringify({ alg: "ES256", kid: keyId }));
  const claims = b64urlText(JSON.stringify({ iss: teamId, iat }));
  const key = await crypto.subtle.importKey(
    "pkcs8",
    pemToBytes(privateKey),
    { name: "ECDSA", namedCurve: "P-256" },
    false,
    ["sign"],
  );
  const signature = await crypto.subtle.sign(
    { name: "ECDSA", hash: "SHA-256" },
    key,
    new TextEncoder().encode(`${header}.${claims}`),
  );
  const jwt = `${header}.${claims}.${b64url(new Uint8Array(signature))}`;
  apnsJwt = jwt;
  apnsJwtExpMs = now + 50 * 60 * 1000;
  return jwt;
}

async function sendApns(
  target: PushTarget,
  message: Message,
  timeout: number,
): Promise<Delivery> {
  if (!target.token) throw new PushConfigError("target APNs sin token");
  const topic = env("PUSH_APNS_TOPIC");
  if (!topic) {
    throw new PushConfigError("APNs sin configurar: falta PUSH_APNS_TOPIC");
  }
  const jwt = await apnsJwtToken();
  const sandbox = (env("PUSH_APNS_ENV") || "production").toLowerCase() ===
    "sandbox";
  const base = env("PUSH_APNS_ENDPOINT") ||
    (sandbox ? "https://api.sandbox.push.apple.com" : "https://api.push.apple.com");
  const res = await fetchTimeout(
    `${base.replace(/\/+$/, "")}/3/device/${encodeURIComponent(target.token)}`,
    {
      method: "POST",
      headers: {
        authorization: `bearer ${jwt}`,
        "apns-topic": topic,
        "apns-push-type": "alert",
        "apns-priority": "10",
        "content-type": "application/json",
      },
      body: JSON.stringify({
        aps: {
          alert: {
            title: clip(message.title, 200),
            body: clip(message.text, 3500),
          },
          sound: "default",
        },
        ...message.data,
        alert_id: message.alertId,
        elder_id: message.elderId,
        level: message.level,
        action: message.action,
        occurred_at: message.occurredAt,
      }),
    },
    timeout,
  );
  return {
    provider: "apns",
    ok: res.ok,
    status: res.status,
    ...(res.ok ? {} : { error: `APNs HTTP ${res.status}` }),
  };
}

async function sendWebhook(
  message: Message,
  timeout: number,
): Promise<Delivery> {
  let url = env("PUSH_WEBHOOK_URL");
  if (!url) {
    throw new PushConfigError("webhook sin configurar: falta PUSH_WEBHOOK_URL");
  }
  const insecureAllowed = truthy(env("PUSH_ALLOW_INSECURE_WEBHOOK"));
  if (!url.startsWith("https://") && !insecureAllowed) {
    throw new PushConfigError("PUSH_WEBHOOK_URL debe ser HTTPS");
  }
  const token = env("PUSH_WEBHOOK_TOKEN");
  const res = await fetchTimeout(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({
      alert_id: message.alertId,
      elder_id: message.elderId,
      action: message.action,
      level: message.level,
      title: message.title,
      text: message.text,
      occurred_at: message.occurredAt,
      data: message.data,
    }),
  }, timeout);
  return {
    provider: "webhook",
    ok: res.ok,
    status: res.status,
    ...(res.ok ? {} : { error: `webhook HTTP ${res.status}` }),
  };
}

async function sendOne(
  target: PushTarget,
  message: Message,
  timeout: number,
): Promise<Delivery> {
  try {
    if (target.provider === "fcm") return await sendFcm(target, message, timeout);
    if (target.provider === "apns") return await sendApns(target, message, timeout);
    if (target.provider === "webhook") return await sendWebhook(message, timeout);
    return {
      provider: target.provider,
      ok: false,
      error: "proveedor de push desconocido",
    };
  } catch (e) {
    if (e instanceof PushConfigError) {
      return { provider: target.provider, ok: false, error: e.message };
    }
    if (e instanceof PushTimeoutError) {
      return { provider: target.provider, ok: false, error: "timeout de envio" };
    }
    // No se registra el token ni el cuerpo. Solo el tipo de error.
    console.error(
      `push ${target.provider} fallo: ${(e as Error)?.name ?? "Error"}`,
    );
    return {
      provider: target.provider,
      ok: false,
      error: "fallo de red al enviar",
    };
  }
}

function validateTargets(value: unknown): PushTarget[] {
  if (value === undefined || value === null) return [];
  if (!Array.isArray(value)) throw new Error("targets debe ser una lista");
  const out: PushTarget[] = [];
  const seen = new Set<string>();
  for (const raw of value) {
    if (!raw || typeof raw !== "object") {
      throw new Error("target invalido");
    }
    const provider = (raw as PushTarget).provider;
    if (provider !== "fcm" && provider !== "apns" && provider !== "webhook") {
      throw new Error("target con provider desconocido");
    }
    const token = typeof (raw as PushTarget).token === "string"
      ? (raw as PushTarget).token?.trim()
      : undefined;
    if ((provider === "fcm" || provider === "apns") && !token) {
      throw new Error(`target ${provider} sin token`);
    }
    const key = `${provider}|${token ?? ""}`;
    if (seen.has(key)) continue;
    seen.add(key);
    out.push({ provider, ...(token ? { token } : {}) });
  }
  return out;
}

function stableKey(body: PushBody): string {
  return [
    body.elder_id ?? "",
    body.alert_id ?? "",
    body.action ?? "",
    body.occurred_at ?? "",
  ].join("|");
}

Deno.serve(async (req: Request) => {
  if (req.method === "OPTIONS") {
    return new Response(null, { status: 204, headers: CORS });
  }
  if (req.method !== "POST") return errRes("solo POST", 405);

  const { baseUrl, anonKey, serviceKey } = supabaseEnv();
  const jwt = bearer(req);
  if (!jwt) return errRes("falta la sesion (Authorization Bearer)", 401);
  const isService = Boolean(serviceKey) && sameSecret(jwt, serviceKey);
  let callerScope = "service";
  if (!isService) {
    if (!baseUrl || !anonKey) {
      return errRes("push-dispatch sin SUPABASE_URL/SUPABASE_ANON_KEY", 503);
    }
    const user = await verifyUser(jwt, baseUrl, anonKey);
    if (!user || user.isAnonymous) {
      return errRes("se necesita una sesion de usuario o service_role", 401);
    }
    callerScope = `user:${user.id}`;
  }

  let body: PushBody;
  try {
    body = await req.json() as PushBody;
  } catch {
    return errRes("cuerpo JSON no valido", 400);
  }
  if (!body || typeof body !== "object") {
    return errRes("cuerpo JSON no valido", 400);
  }
  const alertId = (body.alert_id ?? "").trim();
  const elderId = (body.elder_id ?? "").trim();
  const text = (body.text ?? "").trim();
  if (!alertId) return errRes("falta alert_id", 400);
  if (!elderId) return errRes("falta elder_id", 400);
  if (!text) return errRes("falta text", 400);

  const headerKey = (req.headers.get("Idempotency-Key") ?? "").trim();
  const rawKey = headerKey || (body.idempotency_key ?? "").trim() ||
    stableKey(body);
  if (!rawKey) {
    return errRes("falta idempotency_key (o elder/alerta/accion/fecha)", 400);
  }
  const idempotencyKey = `${callerScope}:${rawKey}`;
  const nowMs = Date.now();
  const cached = idempotencyCache.get(idempotencyKey);
  if (cached && cached.expiresAt > nowMs) {
    return jsonRes({ ...cached.body, deduplicated: true });
  }

  let targets: PushTarget[];
  try {
    targets = validateTargets(body.targets);
  } catch (e) {
    return errRes((e as Error).message, 400);
  }
  if (!targets.length) {
    if (env("PUSH_WEBHOOK_URL")) targets = [{ provider: "webhook" }];
    else {
      return errRes(
        "sin targets: pasa targets[] o configura PUSH_WEBHOOK_URL",
        400,
      );
    }
  }

  const message: Message = {
    alertId,
    elderId,
    action: (body.action ?? "").trim(),
    level: (body.level ?? "").trim(),
    title: (body.title ?? "Aviso de Lazarillo").trim() || "Aviso de Lazarillo",
    text,
    occurredAt: (body.occurred_at ?? new Date().toISOString()).trim(),
    data: Object.fromEntries(
      Object.entries(body.data ?? {}).filter(([, v]) => typeof v === "string"),
    ),
  };

  const dryRun = truthy(env("PUSH_DRY_RUN")) || body.dry_run === true;
  const timeout = timeoutMs();
  const deliveries: Delivery[] = [];
  if (dryRun) {
    for (const t of targets) {
      deliveries.push({ provider: t.provider, ok: true, planned: true });
    }
  } else {
    for (const t of targets) {
      deliveries.push(await sendOne(t, message, timeout));
    }
  }
  const response: PushResponse = {
    ok: deliveries.every((d) => d.ok),
    dry_run: dryRun,
    deduplicated: false,
    deliveries,
  };

  idempotencyCache.set(idempotencyKey, {
    expiresAt: nowMs + idempotencyTtlMs(),
    body: response,
  });
  // Poda barata de entradas caducadas (el aislado se recicla solo).
  if (idempotencyCache.size > 1000) {
    for (const [k, v] of idempotencyCache) {
      if (v.expiresAt <= nowMs) idempotencyCache.delete(k);
    }
  }

  return jsonRes(response);
});

export function resetPushDispatchForTests(): void {
  idempotencyCache.clear();
  fcmToken = "";
  fcmTokenExpMs = 0;
  apnsJwt = "";
  apnsJwtExpMs = 0;
}
