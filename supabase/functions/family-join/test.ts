// Tests Deno de family-join con fetch simulado (sin red ni Supabase real).
// Ejecutar: deno test --allow-env family-join/test.ts

import { handler } from "./index.ts";
import {
  attemptsCountRoute,
  attemptsInsertRoute,
  authRoute,
  installFetchMock,
  rpcRoute,
  setSupabaseEnv,
  USER_ID,
  USER_JWT,
} from "../_shared/test_mocks.ts";

setSupabaseEnv();

const TABLE = "family_join_attempts";
const RPC = "lazarillo_join_family";
const GENERIC = "no se pudo unir a la familia";

function joinRequest(
  body: string = JSON.stringify({ invite_code: "code-15" }),
  jwt: string | null = USER_JWT,
): Request {
  const headers: Record<string, string> = {
    "content-type": "application/json",
  };
  if (jwt) headers.authorization = `Bearer ${jwt}`;
  return new Request("http://localhost/family-join", {
    method: "POST",
    headers,
    body,
  });
}

Deno.test("family-join: sin Authorization -> 401 sin llamadas de red", async () => {
  const mock = installFetchMock([]);
  try {
    const res = await handler(joinRequest(undefined, null));
    if (res.status !== 401) throw new Error(`status ${res.status}`);
    if (mock.calls.length !== 0) {
      throw new Error(`fetch inesperado: ${mock.calls.length}`);
    }
  } finally {
    mock.restore();
  }
});

Deno.test("family-join: JWT inválido (clave anon) -> 401", async () => {
  const mock = installFetchMock([authRoute()]);
  try {
    const res = await handler(joinRequest(undefined, "anon-test"));
    if (res.status !== 401) throw new Error(`status ${res.status}`);
    if (mock.calls.length !== 1) {
      throw new Error(`fetch inesperado: ${mock.calls.length}`);
    }
  } finally {
    mock.restore();
  }
});

Deno.test("family-join: éxito cuenta antes, llama RPC con JWT y NO duplica intento", async () => {
  const mock = installFetchMock([
    authRoute(),
    attemptsCountRoute(TABLE, 3),
    rpcRoute(RPC, "fam-1"),
  ]);
  try {
    const res = await handler(joinRequest());
    if (res.status !== 200) throw new Error(`status ${res.status}`);
    const json = await res.json();
    if (json.family_id !== "fam-1") {
      throw new Error(`family_id ${JSON.stringify(json)}`);
    }

    const order = mock.calls.map((c) => `${c.method} ${c.url}`);
    if (order.length !== 3) throw new Error(`llamadas: ${order.join(" | ")}`);
    if (!order[0].includes("/auth/v1/user")) throw new Error("auth no primero");
    if (!order[1].includes(`/rest/v1/${TABLE}?select=id`)) {
      throw new Error("no se contó antes de la RPC");
    }
    const countCall = mock.calls[1];
    if (countCall.headers.get("prefer") !== "count=exact") {
      throw new Error("no se contó (Prefer: count=exact)");
    }
    if (countCall.headers.get("authorization") !== "Bearer service-test") {
      throw new Error("el conteo no usa service_role");
    }
    if (!order[2].includes(`/rpc/${RPC}`)) throw new Error("RPC no llamada");
    if (mock.calls.some((c) => c.method === "POST" &&
      c.url.includes(`/rest/v1/${TABLE}`))) {
      throw new Error("éxito: la Edge Function duplicó el intento de la RPC");
    }

    const rpc = mock.calls[2];
    if (rpc.headers.get("authorization") !== `Bearer ${USER_JWT}`) {
      throw new Error("la RPC no usa el JWT del llamante");
    }
    if (!rpc.body?.includes("code-15")) throw new Error("código no enviado");
  } finally {
    mock.restore();
  }
});

