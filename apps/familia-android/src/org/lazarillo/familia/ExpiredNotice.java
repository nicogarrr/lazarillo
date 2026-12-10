package org.lazarillo.familia;

import org.json.JSONObject;

import java.time.Instant;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.Locale;

/** Datos mínimos del historial. Nunca usa el número ni el cuerpo de un mensaje. */
final class ExpiredNotice {
    private static final long KEEP_MS = 7L * 24 * 60 * 60 * 1000;
    static final String COLUMNS = "elder_id,id,kind,sender,known,call_count,happened_at,seen_at,expired_at";
    final String elderId, id, sender;
    final boolean call, seen;
    final int count;
    final long happenedAt, expiredAt;

    private ExpiredNotice(String elderId, String id, String sender, boolean call, boolean seen,
                          int count, long happenedAt, long expiredAt) {
        this.elderId = elderId;
        this.id = id;
        this.sender = sender;
        this.call = call;
        this.seen = seen;
        this.count = count;
        this.happenedAt = happenedAt;
        this.expiredAt = expiredAt;
    }

    static ExpiredNotice fromRow(JSONObject row) {
        String elderId = row.optString("elder_id", ""), id = row.optString("id", "");
        String kind = row.optString("kind", ""), name = row.optString("sender", "").trim();
        long happenedAt = date(row, "happened_at"), expiredAt = date(row, "expired_at");
        if (elderId.isEmpty() || id.isEmpty() || happenedAt <= 0 || expiredAt < happenedAt
                || !(kind.equals("call") || kind.equals("sms"))) return null;
        return new ExpiredNotice(elderId, id,
                row.optBoolean("known") && !name.isEmpty() ? name : "número desconocido",
                kind.equals("call"), date(row, "seen_at") > 0,
                Math.max(1, row.optInt("call_count", 1)), happenedAt, expiredAt);
    }

    private static long date(JSONObject row, String key) {
        try { return java.time.OffsetDateTime.parse(row.optString(key, "")).toInstant().toEpochMilli(); }
        catch (RuntimeException ignored) { return 0; }
    }

    boolean recent(long now) { return expiredAt >= now - KEEP_MS; }

    String title() {
        if (!call) return "Mensaje de " + sender;
        return (count > 1 ? count + " llamadas perdidas de " : "Llamada perdida de ") + sender;
    }

    String detail() {
        String time = DateTimeFormatter.ofPattern("d MMM, HH:mm", new Locale("es", "ES"))
                .withZone(ZoneId.systemDefault()).format(Instant.ofEpochMilli(happenedAt));
        return time + (seen ? " · Lo abrió" : " · No lo abrió");
    }

    @Override public String toString() {
        return elderId + "|" + id + "|" + title() + "|" + happenedAt + "|" + expiredAt + "|" + seen;
    }
}
