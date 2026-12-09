// Ensayo de emtusa-bus bajo Node >= 22 (type stripping) con shim de Deno y fetch
// simulado. No toca la red. Uso:  node --experimental-strip-types test.mjs
// (en Node 22.x basta `node test.mjs`; añadir el flag si tu versión lo pide).
import assert from "node:assert/strict";
import { pathToFileURL, fileURLToPath } from "node:url";
import { resolve, dirname, join } from "node:path";
import { tmpdir } from "node:os";
import { copyFileSync, rmSync } from "node:fs";

const realNow = Date.now; let delta = 0; Date.now = () => realNow() + delta;
const avanza = (ms) => { delta += ms; };
const SECRETO_USER = "usuario.secreto@ejemplo.test";
const SECRETO_PASS = "clave-super-secreta-123";
let modo = {};            // comportamiento de EMTUSA en cada caso
let llamadas = [];        // registro de URLs pedidas
let jwtValidos = new Set(["jwt-usuario"]);

let sinSecretos = false;      // el siguiente import de la función arranca sin credenciales EMTUSA
globalThis.Deno = {
  env: { get: (k) => ({
    SUPABASE_URL: "https://stub.supabase.co", SUPABASE_ANON_KEY: "anon-key",
    ...(sinSecretos ? {} : { EMTUSA_USER: SECRETO_USER, EMTUSA_PASS: SECRETO_PASS }),
  })[k] },
  serve: (h) => { globalThis.__h = h; },
};
globalThis.fetch = async (url, opts = {}) => {
  const u = String(url);
  llamadas.push({ u, body: opts.body ? String(opts.body) : "" });
  if (u.endsWith("/auth/v1/user")) {
    if (modo.authCaida) throw new TypeError("auth inalcanzable");
    if (modo.anonimo) return new Response(JSON.stringify({ is_anonymous: true }), { status: 200 });
    const t = (opts.headers?.Authorization ?? "").replace("Bearer ", "");
    return jwtValidos.has(t) ? new Response("{}", { status: 200 }) : new Response("{}", { status: 401 });
  }
  if (u.includes("/rest/v1/elder_bus_stops")) {
    return new Response(JSON.stringify([
      { idparada: 2, descripcion: "UNO", position: 0 },
      { idparada: 3, descripcion: "DOS", position: 1 },
    ]), { status: 200 });
  }
  if (u.endsWith("/login")) {
    if (modo.loginRed) throw new TypeError(`error sending request for url (${u}?${opts.body})`);
    if (modo.loginFalla) return new Response("{}", { status: 500 });
    modo.logins = (modo.logins ?? 0) + 1;
    return new Response(JSON.stringify({ access_token: "tok" + modo.logins, expires_in: 3600 }), { status: 200 });
  }
  if (u.includes("paradas/parada/2")) {
    (modo.tokensP2 ??= []).push(String(opts.headers?.Authorization ?? ""));
    if (modo.p2_401_una_vez && !modo._hecho) { modo._hecho = true; return new Response("{}", { status: 401 }); }
    if (modo.p2_sin_campo) return new Response(JSON.stringify({ idparada: 2 }), { status: 200 });
    return new Response(JSON.stringify({ llegadas: [] }), { status: 200 });
  }
  if (u.includes("paradas/parada/3")) {
    if (modo.p3_falla) return new Response("{}", { status: 500 });
    return new Response(JSON.stringify({ llegadas: [{ minutos: 5, linea: { codigo: "6" }, trayecto: { destino: "X" } }] }), { status: 200 });
  }
  return new Response("no stub " + u, { status: 500 });
};

await import(pathToFileURL(resolve(process.argv[1] ?? "index.ts")).href.replace(/test\.mjs$/, "index.ts"));
const h = globalThis.__h;
const mk = (body, jwt = "jwt-usuario") => new Request("https://fn/emtusa-bus", {
  method: "POST", headers: { "Content-Type": "application/json", ...(jwt ? { Authorization: `Bearer ${jwt}` } : {}) },
  body: JSON.stringify(body),
});
const nuevo = () => { modo = {}; llamadas = []; };
let n = 0; const ok = (m) => { n++; console.log("ok:", m); };

// 1. Fuga de credenciales: ni la URL del login las lleva, ni el 502 las devuelve.
nuevo(); modo.loginRed = true;
let r = await h(mk({ action: "arrivals", elder_id: "carmen" }));
let txt = await r.text();
assert.equal(r.status, 200); // una parada que falla no tumba la respuesta (fix 5)
assert.ok(!txt.includes(SECRETO_USER) && !txt.includes(SECRETO_PASS), "respuesta sin credenciales");
assert.ok(llamadas.filter(c => c.u.endsWith("/login")).every(c => !c.u.includes("password=")), "credenciales fuera de la URL");
ok("1a. error de red con URL+credenciales: la respuesta no las filtra y el login no las lleva en la URL");
nuevo(); modo.loginRed = true;
r = await h(mk({ action: "paradas", q: "uno" })); txt = await r.text();
assert.equal(r.status, 502);
assert.ok(!txt.includes(SECRETO_USER) && !txt.includes(SECRETO_PASS) && !txt.includes("login"));
assert.equal(JSON.parse(txt).error, "no se pudo consultar el bus ahora mismo");
ok("1b. paradas con login caído: 502 genérico, sin credenciales ni URL");

