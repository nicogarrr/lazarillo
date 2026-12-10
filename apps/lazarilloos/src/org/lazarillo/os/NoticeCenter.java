package org.lazarillo.os;

import android.Manifest;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.media.AudioManager;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.provider.CallLog;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.HashSet;
import java.util.Set;
import java.util.List;
import java.util.Locale;
import java.util.UUID;
import java.util.regex.Pattern;

/**
 * Answering-machine style notice store (zero scroll, no notification shade):
 * - Nothing shows when there is no notice; a missed call or a legitimate SMS becomes one card.
 * - SMS with web links from unknown senders are dropped silently (smishing shield).
 * - Repeated missed calls from one person collapse into one card, cleared when she calls back.
 * - Notices expire (D13): a missed call from a contact after 24 h, an SMS after 48 h, anything
 *   from an unknown number after 12 h, and any notice 2 h after she has opened it. Expired
 *   notices leave her screens but stay in a 7-day history for the family (D27).
 * - On arrival: a soft chime, the screen wakes and the voice says who it is (held during a call).
 */
public final class NoticeCenter {
    private static final String TAG = "LazarilloNotices";
    private static final String PREFS = "lazarillo_notices_v1";
    private static final String KEY_ITEMS = "items_json";
    private static final String KEY_HISTORY = "history_json";
    private static final String KEY_WATERMARK = "call_log_watermark_ms";
    private static final int MAX_NOTICES = 15;
    private static final int MAX_HISTORY = 60;

    private static final long HOUR_MS = 3_600_000L;
    /** D13 lifetimes. */
    public static final long KNOWN_CALL_LIFETIME_MS = 24 * HOUR_MS;
    public static final long KNOWN_SMS_LIFETIME_MS = 48 * HOUR_MS;
    public static final long UNKNOWN_LIFETIME_MS = 12 * HOUR_MS;
    public static final long SEEN_LIFETIME_MS = 2 * HOUR_MS;
    /** D27: expired notices are kept this long after they expired. */
    public static final long HISTORY_KEEP_MS = 7 * 24 * HOUR_MS;

    /** A repeated disconnect of the same missed call within this window is not a new call. */
    private static final long SAME_CALL_WINDOW_MS = 20_000L;
    /** The CallLog row of a call already recorded live is written a moment later: skip it. */
    private static final long CALL_LOG_SKEW_MS = 3_000L;
    private static final long FIRST_SYNC_LOOKBACK_MS = 5 * 60_000L;
    /** The screen stays lit this long after a notice arrives. */
    private static final long WAKE_MS = 10_000L;
    /** Expiry is re-checked at the next expiry, and at least this often while notices are pending. */
    private static final long EXPIRY_CHECK_MAX_MS = 30 * 60_000L;
    private static final long EXPIRY_CHECK_MIN_MS = 1_000L;
    private static final int MIN_CALLABLE_DIGITS = 3;
    private static final int MIN_SMS_NUMBER_DIGITS = 6;
    /**
     * Stored as senderName when there is no number or sender, for readers of the raw field (the old
     * home banner, the assistant). The screens use senderLabel, which turns them into «NÚMERO OCULTO».
     */
    static final String HIDDEN_NAME = "Número oculto";
    static final String NO_SENDER_NAME = "Aviso";

    public static final String ACTION_NOTICES_CHANGED = "org.lazarillo.os.NOTICES_CHANGED";

    public static final int KIND_MISSED_CALL = 1;
    public static final int KIND_SMS = 2;

    /** Matches URLs / shortlinks commonly used in Spanish smishing campaigns (bank/parcel/traffic scams). */
    private static final Pattern SUSPICIOUS_URL = Pattern.compile(
            "(?i)(https?://|www\\.|[a-z0-9-]+\\.(com|es|net|org|info|xyz|top|ly|me|io|click|link|online|site)(/|\\b))");

    /** Created on first use, so the pure rules (expiryOf, pruneHistory) also load on a plain JVM. */
    private static Handler main;
    private static Context expiryContext;
    private static final Runnable EXPIRY_CHECK = () -> {
        Context c = expiryContext;
        if (c != null) pendingNotices(c);
    };

