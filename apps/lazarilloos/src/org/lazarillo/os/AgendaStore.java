package org.lazarillo.os;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;

/**
 * Almacén local de la agenda en el móvil del mayor (docs/AGENDA.md §6).
 *
 * Flag seguro: {@code agenda_enabled} APAGADO por defecto, clave propia
 * fuera de perfiles/tile_ para que ningún perfil remoto lo encienda
 * (como internet_enabled). Con el flag apagado no se descarga nada, no
 * sale tarjeta, no se arma alarma y no se dice nada; apagarlo borra las
 * copias locales (títulos que pueden ser datos de salud, §9). Solo lo
 * enciende la familia en el panel con PIN (FamilyActivity), tras aplicar
 * la migración 023 en la nube y probar en un móvil real.
 */
final class AgendaStore {

    private AgendaStore() {}

    private static final String PREFS = "lazarillo_os_v2";
    private static final String K_ENABLED = "agenda_enabled";
    private static final String K_ELDER = "agenda_elder_id";
    private static final String K_EVENTS = "agenda_events";
    private static final String K_SEEN = "agenda_seen_versions";
    private static final String K_DELETED = "agenda_deleted_versions";
    private static final String K_ACKS = "agenda_ack_state";
    private static final String K_ACK_QUEUE = "agenda_ack_queue";
    private static final String K_REFUSALS = "agenda_refusal_queue";

    /** Como mucho 200 acks en cola; los de hace más de 7 días se tiran (§6.4). */
    static final int MAX_QUEUED_ACKS = 200;
    /** Memoria de versiones: como mucho 2000 citas (§6.3). */
    static final int MAX_SEEN_VERSIONS = 2000;

