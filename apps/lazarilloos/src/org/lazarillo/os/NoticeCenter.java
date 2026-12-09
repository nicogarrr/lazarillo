package org.lazarillo.os;

import android.Manifest;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.provider.CallLog;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.UUID;
import java.util.regex.Pattern;

/**
 * Answering-machine style temporary notice store (Zero Scroll, Zero Notification Shade):
 * - Invisible when empty (zero clutter on Home screen).
 * - Shows 1 temporary tactile card below the clock when a missed call or legitimate SMS arrives.
 * - Automatically blocks smishing SMS containing web links from unknown senders.
 * - Collapses repeated missed calls from the same person into 1 card and auto-clears when called back.
 */
public final class NoticeCenter {
    private static final String TAG = "LazarilloNotices";
    private static final String PREFS = "lazarillo_notices_v1";
    private static final int MAX_NOTICES = 15;

    public static final String ACTION_NOTICES_CHANGED = "org.lazarillo.os.NOTICES_CHANGED";

    public static final int KIND_MISSED_CALL = 1;
    public static final int KIND_SMS = 2;

    /** Matches URLs / shortlinks commonly used in Spanish smishing campaigns (bank/parcel/traffic scams). */
    private static final Pattern SUSPICIOUS_URL = Pattern.compile(
            "(?i)(https?://|www\\.|[a-z0-9-]+\\.(com|es|net|org|info|xyz|top|ly|me|io|click|link|online|site)(/|\\b))");

    public static final class NoticeItem {
        public final String id;
        public final int kind;
        public final String senderName;
        public final String phone;
        public final String body;
        public final long timestampMs;
        public final int count;

        public NoticeItem(String id, int kind, String senderName, String phone,
                          String body, long timestampMs, int count) {
            this.id = id;
            this.kind = kind;
            this.senderName = senderName == null ? "" : senderName;
            this.phone = phone == null ? "" : phone;
            this.body = body == null ? "" : body;
            this.timestampMs = timestampMs;
            this.count = Math.max(1, count);
        }

        public boolean isMissedCall() {
            return kind == KIND_MISSED_CALL;
        }

        public boolean isCallable() {
            String digits = phone.replaceAll("[^0-9]", "");
            return digits.length() >= 3;
        }

        public String timeHm() {
            return new SimpleDateFormat("HH:mm", new Locale("es", "ES")).format(new Date(timestampMs));
        }
    }

    private NoticeCenter() {}

