// escalation.ts - politica pura de escalado de avisos a la familia.
//
// Sin red, sin BD y sin relojes propios: decide el siguiente paso a partir
// del estado del aviso. La usan push-dispatch (canal real tras flag) y los
// ensayos/evals; el claim de avisos vencidos vive en la migracion 022
// (lazarillo_claim_due_escalations) y las confirmaciones de la familia en
// lazarillo_confirm_alert.
//
// Reglas de seguridad que NO se negocian aqui:
//   * Un CRITICO nunca se silencia por horario nocturno ni por "no molestar".
//   * El escalado nunca llama al 112 ni a teleasistencia por su cuenta: el
//     ultimo paso es GUIAR a una persona ("emergency_guidance") para que
//     decida y llame ella. Ver docs/EMERGENCIAS-112.md.
//   * Si alguien confirma "voy" o "llamo", el escalado se detiene: ya hay
//     una persona encargandose y seguir avisando solo genera ruido.
//   * "no_puedo" no detiene nada: acelera al siguiente paso, porque esa
//     persona acaba de decir que no puede atenderlo.
//   * Resuelto o acusado sin confirmacion de accion: se detiene el ruido,
//     pero un CRITICO acusado sin "voy/llamo" sigue escalando (ver el aviso
//     no es atenderlo).

export type AlertLevel = "INFO" | "VIGILANCIA" | "AVISO" | "CRITICO";
export type ConfirmationKind = "voy" | "llamo" | "no_puedo" | "resuelto";
export type EscalationAction =
  | "none"
  | "notify_family"
  | "renotify_family"
  | "call_chain"
  | "emergency_guidance"
  | "digest";

export interface EscalationInput {
  level: string;
  /** Minutos desde que ocurrio el aviso (reloj del llamante). */
  ageMinutes: number;
  /** Paso de escalado ya ejecutado (0 = aun ninguno). */
  step: number;
  acknowledged: boolean;
  resolved: boolean;
  confirmations: ConfirmationKind[];
  /** true si la familia esta en horario de silencio configurado. */
  quietHours?: boolean;
}

export interface EscalationDecision {
  action: EscalationAction;
  /** Paso que queda ejecutado tras esta decision (sin cambio si none/digest). */
  nextStep: number;
  /** Minutos hasta el siguiente paso; null si no hay siguiente paso. */
  nextInMinutes: number | null;
  reason: string;
}

// Tiempos (minutos desde el aviso) en que toca cada paso, por nivel.
// CRITICO: avisar ya, reavisar a los 2, cadena de llamadas a los 5 y guia
// de emergencia a una persona a los 10. AVISO: ya, 15 y 60. VIGILANCIA no
// interrumpe: va al resumen. INFO nunca escala.
const SCHEDULE: Record<string, { at: number[]; actions: EscalationAction[] }> = {
  CRITICO: {
    at: [0, 2, 5, 10],
    actions: ["notify_family", "renotify_family", "call_chain", "emergency_guidance"],
  },
  AVISO: {
    at: [0, 15, 60],
    actions: ["notify_family", "renotify_family", "call_chain"],
  },
};

function stop(reason: string, step: number): EscalationDecision {
  return { action: "none", nextStep: step, nextInMinutes: null, reason };
}

export function decideEscalation(input: EscalationInput): EscalationDecision {
  const level = (input.level ?? "").trim().toUpperCase();
  const step = Math.max(0, Math.floor(input.step || 0));
  const age = Math.max(0, input.ageMinutes || 0);
  const confirmations = input.confirmations ?? [];

  if (input.resolved || confirmations.includes("resuelto")) {
    return stop("resuelto: no se escala mas", step);
  }
  if (confirmations.includes("voy") || confirmations.includes("llamo")) {
    return stop("un familiar confirmo que se encarga (voy/llamo)", step);
  }
  if (level === "INFO") return stop("INFO nunca escala", step);
  if (level === "VIGILANCIA") {
    return {
      action: "digest",
      nextStep: step,
      nextInMinutes: null,
      reason: "VIGILANCIA va al resumen, no interrumpe",
    };
  }
  const schedule = SCHEDULE[level];
  if (!schedule) return stop(`nivel desconocido (${level || "vacio"}): no se escala`, step);

  // Acusado ("me encargo" sin decir voy/llamo) detiene AVISO, pero un
  // CRITICO acusado sin accion confirmada sigue escalando: ver no es ir.
  if (input.acknowledged && level !== "CRITICO") {
    return stop("acusado por la familia", step);
  }

  // "no_puedo" adelanta el siguiente paso a ahora mismo.
  const accelerate = confirmations.includes("no_puedo");

  // Horario de silencio: retrasa AVISO hasta que acabe (lo decide el
  // llamante reintentando), nunca un CRITICO.
  if (input.quietHours && level !== "CRITICO" && step === 0 && !accelerate) {
    return {
      action: "none",
      nextStep: step,
      nextInMinutes: 30,
      reason: "horario de silencio: AVISO espera, CRITICO nunca espera",
    };
  }

  const nextIndex = step; // step = pasos ya ejecutados; toca el indice step
  if (nextIndex >= schedule.at.length) {
    return stop("escalado agotado: queda en manos de personas", step);
  }
  const dueAt = schedule.at[nextIndex];
  if (!accelerate && age < dueAt) {
    return {
      action: "none",
      nextStep: step,
      nextInMinutes: Math.ceil(dueAt - age),
      reason: `aun no toca el paso ${nextIndex + 1} (a los ${dueAt} min)`,
    };
  }
  const following = schedule.at[nextIndex + 1];
  return {
    action: schedule.actions[nextIndex],
    nextStep: nextIndex + 1,
    nextInMinutes: following === undefined ? null : Math.max(0, following - age),
    reason: accelerate
      ? "un familiar dijo que no puede: se adelanta el siguiente paso"
      : `toca el paso ${nextIndex + 1} de ${level} (a los ${dueAt} min)`,
  };
}