    public static final class NoticeItem {
        public final String id;
        public final int kind;
        /** Name of the contact, or the number / sender text as it arrived. Prefer NoticeCenter.senderLabel. */
        public final String senderName;
        public final String phone;
        public final String body;
        /** When the call or message happened (network time): shown and spoken. */
        public final long timestampMs;
        /**
         * When this phone received it (or the last new call of a merged card). The D13 lifetime
         * counts from here, so a message delayed by the network does not expire on arrival.
         */
        public final long arrivedAtMs;
        public final int count;
        /** The sender was one of her contacts when the notice arrived. */
        public final boolean known;
        /** When she first saw it in NoticeActivity (0 = never). */
        public final long seenAtMs;
        /** When it expired (history entries only, 0 otherwise). */
        public final long expiredAtMs;

        /** Arrival time = timestampMs (items stored before arrivedAtMs existed). */
        public NoticeItem(String id, int kind, String senderName, String phone, String body,
                          long timestampMs, int count, boolean known, long seenAtMs, long expiredAtMs) {
            this(id, kind, senderName, phone, body, timestampMs, timestampMs, count, known, seenAtMs, expiredAtMs);
        }

        public NoticeItem(String id, int kind, String senderName, String phone, String body, long timestampMs,
                          long arrivedAtMs, int count, boolean known, long seenAtMs, long expiredAtMs) {
            this.id = id == null ? "" : id;
            this.kind = kind;
            this.senderName = senderName == null ? "" : senderName;
            this.phone = phone == null ? "" : phone;
            this.body = body == null ? "" : body;
            this.timestampMs = timestampMs;
            this.arrivedAtMs = Math.max(timestampMs, arrivedAtMs);
            this.count = Math.max(1, count);
            this.known = known;
            this.seenAtMs = Math.max(0L, seenAtMs);
            this.expiredAtMs = Math.max(0L, expiredAtMs);
        }

        public boolean isMissedCall() {
            return kind == KIND_MISSED_CALL;
        }

        /** The stored number has enough digits to be dialled (whether she may be offered it is canCallBack). */
        public boolean isCallable() {
            return digitCount(phone) >= MIN_CALLABLE_DIGITS;
        }

        /** Only her contacts get a call-back key; unknown numbers never do (anti-wangiri). */
        public boolean canCallBack() {
            return known && isCallable();
        }

        public long expiresAtMs() {
            return expiryOf(kind, known, arrivedAtMs, seenAtMs);
        }

        public String timeHm() {
            return new SimpleDateFormat("HH:mm", new Locale("es", "ES")).format(new Date(timestampMs));
        }

        NoticeItem withSeen(long seenAt) {
            return new NoticeItem(id, kind, senderName, phone, body, timestampMs, arrivedAtMs, count, known,
                    seenAt, expiredAtMs);
        }

        NoticeItem withExpired(long expiredAt) {
            return new NoticeItem(id, kind, senderName, phone, body, timestampMs, arrivedAtMs, count, known,
                    seenAtMs, expiredAt);
        }
    }

    private NoticeCenter() {}

    /**
     * D13 in one place (pure, no Context): the lifetime from when the phone received it, by kind
     * and sender, cut to SEEN_LIFETIME_MS after she first saw it.
     */
    static long expiryOf(int kind, boolean known, long arrivedAtMs, long seenAtMs) {
        long lifetime = !known ? UNKNOWN_LIFETIME_MS
                : (kind == KIND_MISSED_CALL ? KNOWN_CALL_LIFETIME_MS : KNOWN_SMS_LIFETIME_MS);
        long expires = arrivedAtMs + lifetime;
        if (seenAtMs > 0L) expires = Math.min(expires, seenAtMs + SEEN_LIFETIME_MS);
        return expires;
    }

