// escalation-worker - proceso servidor que reclama avisos vencidos y
// ejecuta el siguiente paso de escalado, en bucle por lotes.
//
// Hasta la 028 el claim existia (022) y el escalado arrancaba solo (025),
// pero nadie reclamaba: un CRITICO sin confirmar no reavisaba a nadie.
// Este worker cierra el bucle:
//
//   claim (SKIP LOCKED, 022/028) -> decideEscalation (_shared/escalation.ts)
//   -> push-dispatch (service_role, texto generico sin datos del mayor)
//   -> complete (paso + siguiente vencimiento) o fail (backoff/dead-letter)
//
// FLAG: sin PUSH_REAL_CHANNEL=1 (defecto) NO reclama nada. Reclamar y
// avanzar pasos sin enviar consumiria el escalado en silencio; con el
// flag apagado el vencimiento se queda donde esta y, al encenderlo, el
// primer paso debido sale entonces. PUSH_DRY_RUN=1 tampoco reclama.
//
// Seguridad:
//   * Solo service_role (o ESCALATION_WORKER_SECRET si se define, para no
//     poner la service_role en el cron). Sin SUPABASE_SERVICE_ROLE_KEY
//     responde 503: fail-closed, nunca reclama sin poder completar.
//   * El texto push es generico por accion: ni el texto del aviso ni el
//     nombre del mayor viajan a la pantalla de bloqueo. El detalle vive
//     en la app, tras la sesion de la familia.
//   * Nunca llama al 112: el ultimo paso guia a una persona
//     (emergency_guidance), como manda _shared/escalation.ts.
//   * La respuesta es solo conteos: sin ids, textos ni tokens.
//   * Idempotencia por aviso+paso+intento: un reintento tras fallo no
//     queda deduplicado por la cache de push-dispatch, y un duplicado
//     del mismo intento si.
//
// Programacion: cron de Supabase (pg_cron + pg_net) o funcion programada
// llamando cada minuto; ejemplo en README.md de esta carpeta. Desplegar
// el worker no enciende nada: sin flag responde flag_off y no reclama.

import {
  bearer,
  CORS,
  env,
  errRes,
  jsonRes,
  supabaseEnv,
} from "../_shared/auth.ts";
import {
  type ConfirmationKind,
  decideEscalation,
  type EscalationAction,
} from "../_shared/escalation.ts";

interface Claimed {
  message_id: number;
  elder_id: string;
  alerta_id: string;
  nivel: string;
  accion: string;
  texto: string;
  occurred_at: string;
  escalation_step: number;
  acknowledged: boolean;
  confirmations: string[];
  escalation_attempts: number;
}

interface Summary {
  ok: boolean;
  flag_off: boolean;
  dry_run: boolean;
  batches: number;
  claimed: number;
  dispatched: number;
  stopped: number;
  rescheduled: number;
  failed: number;
  dead: number;
  errors: number;
  truncated: boolean;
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

/** Backoff de reintento por intento ya fallido (minutos): 1, 2, 5, 10, 15. */
export function backoffMinutes(attemptsBefore: number): number {
  const table = [1, 2, 5, 10, 15];
  const i = Math.min(table.length - 1, Math.max(0, Math.floor(attemptsBefore || 0)));
  return table[i];
}

/**
 * Texto push generico por paso. Sin nombre ni detalle del aviso: la
 * pantalla de bloqueo no es sitio para datos de salud. El ultimo paso
 * guia a una persona; el sistema nunca llama al 112 por su cuenta.
 */
export function textForAction(action: EscalationAction, level: string): string {
  const critico = level.trim().toUpperCase() === "CRITICO";
  switch (action) {
    case "notify_family":
      return critico
        ? "Aviso urgente de tu familia. Abre Lazarillo Familia y confirma si vas o llamas."
        : "Hay un aviso de tu familia. Abre Lazarillo Familia para verlo.";
    case "renotify_family":
      return "Sigue sin confirmar un aviso de tu familia. Abre Lazarillo Familia y confirma si vas o llamas.";
    case "call_chain":
      return "Nadie ha confirmado el aviso. Llama ahora a tu familia y acuerda quien va.";
    case "emergency_guidance":
      return "El aviso urgente sigue sin confirmar. Si crees que es una emergencia, llama tu al 112.";
    default:
      return "Hay un aviso de tu familia. Abre Lazarillo Familia para verlo.";
  }
}

function serviceHeaders(serviceKey: string): HeadersInit {
  return {
    apikey: serviceKey,
    Authorization: `Bearer ${serviceKey}`,
    "Content-Type": "application/json",
  };
}

async function rpc(
  baseUrl: string,
  serviceKey: string,
  fn: string,
  args: Record<string, unknown>,
  timeoutMs: number,
): Promise<{ ok: boolean; status: number; body: unknown }> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(`${baseUrl}/rest/v1/rpc/${fn}`, {
      method: "POST",
      headers: serviceHeaders(serviceKey),
      body: JSON.stringify(args),
      signal: controller.signal,
    });
    const body = await res.json().catch(() => null);
    return { ok: res.ok, status: res.status, body };
  } finally {
    clearTimeout(timer);
  }
}

