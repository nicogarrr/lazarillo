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
//     "targets": "opcional y SOLO para service_role; con JWT de usuario se
//       IGNORA y los destinos se leen de la BD (ver Seguridad)",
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
// servidor). Autorizacion: el elder_id se resuelve contra la BD con
// service_role; un usuario normal solo puede disparar avisos si es el
// device enlazado a ese mayor o un admin de su familia (un viewer no: con
// el canal real encendido, cualquier miembro podria mandar un CRITICO
// falso o un texto de estafa a toda la familia). Los tokens de destino se
// leen de family_push_tokens (028: FCM/APNs registrados por las apps) y
// de family_members.apns_push_token heredado, nunca del payload. Un
// token que FCM/APNs declara muerto (404/410) se borra de la BD. El campo targets solo se honra para la service_role. Nivel y
// accion son enums cerrados, texto/titulo tienen tope, `data` se minimiza
// (claves seguras, valores cortos, sin claves reservadas) y hay un limite
// de envios por llamante+mayor. No registra tokens, claves ni el cuerpo.
//
// FLAG DEL CANAL REAL: sin PUSH_REAL_CHANNEL=1 (defecto) ningun envio sale
// de verdad aunque haya adaptadores configurados: la respuesta es dry_run
// con channel="simulado" y flag_off=true. Encender el canal real es una
// decision de piloto (docs/CANAL-AVISO-REAL.md), no un efecto de desplegar.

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
  /** De donde salio: solo los de BD se podan si el proveedor los da por muertos. */
  source?: "db" | "legacy" | "payload";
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
  channel: "real" | "simulado";
  flag_off: boolean;
  deduplicated: boolean;
  deliveries: Delivery[];
  /** Tokens muertos (FCM 404 / APNs 410) borrados de la BD en este envio. */
  pruned_tokens: number;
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
const rateCache = new Map<string, number[]>();

const LEVELS = new Set(["INFO", "VIGILANCIA", "AVISO", "CRITICO"]);
const ACTIONS = new Set([
  "abrir", "subir", "escalar", "silenciada", "resolver", "descartar",
  "expirar",
]);
const RESERVED_DATA_KEYS = new Set([
  "alert_id", "elder_id", "action", "level", "occurred_at", "aps",
  "title", "text", "token",
]);

function rateLimitPerMin(): number {
  const n = Number(env("PUSH_RATE_LIMIT_PER_MIN"));
  return Number.isFinite(n) && n >= 1 ? Math.min(n, 600) : 10;
}

/** Ventana deslizante de 60 s por llamante+mayor (memoria del aislado). */
function rateLimited(key: string, nowMs: number): boolean {
  const hits = (rateCache.get(key) ?? []).filter((t) => nowMs - t < 60_000);
  if (hits.length >= rateLimitPerMin()) {
    rateCache.set(key, hits);
    return true;
  }
  hits.push(nowMs);
  rateCache.set(key, hits);
  if (rateCache.size > 1000) {
    for (const [k, v] of rateCache) {
      if (!v.length || nowMs - v[v.length - 1] >= 60_000) rateCache.delete(k);
    }
  }
  return false;
}

/** data minimizada: max 8 claves seguras, valores cortos, sin reservadas. */
function minimizeData(
  raw: Record<string, string> | undefined,
): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [k, v] of Object.entries(raw ?? {})) {
    if (Object.keys(out).length >= 8) break;
    if (typeof v !== "string") continue;
    if (!/^[a-z0-9_]{1,32}$/.test(k) || RESERVED_DATA_KEYS.has(k)) continue;
    out[k] = v.slice(0, 200);
  }
  return out;
}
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

function serviceHeaders(serviceKey: string): HeadersInit {
  return {
    apikey: serviceKey,
    Authorization: `Bearer ${serviceKey}`,
  };
}

/** elder_id -> familia y device enlazado (null si el mayor no existe). */
async function familyOfElder(
  baseUrl: string,
  serviceKey: string,
  elderId: string,
): Promise<{ familyId: string; deviceUserId: string } | null> {
  const url =
    `${baseUrl}/rest/v1/elders?select=family_id,device_user_id&id=eq.${
      encodeURIComponent(elderId)
    }&limit=1`;
  const res = await fetch(url, { headers: serviceHeaders(serviceKey) });
  if (!res.ok) throw new Error(`elders HTTP ${res.status}`);
  const rows = await res.json().catch(() => null) as
    | { family_id?: string; device_user_id?: string | null }[]
    | null;
  const fam = rows?.[0]?.family_id;
  if (typeof fam !== "string" || !fam) return null;
  const dev = rows?.[0]?.device_user_id;
  return { familyId: fam, deviceUserId: typeof dev === "string" ? dev : "" };
}