    private static SharedPreferences prefs(Context c) {
        Context storage = c.isDeviceProtectedStorage() ? c : c.createDeviceProtectedStorageContext();
        return storage.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    // --- reading --------------------------------------------------------------------------------

    /** The notices she should see now, newest first. Expired ones move to the history here. */
    public static List<NoticeItem> pendingNotices(Context c) {
        syncFromCallLog(c);
        return expirePendingNotices(c);
    }

    static List<NoticeItem> expirePendingNotices(Context c) {
        boolean changed;
        List<NoticeItem> live = new ArrayList<>();
        synchronized (NoticeCenter.class) {
            long now = System.currentTimeMillis();
            List<NoticeItem> expired = new ArrayList<>();
            for (NoticeItem it : loadList(c, KEY_ITEMS)) {
                if (now >= it.expiresAtMs()) {
                    expired.add(it.withExpired(it.expiresAtMs()));
                } else {
                    live.add(it);
                }
            }
            changed = !expired.isEmpty();
            if (changed) {
                saveList(c, KEY_ITEMS, live);
                addToHistory(c, expired, now);
                Log.i(TAG, expired.size() + " notice(s) expired");
            }
        }
        scheduleExpiryCheck(c, live);
        if (changed) notifyChanged(c);
        return live;
    }

    /** Expired (and overflowed) notices from the last 7 days, newest first, for the family (D27). */
    public static List<NoticeItem> expiredHistory(Context c) {
        synchronized (NoticeCenter.class) {
            long now = System.currentTimeMillis();
            List<NoticeItem> all = loadList(c, KEY_HISTORY);
            List<NoticeItem> kept = pruneHistory(all, now);
            if (kept.size() != all.size()) saveList(c, KEY_HISTORY, kept);
            return kept;
        }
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

    /** What the screens show as the sender: the contact's first name, the number 3-3-3, or the SMS sender text. */
    public static String senderLabel(Context c, NoticeItem item) {
        LazarilloStore.ContactItem contact = LazarilloStore.findContactByNumber(c, item.phone);
        if (contact != null) return titleCase(shortFamilyName(contact.name));
        String label = labelWithoutContact(item);
        return !label.isEmpty() ? label : item.isMissedCall() ? HIDDEN_NAME : NO_SENDER_NAME;
    }

    /**
     * The label when no contact matches (pure): the stored name of a former contact, the number
     * 3-3-3, or the sender as it came (a short code «22123», «CentroSalud»); "" for a hidden number.
     */
    static String labelWithoutContact(NoticeItem item) {
        String stored = item.senderName.trim();
        if (item.known && !stored.isEmpty()) return titleCase(stored);
        if (item.isCallable()) return formatPhoneForDisplay(item.phone);
        if (stored.isEmpty() || stored.equals(HIDDEN_NAME) || stored.equals(NO_SENDER_NAME)) return "";
        return stored;
    }

    /** True when the sender is not one of her contacts now (a contact added later counts as known). */
    public static boolean isUnknownSender(Context c, NoticeItem item) {
        return LazarilloStore.findContactByNumber(c, item.phone) == null && !item.known;
    }

    // --- writing --------------------------------------------------------------------------------

    /** Ingests any new missed calls from Android's CallLog once, advancing a persistent watermark. */
    public static void syncFromCallLog(Context c) {
        if (c.checkSelfPermission(Manifest.permission.READ_CALL_LOG) != PackageManager.PERMISSION_GRANTED) {
            return;
        }
        SharedPreferences p = prefs(c);
        long now = System.currentTimeMillis();
        long watermark = p.getLong(KEY_WATERMARK, -1L);
        if (watermark < 0L) {
            watermark = now - FIRST_SYNC_LOOKBACK_MS;
            p.edit().putLong(KEY_WATERMARK, watermark).apply();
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
            p.edit().putLong(KEY_WATERMARK, newestSeen).apply();
            boolean stored = false;
            for (int i = 0; i < numbers.size(); i++) {
                stored |= recordMissedCallInternal(c, numbers.get(i), dates.get(i), false);
            }
            // Calls found only in the CallLog (every hidden number) must still reach Home and the bars.
            if (stored) {
                notifyChanged(c);
                chimeForCallLog(c);
            }
        }
    }

    /** A call she did not answer, reported live by the in-call service: stored and announced. */
    public static void recordMissedCall(Context c, String rawPhone, long whenMs) {
        // Advance the watermark so the same call written to the CallLog a moment later is not counted twice
        SharedPreferences p = prefs(c);
        long prev = p.getLong(KEY_WATERMARK, 0L);
        if (whenMs + CALL_LOG_SKEW_MS > prev) {
            p.edit().putLong(KEY_WATERMARK, whenMs + CALL_LOG_SKEW_MS).apply();
        }
        recordMissedCallInternal(c, rawPhone, whenMs, true);
    }

    /** Stores (or merges) a missed call; false when it was not stored (unknown caller, firewall on). */
    private static boolean recordMissedCallInternal(Context c, String rawPhone, long whenMs, boolean live) {
        String cleanPhone = rawPhone == null ? "" : rawPhone.trim();
        LazarilloStore.ContactItem contact = LazarilloStore.findContactByNumber(c, cleanPhone);

        // If the family enabled unknown-caller blocking, never display 1-ring unknown spam missed calls
        if (contact == null && LazarilloStore.blockUnknownCallers(c)) {
            Log.i(TAG, "Ignored missed call from unknown number while firewall active");
            return false;
        }
        boolean known = contact != null;
        String name = known ? shortFamilyName(contact.name) : formatPhoneForDisplay(cleanPhone);
        if (name.isEmpty()) name = HIDDEN_NAME;
        long when = clampToNow(whenMs);
        long arrived = System.currentTimeMillis();
        String norm = normalize9(cleanPhone);

        NoticeItem stored;
        boolean isNew;
        synchronized (NoticeCenter.class) {
            List<NoticeItem> list = loadList(c, KEY_ITEMS);
            // Collapse multiple missed calls from the same caller into one single card
            int existingIdx = -1;
            for (int i = 0; i < list.size(); i++) {
                NoticeItem it = list.get(i);
                if (it.kind != KIND_MISSED_CALL) continue;
                boolean samePhone = !norm.isEmpty() && norm.equals(normalize9(it.phone));
                boolean hiddenAgain = norm.isEmpty() && it.phone.isEmpty();
                if (samePhone || hiddenAgain) {
                    existingIdx = i;
                    break;
                }
            }
            if (existingIdx >= 0) {
                NoticeItem old = list.remove(existingIdx);
                isNew = Math.abs(when - old.timestampMs) >= SAME_CALL_WINDOW_MS;
                // A new call is news: the count grows and the 2 h "seen" clock starts again.
                stored = new NoticeItem(old.id, KIND_MISSED_CALL, name,
                        cleanPhone.isEmpty() ? old.phone : cleanPhone, "", Math.max(when, old.timestampMs),
                        isNew ? arrived : old.arrivedAtMs, isNew ? old.count + 1 : old.count, known,
                        isNew ? 0L : old.seenAtMs, 0L);
            } else {
                isNew = true;
                stored = new NoticeItem("call_" + UUID.randomUUID(), KIND_MISSED_CALL, name, cleanPhone,
                        "", when, arrived, 1, known, 0L, 0L);
            }
            list.add(0, stored);
            trimAndSave(c, list);
        }
        if (!live) return true;
        notifyChanged(c);
        if (isNew) announceArrival(c, stored);
        return true;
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

        boolean isNumber = digitCount(sender) >= MIN_SMS_NUMBER_DIGITS && !hasLetters(sender);
        LazarilloStore.ContactItem contact = isNumber ? LazarilloStore.findContactByNumber(c, sender) : null;

        // Anti-Smishing Shield: unknown sender + any link = dropped silently before the elder ever sees it
        if (contact == null && SUSPICIOUS_URL.matcher(body).find()) {
            Log.i(TAG, "Blocked suspicious SMS containing link from non-contact sender");
            // Aviso a la familia (escudo anti-estafa): el SMS se tira igual,
            // pero queda registrado en elder_alert_messages vía AlertEngine.
            ScamShieldCore.reportar(c, ScamShieldCore.T_SMS);
            return true;
        }

        // Strip raw URLs even from known contacts so the voice never spells out "https://..."
        String safeBody = SUSPICIOUS_URL.matcher(body).replaceAll("").replaceAll("\\s{2,}", " ").trim();
        if (safeBody.isEmpty()) return false;

        boolean known = contact != null;
        String name;
        String phone = "";
        if (known) {
            name = shortFamilyName(contact.name);
            phone = contact.phone;
        } else if (isNumber) {
            name = formatPhoneForDisplay(sender);
            phone = sender;
        } else {
            name = sender.isEmpty() ? NO_SENDER_NAME : sender;
        }

        // Shown with the network time; the lifetime counts from now (a delayed SMS must not expire on arrival).
        NoticeItem stored = new NoticeItem("sms_" + UUID.randomUUID(), KIND_SMS, name, phone, safeBody,
                clampToNow(whenMs), System.currentTimeMillis(), 1, known, 0L, 0L);
        synchronized (NoticeCenter.class) {
            List<NoticeItem> list = loadList(c, KEY_ITEMS);
            list.add(0, stored);
            trimAndSave(c, list);
        }
        notifyChanged(c);
        announceArrival(c, stored);
        return false;
    }

    /** She has seen this notice on the Aviso screen: from now on it expires within SEEN_LIFETIME_MS. */
    public static void markSeen(Context c, String id) {
        if (id == null || id.isEmpty()) return;
        List<NoticeItem> live;
        synchronized (NoticeCenter.class) {
            List<NoticeItem> list = loadList(c, KEY_ITEMS);
            boolean changed = false;
            for (int i = 0; i < list.size(); i++) {
                NoticeItem it = list.get(i);
                if (id.equals(it.id) && it.seenAtMs == 0L) {
                    list.set(i, it.withSeen(System.currentTimeMillis()));
                    changed = true;
                }
            }
            if (changed) saveList(c, KEY_ITEMS, list);
            live = list;
        }
        scheduleExpiryCheck(c, live);
    }

    /** Automatically clears missed-call notices when the elder calls that person back or talks to them. */
    public static void clearMissedCallsForNumber(Context c, String rawPhone) {
        String norm = normalize9(rawPhone);
        if (norm.isEmpty()) return;
        boolean removed;
        synchronized (NoticeCenter.class) {
            List<NoticeItem> list = loadList(c, KEY_ITEMS);
            removed = list.removeIf(it -> it.kind == KIND_MISSED_CALL && norm.equals(normalize9(it.phone)));
            if (removed) saveList(c, KEY_ITEMS, list);
        }
        if (removed) notifyChanged(c);
    }

    public static void dismissNotice(Context c, String id) {
        if (id == null || id.isEmpty()) return;
        boolean removed;
        synchronized (NoticeCenter.class) {
            List<NoticeItem> list = loadList(c, KEY_ITEMS);
            removed = list.removeIf(it -> id.equals(it.id));
            if (removed) saveList(c, KEY_ITEMS, list);
        }
        if (removed) notifyChanged(c);
    }

    // --- arrival: chime, wake, voice --------------------------------------------------------------

    /**
     * A new notice: the screen wakes, a soft chime, and «Tienes un mensaje de Pilar. Toca la tarjeta
     * amarilla.» The voice waits for the end of a call (speakAmbient) and the chime is skipped during
     * one. With the ringer silenced (church, doctor, the 1 h silence) nothing is heard. On the Aviso
     * screen itself only the chime plays: the voice may be reading the notice she has open.
     */
    private static void announceArrival(Context c, NoticeItem item) {
        Context app = c.getApplicationContext();
        boolean inCall = LazarilloInCallService.currentCall() != null;
        wakeScreen(app);
        if (!ringerAllowsSound(app)) return;
        if (!inCall) Ui.softChime(app);
        if (NoticeActivity.isShowing()) return;
        VoiceSpeaker.speakAmbient(app, arrivalSentence(app, item));
    }

    /**
     * Calls found only in the CallLog (hidden numbers, or the app was stopped) get one soft chime
     * per sync, never a sentence: the TitleBar swap no longer chimes for NOTICE.
     */
    private static void chimeForCallLog(Context c) {
        Context app = c.getApplicationContext();
        if (LazarilloInCallService.currentCall() != null || !ringerAllowsSound(app)) return;
        Ui.softChime(app);
    }

    static String arrivalSentence(Context c, NoticeItem item) {
        if (isUnknownSender(c, item)) return c.getString(R.string.notice_arrival_unknown);
        String who = senderLabel(c, item);
        return item.isMissedCall()
                ? c.getString(R.string.notice_arrival_call, who)
                : c.getString(R.string.notice_arrival_sms, who);
    }

    @SuppressWarnings("deprecation")
    private static void wakeScreen(Context app) {
        try {
            PowerManager pm = (PowerManager) app.getSystemService(Context.POWER_SERVICE);
            if (pm == null || pm.isInteractive()) return;
            PowerManager.WakeLock wl = pm.newWakeLock(PowerManager.SCREEN_BRIGHT_WAKE_LOCK
                    | PowerManager.ACQUIRE_CAUSES_WAKEUP, "lazarillo:notice");
            wl.acquire(WAKE_MS);
        } catch (RuntimeException e) {
            Log.w(TAG, "could not wake the screen for a notice", e);
        }
    }

    private static boolean ringerAllowsSound(Context app) {
        AudioManager am = (AudioManager) app.getSystemService(Context.AUDIO_SERVICE);
        return !LazarilloStore.isTemporaryQuietActive(app)
                && (am == null || am.getRingerMode() == AudioManager.RINGER_MODE_NORMAL);
    }

    // --- expiry timer -----------------------------------------------------------------------------

    /** Re-reads the list when the next notice expires, so Home and the title bars drop it in time. */
    private static void scheduleExpiryCheck(Context c, List<NoticeItem> live) {
        Handler h = mainHandler();
        h.removeCallbacks(EXPIRY_CHECK);
        if (live.isEmpty()) return;
        long next = Long.MAX_VALUE;
        for (NoticeItem it : live) next = Math.min(next, it.expiresAtMs());
        long delay = next - System.currentTimeMillis() + EXPIRY_CHECK_MIN_MS;
        delay = Math.max(EXPIRY_CHECK_MIN_MS, Math.min(delay, EXPIRY_CHECK_MAX_MS));
        expiryContext = c.getApplicationContext();
        h.postDelayed(EXPIRY_CHECK, delay);
    }

    private static synchronized Handler mainHandler() {
        if (main == null) main = new Handler(Looper.getMainLooper());
        return main;
    }

    // --- storage ----------------------------------------------------------------------------------

    private static List<NoticeItem> loadList(Context c, String key) {
        String raw = prefs(c).getString(key, "");
        List<NoticeItem> out = new ArrayList<>();
        if (raw.isEmpty()) return out;
        try {
            JSONArray arr = new JSONArray(raw);
            for (int i = 0; i < arr.length(); i++) {
                JSONObject o = arr.getJSONObject(i);
                String phone = o.optString("phone", "");
                // Notices stored before the "known" flag existed: a contact's number is known.
                boolean known = o.has("known") ? o.optBoolean("known", false)
                        : LazarilloStore.findContactByNumber(c, phone) != null;
                long timestamp = o.optLong("timestampMs", 0L);
                out.add(new NoticeItem(
                        o.optString("id", ""),
                        o.optInt("kind", KIND_MISSED_CALL),
                        o.optString("senderName", ""),
                        phone,
                        o.optString("body", ""),
                        timestamp,
                        o.optLong("arrivedAtMs", timestamp),
                        o.optInt("count", 1),
                        known,
                        o.optLong("seenAtMs", 0L),
                        o.optLong("expiredAtMs", 0L)));
            }
        } catch (JSONException e) {
            Log.w(TAG, "notice list unreadable, starting empty", e);
        }
        return out;
    }

    private static void saveList(Context c, String key, List<NoticeItem> list) {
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
                o.put("arrivedAtMs", it.arrivedAtMs);
                o.put("count", it.count);
                o.put("known", it.known);
                o.put("seenAtMs", it.seenAtMs);
                o.put("expiredAtMs", it.expiredAtMs);
                arr.put(o);
            } catch (JSONException e) {
                Log.w(TAG, "notice not saved", e);
            }
        }
        prefs(c).edit().putString(key, arr.toString()).apply();
    }