Deno.test("family-join: si la RPC falla, el intento se registra y el error es genérico", async () => {
  const mock = installFetchMock([
    authRoute(),
    attemptsCountRoute(TABLE, 4),
    rpcRoute(RPC, { message: "código de invitación no válido" }, 400),
    attemptsInsertRoute(TABLE, 322),
  ]);
  try {
    const res = await handler(joinRequest());
    if (res.status !== 400) throw new Error(`status ${res.status}`);
    const json = await res.json();
    if (json.error !== GENERIC) throw new Error(`error ${JSON.stringify(json)}`);

    const insert = mock.calls.find((c) => c.method === "POST" &&
      c.url.includes(`/rest/v1/${TABLE}`));
    if (!insert) throw new Error("el fallo no se registró como intento");
    if (insert.headers.get("authorization") !== "Bearer service-test") {
      throw new Error("el intento fallido no usa service_role");
    }
    if (!insert.body?.includes(USER_ID)) throw new Error("insert sin user_id");
    if (mock.calls.some((c) => c.method === "DELETE")) {
      throw new Error("no debe borrarse ningún intento");
    }
  } finally {
    mock.restore();
  }
});

Deno.test("family-join: 21º intento en la hora -> 429 sin RPC ni intento", async () => {
  const mock = installFetchMock([
    authRoute(),
    attemptsCountRoute(TABLE, 20),
    rpcRoute(RPC, "no-debe-llamarse"),
    attemptsInsertRoute(TABLE, 323),
  ]);
  try {
    const res = await handler(joinRequest());
    if (res.status !== 429) throw new Error(`status ${res.status}`);
    const json = await res.json();
    if (json.error !== GENERIC) throw new Error(`error ${JSON.stringify(json)}`);
    if (mock.calls.some((c) => c.url.includes(`/rpc/${RPC}`))) {
      throw new Error("se llamó a la RPC por encima del límite");
    }
    if (mock.calls.some((c) => c.method === "POST" &&
      c.url.includes(`/rest/v1/${TABLE}`))) {
      throw new Error("un intento bloqueado no debe alargar el bloqueo");
    }
  } finally {
    mock.restore();
  }
});

Deno.test("family-join: fallo al contar intentos -> 503 fail closed", async () => {
  const mock = installFetchMock([
    authRoute(),
    attemptsCountRoute(TABLE, 0, 500),
    rpcRoute(RPC, "no-debe-llamarse"),
  ]);
  try {
    const res = await handler(joinRequest());
    if (res.status !== 503) throw new Error(`status ${res.status}`);
    if (mock.calls.some((c) => c.url.includes(`/rpc/${RPC}`))) {
      throw new Error("se llamó a la RPC sin poder contar");
    }
  } finally {
    mock.restore();
  }
});

Deno.test("family-join: GET -> 405", async () => {
  const mock = installFetchMock([]);
  try {
    const res = await handler(
      new Request("http://localhost/family-join", { method: "GET" }),
    );
    if (res.status !== 405) throw new Error(`status ${res.status}`);
  } finally {
    mock.restore();
  }
});

Deno.test("family-join: JSON inválido -> 400 sin insertar intento", async () => {
  const mock = installFetchMock([authRoute()]);
  try {
    const res = await handler(joinRequest("{no-es-json"));
    if (res.status !== 400) throw new Error(`status ${res.status}`);
    if (mock.calls.length !== 1) {
      throw new Error(`se registró un intento con JSON inválido: ${mock.calls.length}`);
    }
  } finally {
    mock.restore();
  }
});

Deno.test("family-join: content-range ilegible -> 503 fail closed", async () => {
  const mock = installFetchMock([
    authRoute(),
    {
      match: (url, method) =>
        method === "GET" && url.includes(`/rest/v1/${TABLE}`),
      respond: () =>
        new Response("[]", {
          status: 200,
          headers: { "content-range": "0-0/*" },
        }),
    },
    rpcRoute(RPC, "no-debe-llamarse"),
    attemptsInsertRoute(TABLE, 325),
  ]);
  try {
    const res = await handler(joinRequest());
    if (res.status !== 503) throw new Error(`status ${res.status}`);
    if (mock.calls.some((c) => c.method === "POST" &&
      c.url.includes(`/rest/v1/${TABLE}`))) {
      throw new Error("no debe registrar intento si no pudo contar");
    }
  } finally {
    mock.restore();
  }
});