/** Rol del usuario en la familia del mayor (null si no es miembro). */
async function familyRole(
  baseUrl: string,
  serviceKey: string,
  familyId: string,
  userId: string,
): Promise<string | null> {
  const url = `${baseUrl}/rest/v1/family_members?select=role&family_id=eq.${
    encodeURIComponent(familyId)
  }&user_id=eq.${encodeURIComponent(userId)}&limit=1`;
  const res = await fetch(url, { headers: serviceHeaders(serviceKey) });
  if (!res.ok) throw new Error(`family_members HTTP ${res.status}`);
  const rows = await res.json().catch(() => null) as
    | { role?: string }[]
    | null;
  const role = rows?.[0]?.role;
  return typeof role === "string" && role ? role : null;
}

/**
 * Tokens guardados de los dispositivos de la familia (sin duplicados):
 * family_push_tokens (028, FCM y APNs registrados por las apps) unidos a
 * los apns_push_token heredados de family_members (001/024). Si la tabla
 * de la 028 aun no existe (despliegue a medias), se sigue con los
 * heredados y el webhook: degradar, no quedarse sin canal.
 */
async function familyPushTargets(
  baseUrl: string,
  serviceKey: string,
  familyId: string,
): Promise<PushTarget[]> {
  const url =
    `${baseUrl}/rest/v1/family_members?select=user_id,apns_push_token&family_id=eq.${
      encodeURIComponent(familyId)
    }`;
  const res = await fetch(url, { headers: serviceHeaders(serviceKey) });
  if (!res.ok) throw new Error(`tokens HTTP ${res.status}`);
  const rows = await res.json().catch(() => null) as
    | { user_id?: string; apns_push_token?: string | null }[]
    | null;
  const out: PushTarget[] = [];
  const seen = new Set<string>();
  const add = (t: PushTarget) => {
    const key = `${t.provider}|${t.token ?? ""}`;
    if (t.token && !seen.has(key)) {
      seen.add(key);
      out.push(t);
    }
  };
  const userIds: string[] = [];
  for (const row of rows ?? []) {
    if (typeof row?.user_id === "string" && row.user_id) {
      userIds.push(row.user_id);
    }
    const token = (row?.apns_push_token ?? "").trim();
    if (token) add({ provider: "apns", token, source: "legacy" });
  }
  if (userIds.length) {
    try {
      const inList = userIds.map((id) => encodeURIComponent(id)).join(",");
      const tokensUrl =
        `${baseUrl}/rest/v1/family_push_tokens?select=provider,token` +
        `&provider=in.(fcm,apns)&user_id=in.(${inList})`;
      const tres = await fetch(tokensUrl, {
        headers: serviceHeaders(serviceKey),
      });
      if (!tres.ok) throw new Error(`family_push_tokens HTTP ${tres.status}`);
      const trows = await tres.json().catch(() => null) as
        | { provider?: string; token?: string | null }[]
        | null;
      for (const row of trows ?? []) {
        const provider = row?.provider === "fcm"
          ? "fcm"
          : row?.provider === "apns"
          ? "apns"
          : null;
        const token = (row?.token ?? "").trim();
        if (provider && token) add({ provider, token, source: "db" });
      }
    } catch (e) {
      // Sin la 028 aplicada (o con la tabla caida) quedan los heredados
      // y el webhook. Se registra el tipo, nunca tokens ni la URL.
      console.error(
        "family_push_tokens no disponible, sigo con heredados",
        (e as Error)?.name ?? "Error",
      );
    }
  }
  return out;
}

/**
 * Poda de tokens muertos: FCM 404 (UNREGISTERED) y APNs 410 (Unregistered)
 * significan que ese movil ya no existe para push. Se borra de
 * family_push_tokens y, si era heredado, se limpia la columna. Solo
 * destinos leidos de la BD; un target del payload no toca la BD.
 * Best-effort: un fallo al podar no cambia el resultado del envio.
 */