    /** Keeps the newest MAX_NOTICES; any older one goes to the history instead of being lost. */
    private static void trimAndSave(Context c, List<NoticeItem> list) {
        List<NoticeItem> kept = new ArrayList<>(list.subList(0, Math.min(list.size(), MAX_NOTICES)));
        if (list.size() > MAX_NOTICES) {
            long now = System.currentTimeMillis();
            List<NoticeItem> overflow = new ArrayList<>();
            for (NoticeItem it : list.subList(MAX_NOTICES, list.size())) overflow.add(it.withExpired(Math.min(now, it.expiresAtMs())));
            addToHistory(c, overflow, now);
        }
        saveList(c, KEY_ITEMS, kept);
    }

    private static void addToHistory(Context c, List<NoticeItem> expired, long now) {
        List<NoticeItem> history = new ArrayList<>(expired);
        history.addAll(loadList(c, KEY_HISTORY));
        saveList(c, KEY_HISTORY, pruneHistory(history, now));
    }

    /** Drops entries that expired more than HISTORY_KEEP_MS ago and keeps at most MAX_HISTORY. */
    static List<NoticeItem> pruneHistory(List<NoticeItem> history, long now) {
        List<NoticeItem> kept = new ArrayList<>();
        for (NoticeItem it : history) {
            if (now - it.expiredAtMs <= HISTORY_KEEP_MS && kept.size() < MAX_HISTORY) kept.add(it);
        }
        return kept;
    }

