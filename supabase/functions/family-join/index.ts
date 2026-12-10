// family-join — unirse a una familia con rate limit por usuario.
//
// POST { invite_code: "..." } con Authorization: Bearer <JWT de usuario>.
// Límite: 20 intentos/hora por usuario en family_join_attempts. Se cuentan
// antes de la RPC y, si la RPC falla (código inválido/caducado, cuotas, etc.),
// el fallo se registra con service_role: los fallos también cuentan. Si acierta,
// la propia RPC inserta su intento (sin duplicar). La RPC lazarillo_join_family
// se llama con el JWT del llamante: la RLS y los permisos siguen siendo suyos.
//
// Respuesta 200: { family_id: "<uuid>" }.
// Errores al cliente: genéricos (no se distingue código inválido de cuota).

import { createGuardedRpcHandler } from "../_shared/guarded_rpc.ts";

const handler = createGuardedRpcHandler({
  attemptsTable: "family_join_attempts",
  limitPerHour: 20,
  rpcName: "lazarillo_join_family",
  genericError: "no se pudo unir a la familia",
  buildRpcBody: (body) => ({
    p_invite_code: typeof body.invite_code === "string"
      ? body.invite_code
      : "",
  }),
  successBody: (result) => ({ family_id: result }),
});

if (import.meta.main) {
  Deno.serve(handler);
}

export { handler };
