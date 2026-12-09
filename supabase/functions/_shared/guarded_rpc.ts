// Guarded RPC — límite por usuario + intento registrado + llamada a una RPC.
//
// Por qué existe: las RPC de 012 cuentan intentos COMPLETADOS porque un
// RAISE EXCEPTION revierte la transacción entera (incluida la fila del
// intento). Para contar también los fallos sin transacciones autónomas, la
// Edge Function escribe el intento con service_role en una petición REST
// separada DESPUÉS de que la RPC falle:
//
//   1. Verifica el JWT del llamante contra auth/v1/user (la clave anon no
//      sirve como sesión).
//   2. Cuenta con service_role los intentos de la última hora en
//      family_join_attempts/device_claim_attempts.
//   3. Si ya está en el límite: 429 genérico, sin llamar a la RPC.
//   4. Llama a la RPC con el JWT DEL LLAMANTE (la función SQL sigue siendo la
//      que aplica RLS/permisos y su propio rate limit).
//   5. Si la RPC falla, registra el intento con service_role (los fallos
//      cuentan). Si acierta, la propia RPC ya insertó su intento: no se
//      duplica. El registro va después de la RPC a propósito: insertarlo antes
//      haría que la RPC contase su propio intento y rechazase la llamada
//      número 20 (o 10) por el límite SQL de 012.
//
// Sin secretos en el código: SUPABASE_URL, SUPABASE_ANON_KEY y
// SUPABASE_SERVICE_ROLE_KEY se leen del entorno de Supabase.
//
// Los errores al cliente son genéricos; el detalle (status, cuerpo truncado)
// solo va al log interno. Nunca se registra el cuerpo de la petición (lleva el
// código de invitación o de vinculación).

export interface GuardedRpcOptions {
  /** Tabla privada de intentos (family_join_attempts o device_claim_attempts). */
  attemptsTable: string;
  /** Límite de intentos por usuario en la última hora. */
  limitPerHour: number;
  /** Nombre de la RPC de PostgREST (lazarillo_join_family...). */
  rpcName: string;
  /** Mensaje genérico que se devuelve al cliente ante cualquier fallo. */
  genericError: string;
  /** Traduce el JSON del cliente a los parámetros de la RPC. */
  buildRpcBody: (body: Record<string, unknown>) => Record<string, unknown>;
  /** Da forma al resultado de la RPC en la respuesta 200. */
  successBody: (result: unknown) => Record<string, unknown>;
}

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers":
    "authorization, x-client-info, apikey, content-type",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};

const HOUR_MS = 60 * 60 * 1000;

function jsonRes(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { ...CORS, "Content-Type": "application/json" },
  });
}

function env(name: string): string {
  return Deno.env.get(name) ?? "";
}

function serviceHeaders(
  serviceKey: string,
  extra: Record<string, string> = {},
): HeadersInit {
  return {
    apikey: serviceKey,
    Authorization: `Bearer ${serviceKey}`,
    "Content-Type": "application/json",
    ...extra,
  };
}

/** Usuario real detrás del JWT: sin sesión de Auth válida no se sigue. */
async function verifyUser(
  jwt: string,
  baseUrl: string,
  anonKey: string,
): Promise<string | null> {
  try {
    const res = await fetch(`${baseUrl}/auth/v1/user`, {
      headers: { apikey: anonKey, Authorization: `Bearer ${jwt}` },
    });
    if (!res.ok) return null;
    const user = await res.json().catch(() => null) as
      | { id?: string; is_anonymous?: boolean }
      | null;
    if (!user || typeof user.id !== "string" || user.is_anonymous === true) {
      return null;
    }
    return user.id;
  } catch (e) {
    console.error("auth/v1/user inalcanzable", e);
    return null;
  }
}

/** Registra el intento fallido con service_role (best effort: no rompe la respuesta). */
async function recordAttempt(
  baseUrl: string,
  serviceKey: string,
  table: string,
  userId: string,
): Promise<void> {
  try {
    const res = await fetch(
      `${baseUrl}/rest/v1/${table}`,
      {
        method: "POST",
        headers: serviceHeaders(serviceKey, {
          Prefer: "return=minimal",
        }),
        body: JSON.stringify({ user_id: userId }),
      },
    );
    if (!res.ok) {
      console.error(`attempt insert HTTP ${res.status}`);
    }
  } catch (e) {
    console.error("attempt insert falló", e);
  }
}

