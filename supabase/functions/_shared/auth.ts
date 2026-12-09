// Utilidades comunes de auth/HTTP para las Edge Functions nuevas.
// No guarda secretos: solo lee variables de entorno del proyecto Supabase.

export const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers":
    "authorization, x-client-info, apikey, content-type, idempotency-key",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};

export function jsonRes(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { ...CORS, "Content-Type": "application/json" },
  });
}

export function errRes(error: string, status: number): Response {
  return jsonRes({ error }, status);
}

export function env(name: string): string {
  return Deno.env.get(name) ?? "";
}

/** SUPABASE_URL sin barra final y claves del proyecto. */
export function supabaseEnv(): {
  baseUrl: string;
  anonKey: string;
  serviceKey: string;
} {
  return {
    baseUrl: env("SUPABASE_URL").replace(/\/+$/, ""),
    anonKey: env("SUPABASE_ANON_KEY"),
    serviceKey: env("SUPABASE_SERVICE_ROLE_KEY"),
  };
}

/**
 * Comprueba que el JWT pertenece a un usuario real de Supabase Auth.
 * La clave anon es publica y verify_jwt la acepta: esta comprobacion extra
 * contra auth/v1/user es la que impide usarla como sesion.
 *
 * Lado seguro: si auth/v1/user no contesta, devuelve null (no se sirve).
 */
export async function verifyUser(
  jwt: string,
  baseUrl: string,
  anonKey: string,
): Promise<{ id: string; isAnonymous: boolean } | null> {
  if (!jwt || !baseUrl || !anonKey) return null;
  try {
    const res = await fetch(`${baseUrl}/auth/v1/user`, {
      headers: { apikey: anonKey, Authorization: `Bearer ${jwt}` },
    });
    if (!res.ok) return null;
    const user = await res.json().catch(() => null) as
      | { id?: string; is_anonymous?: boolean }
      | null;
    if (!user || typeof user.id !== "string") return null;
    return { id: user.id, isAnonymous: user.is_anonymous === true };
  } catch (e) {
    console.error("auth/v1/user inalcanzable", e);
    return null;
  }
}

export function bearer(req: Request): string {
  return (req.headers.get("Authorization") ?? "").replace(/^Bearer\s+/i, "")
    .trim();
}