    // ---- Seguimiento de subida a la nube (historial de la familia) ------------------------------

    private static final String KEY_UPLOADED = "uploaded_ids_csv";

    /** Ids de avisos caducados ya subidos a elder_expired_notices. */
    public static Set<String> noticesUploaded(Context c) {
        String csv = prefs(c)
                .getString(KEY_UPLOADED, "");
        Set<String> out = new HashSet<>();
        for (String id : csv.split(",")) if (!id.isEmpty()) out.add(id);
        return out;
    }

    public static void setNoticesUploaded(Context c, Set<String> ids) {
        StringBuilder sb = new StringBuilder();
        for (String id : ids) {
            if (sb.length() > 0) sb.append(',');
            sb.append(id);
        }
        prefs(c)
                .edit().putString(KEY_UPLOADED, sb.toString()).apply();
    }

    /** Al cambiar de mayor o proyecto no se comparte el historial anterior. */
    static synchronized void resetForIdentityChange(Context c) {
        prefs(c).edit().remove(KEY_ITEMS).remove(KEY_HISTORY).remove(KEY_UPLOADED)
                .putLong(KEY_WATERMARK, System.currentTimeMillis()).apply();
    }

    private static String formatPhoneForDisplay(String raw) {
        String digits = normalize9(raw);
        return digits.length() == 9
                ? digits.substring(0, 3) + " " + digits.substring(3, 6) + " " + digits.substring(6)
                : raw == null ? "" : raw.trim();
    }

