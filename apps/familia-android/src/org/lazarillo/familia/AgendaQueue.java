package org.lazarillo.familia;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Cola offline de la agenda de familia (docs/AGENDA.md §4): cambios que la
 * nube aún no ha aceptado. Núcleo puro, sin tipos Android ni JSON: quien
 * persiste y quien habla con la nube es FamilyStore, quien pinta es
 * AgendaScreen. Esto se prueba en la JVM (AgendaQueueTest).
 *
 * Reglas que este núcleo garantiza:
 * - Un cambio pendiente nunca se presenta como guardado: las etiquetas dicen
 *   que aún no está en la nube y que su móvil no lo ve.
 * - Cambiar/borrar se prepara al pulsar, con su versión monótona y la
 *   condición del updated_at leído; al volver la red se manda tal cual.
 * - Editar un cambio que aún no se ha intentado mandar lo fusiona (misma
 *   condición, versión mayor). Editar uno que ya se intentó y cuya respuesta
 *   se perdió encadena un cambio nuevo detrás: fusionarlo fingiría que la
 *   nube tiene el contenido nuevo cuando puede tener el anterior.
 * - Borrar una cita cuya creación pendiente nunca se intentó simplemente
 *   descarta la creación; si la creación pudo llegar, el borrado se encadena.
 * - Rechazada por la nube (códigos 22…, 23…, 42501, 54000) sale de
 *   pendientes con aviso y no se reintenta sola. Sin red, sin la migración
 *   023 (404 PGRST205), 429 o 5xx se queda pendiente para el próximo intento.
 */
final class AgendaQueue {
    private AgendaQueue() {}

    /** Tope de cambios pendientes: más que esto no se encola (y se dice). */
    static final int MAX_PENDING = 100;

    enum Kind { CREATE, UPDATE, DELETE }

    /** Qué pasó con un intento de envío, según la respuesta de la nube. */
    enum Verdict {
        /** La nube lo aceptó (o ya lo tenía con esta versión): sale de la cola. */
        DONE,
        /** Sin respuesta (sin red): se queda y se para de intentar el resto. */
        KEEP_OFFLINE,
        /** La nube no tiene la 023 todavía: se queda para cuando esté. */
        KEEP_UNAVAILABLE,
        /** Error pasajero de la nube (429/5xx): se queda, sin avisar aún. */
        KEEP_RETRY,
        /** La nube lo rechazó: sale de pendientes y se avisa con el motivo. */
        REJECTED
    }

    /** Un cambio pendiente de enviar. */
    static final class Op {
        String opId = "";
        Kind kind = Kind.CREATE;
        /** Contenido completo (en DELETE, el último conocido, para enseñarla). */
        AgendaCore.Event event = new AgendaCore.Event();
        /** Versión preparada al pulsar; se manda tal cual. */
        long versionAt;
        /**
         * updated_at leído de la nube: condición del PATCH. Vacío en CREATE y
         * en cambios encadenados tras otro pendiente (se resuelve al enviar
         * comprobando baseVersionAt, nunca pisando a ciegas).
         */
        String baseUpdatedAt = "";
        /** Versión de la fila sobre la que se preparó el cambio (0 en CREATE). */
        long baseVersionAt;
        long queuedAtMs;
        /** Ya se intentó mandar y la respuesta pudo perderse. */
        boolean attempted;
        /** Versión del último intento (para reconocer nuestra propia escritura). */
        long attemptedVersionAt;
        /** Ya se le dijo a la familia que quedó pendiente (no repetir el aviso). */
        boolean announcedPending;

        Op copy() {
            Op o = new Op();
            o.opId = opId;
            o.kind = kind;
            o.event = event == null ? null : event.copy();
            o.versionAt = versionAt;
            o.baseUpdatedAt = baseUpdatedAt;
            o.baseVersionAt = baseVersionAt;
            o.queuedAtMs = queuedAtMs;
            o.attempted = attempted;
            o.attemptedVersionAt = attemptedVersionAt;
            o.announcedPending = announcedPending;
            return o;
        }
    }

    /** Aviso que queda hasta que la familia lo lee: conflicto o rechazo. */
    static final class Notice {
        String noticeId = "";
        String elderId = "";
        String eventId = "";
        String title = "";
        String message = "";
        long atMs;

        Notice copy() {
            Notice n = new Notice();
            n.noticeId = noticeId;
            n.elderId = elderId;
            n.eventId = eventId;
            n.title = title;
            n.message = message;
            n.atMs = atMs;
            return n;
        }
    }