async function pruneDeadTokens(
  baseUrl: string,
  serviceKey: string,
  targets: PushTarget[],
  deliveries: Delivery[],
): Promise<number> {
  let pruned = 0;
  for (let i = 0; i < targets.length; i++) {
    const t = targets[i];
    const d = deliveries[i];
    if (!t.token || !d || d.ok) continue;
    const dead = (t.provider === "fcm" && d.status === 404) ||
      (t.provider === "apns" && d.status === 410);
    if (!dead || (t.source !== "db" && t.source !== "legacy")) continue;
    try {
      const del = await fetch(
        `${baseUrl}/rest/v1/family_push_tokens?provider=eq.${t.provider}` +
          `&token=eq.${encodeURIComponent(t.token)}`,
        { method: "DELETE", headers: serviceHeaders(serviceKey) },
      );
      if (t.source === "legacy") {
        await fetch(
          `${baseUrl}/rest/v1/family_members?apns_push_token=eq.${
            encodeURIComponent(t.token)
          }`,
          {
            method: "PATCH",
            headers: serviceHeaders(serviceKey),
            body: JSON.stringify({ apns_push_token: null }),
          },
        );
      }
      if (del.ok) pruned++;
    } catch (e) {
      console.error(
        "poda de token muerto fallo",
        (e as Error)?.name ?? "Error",
      );
    }
  }
  return pruned;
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
  let userId = "";
  if (!isService) {
    if (!baseUrl || !anonKey || !serviceKey) {
      return errRes(
        "push-dispatch sin SUPABASE_URL/SUPABASE_ANON_KEY/SUPABASE_SERVICE_ROLE_KEY",
        503,
      );
    }
    const user = await verifyUser(jwt, baseUrl, anonKey);
    if (!user || user.isAnonymous) {
      return errRes("se necesita una sesion de usuario o service_role", 401);
    }
    userId = user.id;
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
  const level = (body.level ?? "").trim().toUpperCase();
  const action = (body.action ?? "").trim().toLowerCase();
  if (level && !LEVELS.has(level)) return errRes("level no valido", 400);
  if (action && !ACTIONS.has(action)) return errRes("action no valida", 400);
  if (alertId.length > 128 || elderId.length > 128) {
    return errRes("identificador demasiado largo", 400);
  }
  if (text.length > 1000) return errRes("text demasiado largo", 400);
  if ((body.title ?? "").trim().length > 120) {
    return errRes("title demasiado largo", 400);
  }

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

  // Autorizacion y destinos, siempre con service_role contra la BD:
  //   1. elder_id -> familia (404 para service_role; 403 para usuarios, sin
  //      oraculo de ids).
  //   2. Un usuario normal debe ser miembro de esa familia (403 si no).
  //   3. Los tokens se leen de family_push_tokens (028) y de
  //      family_members.apns_push_token heredado; el campo targets del
  //      payload solo se honra para la service_role.
  let elder: { familyId: string; deviceUserId: string } | null;
  try {
    elder = await familyOfElder(baseUrl, serviceKey, elderId);
  } catch (e) {
    console.error("elders lookup fallo", (e as Error)?.name ?? "Error");
    return errRes("autorizacion no disponible", 503);
  }
  if (!elder) {
    return isService
      ? errRes("mayor no encontrado", 404)
      : errRes("sin acceso a este mayor", 403);
  }
  const familyId = elder.familyId;
  if (!isService) {
    // Solo el device de este mayor o un admin disparan avisos a la familia.
    let allowed = elder.deviceUserId !== "" && elder.deviceUserId === userId;
    if (!allowed) {
      try {
        allowed = await familyRole(baseUrl, serviceKey, familyId, userId) ===
          "admin";
      } catch (e) {
        console.error(
          "family_members lookup fallo",
          (e as Error)?.name ?? "Error",
        );
        return errRes("autorizacion no disponible", 503);
      }
    }
    if (!allowed) return errRes("sin acceso a este mayor", 403);
  }
  if (rateLimited(`${callerScope}:${elderId}`, nowMs)) {
    return errRes("demasiados avisos seguidos, espera un minuto", 429);
  }

  let targets: PushTarget[];
  try {
    targets = await familyPushTargets(baseUrl, serviceKey, familyId);
  } catch (e) {
    console.error("tokens lookup fallo", (e as Error)?.name ?? "Error");
    return errRes("autorizacion no disponible", 503);
  }
  if (isService) {
    let payloadTargets: PushTarget[];
    try {
      payloadTargets = validateTargets(body.targets);
    } catch (e) {
      return errRes((e as Error).message, 400);
    }
    const seen = new Set(targets.map((t) => `${t.provider}|${t.token ?? ""}`));
    for (const t of payloadTargets) {
      const key = `${t.provider}|${t.token ?? ""}`;
      if (!seen.has(key)) {
        seen.add(key);
        targets.push({ ...t, source: "payload" });
      }
    }
  }
  if (!targets.length) {
    if (env("PUSH_WEBHOOK_URL")) targets = [{ provider: "webhook" }];
    else {
      return errRes(
        "sin destinos: la familia no tiene tokens registrados (028) y falta PUSH_WEBHOOK_URL",
        400,
      );
    }
  }

  const message: Message = {
    alertId,
    elderId,
    action,
    level,
    title: (body.title ?? "Aviso de Lazarillo").trim() || "Aviso de Lazarillo",
    text,
    occurredAt: (body.occurred_at ?? new Date().toISOString()).trim(),
    data: minimizeData(body.data),
  };

  const realChannel = truthy(env("PUSH_REAL_CHANNEL"));
  const dryRun = !realChannel || truthy(env("PUSH_DRY_RUN")) ||
    body.dry_run === true;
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
  const prunedTokens = dryRun
    ? 0
    : await pruneDeadTokens(baseUrl, serviceKey, targets, deliveries);
  const response: PushResponse = {
    ok: deliveries.every((d) => d.ok),
    dry_run: dryRun,
    channel: realChannel && !dryRun ? "real" : "simulado",
    flag_off: !realChannel,
    deduplicated: false,
    deliveries,
    pruned_tokens: prunedTokens,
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
  rateCache.clear();
  fcmToken = "";
  fcmTokenExpMs = 0;
  apnsJwt = "";
  apnsJwtExpMs = 0;
}