    private static void notifyChanged(Context c) {
        c.sendBroadcast(new Intent(ACTION_NOTICES_CHANGED).setPackage(c.getPackageName()));
    }

    // --- text helpers -----------------------------------------------------------------------------

    private static long clampToNow(long whenMs) {
        long now = System.currentTimeMillis();
        return whenMs <= 0L || whenMs > now ? now : whenMs;
    }

    private static int digitCount(String s) {
        if (s == null) return 0;
        int n = 0;
        for (int i = 0; i < s.length(); i++) {
            if (Character.isDigit(s.charAt(i))) n++;
        }
        return n;
    }

    static boolean hasLetters(String s) {
        if (s == null) return false;
        for (int i = 0; i < s.length(); i++) {
            if (Character.isLetter(s.charAt(i))) return true;
        }
        return false;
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

    /** «PACO» or «paco» → «Paco» (people's names are shown in Title case). */
    static String titleCase(String s) {
        if (s == null) return "";
        Locale es = new Locale("es", "ES");
        StringBuilder out = new StringBuilder(s.length());
        boolean start = true;
        for (int i = 0; i < s.length(); i++) {
            char ch = s.charAt(i);
            if (Character.isLetter(ch)) {
                out.append(start ? String.valueOf(ch).toUpperCase(es) : String.valueOf(ch).toLowerCase(es));
                start = false;
            } else {
                out.append(ch);
                start = Character.isWhitespace(ch) || ch == '-';
            }
        }
        return out.toString().trim();
    }
}
