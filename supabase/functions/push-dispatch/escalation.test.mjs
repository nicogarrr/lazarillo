// Evals de la politica de escalado (_shared/escalation.ts), sin red.
// Uso: node supabase/functions/push-dispatch/escalation.test.mjs
// Cada escenario es un caso de piloto realista: si la politica cambia,
// estos casos dicen que comportamiento se rompe antes de desplegar nada.

import assert from "node:assert/strict";
import { decideEscalation } from "../_shared/escalation.ts";

let n = 0;
function caso(nombre, input, esperado) {
  const d = decideEscalation(input);
  assert.equal(d.action, esperado, `${nombre}: esperaba ${esperado}, salio ${d.action} (${d.reason})`);
  n++;
  console.log(`ok: ${nombre} -> ${d.action}`);
}

const base = { ageMinutes: 0, step: 0, acknowledged: false, resolved: false, confirmations: [] };

// CRITICO (SOS/caida candidata): cadena completa 0/2/5/10.
caso("critico recien ocurrido avisa a la familia",
  { ...base, level: "CRITICO" }, "notify_family");
caso("critico a 1 min con paso 1 hecho aun no reavisa",
  { ...base, level: "CRITICO", ageMinutes: 1, step: 1 }, "none");
caso("critico a 2 min sin acuse reavisa",
  { ...base, level: "CRITICO", ageMinutes: 2, step: 1 }, "renotify_family");
caso("critico a 5 min sin acuse pasa a cadena de llamadas",
  { ...base, level: "CRITICO", ageMinutes: 5, step: 2 }, "call_chain");
caso("critico a 10 min guia a una persona, nunca llama solo al 112",
  { ...base, level: "CRITICO", ageMinutes: 10, step: 3 }, "emergency_guidance");
caso("critico con escalado agotado se detiene",
  { ...base, level: "CRITICO", ageMinutes: 90, step: 4 }, "none");
caso("critico de madrugada NO se silencia",
  { ...base, level: "CRITICO", quietHours: true }, "notify_family");
caso("critico acusado sin voy/llamo sigue escalando (ver no es ir)",
  { ...base, level: "CRITICO", ageMinutes: 2, step: 1, acknowledged: true }, "renotify_family");

// Confirmaciones de la familia.
caso("voy detiene el escalado",
  { ...base, level: "CRITICO", ageMinutes: 6, step: 2, confirmations: ["voy"] }, "none");
caso("llamo detiene el escalado",
  { ...base, level: "AVISO", ageMinutes: 20, step: 1, confirmations: ["llamo"] }, "none");
caso("no_puedo adelanta el siguiente paso aunque no toque por tiempo",
  { ...base, level: "CRITICO", ageMinutes: 1, step: 1, confirmations: ["no_puedo"] }, "renotify_family");
caso("resuelto detiene todo",
  { ...base, level: "CRITICO", ageMinutes: 6, step: 2, resolved: true }, "none");
caso("confirmacion resuelto detiene todo",
  { ...base, level: "AVISO", ageMinutes: 20, step: 1, confirmations: ["resuelto"] }, "none");

// AVISO / VIGILANCIA / INFO.
caso("aviso recien ocurrido avisa",
  { ...base, level: "AVISO" }, "notify_family");
caso("aviso acusado se detiene",
  { ...base, level: "AVISO", ageMinutes: 20, step: 1, acknowledged: true }, "none");
caso("aviso en horario de silencio espera",
  { ...base, level: "AVISO", quietHours: true }, "none");
caso("aviso a 60 min sin acuse pasa a cadena de llamadas",
  { ...base, level: "AVISO", ageMinutes: 60, step: 2 }, "call_chain");
caso("vigilancia va al resumen, no interrumpe",
  { ...base, level: "VIGILANCIA", ageMinutes: 120 }, "digest");
caso("info nunca escala",
  { ...base, level: "INFO", ageMinutes: 120 }, "none");
caso("nivel desconocido no escala (falla cerrado)",
  { ...base, level: "OTRO", ageMinutes: 120 }, "none");

// nextInMinutes coherente para programar el siguiente claim.
const d = decideEscalation({ ...base, level: "CRITICO", ageMinutes: 0, step: 1 });
assert.equal(d.nextInMinutes, 2, "tras avisar, el reaviso toca en 2 min");
console.log("ok: nextInMinutes programa el siguiente paso");

console.log(`TODAS LAS EVALS DE ESCALADO OK (${n + 1})`);