    enum EnqueueAction {
        /** Cambio nuevo en la cola. */
        QUEUED,
        /** Se fusionó con el pendiente que aún no se había intentado. */
        COALESCED,
        /** Quedó encadenado detrás de un pendiente ya intentado. */
        CHAINED,
        /** Borrar una creación nunca intentada: no queda nada que mandar. */
        DROPPED_CREATE,
        /** Ya había un borrado pendiente: no se duplica. */
        ALREADY_DELETING,
        /** Cola llena: no se encoló nada. */
        FULL
    }

    static final class EnqueueResult {
        final EnqueueAction action;
        /** El op resultante, o null si no queda ninguno (DROPPED_CREATE/FULL). */
        final Op op;

        EnqueueResult(EnqueueAction action, Op op) {
            this.action = action;
            this.op = op;
        }
    }

    // ------------------------------------------------------------------------------------------
    // Encolar (fusionar / encadenar)

    /**
     * Apunta un crear/cambiar. {@code isNew} solo es true para una cita que no
     * existe ni en la nube ni en la cola; editar una creación pendiente entra
     * con isNew=false y el id ya asignado. {@code knownVersionAt} es el mayor
     * version_at conocido fuera de la cola (nube y refusal, §4): la versión
     * preparada lo supera siempre, y también supera a cualquier pendiente.
     * {@code inFlightOpIds} son los ops que se están mandando ahora mismo:
     * cuentan como intentados.
     */
    static EnqueueResult enqueueSave(List<Op> queue, AgendaCore.Event draft, boolean isNew,
                                     long nowMs, long knownVersionAt, List<String> inFlightOpIds,
                                     String newOpId) {
        Op last = lastFor(queue, draft.id);
        if (!isNew && last != null && last.kind != Kind.DELETE
                && !last.attempted && !inFlight(inFlightOpIds, last)) {
            // Aún no se ha intentado: el contenido nuevo sustituye al pendiente,
            // con la misma condición y una versión mayor que todo lo conocido.
            last.event = draft.copy();
            last.versionAt = AgendaCore.nextVersion(nowMs,
                    Math.max(last.versionAt, knownVersionAt));
            last.queuedAtMs = nowMs;
            return new EnqueueResult(EnqueueAction.COALESCED, last);
        }
        if (queue.size() >= MAX_PENDING) return new EnqueueResult(EnqueueAction.FULL, null);
        Op op = new Op();
        op.opId = newOpId;
        op.event = draft.copy();
        op.queuedAtMs = nowMs;
        long previous = knownVersionAt;
        if (last != null) previous = Math.max(previous, last.versionAt);
        if (isNew && last == null) {
            op.kind = Kind.CREATE;
            op.baseUpdatedAt = "";
            op.baseVersionAt = 0;
        } else if (last != null && last.kind != Kind.DELETE
                && (last.attempted || inFlight(inFlightOpIds, last))) {
            // Encadenado: se aplica sobre lo que deje el pendiente anterior,
            // comprobando su versión al enviar (baseUpdatedAt vacío).
            op.kind = Kind.UPDATE;
            op.baseUpdatedAt = "";
            op.baseVersionAt = last.versionAt;
        } else {
            op.kind = Kind.UPDATE;
            op.baseUpdatedAt = draft.updatedAt == null ? "" : draft.updatedAt;
            op.baseVersionAt = draft.versionAt;
            previous = Math.max(previous, draft.versionAt);
        }
        op.versionAt = AgendaCore.nextVersion(nowMs, previous);
        queue.add(op);
        return new EnqueueResult(
                op.kind == Kind.UPDATE && op.baseUpdatedAt.isEmpty() && last != null
                        ? EnqueueAction.CHAINED : EnqueueAction.QUEUED, op);
    }

