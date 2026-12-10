// Tests Deno de device-claim con fetch simulado (sin red ni Supabase real).
// Ejecutar: deno test --allow-env device-claim/test.ts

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

const TABLE = "device_claim_attempts";
const RPC = "lazarillo_claim_device";
const GENERIC = "no se pudo completar la operación";

function claimRequest(
  body: string = JSON.stringify({ elder_id: "carmen-a1b2c3", code: "abc123" }),
  jwt: string | null = USER_JWT,
): Request {
  const headers: Record<string, string> = {
    "content-type": "application/json",
  };
  if (jwt) headers.authorization = `Bearer ${jwt}`;
  return new Request("http://localhost/device-claim", {
    method: "POST",
    headers,
    body,
  });
}

Deno.test("device-claim: éxito cuenta antes, mapea parámetros y NO duplica intento", async () => {
  const mock = installFetchMock([
    authRoute(),
    attemptsCountRoute(TABLE, 2),
    rpcRoute(RPC, null),
  ]);
  try {
    const res = await handler(claimRequest());
    if (res.status !== 200) throw new Error(`status ${res.status}`);
    const json = await res.json();
    if (json.ok !== true) throw new Error(`body ${JSON.stringify(json)}`);

    const order = mock.calls.map((c) => `${c.method} ${c.url}`);
    if (order.length !== 3) throw new Error(`llamadas: ${order.join(" | ")}`);
    if (mock.calls.some((c) => c.method === "POST" &&
      c.url.includes(`/rest/v1/${TABLE}`))) {
      throw new Error("éxito: la Edge Function duplicó el intento de la RPC");
    }

    const rpc = mock.calls.find((c) => c.url.includes(`/rpc/${RPC}`));
    if (!rpc) throw new Error("RPC no llamada");
    if (rpc.headers.get("authorization") !== `Bearer ${USER_JWT}`) {
      throw new Error("la RPC no usa el JWT del llamante");
    }
    if (!rpc.body?.includes('"p_elder_id":"carmen-a1b2c3"')) {
      throw new Error(`parámetros RPC: ${rpc.body}`);
    }
    if (!rpc.body?.includes('"p_code":"abc123"')) {
      throw new Error(`parámetros RPC: ${rpc.body}`);
    }
  } finally {
    mock.restore();
  }
});

Deno.test("device-claim: RPC falla -> intento registrado y error genérico", async () => {
  const mock = installFetchMock([
    authRoute(),
    attemptsCountRoute(TABLE, 3),
    rpcRoute(RPC, { message: "código no válido o ya usado" }, 400),
    attemptsInsertRoute(TABLE, 502),
  ]);
  try {
    const res = await handler(claimRequest());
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
  } finally {
    mock.restore();
  }
});

Deno.test("device-claim: 11º intento en la hora -> 429 sin RPC ni intento", async () => {
  const mock = installFetchMock([
    authRoute(),
    attemptsCountRoute(TABLE, 10),
    rpcRoute(RPC, null),
    attemptsInsertRoute(TABLE, 503),
  ]);
  try {
    const res = await handler(claimRequest());
    if (res.status !== 429) throw new Error(`status ${res.status}`);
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

Deno.test("device-claim: sin JWT -> 401 sin llamadas de red", async () => {
  const mock = installFetchMock([]);
  try {
    const res = await handler(claimRequest(undefined, null));
    if (res.status !== 401) throw new Error(`status ${res.status}`);
    if (mock.calls.length !== 0) {
      throw new Error(`fetch inesperado: ${mock.calls.length}`);
    }
  } finally {
    mock.restore();
  }
});

Deno.test("device-claim: fallo al contar intentos -> 503 fail closed", async () => {
  const mock = installFetchMock([
    authRoute(),
    attemptsCountRoute(TABLE, 0, 500),
    rpcRoute(RPC, null),
  ]);
  try {
    const res = await handler(claimRequest());
    if (res.status !== 503) throw new Error(`status ${res.status}`);
    if (mock.calls.some((c) => c.url.includes(`/rpc/${RPC}`))) {
      throw new Error("se llamó a la RPC sin poder contar");
    }
  } finally {
    mock.restore();
  }
});
