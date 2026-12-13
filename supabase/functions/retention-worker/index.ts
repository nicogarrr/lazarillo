// retention-worker - cliente servidor que vacia la cola de huerfanos de
// Storage (029/030) y aplica la retencion de datos (030), tras flags.
//
// Hasta la 029 borrar un contacto dejaba su foto en contact-photos para
// siempre; la 029 la encola y la 030 le da cliente:
//
//   lazarillo_photo_orphans() -> Storage API DELETE (por bucket)
//     -> lazarillo_photo_orphan_done() por objeto confirmado
//     -> lazarillo_photo_orphan_failed() si Storage falla (intentos+1)
//   lazarillo_retention_purge(dry_run, limit) -> conteos por tabla
//
// FLAGS (defecto apagados; desplegar no enciende nada):
//   * PHOTO_ORPHAN_DRAIN=1  vacia la cola de huerfanos.
//   * DATA_RETENTION_ENABLED=1  purga segun la politica de la 030.
//   * RETENTION_DRY_RUN=1   con cualquiera de los dos: solo cuenta
//     (huerfanos listados sin borrar; purga con dry_run=true).
// Sin ningun flag responde flag_off y no llama a nada.
//
// Seguridad:
//   * Solo service_role (o RETENTION_WORKER_SECRET si se define, para no
//     poner la service_role en el cron). Sin SUPABASE_SERVICE_ROLE_KEY
//     responde 503: fail-closed.
//   * Nunca borra de storage.objects por SQL (dejaria el fichero en S3):
//     solo por la Storage API, y confirma despues. Un objeto que ya no
//     existe cuenta como already_gone y tambien se confirma: el objetivo
//     (que no exista) ya se cumple.
//   * La lista SQL excluye rutas que un contacto ha vuelto a referenciar
//     (030): el worker nunca borra la foto viva de un contacto.
//   * La respuesta es solo conteos: ni rutas (llevan el elder_id) ni ids
//     ni tokens salen de aqui; los errores registrados tampoco llevan ruta.
import { bearer, CORS, env, errRes, jsonRes, supabaseEnv } from "../_shared/auth.ts";

interface Orphan {
  bucket: string;
  path: string;
  elder_id: string | null;
  reason: string;
  queued_at: string;
}

interface Summary {
  ok: boolean;
  flag_off: boolean;
  dry_run: boolean;
  orphans_listed: number;
  orphans_deleted: number;
  orphans_already_gone: number;
  orphans_failed: number;
  orphans_truncated: boolean;
  retention: Record<string, number> | null;
  retention_truncated: boolean;
  errors: number;
}

function truthy(value: string): boolean {
  return ["1", "true", "yes", "on"].includes(value.trim().toLowerCase());
}

function sameSecret(a: string, b: string): boolean {
  if (!a || !b || a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) {
    diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  }
  return diff === 0;
}

function clampInt(raw: unknown, fallback: number, min: number, max: number): number {
  // env() devuelve "" sin definir y Number("") es 0: sin esto el defecto
  // caia al minimo (lote 1, timeout 1 s) en vez de al fallback.
  if (raw === undefined || raw === null || raw === "") return fallback;
  const n = typeof raw === "number" ? raw : Number(raw);
  if (!Number.isFinite(n)) return fallback;
  return Math.min(max, Math.max(min, Math.floor(n)));
}

function serviceHeaders(serviceKey: string): HeadersInit {
  return {
    apikey: serviceKey,
    Authorization: `Bearer ${serviceKey}`,
    "Content-Type": "application/json",
  };
}

async function call(
  url: string,
  serviceKey: string,
  method: string,
  body: unknown,
  timeoutMs: number,
): Promise<{ ok: boolean; status: number; body: unknown }> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(url, {
      method,
      headers: serviceHeaders(serviceKey),
      body: JSON.stringify(body),
      signal: controller.signal,
    });
    const parsed = await res.json().catch(() => null);
    return { ok: res.ok, status: res.status, body: parsed };
  } finally {
    clearTimeout(timer);
  }
}

const rpc = (
  baseUrl: string,
  serviceKey: string,
  fn: string,
  args: Record<string, unknown>,
  timeoutMs: number,
) => call(`${baseUrl}/rest/v1/rpc/${fn}`, serviceKey, "POST", args, timeoutMs);