    /**
     * Apunta un borrado preparado al pulsar «Borrar» (§4): tombstone con
     * versión nueva y la condición del updated_at leído, mandado tal cual
     * cuando haya red.
     */
    static EnqueueResult enqueueDelete(List<Op> queue, AgendaCore.Event event, long nowMs,
                                       long knownVersionAt, List<String> inFlightOpIds,
                                       String newOpId) {
        Op last = lastFor(queue, event.id);
        if (last != null && last.kind == Kind.DELETE) {
            return new EnqueueResult(EnqueueAction.ALREADY_DELETING, last);
        }
        if (last != null && last.kind == Kind.CREATE
                && !last.attempted && !inFlight(inFlightOpIds, last)) {
            // Nunca salió de este móvil: descartarla es todo el borrado.
            queue.remove(last);
            return new EnqueueResult(EnqueueAction.DROPPED_CREATE, null);
        }
        if (last != null && last.kind == Kind.UPDATE
                && !last.attempted && !inFlight(inFlightOpIds, last)) {
            // El cambio pendiente no llegó a intentarse: el borrado lo sustituye
            // con su misma condición (la fila de la nube no se ha movido).
            Op op = new Op();
            op.opId = last.opId;
            op.kind = Kind.DELETE;
            op.event = event.copy();
            op.baseUpdatedAt = last.baseUpdatedAt;
            op.baseVersionAt = last.baseVersionAt;
            op.queuedAtMs = nowMs;
            op.versionAt = AgendaCore.nextVersion(nowMs,
                    Math.max(last.versionAt, knownVersionAt));
            queue.set(queue.indexOf(last), op);
            return new EnqueueResult(EnqueueAction.COALESCED, op);
        }
        if (queue.size() >= MAX_PENDING) return new EnqueueResult(EnqueueAction.FULL, null);
        Op op = new Op();
        op.opId = newOpId;
        op.kind = Kind.DELETE;
        op.event = event.copy();
        op.queuedAtMs = nowMs;
        long previous = Math.max(knownVersionAt, event.versionAt);
        if (last != null) {
            // Encadenado tras una creación/cambio que pudo llegar a la nube.
            op.baseUpdatedAt = "";
            op.baseVersionAt = last.versionAt;
            previous = Math.max(previous, last.versionAt);
        } else {
            op.baseUpdatedAt = event.updatedAt == null ? "" : event.updatedAt;
            op.baseVersionAt = event.versionAt;
        }
        op.versionAt = AgendaCore.nextVersion(nowMs, previous);
        queue.add(op);
        return new EnqueueResult(
                last != null ? EnqueueAction.CHAINED : EnqueueAction.QUEUED, op);
    }

    private static boolean inFlight(List<String> inFlightOpIds, Op op) {
        return inFlightOpIds != null && inFlightOpIds.contains(op.opId);
    }

    /** Último op pendiente de esta cita, o null. */
    static Op lastFor(List<Op> queue, String eventId) {
        Op found = null;
        for (Op op : queue) {
            if (op.event != null && op.event.id.equals(eventId)) found = op;
        }
        return found;
    }

    static List<Op> forElder(List<Op> queue, String elderId) {
        List<Op> out = new ArrayList<>();
        for (Op op : queue) {
            if (op.event != null && op.event.elderId.equals(elderId)) out.add(op);
        }
        return out;
    }

    /** Mayor version_at pendiente de esta cita (0 si no hay ninguno). */
    static long pendingVersionFor(List<Op> queue, String eventId) {
        long max = 0;
        for (Op op : queue) {
            if (op.event != null && op.event.id.equals(eventId)) {
                max = Math.max(max, op.versionAt);
            }
        }
        return max;
    }

    // ------------------------------------------------------------------------------------------
    // Clasificar la respuesta de la nube (§4)

    private static final Pattern CODE = Pattern.compile(
            "\"code\"\\s*:\\s*\"([^\"]+)\"");

    /** Código de error de PostgREST/Postgres del cuerpo, o "" si no hay. */
    static String errorCode(String body) {
        if (body == null) return "";
        Matcher m = CODE.matcher(body);
        return m.find() ? m.group(1).trim() : "";
    }

    /** ¿Es un rechazo definitivo de la nube (§4: 22…, 23…, 42501, 54000)? */
    static boolean isRejectionCode(String code) {
        if (code == null || code.isEmpty()) return false;
        return code.startsWith("22") || code.startsWith("23")
                || code.equals("42501") || code.equals("54000");
    }

    /**
     * Qué hacer con el op tras una respuesta. {@code status} 0 = sin respuesta
     * (sin red). El 2xx con cero filas de un PATCH no se clasifica aquí: quien
     * envía lee la fila y decide si es nuestra escritura, un conflicto o que
     * ya no existe (nunca se pisa sin mirar).
     */
    static Verdict classify(int status, String body) {
        if (status == 0) return Verdict.KEEP_OFFLINE;
        if (status >= 200 && status < 300) return Verdict.DONE;
        String code = errorCode(body);
        if (status == 404 && code.equals("PGRST205")) {
            return Verdict.KEEP_UNAVAILABLE;
        }
        if (isRejectionCode(code)) return Verdict.REJECTED;
        if (status == 429 || status >= 500) return Verdict.KEEP_RETRY;
        if (status == 401 || status == 403) {
            // Sesión caducada o cuenta de solo lectura sin código 42501: puede
            // arreglarse al volver a entrar; no se tira el cambio en silencio.
            return Verdict.KEEP_RETRY;
        }
        if (status == 400 || status == 409 || status == 422) return Verdict.REJECTED;
        return Verdict.KEEP_RETRY;
    }