const CONFIRMATIONS = new Set(["voy", "llamo", "no_puedo", "resuelto"]);

async function processOne(
  claimed: Claimed,
  baseUrl: string,
  serviceKey: string,
  timeoutMs: number,
  maxAttempts: number,
  summary: Summary,
): Promise<void> {
  const occurredMs = Date.parse(claimed.occurred_at ?? "");
  // Sin fecha valida se trata como vencido de sobra: mejor escalar el
  // paso debido que dejar un CRITICO parado por un dato roto.
  const ageMinutes = Number.isFinite(occurredMs)
    ? Math.max(0, (Date.now() - occurredMs) / 60_000)
    : 24 * 60;
  const decision = decideEscalation({
    level: claimed.nivel ?? "",
    ageMinutes,
    step: claimed.escalation_step ?? 0,
    acknowledged: claimed.acknowledged === true,
    resolved: false,
    confirmations: (claimed.confirmations ?? []).filter(
      (c): c is ConfirmationKind => CONFIRMATIONS.has(c),
    ),
  });

  const complete = async (nextInMinutes: number | null): Promise<boolean> => {
    try {
      const r = await rpc(baseUrl, serviceKey, "lazarillo_complete_escalation", {
        p_message_id: claimed.message_id,
        p_next_step: decision.nextStep,
        p_next_in_minutes: nextInMinutes,
      }, timeoutMs);
      return r.ok;
    } catch {
      return false;
    }
  };
  const fail = async (code: string): Promise<void> => {
    summary.failed++;
    try {
      const r = await rpc(baseUrl, serviceKey, "lazarillo_fail_escalation", {
        p_message_id: claimed.message_id,
        p_error: code,
        p_retry_in_minutes: backoffMinutes(claimed.escalation_attempts ?? 0),
        p_max_attempts: maxAttempts,
      }, timeoutMs);
      if (!r.ok) {
        summary.errors++;
        return;
      }
      const rows = Array.isArray(r.body) ? r.body : [];
      if (rows[0]?.dead === true) summary.dead++;
    } catch {
      // El claim dejo un vencimiento provisional de +15 min: si ni el
      // fallo se puede registrar, el aviso vuelve a ser reclamable.
      summary.errors++;
    }
  };

  if (decision.action === "none" || decision.action === "digest") {
    // Parado (voy/llamo/resuelto/acusado) o aun no toca: se fija el
    // vencimiento que dice la politica sin enviar nada.
    const nextIn = decision.nextInMinutes === null
      ? null
      : Math.max(1, Math.ceil(decision.nextInMinutes));
    if (await complete(nextIn)) {
      if (nextIn === null) summary.stopped++;
      else summary.rescheduled++;
    } else {
      summary.errors++;
    }
    return;
  }

  // Enviar por push-dispatch con service_role: los destinos los lee el
  // de la BD (tokens registrados 028 + APNs heredados + webhook).
  let dispatch: { ok: boolean; status: number; body: unknown };
  try {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const res = await fetch(`${baseUrl}/functions/v1/push-dispatch`, {
        method: "POST",
        headers: serviceHeaders(serviceKey),
        body: JSON.stringify({
          idempotency_key:
            `esc:${claimed.message_id}:${claimed.escalation_step ?? 0}:${claimed.escalation_attempts ?? 0}`,
          alert_id: claimed.alerta_id,
          elder_id: claimed.elder_id,
          action: "escalar",
          level: (claimed.nivel ?? "").trim().toUpperCase(),
          title: "Aviso de Lazarillo",
          text: textForAction(decision.action, claimed.nivel ?? ""),
          occurred_at: claimed.occurred_at,
          data: {
            escalation_action: decision.action,
            message_id: String(claimed.message_id),
          },
        }),
        signal: controller.signal,
      });
      dispatch = {
        ok: res.ok,
        status: res.status,
        body: await res.json().catch(() => null),
      };
    } finally {
      clearTimeout(timer);
    }
  } catch (e) {
    await fail(
      (e as { name?: string })?.name === "AbortError"
        ? "dispatch_timeout"
        : "dispatch_network",
    );
    return;
  }

  if (!dispatch.ok) {
    await fail(`dispatch_http_${dispatch.status}`);
    return;
  }
  const body = (dispatch.body ?? {}) as {
    dry_run?: boolean;
    flag_off?: boolean;
    deliveries?: { ok?: boolean; planned?: boolean }[];
  };
  // Si push-dispatch responde simulado (flag apagado en su entorno), el
  // paso NO se da por enviado: se reintenta, no se consume en silencio.
  if (body.flag_off === true || body.dry_run === true) {
    await fail("dispatch_flag_off");
    return;
  }
  const delivered = (body.deliveries ?? []).some(
    (d) => d?.ok === true && d?.planned !== true,
  );
  if (!delivered) {
    await fail("dispatch_no_delivery");
    return;
  }

  // Paso enviado. Siguiente vencimiento segun la politica, con un suelo
  // de 2 min entre pasos ejecutados: tras una caida del servidor, los
  // pasos vencidos no salen todos en el mismo segundo.
  const nextIn = decision.nextInMinutes === null
    ? null
    : Math.max(2, Math.ceil(decision.nextInMinutes));
  if (await complete(nextIn)) summary.dispatched++;
  else summary.errors++;
}

