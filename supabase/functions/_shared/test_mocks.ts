// Utilidades de test Deno: fetch simulado, sin red ni Supabase real.
// No es un archivo de test (no termina en _test.ts): no lo ejecuta `deno test`
// por sí solo.

export interface FetchCall {
  url: string;
  method: string;
  headers: Headers;
  body: string | null;
}

export interface MockRoute {
  match: (url: string, method: string) => boolean;
  respond: (call: FetchCall) => Response | Promise<Response>;
}

export function installFetchMock(routes: MockRoute[]): {
  calls: FetchCall[];
  restore: () => void;
} {
  const original = globalThis.fetch;
  const calls: FetchCall[] = [];
  globalThis.fetch = (async (
    input: RequestInfo | URL,
    init?: RequestInit,
  ) => {
    const req = input instanceof Request ? input : new Request(input, init);
    const body = req.clone().body ? await req.clone().text() : null;
    const call: FetchCall = {
      url: req.url,
      method: req.method,
      headers: req.headers,
      body,
    };
    calls.push(call);
    const route = routes.find((r) => r.match(call.url, call.method));
    if (!route) throw new Error(`fetch inesperado: ${call.method} ${call.url}`);
    return await route.respond(call);
  }) as typeof fetch;

  return {
    calls,
    restore: () => {
      globalThis.fetch = original;
    },
  };
}

export function jsonResponse(
  body: unknown,
  init: ResponseInit = {},
): Response {
  return new Response(JSON.stringify(body), {
    status: init.status ?? 200,
    headers: { "content-type": "application/json", ...(init.headers ?? {}) },
  });
}

export function setSupabaseEnv(): void {
  Deno.env.set("SUPABASE_URL", "https://proyecto.test");
  Deno.env.set("SUPABASE_ANON_KEY", "anon-test");
  Deno.env.set("SUPABASE_SERVICE_ROLE_KEY", "service-test");
}

export const USER_ID = "11111111-1111-1111-1111-111111111111";
export const USER_JWT = "user-jwt";

export function authRoute(): MockRoute {
  return {
    match: (url) => url.includes("/auth/v1/user"),
    respond: (call) => {
      if (call.headers.get("authorization") === `Bearer ${USER_JWT}`) {
        return jsonResponse({ id: USER_ID, is_anonymous: false });
      }
      return jsonResponse({ error: "no autorizado" }, { status: 401 });
    },
  };
}

export function attemptsInsertRoute(
  table: string,
  id = 123,
  status = 201,
): MockRoute {
  return {
    match: (url, method) =>
      method === "POST" && url.includes(`/rest/v1/${table}`),
    respond: () => jsonResponse([{ id }], { status }),
  };
}

export function attemptsCountRoute(
  table: string,
  total: number,
  status = 200,
): MockRoute {
  return {
    match: (url, method) =>
      method === "GET" && url.includes(`/rest/v1/${table}?select=id`),
    respond: () =>
      new Response("[]", {
        status,
        headers: {
          "content-type": "application/json",
          "content-range": `0-0/${total}`,
        },
      }),
  };
}

export function rpcRoute(
  name: string,
  result: unknown,
  status = 200,
): MockRoute {
  return {
    match: (url, method) =>
      method === "POST" && url.includes(`/rest/v1/rpc/${name}`),
    respond: () => jsonResponse(result, { status }),
  };
}
