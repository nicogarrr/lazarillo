// device-claim — vincular el móvil de un mayor con rate limit por usuario.
//
// POST { elder_id: "...", code: "..." } con Authorization: Bearer <JWT>.
// Límite: 10 intentos/hora por usuario en device_claim_attempts. Se cuentan
// antes de la RPC y, si la RPC falla (código inválido/caducado, cuotas,
// unique_violation del device único, etc.), el fallo se registra con
// service_role: los fallos también cuentan. Si acierta, la propia RPC inserta
// su intento (sin duplicar). La RPC lazarillo_claim_device se llama con el JWT
// del llamante.
//
// Respuesta 200: { ok: true }.
// Errores al cliente: genéricos (anti-oráculo de ids/códigos).

import { createGuardedRpcHandler } from "../_shared/guarded_rpc.ts";

const handler = createGuardedRpcHandler({
  attemptsTable: "device_claim_attempts",
  limitPerHour: 10,
  rpcName: "lazarillo_claim_device",
  genericError: "no se pudo completar la operación",
  buildRpcBody: (body) => ({
    p_elder_id: typeof body.elder_id === "string" ? body.elder_id : "",
    p_code: typeof body.code === "string" ? body.code : "",
  }),
  successBody: () => ({ ok: true }),
});

if (import.meta.main) {
  Deno.serve(handler);
}

export { handler };