Deno.serve(async (req: Request) => {
  if (req.method === "OPTIONS") {
    return new Response(null, { status: 204, headers: CORS });
  }
  if (req.method !== "POST") return errRes("solo POST", 405);

  const { baseUrl, serviceKey } = supabaseEnv();
  if (!baseUrl || !serviceKey) {
    return errRes(
      "escalation-worker sin SUPABASE_URL/SUPABASE_SERVICE_ROLE_KEY",
      503,
    );
  }
  const jwt = bearer(req);
  const workerSecret = env("ESCALATION_WORKER_SECRET");
  const authorized = sameSecret(jwt, serviceKey) ||
    (workerSecret !== "" && sameSecret(jwt, workerSecret));
  if (!authorized) return errRes("solo servidor", 401);

  const summary: Summary = {
    ok: true,
    flag_off: false,
    dry_run: false,
    batches: 0,
    claimed: 0,
    dispatched: 0,
    stopped: 0,
    rescheduled: 0,
    failed: 0,
    dead: 0,
    errors: 0,
    truncated: false,
  };

  // Flag apagado: no reclamar. El escalado no se consume sin enviar.
  if (!truthy(env("PUSH_REAL_CHANNEL"))) {
    summary.flag_off = true;
    return jsonRes(summary);
  }
  if (truthy(env("PUSH_DRY_RUN"))) {
    summary.dry_run = true;
    return jsonRes(summary);
  }

  let body: { limit?: unknown; max_batches?: unknown } = {};
  try {
    const parsed = await req.json();
    if (parsed && typeof parsed === "object") body = parsed;
  } catch {
    // Cuerpo vacio = valores por defecto (el cron no manda nada).
  }
  const limit = clampInt(
    body.limit ?? env("ESCALATION_BATCH_LIMIT"),
    50,
    1,
    200,
  );
  const maxBatches = clampInt(
    body.max_batches ?? env("ESCALATION_MAX_BATCHES"),
    5,
    1,
    20,
  );
  const maxAttempts = clampInt(env("ESCALATION_MAX_ATTEMPTS"), 5, 1, 10);
  const timeoutMs = clampInt(env("ESCALATION_TIMEOUT_MS"), 15_000, 1_000, 60_000);

  for (let batch = 0; batch < maxBatches; batch++) {
    let claim: { ok: boolean; status: number; body: unknown };
    try {
      claim = await rpc(baseUrl, serviceKey, "lazarillo_claim_due_escalations", {
        p_limit: limit,
      }, timeoutMs);
    } catch {
      summary.ok = false;
      summary.errors++;
      return jsonRes(summary, 502);
    }
    if (!claim.ok) {
      summary.ok = false;
      summary.errors++;
      console.error(`claim de escalados fallo: HTTP ${claim.status}`);
      return jsonRes(summary, 502);
    }
    const rows = (Array.isArray(claim.body) ? claim.body : []) as Claimed[];
    summary.batches++;
    summary.claimed += rows.length;
    for (const claimed of rows) {
      await processOne(claimed, baseUrl, serviceKey, timeoutMs, maxAttempts, summary);
    }
    if (rows.length < limit) break;
    if (batch === maxBatches - 1) summary.truncated = true;
  }

  return jsonRes(summary);
});