    /** Motivo del rechazo en lenguaje llano, para el aviso que queda. */
    static String rejectionMessage(String code, int status, String cloudMessage) {
        String title = "La nube no aceptó el cambio";
        if ("54000".equals(code)) {
            return title + ": su agenda está llena (300 cosas). "
                    + "Borra alguna cita y vuelve a apuntarla.";
        }
        if ("42501".equals(code) || status == 401 || status == 403) {
            return title + ": solo un admin de la familia puede cambiar la agenda.";
        }
        if (code != null && code.startsWith("22")) {
            return title + ": algún dato no vale para su agenda"
                    + (cloudMessage == null || cloudMessage.isEmpty() ? "." : cloudMessage + ".")
                    + " Si la hora de este móvil va adelantada, ponlo en hora y vuelve a guardarla.";
        }
        if (code != null && code.startsWith("23")) {
            return title + ": choca con una regla de su agenda"
                    + (cloudMessage == null || cloudMessage.isEmpty() ? "." : cloudMessage + ".");
        }
        return title + " (HTTP " + status + ")"
                + (cloudMessage == null || cloudMessage.isEmpty() ? "." : cloudMessage + ".");
    }

    static String conflictMessage(Kind kind) {
        if (kind == Kind.DELETE) {
            return "La cita cambió en la nube antes de que llegara el borrado, "
                    + "así que no se ha borrado. Mira la versión nueva y decide.";
        }
        return "La cita cambió en la nube antes de que llegara este cambio, "
                + "así que no se ha pisado. Mira la versión nueva y decide.";
    }

    static String goneMessage(Kind kind) {
        if (kind == Kind.DELETE) {
            return "La cita ya no estaba en la nube cuando llegó el borrado.";
        }
        return "La cita ya no está en la nube, así que el cambio no se ha guardado.";
    }

    // ------------------------------------------------------------------------------------------
    // Etiquetas honestas (nunca «guardado» antes de que la nube acepte)

    static String kindLabel(Kind kind) {
        switch (kind) {
            case CREATE: return "Nueva cita";
            case UPDATE: return "Cambio";
            default: return "Borrado";
        }
    }

    /** Línea de estado de un op pendiente: deja claro que aún no ha llegado. */
    static String pendingLabel(Op op) {
        switch (op.kind) {
            case CREATE:
                return "Pendiente de enviar: aún no está en la nube y su móvil no la ve.";
            case UPDATE:
                return "Cambio pendiente de enviar: su móvil aún ve la versión anterior.";
            default:
                return "Borrado pendiente de enviar: su móvil aún la ve.";
        }
    }

    static String queuedToast(Kind kind) {
        switch (kind) {
            case CREATE:
                return "Guardada en este móvil, pendiente de enviar. "
                        + "Su móvil aún no la ve: se mandará al volver la conexión.";
            case UPDATE:
                return "Cambio guardado en este móvil, pendiente de enviar. "
                        + "Su móvil aún ve la versión anterior.";
            default:
                return "Borrado guardado en este móvil, pendiente de enviar. "
                        + "Su móvil aún ve la cita.";
        }
    }

    static String sentToast(Kind kind) {
        switch (kind) {
            case CREATE: return "Cita apuntada. Su móvil la recoge en unos minutos.";
            case UPDATE: return "Cita cambiada. Su móvil la recoge en unos minutos.";
            default: return "Cita borrada. Dejará de avisarle.";
        }
    }

    // ------------------------------------------------------------------------------------------
    // Validación al cargar de disco (falla cerrado: lo ilegible no se manda)

    static boolean opLooksValid(Op op) {
        if (op == null || op.opId == null || op.opId.isEmpty() || op.event == null) return false;
        AgendaCore.Event e = op.event;
        if (e.id == null || e.elderId == null || e.elderId.isEmpty()) return false;
        if (!AgendaCore.idBoundTo(e.elderId, e.id)) return false;
        if (op.versionAt <= 0) return false;
        if (op.kind == Kind.DELETE) return true;
        try {
            AgendaCore.eventPayload(e, op.versionAt);
            return true;
        } catch (IllegalArgumentException bad) {
            return false;
        }
    }

    static Kind kindFromName(String name) {
        if (name == null) return null;
        try {
            return Kind.valueOf(name.trim().toUpperCase(Locale.ROOT));
        } catch (IllegalArgumentException bad) {
            return null;
        }
    }
}