async function drainOrphans(
  baseUrl: string,
  serviceKey: string,
  limit: number,
  dryRun: boolean,
  timeoutMs: number,
  summary: Summary,
): Promise<void> {
  let list: { ok: boolean; status: number; body: unknown };
  try {
    list = await rpc(baseUrl, serviceKey, "lazarillo_photo_orphans", {}, timeoutMs);
  } catch {
    summary.ok = false;
    summary.errors++;
    return;
  }
  if (!list.ok || !Array.isArray(list.body)) {
    summary.ok = false;
    summary.errors++;
    console.error(`lista de huerfanos fallo: HTTP ${list.status}`);
    return;
  }
  const orphans = (list.body as Orphan[]).filter(
    (o) => o && typeof o.bucket === "string" && typeof o.path === "string",
  );
  summary.orphans_listed = orphans.length;
  const batch = orphans.slice(0, limit);
  summary.orphans_truncated = orphans.length > batch.length;
  if (dryRun) return;

  // Borrar por bucket en una llamada Storage API por bucket.
  const byBucket = new Map<string, Orphan[]>();
  for (const orphan of batch) {
    const group = byBucket.get(orphan.bucket) ?? [];
    group.push(orphan);
    byBucket.set(orphan.bucket, group);
  }
  for (const [bucket, group] of byBucket) {
    let deleted: Set<string> | null = null;
    let errorCode = "";
    try {
      const res = await call(
        `${baseUrl}/storage/v1/object/${encodeURIComponent(bucket)}`,
        serviceKey,
        "DELETE",
        { prefixes: group.map((o) => o.path) },
        timeoutMs,
      );
      if (res.ok && Array.isArray(res.body)) {
        deleted = new Set(
          (res.body as { name?: unknown }[])
            .map((o) => o?.name)
            .filter((n): n is string => typeof n === "string"),
        );
      } else {
        errorCode = `storage_http_${res.status}`;
      }
    } catch (e) {
      errorCode = (e as { name?: string })?.name === "AbortError"
        ? "storage_timeout"
        : "storage_network";
    }
    for (const orphan of group) {
      if (deleted === null) {
        // Storage fallo: el huerfano sigue en cola con su intento
        // registrado; la proxima pasada lo reintenta.
        summary.orphans_failed++;
        summary.errors++;
        try {
          await rpc(baseUrl, serviceKey, "lazarillo_photo_orphan_failed", {
            p_bucket: orphan.bucket,
            p_path: orphan.path,
            p_error: errorCode,
          }, timeoutMs);
        } catch {
          summary.errors++;
        }
        continue;
      }
      const wasDeleted = deleted.has(orphan.path);
      try {
        const done = await rpc(
          baseUrl,
          serviceKey,
          "lazarillo_photo_orphan_done",
          { p_bucket: orphan.bucket, p_path: orphan.path },
          timeoutMs,
        );
        if (!done.ok) {
          summary.errors++;
          continue;
        }
      } catch {
        summary.errors++;
        continue;
      }
      if (wasDeleted) summary.orphans_deleted++;
      else summary.orphans_already_gone++;
    }
  }
}

async function purgeRetention(
  baseUrl: string,
  serviceKey: string,
  limit: number,
  dryRun: boolean,
  timeoutMs: number,
  summary: Summary,
): Promise<void> {
  let res: { ok: boolean; status: number; body: unknown };
  try {
    res = await rpc(baseUrl, serviceKey, "lazarillo_retention_purge", {
      p_dry_run: dryRun,
      p_limit: limit,
    }, timeoutMs);
  } catch {
    summary.ok = false;
    summary.errors++;
    return;
  }
  if (!res.ok || !res.body || typeof res.body !== "object") {
    summary.ok = false;
    summary.errors++;
    console.error(`purga de retencion fallo: HTTP ${res.status}`);
    return;
  }
  const body = res.body as {
    counts?: Record<string, unknown>;
    truncated?: unknown;
  };
  const counts: Record<string, number> = {};
  for (const [key, value] of Object.entries(body.counts ?? {})) {
    if (typeof value === "number") counts[key] = value;
  }
  summary.retention = counts;
  summary.retention_truncated = body.truncated === true;
}

Deno.serve(async (req: Request) => {
  if (req.method === "OPTIONS") {
    return new Response(null, { status: 204, headers: CORS });
  }
  if (req.method !== "POST") return errRes("solo POST", 405);

  const { baseUrl, serviceKey } = supabaseEnv();
  if (!baseUrl || !serviceKey) {
    return errRes(
      "retention-worker sin SUPABASE_URL/SUPABASE_SERVICE_ROLE_KEY",
      503,
    );
  }
  const jwt = bearer(req);
  const workerSecret = env("RETENTION_WORKER_SECRET");
  const authorized = sameSecret(jwt, serviceKey) ||
    (workerSecret !== "" && sameSecret(jwt, workerSecret));
  if (!authorized) return errRes("solo servidor", 401);

  const drain = truthy(env("PHOTO_ORPHAN_DRAIN"));
  const retention = truthy(env("DATA_RETENTION_ENABLED"));
  const summary: Summary = {
    ok: true,
    flag_off: !drain && !retention,
    dry_run: truthy(env("RETENTION_DRY_RUN")),
    orphans_listed: 0,
    orphans_deleted: 0,
    orphans_already_gone: 0,
    orphans_failed: 0,
    orphans_truncated: false,
    retention: null,
    retention_truncated: false,
    errors: 0,
  };
  // Sin flags no se llama a nada: desplegar el worker no borra nada.
  if (summary.flag_off) return jsonRes(summary);

  let body: { orphan_limit?: unknown; purge_limit?: unknown } = {};
  try {
    const parsed = await req.json();
    if (parsed && typeof parsed === "object") body = parsed;
  } catch {
    // Cuerpo vacio = valores por defecto (el cron no manda nada).
  }
  const orphanLimit = clampInt(
    body.orphan_limit ?? (env("RETENTION_ORPHAN_LIMIT") || undefined),
    200,
    1,
    1000,
  );
  const purgeLimit = clampInt(
    body.purge_limit ?? (env("RETENTION_PURGE_LIMIT") || undefined),
    5000,
    1,
    50000,
  );
  const timeoutMs = clampInt(env("RETENTION_TIMEOUT_MS"), 15_000, 1_000, 60_000);

  if (drain) {
    await drainOrphans(baseUrl, serviceKey, orphanLimit, summary.dry_run, timeoutMs, summary);
  }
  if (retention) {
    await purgeRetention(baseUrl, serviceKey, purgeLimit, summary.dry_run, timeoutMs, summary);
  }
  return jsonRes(summary, summary.ok ? 200 : 502);
});
