// Runner Node (>=22, type stripping) para los tests Deno de family-join y
// device-claim, sin instalar Deno: shim minimo de Deno.test/env/serve y
// ejecucion secuencial de los casos registrados. Los tests siguen siendo
// los mismos ficheros test.ts que corre `deno test --allow-env`; esto solo
// cambia el ejecutor, no los casos. Sin red: fetch va simulado en los tests.
//
// Uso: node --experimental-strip-types supabase/functions/test_node.mjs
const casos = [];
const env = new Map();
globalThis.Deno = {
  env: {
    get: (k) => env.get(k),
    set: (k, v) => env.set(k, String(v)),
    delete: (k) => env.delete(k),
  },
  serve: () => {},
  test: (nombre, fn) => casos.push({ nombre, fn }),
};

await import("./family-join/test.ts");
await import("./device-claim/test.ts");

let fallos = 0;
for (const { nombre, fn } of casos) {
  try {
    await fn();
    console.log(`ok: ${nombre}`);
  } catch (e) {
    fallos++;
    console.error(`FALLO: ${nombre}\n  ${e?.stack ?? e}`);
  }
}
if (casos.length === 0) {
  console.error("FALLO: ningun caso registrado (imports rotos?)");
  process.exit(1);
}
if (fallos > 0) {
  console.error(`${fallos}/${casos.length} casos de Edge Functions fallaron`);
  process.exit(1);
}
console.log(`TODOS LOS ENSAYOS family-join + device-claim OK (${casos.length})`);