function totalFromContentRange(header: string | null): number | null {
  if (!header) return null;
  const match = header.match(/\/(\d+|\*)$/);
  if (!match || match[1] === "*") return null;
  return Number(match[1]);
}

/** Cuenta los intentos del usuario en la última hora (incluye el recién insertado). */
async function countAttempts(
  baseUrl: string,
  serviceKey: string,
  table: string,
  userId: string,
): Promise<number> {
  const since = new Date(Date.now() - HOUR_MS).toISOString();
  const query =
    `${baseUrl}/rest/v1/${table}?select=id&user_id=eq.${encodeURIComponent(userId)}` +
    `&attempted_at=gte.${encodeURIComponent(since)}`;
  const res = await fetch(query, {
    headers: serviceHeaders(serviceKey, {
      Prefer: "count=exact",
      Range: "0-0",
    }),
  });
  if (!res.ok) throw new Error(`attempt count HTTP ${res.status}`);
  const total = totalFromContentRange(res.headers.get("content-range"));
  if (total === null) throw new Error("attempt count sin content-range");
  return total;
}

export function createGuardedRpcHandler(
  options: GuardedRpcOptions,
): (req: Request) => Promise<Response> {
  return async (req: Request): Promise<Response> => {
    if (req.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: CORS });
    }
    if (req.method !== "POST") {
      return jsonRes({ error: options.genericError }, 405);
    }

    const baseUrl = env("SUPABASE_URL").replace(/\/+$/, "");
    const anonKey = env("SUPABASE_ANON_KEY");
    const serviceKey = env("SUPABASE_SERVICE_ROLE_KEY");
    if (!baseUrl || !anonKey || !serviceKey) {
      console.error(
        "faltan SUPABASE_URL/SUPABASE_ANON_KEY/SUPABASE_SERVICE_ROLE_KEY",
      );
      return jsonRes({ error: options.genericError }, 503);
    }

    const authHeader = req.headers.get("Authorization") ?? "";
    const jwt = authHeader.replace(/^Bearer\s+/i, "").trim();
    if (!jwt) {
      return jsonRes({ error: "no autorizado" }, 401);
    }
    const userId = await verifyUser(jwt, baseUrl, anonKey);
    if (!userId) {
      return jsonRes({ error: "no autorizado" }, 401);
    }

    let body: Record<string, unknown> = {};
    try {
      const parsed = await req.json();
      if (parsed && typeof parsed === "object") {
        body = parsed as Record<string, unknown>;
      }
    } catch {
      return jsonRes({ error: options.genericError }, 400);
    }

    try {
      const total = await countAttempts(
        baseUrl,
        serviceKey,
        options.attemptsTable,
        userId,
      );
      if (total >= options.limitPerHour) {
        // Ya en el límite: no se llama a la RPC ni se alarga el bloqueo.
        return jsonRes({ error: options.genericError }, 429);
      }

      const rpcRes = await fetch(
        `${baseUrl}/rest/v1/rpc/${options.rpcName}`,
        {
          method: "POST",
          headers: {
            apikey: anonKey,
            Authorization: `Bearer ${jwt}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify(options.buildRpcBody(body)),
        },
      );

      if (!rpcRes.ok) {
        const detail = await rpcRes.text().catch(() => "");
        // El intento fallido se registra DESPUÉS del fallo: la RPC lo habría
        // deshecho con su rollback. Así los fallos cuentan sin duplicar éxitos.
        await recordAttempt(
          baseUrl,
          serviceKey,
          options.attemptsTable,
          userId,
        );
        console.error(
          `${options.rpcName} HTTP ${rpcRes.status}`,
          detail.slice(0, 500),
        );
        return jsonRes({ error: options.genericError }, 400);
      }

      // Éxito: el intento ya lo insertó la RPC de 012 (una sola fila).
      const result = await rpcRes.json().catch(() => null);
      return jsonRes(options.successBody(result));
    } catch (e) {
      console.error(`${options.rpcName} falló`, e);
      return jsonRes({ error: options.genericError }, 503);
    }
  };
}