    private static SharedPreferences prefs(Context c) {
        Context storage = c.isDeviceProtectedStorage() ? c : c.createDeviceProtectedStorageContext();
        return storage.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    public static List<NoticeItem> pendingNotices(Context c) {
        syncFromCallLog(c);
        return loadRawList(c);
    }

    public static String summaryKey(Context c) {
        List<NoticeItem> list = pendingNotices(c);
        if (list.isEmpty()) return "";
        StringBuilder sb = new StringBuilder();
        for (NoticeItem n : list) {
            sb.append(n.id).append(':').append(n.count).append(':').append(n.timestampMs).append(';');
        }
        return sb.toString();
    }

    /** Ingests any new missed calls from Android's CallLog once, advancing a persistent watermark. */
    public static void syncFromCallLog(Context c) {
        if (c.checkSelfPermission(Manifest.permission.READ_CALL_LOG) != PackageManager.PERMISSION_GRANTED) {
            return;
        }
        SharedPreferences p = prefs(c);
        long now = System.currentTimeMillis();
        long watermark = p.getLong("call_log_watermark_ms", -1L);
        if (watermark < 0L) {
            watermark = now - 5 * 60_000L;
            p.edit().putLong("call_log_watermark_ms", watermark).apply();
        }

        long newestSeen = watermark;
        List<String> numbers = new ArrayList<>();
        List<Long> dates = new ArrayList<>();
        try (Cursor cur = c.getContentResolver().query(
                CallLog.Calls.CONTENT_URI,
                new String[]{CallLog.Calls.NUMBER, CallLog.Calls.DATE, CallLog.Calls.TYPE},
                CallLog.Calls.TYPE + " = ? AND " + CallLog.Calls.DATE + " > ?",
                new String[]{String.valueOf(CallLog.Calls.MISSED_TYPE), String.valueOf(watermark)},
                CallLog.Calls.DATE + " ASC")) {
            if (cur != null) {
                while (cur.moveToNext()) {
                    String num = cur.getString(0);
                    long dateMs = cur.getLong(1);
                    if (dateMs > newestSeen) newestSeen = dateMs;
                    numbers.add(num == null ? "" : num);
                    dates.add(dateMs);
                }
            }
        } catch (RuntimeException e) {
            Log.w(TAG, "CallLog query skipped", e);
            return;
        }

        if (newestSeen > watermark) {
            p.edit().putLong("call_log_watermark_ms", newestSeen).apply();
            for (int i = 0; i < numbers.size(); i++) {
                recordMissedCallInternal(c, numbers.get(i), dates.get(i), false);
            }
        }
    }

    public static void recordMissedCall(Context c, String rawPhone, long whenMs) {
        // Advance watermark slightly so the same call written to CallLog 1s later is not double-counted
        SharedPreferences p = prefs(c);
        long prev = p.getLong("call_log_watermark_ms", 0L);
        if (whenMs + 3000L > prev) {
            p.edit().putLong("call_log_watermark_ms", whenMs + 3000L).apply();
        }
        recordMissedCallInternal(c, rawPhone, whenMs, true);
    }

    private static void recordMissedCallInternal(Context c, String rawPhone, long whenMs, boolean notify) {
        String cleanPhone = rawPhone == null ? "" : rawPhone.trim();
        LazarilloStore.ContactItem contact = LazarilloStore.findContactByNumber(c, cleanPhone);

        // If the family enabled unknown-caller blocking, never display 1-ring unknown spam missed calls
        if (contact == null && LazarilloStore.blockUnknownCallers(c)) {
            Log.i(TAG, "Ignored missed call from unknown number while firewall active");
            return;
        }

        String displayName = contact != null ? shortFamilyName(contact.name) : formatPhoneForDisplay(cleanPhone);
        if (displayName.isEmpty()) displayName = "Número oculto";

        List<NoticeItem> list = loadRawList(c);
        String norm = normalize9(cleanPhone);

        // Collapse multiple missed calls from the same caller into one single card
        int existingIdx = -1;
        for (int i = 0; i < list.size(); i++) {
            NoticeItem it = list.get(i);
            if (it.kind == KIND_MISSED_CALL) {
                boolean samePhone = !norm.isEmpty() && norm.equals(normalize9(it.phone));
                boolean sameName = norm.isEmpty() && displayName.equalsIgnoreCase(it.senderName);
                if (samePhone || sameName) {
                    existingIdx = i;
                    break;
                }
            }
        }

        if (existingIdx >= 0) {
            NoticeItem old = list.remove(existingIdx);
            // Ignore duplicate callback within 20s of the exact same call disconnect
            int nextCount = (Math.abs(whenMs - old.timestampMs) < 20_000L) ? old.count : (old.count + 1);
            list.add(0, new NoticeItem(old.id, KIND_MISSED_CALL, displayName,
                    cleanPhone.isEmpty() ? old.phone : cleanPhone, "", Math.max(whenMs, old.timestampMs), nextCount));
        } else {
            list.add(0, new NoticeItem("call_" + UUID.randomUUID().toString(),
                    KIND_MISSED_CALL, displayName, cleanPhone, "", whenMs, 1));
        }

        trimAndSave(c, list);
        if (notify) notifyChanged(c);
    }

    /**
     * Filtra un SMS entrante contra enlaces de phishing y guarda los mensajes
     * legítimos de familia/centro de salud.
     *
     * @return true si el escudo decidió BLOQUEARLO (el receptor debe abortar
     *         la difusión para que no llegue a la bandeja); false si se muestra.
     */
    public static boolean onIncomingSms(Context c, String rawSender, String rawBody, long whenMs) {
        if (rawBody == null || rawBody.trim().isEmpty()) return false;
        String sender = rawSender == null ? "" : rawSender.trim();
        String body = rawBody.trim();

        boolean callable = sender.replaceAll("[^0-9]", "").length() >= 6;
        LazarilloStore.ContactItem contact = callable ? LazarilloStore.findContactByNumber(c, sender) : null;

        // Anti-Smishing Shield: unknown sender + any link = dropped silently before the elder ever sees it
        if (contact == null && SUSPICIOUS_URL.matcher(body).find()) {
            Log.i(TAG, "Blocked suspicious SMS containing link from non-contact sender");
            // Aviso a la familia (escudo anti-estafa): el SMS se tira igual,
            // pero queda registrado en elder_alert_messages vía AlertEngine.
            ScamShieldCore.reportar(c, ScamShieldCore.T_SMS);
            return true;
        }

        // Strip raw URLs even from known contacts so TTS never spells out "https://..."
        String safeBody = SUSPICIOUS_URL.matcher(body).replaceAll("").replaceAll("\\s{2,}", " ").trim();
        if (safeBody.isEmpty()) return false;

        String displayName;
        String callablePhone = "";
        if (contact != null) {
            displayName = shortFamilyName(contact.name);
            callablePhone = contact.phone;
        } else if (callable) {
            displayName = formatPhoneForDisplay(sender);
            callablePhone = sender;
        } else {
            displayName = sender.isEmpty() ? "Aviso" : sender;
        }

        List<NoticeItem> list = loadRawList(c);
        list.add(0, new NoticeItem("sms_" + UUID.randomUUID().toString(),
                KIND_SMS, displayName, callablePhone, safeBody, whenMs, 1));
        trimAndSave(c, list);
        notifyChanged(c);
        return false;
    }

    /** Automatically clears missed-call notices when the elder calls that person back or talks to them. */
    public static void clearMissedCallsForNumber(Context c, String rawPhone) {
        String norm = normalize9(rawPhone);
        if (norm.isEmpty()) return;
        List<NoticeItem> list = loadRawList(c);
        boolean removed = list.removeIf(it -> it.kind == KIND_MISSED_CALL && norm.equals(normalize9(it.phone)));
        if (removed) {
            trimAndSave(c, list);
            notifyChanged(c);
        }
    }

    public static void dismissNotice(Context c, String id) {
        if (id == null || id.isEmpty()) return;
        List<NoticeItem> list = loadRawList(c);
        if (list.removeIf(it -> id.equals(it.id))) {
            trimAndSave(c, list);
            notifyChanged(c);
        }
    }

    private static List<NoticeItem> loadRawList(Context c) {
        String raw = prefs(c).getString("items_json", "");
        List<NoticeItem> out = new ArrayList<>();
        if (raw.isEmpty()) return out;
        try {
            JSONArray arr = new JSONArray(raw);
            for (int i = 0; i < arr.length(); i++) {
                JSONObject o = arr.getJSONObject(i);
                out.add(new NoticeItem(
                        o.optString("id", ""),
                        o.optInt("kind", KIND_MISSED_CALL),
                        o.optString("senderName", "Familia"),
                        o.optString("phone", ""),
                        o.optString("body", ""),
                        o.optLong("timestampMs", 0L),
                        o.optInt("count", 1)
                ));
            }
        } catch (JSONException ignored) {}
        return out;
    }

    private static void trimAndSave(Context c, List<NoticeItem> list) {
        while (list.size() > MAX_NOTICES) {
            list.remove(list.size() - 1);
        }
        JSONArray arr = new JSONArray();
        for (NoticeItem it : list) {
            try {
                JSONObject o = new JSONObject();
                o.put("id", it.id);
                o.put("kind", it.kind);
                o.put("senderName", it.senderName);
                o.put("phone", it.phone);
                o.put("body", it.body);
                o.put("timestampMs", it.timestampMs);
                o.put("count", it.count);
                arr.put(o);
            } catch (JSONException ignored) {}
        }
        prefs(c).edit().putString("items_json", arr.toString()).apply();
    }

    private static void notifyChanged(Context c) {
        c.sendBroadcast(new Intent(ACTION_NOTICES_CHANGED).setPackage(c.getPackageName()));
    }

    static String normalize9(String raw) {
        if (raw == null) return "";
        String digits = raw.replaceAll("[^0-9]", "");
        if (digits.length() > 9) digits = digits.substring(digits.length() - 9);
        return digits;
    }

    static String shortFamilyName(String full) {
        if (full == null) return "";
        return full.trim().replaceFirst("(?i)^(hija|hijo|nieto|nieta|mayor|mayora|tío|tía)\\s+", "");
    }

    static String formatPhoneForDisplay(String raw) {
        if (raw == null) return "";
        String d = normalize9(raw);
        if (d.length() == 9) {
            return d.substring(0, 3) + " " + d.substring(3, 6) + " " + d.substring(6);
        }
        return raw.trim();
    }
}