    private static SharedPreferences prefs(Context c) {
        Context storage = c.isDeviceProtectedStorage() ? c : c.createDeviceProtectedStorageContext();
        return storage.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    static boolean enabled(Context c) {
        return prefs(c).getBoolean(K_ENABLED, false);
    }

    static void setEnabled(Context c, boolean on) {
        prefs(c).edit().putBoolean(K_ENABLED, on).apply();
    }

    /** Apagar = borrar copias locales y colas; el flag queda apagado. */
    static void disableAndClear(Context c) {
        prefs(c).edit()
                .putBoolean(K_ENABLED, false)
                .remove(K_ELDER).remove(K_EVENTS).remove(K_SEEN).remove(K_DELETED)
                .remove(K_ACKS).remove(K_ACK_QUEUE).remove(K_REFUSALS)
                .apply();
    }

    /**
     * Si cambia el mayor del móvil se borra todo lo de la agenda (§6.3).
     * Devuelve true si el almacén es de este mayor (o estaba vacío).
     */
    static boolean bindElder(Context c, String elderId) {
        String owner = prefs(c).getString(K_ELDER, "");
        if (owner == null || owner.isEmpty()) {
            prefs(c).edit().putString(K_ELDER, elderId).apply();
            return true;
        }
        if (!owner.equals(elderId)) {
            boolean wasEnabled = enabled(c);
            disableAndClear(c);
            prefs(c).edit().putBoolean(K_ENABLED, wasEnabled)
                    .putString(K_ELDER, elderId).apply();
        }
        return true;
    }

    // ---- Citas aceptadas ----

    static List<AgendaRules.Event> events(Context c) {
        List<AgendaRules.Event> out = new ArrayList<>();
        if (!enabled(c)) return out;
        try {
            JSONArray arr = new JSONArray(prefs(c).getString(K_EVENTS, "[]"));
            for (int i = 0; i < arr.length(); i++) {
                AgendaRules.Event e = fromJson(arr.getJSONObject(i));
                if (e != null) out.add(e);
            }
        } catch (JSONException ignored) {
            // Almacén corrupto: sin agenda hasta la próxima descarga buena.
        }
        return out;
    }

    static void saveEvents(Context c, List<AgendaRules.Event> events) {
        JSONArray arr = new JSONArray();
        for (AgendaRules.Event e : events) arr.put(toJson(e));
        prefs(c).edit().putString(K_EVENTS, arr.toString()).apply();
    }

    static JSONObject toJson(AgendaRules.Event e) {
        JSONObject o = new JSONObject();
        try {
            o.put("id", e.id);
            o.put("title", e.title);
            o.put("place", e.place);
            o.put("event_date", e.dateIso);
            o.put("event_time", e.timeHm == null ? JSONObject.NULL : e.timeHm);
            o.put("repeat", e.repeat);
            o.put("remind_day_before", e.remindDayBefore);
            o.put("remind_same_day", e.remindSameDay);
            o.put("lead_minutes", e.leadMinutes);
            o.put("version_at", e.versionAt);
            o.put("schedule_changed_at",
                    e.scheduleChangedAt == null || e.scheduleChangedAt.isEmpty()
                            ? JSONObject.NULL : e.scheduleChangedAt);
        } catch (JSONException ignored) {}
        return o;
    }

    static AgendaRules.Event fromJson(JSONObject o) {
        if (o == null) return null;
        AgendaRules.Event e = new AgendaRules.Event();
        e.id = o.optString("id", "");
        e.title = o.optString("title", "");
        e.place = o.optString("place", "");
        e.dateIso = o.optString("event_date", "");
        e.timeHm = o.isNull("event_time") ? null
                : AgendaRules.timeHmFromRow(o.optString("event_time", ""));
        e.repeat = o.optString("repeat", "none");
        e.remindDayBefore = o.optBoolean("remind_day_before", true);
        e.remindSameDay = o.optBoolean("remind_same_day", true);
        e.leadMinutes = o.optInt("lead_minutes", 60);
        e.versionAt = o.optLong("version_at", 0L);
        e.scheduleChangedAt = o.isNull("schedule_changed_at")
                ? "" : o.optString("schedule_changed_at", "");
        return e;
    }

    /** Clave de contenido para redibujar Inicio solo si cambió algo visible. */
    static String contentKey(Context c) {
        if (!enabled(c)) return "agenda:off";
        StringBuilder k = new StringBuilder("agenda:on:");
        for (AgendaRules.Event e : events(c)) {
            k.append(e.id).append('|').append(e.versionAt).append('|')
                    .append(e.title).append('|').append(e.dateIso)
                    .append('|').append(e.timeHm).append(';');
        }
        return k.toString();
    }

    // ---- Memoria de versiones (§6.3) ----

    private static JSONObject versions(Context c, String key) {
        try {
            return new JSONObject(prefs(c).getString(key, "{}"));
        } catch (JSONException e) {
            return new JSONObject();
        }
    }

    static long seenVersion(Context c, String eventId) {
        return versions(c, K_SEEN).optLong(eventId, 0L);
    }

    static long deletedVersion(Context c, String eventId) {
        return versions(c, K_DELETED).optLong(eventId, 0L);
    }

    static void rememberVersion(Context c, String eventId, long versionAt, boolean deleted) {
        String key = deleted ? K_DELETED : K_SEEN;
        JSONObject map = versions(c, key);
        if (versionAt <= map.optLong(eventId, 0L)) return;
        try {
            map.put(eventId, versionAt);
        } catch (JSONException ignored) {}
        // Tope §6.3: fuera las entradas que no están en uso, empezando por
        // las de versión más vieja. Las que tiene en uso nunca se olvidan.
        if (map.length() > MAX_SEEN_VERSIONS) {
            java.util.Set<String> inUse = new java.util.HashSet<>();
            for (AgendaRules.Event e : events(c)) inUse.add(e.id);
            List<String> ids = new ArrayList<>();
            Iterator<String> it = map.keys();
            while (it.hasNext()) ids.add(it.next());
            ids.sort((a, b) -> Long.compare(map.optLong(a, 0L), map.optLong(b, 0L)));
            for (String id : ids) {
                if (map.length() <= MAX_SEEN_VERSIONS) break;
                if (!inUse.contains(id)) map.remove(id);
            }
        }
        prefs(c).edit().putString(key, map.toString()).apply();
    }

    // ---- Acks: estado local + cola de subida (§6.4) ----

    /**
     * Estado de un ack (cita+día): horas ISO de cada hito y contadores de
     * locución. La primera hora de cada hito gana; confirmar no se infiere
     * nunca de que sonó o se abrió la tarjeta (§4).
     */
    static final class AckState {
        String dayBeforeAt = "";
        String sameDayAt = "";
        String spokenAt = "";
        String seenAt = "";
        String confirmedAt = "";
        String confirmMethod = "";
        String eventVersion = "";
        int attempts;
        long firstSpokenMs;

        boolean confirmed() { return !confirmedAt.isEmpty(); }
        boolean seen() { return !seenAt.isEmpty(); }
    }

    private static JSONObject ackMap(Context c) {
        try {
            return new JSONObject(prefs(c).getString(K_ACKS, "{}"));
        } catch (JSONException e) {
            return new JSONObject();
        }
    }

    static AckState ackState(Context c, String ackKey) {
        AckState s = new AckState();
        JSONObject o = ackMap(c).optJSONObject(ackKey);
        if (o == null) return s;
        s.dayBeforeAt = o.optString("day_before_at", "");
        s.sameDayAt = o.optString("same_day_at", "");
        s.spokenAt = o.optString("spoken_at", "");
        s.seenAt = o.optString("seen_at", "");
        s.confirmedAt = o.optString("confirmed_at", "");
        s.confirmMethod = o.optString("confirm_method", "");
        s.eventVersion = o.optString("event_version", "");
        s.attempts = o.optInt("attempts", 0);
        s.firstSpokenMs = o.optLong("first_spoken_ms", 0L);
        return s;
    }

    private static void saveAckState(Context c, String ackKey, AckState s) {
        JSONObject map = ackMap(c);
        JSONObject o = new JSONObject();
        try {
            o.put("day_before_at", s.dayBeforeAt);
            o.put("same_day_at", s.sameDayAt);
            o.put("spoken_at", s.spokenAt);
            o.put("seen_at", s.seenAt);
            o.put("confirmed_at", s.confirmedAt);
            o.put("confirm_method", s.confirmMethod);
            o.put("event_version", s.eventVersion);
            o.put("attempts", s.attempts);
            o.put("first_spoken_ms", s.firstSpokenMs);
            map.put(ackKey, o);
        } catch (JSONException ignored) {}
        prefs(c).edit().putString(K_ACKS, map.toString()).apply();
    }

    private static String nowIso() {
        return Instant.now().toString();
    }

    /** Aviso dado (tarjeta presentada): víspera o día, primera hora gana. */
    static void recordNoticeGiven(Context c, AgendaRules.NoticeWindow w) {
        if (!enabled(c)) return;
        AckState s = ackState(c, w.ackKey());
        boolean changed = false;
        if (w.kind == AgendaRules.NoticeKind.EVE && s.dayBeforeAt.isEmpty()) {
            s.dayBeforeAt = nowIso(); changed = true;
        }
        if (w.kind == AgendaRules.NoticeKind.DAY && s.sameDayAt.isEmpty()) {
            s.sameDayAt = nowIso(); changed = true;
        }
        if (s.eventVersion.isEmpty() && !w.event.scheduleChangedAt.isEmpty()) {
            s.eventVersion = w.event.scheduleChangedAt; changed = true;
        }
        if (changed) {
            saveAckState(c, w.ackKey(), s);
            queueAck(c, w, s);
        }
    }

    /** La voz terminó la frase: spoken_at y contador de locuciones (§7). */
    static void recordSpoken(Context c, List<AgendaRules.NoticeWindow> windows) {
        if (!enabled(c)) return;
        long nowMs = System.currentTimeMillis();
        for (AgendaRules.NoticeWindow w : windows) {
            AckState s = ackState(c, w.ackKey());
            if (s.spokenAt.isEmpty()) s.spokenAt = nowIso();
            if (s.firstSpokenMs == 0L) s.firstSpokenMs = nowMs;
            s.attempts++;
            saveAckState(c, w.ackKey(), s);
            queueAck(c, w, s);
        }
    }

    static void recordSeen(Context c, AgendaRules.NoticeWindow w) {
        if (!enabled(c)) return;
        AckState s = ackState(c, w.ackKey());
        if (!s.seenAt.isEmpty()) return;
        s.seenAt = nowIso();
        saveAckState(c, w.ackKey(), s);
        queueAck(c, w, s);
    }

    /** Confirmación explícita (tocando o por voz cerrada), nunca inferida. */
    static void recordConfirmed(Context c, AgendaRules.NoticeWindow w, String method) {
        if (!enabled(c)) return;
        AckState s = ackState(c, w.ackKey());
        if (s.confirmed()) return;
        // Nadie confirma un aviso antes de que se dé (§3): sin aviso dado
        // en esta ventana no hay confirmación que subir.
        if (s.dayBeforeAt.isEmpty() && s.sameDayAt.isEmpty()) return;
        s.confirmedAt = nowIso();
        s.confirmMethod = "voice".equals(method) ? "voice" : "tap";
        saveAckState(c, w.ackKey(), s);
        queueAck(c, w, s);
    }

    /**
     * Fila de subida con todas las claves y nulls explícitos (§6.4).
     * Clave de idempotencia: cita + día; reenviarla no duplica nada.
     */
    static JSONObject ackPayload(String elderId, AgendaRules.NoticeWindow w, AckState s) {
        JSONObject o = new JSONObject();
        try {
            o.put("event_id", w.event.id);
            o.put("occurrence_date", w.occurrence.toString());
            o.put("day_before_at", s.dayBeforeAt.isEmpty() ? JSONObject.NULL : s.dayBeforeAt);
            o.put("same_day_at", s.sameDayAt.isEmpty() ? JSONObject.NULL : s.sameDayAt);
            o.put("spoken_at", s.spokenAt.isEmpty() ? JSONObject.NULL : s.spokenAt);
            o.put("seen_at", s.seenAt.isEmpty() ? JSONObject.NULL : s.seenAt);
            o.put("confirmed_at", s.confirmedAt.isEmpty() ? JSONObject.NULL : s.confirmedAt);
            o.put("confirm_method",
                    s.confirmMethod.isEmpty() ? JSONObject.NULL : s.confirmMethod);
            o.put("event_version",
                    s.eventVersion.isEmpty() ? JSONObject.NULL : s.eventVersion);
            o.put("phone_zone", ZoneId.systemDefault().getId());
        } catch (JSONException ignored) {}
        return o;
    }

    private static void queueAck(Context c, AgendaRules.NoticeWindow w, AckState s) {
        JSONArray queue = ackQueue(c);
        String key = w.ackKey();
        JSONArray kept = new JSONArray();
        String cutoff = LocalDate.now().minusDays(7).toString();
        for (int i = 0; i < queue.length(); i++) {
            JSONObject o = queue.optJSONObject(i);
            if (o == null) continue;
            String k = o.optString("event_id", "") + "|" + o.optString("occurrence_date", "");
            if (k.equals(key)) continue; // se sustituye por el estado nuevo
            if (o.optString("occurrence_date", "").compareTo(cutoff) < 0) continue;
            kept.put(o);
        }
        kept.put(ackPayload(LazarilloStore.elderId(c), w, s));
        while (kept.length() > MAX_QUEUED_ACKS) kept.remove(0);
        prefs(c).edit().putString(K_ACK_QUEUE, kept.toString()).apply();
    }

    static JSONArray ackQueue(Context c) {
        try {
            return new JSONArray(prefs(c).getString(K_ACK_QUEUE, "[]"));
        } catch (JSONException e) {
            return new JSONArray();
        }
    }

    /** Quita de la cola los acks que la nube aceptó (2xx), por cita+día. */
    static void clearQueuedAcks(Context c, java.util.Set<String> ackKeys) {
        JSONArray queue = ackQueue(c);
        JSONArray kept = new JSONArray();
        for (int i = 0; i < queue.length(); i++) {
            JSONObject o = queue.optJSONObject(i);
            if (o == null) continue;
            String k = o.optString("event_id", "") + "|" + o.optString("occurrence_date", "");
            if (!ackKeys.contains(k)) kept.put(o);
        }
        prefs(c).edit().putString(K_ACK_QUEUE, kept.toString()).apply();
    }

    // ---- Refusals (§3, §6.4) ----

    static void queueRefusal(Context c, String eventId, long versionAt, String reason) {
        if (!enabled(c)) return;
        JSONArray queue = refusalQueue(c);
        JSONArray kept = new JSONArray();
        for (int i = 0; i < queue.length(); i++) {
            JSONObject o = queue.optJSONObject(i);
            if (o != null && !eventId.equals(o.optString("event_id", ""))) kept.put(o);
        }
        JSONObject o = new JSONObject();
        try {
            o.put("event_id", eventId);
            o.put("version_at", versionAt);
            o.put("reason", reason);
            o.put("refused_at", nowIso());
        } catch (JSONException ignored) {}
        kept.put(o);
        prefs(c).edit().putString(K_REFUSALS, kept.toString()).apply();
    }

    static JSONArray refusalQueue(Context c) {
        try {
            return new JSONArray(prefs(c).getString(K_REFUSALS, "[]"));
        } catch (JSONException e) {
            return new JSONArray();
        }
    }

    static void clearQueuedRefusals(Context c, java.util.Set<String> eventIds) {
        JSONArray queue = refusalQueue(c);
        JSONArray kept = new JSONArray();
        for (int i = 0; i < queue.length(); i++) {
            JSONObject o = queue.optJSONObject(i);
            if (o != null && !eventIds.contains(o.optString("event_id", ""))) kept.put(o);
        }
        prefs(c).edit().putString(K_REFUSALS, kept.toString()).apply();
    }
}
