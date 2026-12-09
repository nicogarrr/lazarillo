package org.lazarillo.os.band;

import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.TimeZone;

/**
 * One event from the elder's bracelet, exactly as the source stated it
 * (mejora 4). Mirrors public.elder_band_events (migración 005) and the
 * Lazarillo contracts:
 *
 *  - Identity comes from tag_id; the person is NEVER guessed.
 *  - Absent data is null, never an invented 0 (a battery not received is
 *    null, not 0 %).
 *  - Falls are NOT_INFERRED unless the source (the UWB baseline in the hub)
 *    asserted them with its certainty CANDIDATO/OBSERVADO; the phone never
 *    infers a fall by itself.
 *  - Zones are plan ids ('dormitorio', 'salon', ...) or UNKNOWN when the
 *    tag has no valid fix (UNKNOWN_ZONE in lazarillo_topics.py).
 *
 * Instances are immutable.
 */
public final class BandEvent {

    public static final String UNKNOWN_ZONE = "UNKNOWN";

    /** elder_band_events.kind */
    public static final String STATE = "state";
    public static final String ZONE_CHANGE = "zone_change";
    public static final String BATTERY = "battery";
    public static final String FALL = "fall";
    public static final String BUTTON = "button";
    public static final String OFFLINE = "offline";

    /** elder_band_state.zone_state */
    public static final String ZONE_OK = "ok";
    public static final String ZONE_NO_FIX = "no_fix";
    public static final String ZONE_UNKNOWN = "unknown";
    public static final String ZONE_OFFLINE = "offline";

    /** last_fall_certainty (alerts/policy.py; the phone adds nothing) */
    public static final String NOT_INFERRED = "NOT_INFERRED";
    public static final String CANDIDATO = "CANDIDATO";
    public static final String OBSERVADO = "OBSERVADO";

    /** elder_band_events.source */
    public static final String SOURCE_SIM = "bridge-sim";
    public static final String SOURCE_BLE = "bridge";

    public final String kind;
    /** Tag id of the bracelet; null = the frame carried none. */
    public final Integer tagId;
    /** Zone id or UNKNOWN; null = the event does not report a zone. */
    public final String room;
    /** ok / no_fix / unknown / offline; null = not reported. */
    public final String zoneState;
    /** 0-100; null = not received (never a guessed 0). */
    public final Integer bandBattery;
    /** NOT_INFERRED unless the source asserted the fall. */
    public final String fallCertainty;
    /** Monotonic sequence from the bracelet; null = absent (seq contract). */
    public final Long seq;
    /** Event time at the bracelet, epoch seconds (utc_s contract). */
    public final long occurredAtUtcS;
    public final String source;

    public BandEvent(String kind, Integer tagId, String room, String zoneState,
                     Integer bandBattery, String fallCertainty, Long seq,
                     long occurredAtUtcS, String source) {
        if (kind == null || kind.isEmpty()) throw new IllegalArgumentException("kind ausente");
        if (bandBattery != null && (bandBattery < 0 || bandBattery > 100))
            throw new IllegalArgumentException("batería fuera de 0-100");
        this.kind = kind;
        this.tagId = tagId;
        this.room = room;
        this.zoneState = zoneState;
        this.bandBattery = bandBattery;
        this.fallCertainty = fallCertainty == null ? NOT_INFERRED : fallCertainty;
        this.seq = seq;
        this.occurredAtUtcS = occurredAtUtcS;
        this.source = source == null ? SOURCE_SIM : source;
    }

    /** One row for POST /rest/v1/elder_band_events (elder_id is added by the caller). */
    public JSONObject toJson() {
        JSONObject o = new JSONObject();
        try {
            o.put("kind", kind);
            o.put("tag_id", tagId == null ? JSONObject.NULL : tagId);
            o.put("room", room == null ? JSONObject.NULL : room);
            o.put("zone_state", zoneState == null ? JSONObject.NULL : zoneState);
            o.put("band_battery", bandBattery == null ? JSONObject.NULL : bandBattery);
            o.put("fall_certainty", fallCertainty);
            o.put("seq", seq == null ? JSONObject.NULL : seq);
            o.put("source", source);
            o.put("occurred_at", isoUtc(occurredAtUtcS));
        } catch (Exception never) {
            // JSONObject.put only throws on broken keys; all keys above are constants.
        }
        return o;
    }

    static String isoUtc(long utcSeconds) {
        SimpleDateFormat f = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.US);
        f.setTimeZone(TimeZone.getTimeZone("UTC"));
        return f.format(new Date(utcSeconds * 1000L));
    }

    @Override public String toString() {
        return "BandEvent{" + kind + ", tag=" + tagId + ", room=" + room
                + ", batt=" + bandBattery + ", fall=" + fallCertainty + ", seq=" + seq + "}";
    }
}