// 2. anon / JWT sin usuario => 401 y NO se gasta la cuenta EMTUSA.
nuevo();
r = await h(mk({ action: "paradas", q: "uno" }, "anon-key"));
assert.equal(r.status, 401);
assert.equal(llamadas.filter(c => c.u.includes("emtusasiri")).length, 0);
ok("2a. clave anon rechazada (401) sin tocar EMTUSA");
r = await h(mk({ action: "paradas", q: "uno" }, null));
assert.equal(r.status, 401);
ok("2b. sin Authorization: 401");

// 3. Caché negativa: 3 llamadas con login caído => 1 solo intento de login.
avanza(120_000); nuevo(); modo.loginFalla = true;
for (let i = 0; i < 3; i++) await h(mk({ action: "paradas", q: "uno" }));
assert.equal(llamadas.filter(c => c.u.endsWith("/login")).length, 1, "un solo login en 60 s");
ok("3. caché negativa: 3 llamadas, 1 login");

// (la caché negativa sigue activa en este aislado; esperamos a que caduque
// moviendo el reloj para el resto de casos)

// 4. Re-login si la API da 401 con token cacheado.
avanza(120_000); nuevo(); modo.p2_401_una_vez = true;
r = await h(mk({ action: "arrivals", elder_id: "carmen" }));
const j4 = await r.json();
assert.equal(r.status, 200);
assert.ok(Array.isArray(j4.paradas[0].llegadas), "la parada 2 acabó dando datos tras renovar");
assert.equal(modo.tokensP2.length, 2, "dos intentos a la parada 2");
assert.notEqual(modo.tokensP2[0], modo.tokensP2[1], "el reintento usa un token NUEVO, no el mismo");
assert.ok((modo.logins ?? 0) >= 1);
ok("4. 401 con token cacheado: renueva y reintenta una vez");

// 5. Ausente != vacío; fallo de una parada no tumba el resto.
avanza(40_000); nuevo(); modo.p2_sin_campo = true;
r = await h(mk({ action: "arrivals", elder_id: "carmen" }));
const j5 = await r.json();
assert.equal(r.status, 200);
assert.equal(j5.paradas[0].error, "sin datos ahora", "parada sin campo llegadas => error, no vacío");
assert.ok(!("llegadas" in j5.paradas[0]));
assert.equal(j5.paradas[1].llegadas[0].minutos, 5, "la otra parada sigue sirviendo");
assert.equal(j5.simulado, false);
ok("5a. falta 'llegadas' = error por parada (no vacío falso); la otra parada sigue");
avanza(40_000); nuevo(); modo.p3_falla = true;
r = await h(mk({ action: "arrivals", elder_id: "carmen" }));
const j5b = await r.json();
assert.deepEqual(j5b.paradas[0].llegadas, []); // lista vacía REAL es un dato válido
assert.equal(j5b.paradas[1].error, "sin datos ahora");
ok("5b. lista vacía real = dato válido; la parada rota va con error");

// 6. auth/v1/user caído => lado seguro: 401 y 0 llamadas a EMTUSA (fail-closed).
nuevo(); modo.authCaida = true;
r = await h(mk({ action: "paradas", q: "uno" }));
assert.equal(r.status, 401);
assert.equal(llamadas.filter(c => c.u.includes("emtusasiri")).length, 0);
ok("6. auth/v1/user no contesta: 401 y EMTUSA intacta");

// 7. Sesión anónima de Supabase (is_anonymous) rechazada.
nuevo(); modo.anonimo = true;
r = await h(mk({ action: "paradas", q: "uno" }));
assert.equal(r.status, 401);
assert.equal(llamadas.filter(c => c.u.includes("emtusasiri")).length, 0);
ok("7. sesión anónima de Supabase: 401");

// 8. Sin secrets EMTUSA => SIMULADO marcado (instancia nueva de la función).
sinSecretos = true;
// Node comparte el módulo aunque cambie la query: copia a un fichero temporal para una instancia nueva.
const dirFn = dirname(fileURLToPath(import.meta.url));
const copia = join(tmpdir(), `emtusa-bus-sim-${process.pid}.ts`);
copyFileSync(join(dirFn, "index.ts"), copia);
await import(pathToFileURL(copia).href);
rmSync(copia, { force: true });
const hSim = globalThis.__h;
assert.notEqual(hSim, h, "instancia nueva");
nuevo();
r = await hSim(mk({ action: "arrivals", elder_id: "carmen" }));
const j8 = await r.json();
assert.equal(j8.simulado, true);
assert.equal(llamadas.filter(c => c.u.includes("emtusasiri")).length, 0, "SIMULADO no toca EMTUSA");
assert.ok(j8.paradas[0].llegadas.every(l => l.destino === "SIMULADO"));
ok("8. sin secrets: simulado:true, destinos SIMULADO y 0 llamadas a EMTUSA");

console.log(`TODOS LOS ENSAYOS DE emtusa-bus OK (${n})`);
