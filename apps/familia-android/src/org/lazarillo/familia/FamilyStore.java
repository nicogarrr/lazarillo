package org.lazarillo.familia;

import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.os.Handler;
import android.os.Looper;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Iterator;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * The family's data and its sync with the cloud. Android twin of FamilyStore in
 * ios/Sources/Models.swift.
 *
 * Threading: every public method must be called on the main thread, every listener and callback
 * runs on the main thread. Network requests run one after another on a single background thread,
 * so writes reach the cloud in the order they were made.
 */
final class FamilyStore {
    /** The phone pulls from the cloud every 3 minutes. */
    static final int PHONE_SYNC_MINUTES = 3;

    static final int CLOUD_NOT_CONFIGURED = 0;
    static final int CLOUD_UNTESTED = 1;
    static final int CLOUD_OK = 2;
    static final int CLOUD_FAILED = 3;

    static final int TOAST_SUCCESS = 0;
    static final int TOAST_INFO = 1;
    static final int TOAST_WARNING = 2;

    interface Listener {
        /** Something changed (data, selection, cloud state, refreshing flag). Main thread. */
        void onStoreChanged();
    }

    interface ToastSink {
        void onToast(String text, int kind);
    }

    private static final String PREFS = "familia";
    private static final String KEY_URL = "supabase_url";
    private static final String KEY_KEY = "supabase_key";
    private static final String KEY_EMAIL = "auth_email";
    private static final String KEY_PASS = "auth_password";
    private static final String KEY_SNAPSHOT = "snapshot";
    private static final String KEY_ALERT_BASELINE = "alert_baseline";
    private static final String KEY_AGENDA_QUEUE = "agenda_queue";
    /** Hash del ultimo token push registrado en esta nube (028), nunca el token. */
    private static final String KEY_PUSH_TOKEN_HASH = "push_token_hash";
    private static final int SNAPSHOT_VERSION = 1;

    private static final String T_CONTACTS = "elder_contacts";
    private static final String T_REMINDERS = "elder_reminders";
    private static final String T_GEOFENCES = "elder_geofences";
    private static final String UPSERT_PREFER = "resolution=merge-duplicates,return=minimal";

    /** Columns of the elders table that only live on this device. */
    private static final Set<String> LOCAL_COLUMNS = new HashSet<>(java.util.Arrays.asList("phone", "device_name"));

    private static FamilyStore instance;

    static synchronized FamilyStore get(Context c) {
        if (instance == null) instance = new FamilyStore(c.getApplicationContext());
        return instance;
    }

    private final Context app;
    private final SharedPreferences prefs;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService net = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "familia-cloud");
        t.setDaemon(true);
        return t;
    });
    private final CopyOnWriteArrayList<Listener> listeners = new CopyOnWriteArrayList<>();
    private ToastSink toastSink;

    private final List<Models.Elder> elders = new ArrayList<>();
    private final List<ExpiredNotice> expiredNotices = new ArrayList<>();
    private String expiredNoticesStatus = "";
    // Agenda (023, docs/AGENDA.md) y volumen mínimo (022, docs/VOLUMEN_REMOTO.md):
    // se leen en el refresco como los avisos caducados; una nube sin esas
    // migraciones responde 404 y el estado queda "unavailable", sin romper nada.
    private final List<AgendaCore.Event> agendaEvents = new ArrayList<>();
    private final List<AgendaCore.Ack> agendaAcks = new ArrayList<>();
    private final List<AgendaCore.Refusal> agendaRefusals = new ArrayList<>();
    private String agendaStatus = "";
    // Cola offline de agenda (§4): cambios guardados en este móvil que la nube
    // aún no ha aceptado, y avisos de conflicto/rechazo hasta que se leen.
    // Se persisten aparte del snapshot, atados a la identidad de la nube.
    private final List<AgendaQueue.Op> agendaQueue = new ArrayList<>();
    private final List<AgendaQueue.Notice> agendaNotices = new ArrayList<>();
    private final Set<String> agendaInFlight = new HashSet<>();
    private boolean agendaFlushing;
    private final Map<String, VolumeArgs.Levels> volumeLevels = new HashMap<>();
    private final Map<String, List<String>> volumeNoticeTexts = new HashMap<>();
    private String volumeStatus = "";
    private int cloudIdentityGeneration;
    private final List<Models.BandState> bandStates = new ArrayList<>();
    private final List<AlertsCore.AlertMsg> alertMessages = new ArrayList<>();
    // La línea base persistida evita duplicar notificaciones; no contiene una
    // lista que la pantalla pueda mostrar tras reiniciar. La tabla puede faltar
    // incluso cuando la comprobación general de la nube da resultado positivo.
    private final Set<String> alertProfilesRead = new LinkedHashSet<>();
    private final List<Models.Contact> contacts = new ArrayList<>();
    private final List<Models.Reminder> reminders = new ArrayList<>();
    private final List<Models.Geofence> geofences = new ArrayList<>();
    private String selectedElderId = Models.Seed.SELECTED;
    /** "table|id" deletes that have not reached the cloud yet, so refresh() must not bring them back. */
    private final LinkedHashSet<String> pendingDeletes = new LinkedHashSet<>();
    /** "table|id" rows saved here that the cloud has not accepted yet; refresh() keeps them and retries. */
    private final LinkedHashSet<String> pendingUpserts = new LinkedHashSet<>();
    /** Elder columns edited here and not sent yet, per grandparent. refresh() leaves them alone. */
    private final Map<String, JSONObject> pendingElderFields = new HashMap<>();
    /** Elder columns being sent right now, per grandparent. refresh() leaves them alone too. */
    private final Map<String, JSONObject> inFlightElderFields = new HashMap<>();
    private final Map<String, Runnable> elderPushTasks = new HashMap<>();
    private final Map<String, Bitmap> imageCache = new HashMap<>();
    /** Avisos ya conocidos, para no notificar los de la primera carga ni repetir los mismos.
     *  Orden de inserción = más recientes primero (la consulta viene desc). */
    private final LinkedHashSet<String> knownAlertKeys = new LinkedHashSet<>();
    private boolean alertsBaselineLoaded;
    /** Avisos con un acuse/resolución en vuelo, para no lanzar la RPC dos veces. */
    private final Set<Long> alertsBeingAcknowledged = new HashSet<>();

    private String supabaseUrl;
    private String supabaseKey;
    private String authEmail = "";
    private String authPassword = "";
    private int cloudState;
    private long cloudCheckedAt;
    private String cloudError = "";
    private boolean refreshing;
    private boolean refreshAgain;
    private final List<Runnable> afterRefresh = new ArrayList<>();
    private Models.Outcome lastElderSync;
    /** Columns of the cloud's elders table (from the last refresh); null until one is known. */
    private Set<String> cloudElderColumns;

    /** Bumped whenever what the screens show may have changed (not for the refreshing spinner alone). */
    private int revision;
    private boolean notifyPosted;
    private final Runnable notifyRunnable = () -> {
        notifyPosted = false;
        for (Listener l : listeners) l.onStoreChanged();
    };
    private final Runnable saveRunnable = this::saveSnapshotNow;

    private FamilyStore(Context app) {
        this.app = app;
        this.prefs = app.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        supabaseUrl = prefs.getString(KEY_URL, "");
        supabaseKey = prefs.getString(KEY_KEY, "");
        authEmail = prefs.getString(KEY_EMAIL, "");
        String storedPassword = prefs.getString(KEY_PASS, "");
        authPassword = SecretCrypto.decrypt(storedPassword);
        if (!storedPassword.isEmpty() && !SecretCrypto.isEncrypted(storedPassword)) {
            // Migración al leer: lo que quedó en texto plano se guarda cifrado.
            prefs.edit().putString(KEY_PASS, SecretCrypto.encrypt(authPassword)).apply();
        }
        // Mejora 2b: con RLS (migración 004) cada llamada REST lleva el access_token de la
        // sesión del familiar; sin login configurado sigue el modo legado (anon como Bearer).
        CloudClient.bearerProvider = () -> {
            if (authEmail.isEmpty() || authPassword.isEmpty()) return null;
            return SupabaseAuth.bearerToken(
                    new SupabaseAuth.AndroidStore(app, supabaseUrl, supabaseKey, authEmail, authPassword),
                    SupabaseAuth.HTTP_TRANSPORT, () -> System.currentTimeMillis() / 1000L);
        };
        cloudState = isCloudConfigured() ? CLOUD_UNTESTED : CLOUD_NOT_CONFIGURED;
        if (!loadSnapshot()) loadSample();
        loadAgendaQueue();
        // La línea base de avisos sobrevive al proceso: sin ella, el sondeo con
        // la app cerrada (AlertsPollReceiver) levanta un proceso nuevo que solo
        // "aprendería" la lista, y un SOS no notificaría NUNCA con la app cerrada.
        AlertsCore.Baseline alertBaseline =
                AlertsCore.decodeBaseline(prefs.getString(KEY_ALERT_BASELINE, null));
        knownAlertKeys.addAll(alertBaseline.keysRecentFirst);
        alertsBaselineLoaded = alertBaseline.loaded;
        // Sample telemetry should look like "today", not like the day it was seeded.
        String today = Models.todayString();
        for (Models.Elder e : elders) if (e.isSample) e.morningCheckinDate = today;
        // Registro de token push (028) tras flag apagado: hoy no-op.
        maybeRegisterPushToken();
    }

    // ==========================================================================================
    // Listeners and toasts

    void addListener(Listener l) {
        if (!listeners.contains(l)) listeners.add(l);
    }

    void removeListener(Listener l) {
        listeners.remove(l);
    }

    void setToastSink(ToastSink sink) {
        toastSink = sink;
    }

    void showToast(String text, int kind) {
        if (toastSink != null) toastSink.onToast(text, kind);
    }

    /** Marks the data as changed: saves soon and tells the listeners (coalesced). */
    private void changed() {
        scheduleSave();
        notifyOnly();
    }

    private void scheduleSave() {
        main.removeCallbacks(saveRunnable);
        main.postDelayed(saveRunnable, 400);
    }

    /** Something the screens show changed (cloud state, sync line), without data to save. */
    private void notifyOnly() {
        revision++;
        notifyChrome();
    }

    /** Only the top bar changed (refreshing spinner, "Comprobado hace..."): screens need no rebuild. */
    private void notifyChrome() {
        if (notifyPosted) return;
        notifyPosted = true;
        main.post(notifyRunnable);
    }

    /** Changes every time the content of the screens may differ. Equal value = nothing to redraw. */
    int revision() {
        return revision;
    }

    /** Writes the snapshot now (the app is going to the background and may be killed). */
    void flush() {
        main.removeCallbacks(saveRunnable);
        saveSnapshotNow();
    }

    // ==========================================================================================
    // Reading state

    /** All grandparents, in display order. Do not modify the list or its objects. */
    /** Estado de la pulsera de un mayor (mejora 6), o null si no hay fila. */
    /** Avisos del AlertEngine del móvil del mayor (006), más recientes primero. */
    List<AlertsCore.AlertMsg> alertMessagesFor(String elderId) {
        List<AlertsCore.AlertMsg> out = new ArrayList<>();
        for (AlertsCore.AlertMsg m : alertMessages) if (m.elderId.equals(elderId)) out.add(m);
        return out;
    }

    boolean hasCurrentAlerts(String elderId) {
        return hasLiveData() && alertProfilesRead.contains(elderId);
    }

    Models.BandState bandStateFor(String elderId) {
        for (Models.BandState b : bandStates) if (b.elderId.equals(elderId)) return b;
        return null;
    }

    List<Models.Elder> elders() {
        return Collections.unmodifiableList(elders);
    }

    String selectedElderId() {
        return selectedElderId;
    }

    void selectElder(String elderId) {
        if (elderId == null || elderId.equals(selectedElderId) || elder(elderId) == null) return;
        selectedElderId = elderId;
        changed();
    }

    /** The selected grandparent (never null). */
    Models.Elder currentElder() {
        Models.Elder e = elder(selectedElderId);
        if (e != null) return e;
        if (!elders.isEmpty()) return elders.get(0);
        Models.Elder blank = new Models.Elder();
        blank.id = "?";
        blank.name = "?";
        return blank;
    }

    Models.Elder elder(String elderId) {
        for (Models.Elder e : elders) if (e.id.equals(elderId)) return e;
        return null;
    }

    /** Contacts of one grandparent sorted by sort_order, then id. A new list; the objects are live. */
    List<Models.Contact> contactsFor(String elderId) {
        List<Models.Contact> list = new ArrayList<>();
        for (Models.Contact c : contacts) if (c.elderId.equals(elderId)) list.add(c);
        Collections.sort(list, (a, b) -> a.sortOrder != b.sortOrder
                ? Integer.compare(a.sortOrder, b.sortOrder) : a.id.compareTo(b.id));
        return list;
    }

    /** The phone shows the first three contacts of the list on its home screen. is_speed_dial is unused. */
    List<Models.Contact> speedDialFor(String elderId) {
        List<Models.Contact> all = contactsFor(elderId);
        return new ArrayList<>(all.subList(0, Math.min(3, all.size())));
    }

    /** Reminders of one grandparent sorted by time. */
    List<Models.Reminder> remindersFor(String elderId) {
        List<Models.Reminder> list = new ArrayList<>();
        for (Models.Reminder r : reminders) if (r.elderId.equals(elderId)) list.add(r);
        Collections.sort(list, (a, b) -> a.timeHm.compareTo(b.timeHm));
        return list;
    }

    /** Medicine reminders only (no wake-up alarms), sorted by time. */
    List<Models.Reminder> medicationsFor(String elderId) {
        List<Models.Reminder> list = remindersFor(elderId);
        list.removeIf(Models.Reminder::isAlarm);
        return list;
    }

    /** Wake-up alarms only, sorted by time. */
    List<Models.Reminder> alarmsFor(String elderId) {
        List<Models.Reminder> list = remindersFor(elderId);
        list.removeIf(r -> !r.isAlarm());
        return list;
    }

    List<Models.Geofence> geofencesFor(String elderId) {
        List<Models.Geofence> list = new ArrayList<>();
        for (Models.Geofence g : geofences) if (g.elderId.equals(elderId)) list.add(g);
        return list;
    }

    Models.Contact contact(String id) {
        for (Models.Contact c : contacts) if (c.id.equals(id)) return c;
        return null;
    }

    Models.Reminder reminder(String id) {
        for (Models.Reminder r : reminders) if (r.id.equals(id)) return r;
        return null;
    }

    String expiredNoticesStatus() { return expiredNoticesStatus; }

    List<ExpiredNotice> expiredNoticesFor(String elderId) {
        List<ExpiredNotice> out = new ArrayList<>();
        long now = System.currentTimeMillis();
        for (ExpiredNotice n : expiredNotices) {
            if (n.elderId.equals(elderId) && n.recent(now)) out.add(n);
        }
        return out;
    }

    String agendaStatus() { return agendaStatus; }

    /** Citas activas de este mayor, próximas primero. */
    List<AgendaCore.Event> agendaEventsFor(String elderId) {
        List<AgendaCore.Event> out = new ArrayList<>();
        for (AgendaCore.Event e : agendaEvents) {
            if (e.elderId.equals(elderId)) out.add(e);
        }
        return AgendaCore.sortedForFamily(out, Models.todayString());
    }

    AgendaCore.Ack agendaAckFor(String eventId, String occurrenceDate) {
        for (AgendaCore.Ack ack : agendaAcks) {
            if (ack.eventId.equals(eventId) && ack.occurrenceDate.equals(occurrenceDate)) return ack;
        }
        return null;
    }

    AgendaCore.Refusal agendaRefusalFor(String eventId) {
        for (AgendaCore.Refusal r : agendaRefusals) {
            if (r.eventId.equals(eventId)) return r;
        }
        return null;
    }

    /** Cambios de agenda pendientes de enviar para este mayor (copias). */
    List<AgendaQueue.Op> agendaPendingFor(String elderId) {
        List<AgendaQueue.Op> out = new ArrayList<>();
        for (AgendaQueue.Op op : AgendaQueue.forElder(agendaQueue, elderId)) out.add(op.copy());
        return out;
    }

    /** Último cambio pendiente de esta cita, o null si no hay ninguno. */
    AgendaQueue.Op agendaPendingForEvent(String eventId) {
        AgendaQueue.Op op = AgendaQueue.lastFor(agendaQueue, eventId);
        return op == null ? null : op.copy();
    }

    /** Avisos de agenda sin leer (conflicto/rechazo) de este mayor. */
    List<AgendaQueue.Notice> agendaNoticesFor(String elderId) {
        List<AgendaQueue.Notice> out = new ArrayList<>();
        for (AgendaQueue.Notice n : agendaNotices) {
            if (n.elderId.equals(elderId)) out.add(n.copy());
        }
        return out;
    }

    String volumeStatus() { return volumeStatus; }

    /** Mínimos guardados en la nube, o null si nunca se fijaron (todo al máximo). */
    VolumeArgs.Levels volumeLevelsFor(String elderId) {
        return volumeLevels.get(elderId);
    }

    /** Avisos de forzado recientes en lenguaje llano, recientes primero. */
    List<String> volumeNoticesFor(String elderId) {
        List<String> out = volumeNoticeTexts.get(elderId);
        return out == null ? new ArrayList<>() : new ArrayList<>(out);
    }

    private void clearExpiredNotices() {
        alertMessages.clear();
        alertProfilesRead.clear();
        expiredNotices.clear();
        expiredNoticesStatus = "";
        agendaEvents.clear();
        agendaAcks.clear();
        agendaRefusals.clear();
        agendaStatus = "";
        volumeLevels.clear();
        volumeNoticeTexts.clear();
        volumeStatus = "";
        cloudIdentityGeneration++;
    }

    boolean isCloudConfigured() {
        return !supabaseUrl.isEmpty() && !supabaseKey.isEmpty();
    }

    /** CLOUD_NOT_CONFIGURED, CLOUD_UNTESTED, CLOUD_OK or CLOUD_FAILED. */
    int cloudState() {
        return cloudState;
    }

    /** When the cloud last answered well (epoch ms), for CLOUD_OK. */
    long cloudCheckedAt() {
        return cloudCheckedAt;
    }

    /** Spanish reason for CLOUD_FAILED. */
    String cloudError() {
        return cloudError;
    }

    String supabaseUrl() {
        return supabaseUrl;
    }

    String supabaseKey() {
        return supabaseKey;
    }

    /** Login Supabase Auth del familiar (mejora 2b); vacío = modo legado. */
    String authEmail() {
        return authEmail;
    }

    /** auth.uid() de la sesión actual, o null en modo legado; para las etiquetas de acuse. */
    String authUserId() {
        return currentAuthUserId();
    }

    /** auth.uid() del token guardado (sin red): claim sub del JWT, o null. */
    String currentAuthUserId() {
        try {
            String token = SupabaseAuth.cachedAccessToken(app);
            if (token == null || token.isEmpty()) return null;
            String[] parts = token.split("\\.");
            if (parts.length < 2) return null;
            String encoded = parts[1];
            int pad = (4 - encoded.length() % 4) % 4;
            if (pad > 0) encoded += "====".substring(0, pad);
            byte[] payload = android.util.Base64.decode(encoded, android.util.Base64.URL_SAFE);
            String sub = new JSONObject(new String(payload, "UTF-8")).optString("sub", "");
            return sub.isEmpty() ? null : sub;
        } catch (Exception e) {
            return null;
        }
    }

    boolean hasAuthLogin() {
        return !authEmail.isEmpty() && !authPassword.isEmpty();
    }

    /** Solo para reutilizar la guardada cuando el campo se deja vacío; nunca se registra. */
    String authPassword() {
        return authPassword;
    }

    boolean isRefreshing() {
        return refreshing;
    }

    /** The cloud answered at least once this session. */
    boolean hasLiveData() {
        return cloudState == CLOUD_OK;
    }

    /** Battery, GPS and check-in of this grandparent come from their phone, not from the example. */
    boolean isLive(Models.Elder e) {
        return hasLiveData() && !e.telemetryIsSample;
    }

    /**
     * False only when the connected cloud is known to lack this elders column (a migration not
     * applied yet), so its setting is not offered: sending it would make the cloud refuse every
     * other setting sent along with it.
     */
    boolean cloudHasElderColumn(String column) {
        return !isCloudConfigured() || cloudElderColumns == null || cloudElderColumns.contains(column);
    }

    /** Result of the last push of elder settings (null while waiting / nothing sent yet). */
    Models.Outcome lastElderSync() {
        return lastElderSync;
    }

    // ==========================================================================================
    // Elder settings (debounced, only the changed columns)

    /**
     * Changes one setting of grandparent elderId (the one the screen was built for, never "whoever
     * is selected now", so a stale screen cannot write to another grandparent). Known columns: name, secret_family_word,
     * show_radio_tile, show_bank_tile, show_whatsapp_tile, auto_speakerphone, block_unknown_callers,
     * return_home_mode, return_home_delay_min, whatsapp_open_mode (sent to the cloud), phone, device_name (only on this device). Any other column is kept in
     * Elder.extras and sent to the cloud as is. Sending waits 0.9 s after the last change.
     */
    void setElderField(String elderId, String column, Object value) {
        Models.Elder e = elder(elderId);
        if (e == null) return;
        Object v = value == null ? JSONObject.NULL : value;
        switch (column) {
            case "allow_elder_alarms": e.allowElderAlarms = Boolean.TRUE.equals(value); break;
            case "med_escalation_enabled": e.medEscalationEnabled = Boolean.TRUE.equals(value); break;
            case "max_elder_alarms": e.maxElderAlarms = value instanceof Number ? ((Number) value).intValue() : 2; break;
            case "name": e.name = String.valueOf(value == null ? "" : value); break;
            case "phone": e.phone = String.valueOf(value == null ? "" : value); break;
            case "device_name": e.deviceName = String.valueOf(value == null ? "" : value); break;
            case "secret_family_word": e.secretFamilyWord = String.valueOf(value == null ? "" : value); break;
            case "show_radio_tile": e.showRadioTile = Boolean.TRUE.equals(value); break;
            case "show_bank_tile": e.showBankTile = Boolean.TRUE.equals(value); break;
            case "show_whatsapp_tile": e.showWhatsappTile = Boolean.TRUE.equals(value); break;
            case "auto_speakerphone": e.autoSpeakerphone = Boolean.TRUE.equals(value); break;
            case "block_unknown_callers": e.blockUnknownCallers = Boolean.TRUE.equals(value); break;
            case "profile":
                e.profile = String.valueOf(value == null ? "esencial" : value);
                break;
            case "profile_overrides":
                if (value instanceof JSONObject) e.profileOverrides = (JSONObject) value;
                break;
            case "return_home_mode": e.returnHomeMode = String.valueOf(value); break;
            case "return_home_delay_min": e.returnHomeDelayMin = value instanceof Number ? ((Number) value).intValue() : 5; break;
            case "whatsapp_open_mode": e.whatsappOpenMode = String.valueOf(value); break;
            default:
                try {
                    e.extras.put(column, v);
                } catch (JSONException ignored) {
                    // only for NaN numbers
                }
        }
        changed();
        if (LOCAL_COLUMNS.contains(column)) return;
        queueElderField(e.id, column, v);
    }

    // ==========================================================================================
    // Perfil de simplificación (diseño v2.5, migración 007)

    /** Versión del texto de consentimiento que ve la familia en el alta. */
    static final String CONSENT_TEXT_VERSION = "v2.5-2026-12-08";

    /**
     * Elección del perfil en el alta (una sola vez; withConsent=true registra el
     * consentimiento del titular) y cambio posterior desde la app de Familia
     * (withConsent=false). El mayor no puede cambiarlo desde su móvil.
     * profile_version la sube el trigger de la migración 007; el móvil aplica
     * el cambio en su próxima sincronización y nunca pisa una versión más nueva.
     */
    void chooseProfile(String elderId, String profile, boolean withConsent) {
        if (!"esencial".equals(profile) && !"medio".equals(profile) && !"avanzado".equals(profile)) {
            return;
        }
        String uid = currentAuthUserId();
        String nowIso = isoNowUtc();
        setElderField(elderId, "profile", profile);
        queueElderField(elderId, "profile_chosen_at", nowIso);
        queueElderField(elderId, "profile_chosen_by", uid == null ? JSONObject.NULL : uid);
        Models.Elder e = elder(elderId);
        if (e != null) e.profileChosenAt = System.currentTimeMillis();
        if (withConsent) {
            queueElderField(elderId, "consent_at", nowIso);
            queueElderField(elderId, "consent_by", uid == null ? JSONObject.NULL : uid);
            queueElderField(elderId, "consent_text_version", CONSENT_TEXT_VERSION);
        }
        changed();
    }

    /**
     * Personalizar una ficha sobre el perfil (diseño v2.5 §5): escribe el override
     * (profile_overrides.tiles.<key>) y, para radio/banco/whatsapp, refleja la
     * columna show_*_tile de siempre, para que un móvil aún sin perfiles vea lo mismo.
     */
    void setProfileTileOverride(String elderId, String key, boolean on) {
        Models.Elder e = elder(elderId);
        if (e == null) return;
        try {
            JSONObject tiles = e.profileOverrides.optJSONObject("tiles");
            if (tiles == null) tiles = new JSONObject();
            tiles.put(key, on);
            e.profileOverrides.put("tiles", tiles);
        } catch (JSONException ignored) {
            // inalcanzable con claves y booleanos
        }
        setElderField(elderId, "profile_overrides", e.profileOverrides);
        switch (key) {
            case "radio": setElderField(elderId, "show_radio_tile", on); break;
            case "bank": setElderField(elderId, "show_bank_tile", on); break;
            case "whatsapp": setElderField(elderId, "show_whatsapp_tile", on); break;
            default: break;
        }
    }

    private static String isoNowUtc() {
        java.text.SimpleDateFormat f = new java.text.SimpleDateFormat(
                "yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.US);
        f.setTimeZone(java.util.TimeZone.getTimeZone("UTC"));
        return f.format(new java.util.Date());
    }

    private void queueElderField(String elderId, String column, Object value) {
        JSONObject fields = pendingElderFields.get(elderId);
        if (fields == null) {
            fields = new JSONObject();
            pendingElderFields.put(elderId, fields);
        }
        try {
            fields.put(column, value);
        } catch (JSONException ignored) {
            // NaN only
        }
        lastElderSync = null;
        Runnable old = elderPushTasks.remove(elderId);
        if (old != null) main.removeCallbacks(old);
        Runnable task = () -> pushElderFields(elderId);
        elderPushTasks.put(elderId, task);
        main.postDelayed(task, 900);
    }

    private void pushElderFields(String elderId) {
        elderPushTasks.remove(elderId);
        // Taken out before sending so edits made meanwhile are kept for the next push.
        JSONObject fields = pendingElderFields.remove(elderId);
        if (fields == null || fields.length() == 0) return;
        markInFlight(elderId, fields);
        String url = supabaseUrl, key = supabaseKey;
        String body = fields.toString();
        background(() -> sendBlocking(url, key, "PATCH", "elders?id=eq." + CloudClient.enc(elderId), body, null, true),
                result -> {
                    Models.Outcome outcome = result != null ? result : Models.Outcome.failed("error inesperado.");
                    clearInFlight(elderId, fields);
                    if (outcome.isFailed()) {
                        JSONObject again = pendingElderFields.get(elderId);
                        if (again == null) {
                            again = new JSONObject();
                            pendingElderFields.put(elderId, again);
                        }
                        Iterator<String> it = fields.keys();
                        while (it.hasNext()) {
                            String k = it.next();
                            if (!again.has(k)) {
                                try {
                                    again.put(k, fields.opt(k));
                                } catch (JSONException ignored) {
                                    // NaN only
                                }
                            }
                        }
                    }
                    lastElderSync = outcome;
                    // Saved so a failed change is retried after a restart too.
                    scheduleSave();
                    notifyOnly();
                });
    }

    private void markInFlight(String elderId, JSONObject fields) {
        JSONObject f = inFlightElderFields.get(elderId);
        if (f == null) {
            f = new JSONObject();
            inFlightElderFields.put(elderId, f);
        }
        Iterator<String> it = fields.keys();
        while (it.hasNext()) {
            String k = it.next();
            try {
                f.put(k, fields.opt(k));
            } catch (JSONException ignored) {
                // NaN only
            }
        }
    }

    private void clearInFlight(String elderId, JSONObject fields) {
        JSONObject f = inFlightElderFields.get(elderId);
        if (f == null) return;
        Iterator<String> it = fields.keys();
        List<String> keys = new ArrayList<>();
        while (it.hasNext()) keys.add(it.next());
        for (String k : keys) f.remove(k);
        if (f.length() == 0) inFlightElderFields.remove(elderId);
    }

    /** Columns of this grandparent that refresh() must not overwrite. */
    private Set<String> blockedColumns(String elderId) {
        Set<String> set = new HashSet<>();
        for (Map<String, JSONObject> m : java.util.Arrays.asList(pendingElderFields, inFlightElderFields)) {
            JSONObject f = m.get(elderId);
            if (f == null) continue;
            Iterator<String> it = f.keys();
            while (it.hasNext()) set.add(it.next());
        }
        return set;
    }

    /** Lets unknown callers through for some hours ("Espera al médico"). */
    void openDoctorWindow(String elderId, int hours) {
        Models.Elder e = elder(elderId);
        if (e == null) return;
        long until = System.currentTimeMillis() + hours * 3_600_000L;
        e.doctorWindowUntil = until;
        changed();
        sendDoctorWindow(e, Models.isoUtc(until),
                "Ventana para el médico abierta hasta las " + Models.hourMinute(until));
    }

    void closeDoctorWindow(String elderId) {
        Models.Elder e = elder(elderId);
        if (e == null) return;
        e.doctorWindowUntil = 0;
        changed();
        sendDoctorWindow(e, null, "Ventana para el médico cerrada");
    }

    private void sendDoctorWindow(Models.Elder e, String iso, String what) {
        JSONObject fields = new JSONObject();
        try {
            fields.put("doctor_window_until", iso == null ? JSONObject.NULL : iso);
        } catch (JSONException ignored) {
            // never
        }
        String id = e.id, name = e.name, url = supabaseUrl, key = supabaseKey, body = fields.toString();
        markInFlight(id, fields);
        background(() -> sendBlocking(url, key, "PATCH", "elders?id=eq." + CloudClient.enc(id), body, null, true),
                result -> {
                    clearInFlight(id, fields);
                    report(result != null ? result : Models.Outcome.failed("error inesperado."), what, name);
                });
    }

    // ==========================================================================================
    // Contacts

    /**
     * Adds a new contact or replaces the one with the same id. photo (may be null) stays on this
     * device. A new contact goes to the end of the list.
     */
    void saveContact(Models.Contact contact, Bitmap photo) {
        Models.Contact c = contact.copy();
        c.isSample = false;
        if (photo != null) {
            storeImage(photo, "contact-" + c.id);
            c.hasPhoto = true;
        }
        int i = indexOfContact(c.id);
        if (i >= 0) {
            contacts.set(i, c);
        } else {
            int max = -1;
            for (Models.Contact o : contactsFor(c.elderId)) max = Math.max(max, o.sortOrder);
            c.sortOrder = max + 1;
            contacts.add(c);
        }
        changed();
        upsertRow(T_CONTACTS, c.id, payloadOrNull(c), "Contacto «" + c.name + "» guardado", nameOf(c.elderId), true);
        if (photo != null) uploadContactPhoto(c.id, c.elderId);
    }

    /**
     * Sube la foto del contacto al bucket privado (mejora G) con ruta nueva y, si sale bien,
     * guarda photo_url (upsert). Si falla, la foto sigue en este móvil y el kiosk enseña las
     * iniciales: se avisa y no se reintenta solo [sin verificar en dispositivo].
     */
    private void uploadContactPhoto(String contactId, String elderId) {
        if (!isCloudConfigured()) return;
        Bitmap bmp = image("contact-" + contactId);
        String ruta = PhotoUploadCore.rutaObjeto(elderId, contactId, System.currentTimeMillis());
        if (bmp == null || ruta == null) return;
        String url = supabaseUrl, key = supabaseKey;
        background(() -> {
            byte[] bytes = PhotoUploadCore.ajustar((maxSide, quality) -> {
                try {
                    Bitmap b = scaleToFit(bmp, maxSide);
                    java.io.ByteArrayOutputStream bo = new java.io.ByteArrayOutputStream();
                    return b.compress(Bitmap.CompressFormat.JPEG, quality, bo) ? bo.toByteArray() : null;
                } catch (RuntimeException e) {
                    return null;
                }
            });
            if (bytes == null) return Models.Outcome.failed("la foto no cabe en 512 KB.");
            CloudClient.Response r = CloudClient.uploadBinary(url, key,
                    PhotoUploadCore.pathSubida(ruta), bytes, "image/jpeg");
            if (r.error != null) return Models.Outcome.failed(r.error);
            if (!r.ok()) return Models.Outcome.failed("la nube no aceptó la foto (HTTP " + r.status + ").");
            return Models.Outcome.OK;
        }, outcome -> {
            if (outcome == null || outcome.isFailed()) {
                showToast("La foto se guardó en este móvil, pero no se pudo subir: "
                        + (outcome != null ? outcome.why : "error inesperado.")
                        + " Su móvil no la verá.", TOAST_WARNING);
                return;
            }
            int i = indexOfContact(contactId);
            if (i < 0) return; // el contacto se borró mientras subía
            Models.Contact c = contacts.get(i);
            c.photoUrl = ruta;
            changed();
            upsertRow(T_CONTACTS, c.id, payloadOrNull(c), "Foto de «" + c.name + "» subida",
                    nameOf(c.elderId), true);
        });
    }

    void deleteContacts(List<String> ids) {
        List<Models.Contact> removed = new ArrayList<>();
        for (Models.Contact c : contacts) if (ids.contains(c.id)) removed.add(c);
        if (removed.isEmpty()) return;
        String elderId = removed.get(0).elderId;
        contacts.removeAll(removed);
        List<String> remote = new ArrayList<>();
        for (Models.Contact c : removed) {
            removeImage("contact-" + c.id);
            pendingUpserts.remove(T_CONTACTS + "|" + c.id);
            if (!c.isSample) remote.add(c.id);
        }
        changed();
        boolean lastOne = contactsFor(elderId).isEmpty();
        deleteRemote(T_CONTACTS, remote,
                removed.size() == 1 ? "Contacto «" + removed.get(0).name + "» quitado" : "Contactos quitados",
                nameOf(elderId),
                lastOne ? "Su móvil conservará sus contactos hasta que añadas otro." : null);
    }

    /** Moves the contact at position `from` of contactsFor(elderId) to position `to` (final index). */
    void moveContact(String elderId, int from, int to) {
        List<Models.Contact> list = contactsFor(elderId);
        if (from < 0 || from >= list.size() || to < 0 || to >= list.size() || from == to) return;
        Models.Contact moving = list.remove(from);
        list.add(to, moving);
        List<Models.Contact> changedRows = new ArrayList<>();
        for (int order = 0; order < list.size(); order++) {
            Models.Contact c = list.get(order);
            if (c.sortOrder != order) {
                c.sortOrder = order;
                changedRows.add(c);
            }
        }
        changed();
        String elderName = nameOf(elderId);
        List<Models.Contact> real = new ArrayList<>();
        for (Models.Contact c : changedRows) if (!c.isSample) real.add(c);
        if (real.isEmpty() || !isCloudConfigured()) return;
        final int[] left = {real.size()};
        final Models.Outcome[] worst = {Models.Outcome.OK};
        for (Models.Contact c : real) {
            upsertRow(T_CONTACTS, c.id, payloadOrNull(c), null, elderName, false, outcome -> {
                if (outcome.isFailed()) worst[0] = outcome;
                if (--left[0] == 0 && worst[0].isFailed()) report(worst[0], "Nuevo orden guardado", elderName);
            });
        }
    }

    private int indexOfContact(String id) {
        for (int i = 0; i < contacts.size(); i++) if (contacts.get(i).id.equals(id)) return i;
        return -1;
    }

    // ==========================================================================================
    // Reminders

    /** Adds a new reminder or replaces the one with the same id. boxPhoto (may be null) stays here. */
    void saveReminder(Models.Reminder reminder, Bitmap boxPhoto) {
        Models.Reminder r = putReminder(reminder, boxPhoto);
        changed();
        upsertRow(T_REMINDERS, r.id, payloadOrNull(r),
                (r.isAlarm() ? "Despertador de las " : "Aviso de las ") + r.timeHm + " guardado", nameOf(r.elderId), true);
    }

    /**
     * Adds several rows of one medicine at once (several times a day, «Copiar a otra hora»):
     * each row is its own elder_reminders row with the same title, and the family hears one
     * honest result for the whole batch, not one toast per time. boxPhoto (may be null) is
     * kept here, copied to each row.
     */
    void addReminders(List<Models.Reminder> rows, Bitmap boxPhoto) {
        if (rows.isEmpty()) return;
        List<Models.Reminder> saved = new ArrayList<>();
        List<String> times = new ArrayList<>();
        for (Models.Reminder row : rows) {
            Models.Reminder r = putReminder(row, boxPhoto);
            saved.add(r);
            times.add(r.timeHm);
        }
        changed();
        Models.Reminder first = saved.get(0);
        String what = MedTimes.savedWhat(first.title, times);
        String elderName = nameOf(first.elderId);
        final int[] left = {saved.size()};
        final Models.Outcome[] worst = {Models.Outcome.OK};
        final List<String> failedTimes = new ArrayList<>();
        for (Models.Reminder r : saved) {
            upsertRow(T_REMINDERS, r.id, payloadOrNull(r), null, elderName, false, outcome -> {
                if (outcome.isFailed()) {
                    worst[0] = outcome;
                    failedTimes.add(r.timeHm);
                } else if (outcome.kind == Models.Outcome.LOCAL && !worst[0].isFailed()) {
                    worst[0] = outcome;
                }
                if (--left[0] == 0) {
                    if (worst[0].isFailed() && failedTimes.size() < saved.size()) {
                        showToast(what + " en esta app, pero " + MedTimes.failedPart(failedTimes, saved.size())
                                + ". Se reintentará.", TOAST_WARNING);
                    } else {
                        report(worst[0], what, elderName);
                    }
                }
            });
        }
    }

    /** Adds the reminder here or replaces the one with its id; keeps boxPhoto (may be null). */
    private Models.Reminder putReminder(Models.Reminder reminder, Bitmap boxPhoto) {
        Models.Reminder r = reminder.copy();
        r.isSample = false;
        if (boxPhoto != null) {
            storeImage(boxPhoto, "box-" + r.id);
            r.hasBoxPhoto = true;
        }
        int i = -1;
        for (int k = 0; k < reminders.size(); k++) if (reminders.get(k).id.equals(r.id)) i = k;
        if (i >= 0) reminders.set(i, r); else reminders.add(r);
        return r;
    }

    /** Removes reminders here; in the cloud they are switched off (active=false), the phone drops them. */
    void deleteReminders(List<String> ids) {
        List<Models.Reminder> removed = new ArrayList<>();
        for (Models.Reminder r : reminders) if (ids.contains(r.id)) removed.add(r);
        if (removed.isEmpty()) return;
        String elderId = removed.get(0).elderId;
        reminders.removeAll(removed);
        List<String> remote = new ArrayList<>();
        for (Models.Reminder r : removed) {
            removeImage("box-" + r.id);
            pendingUpserts.remove(T_REMINDERS + "|" + r.id);
            if (!r.isSample) remote.add(r.id);
        }
        changed();
        boolean alarms = removed.get(0).isAlarm();
        // The warning is about medicines; the last alarm going away needs none.
        boolean lastOne = !alarms && medicationsFor(elderId).isEmpty();
        deleteRemote(T_REMINDERS, remote,
                removed.size() == 1
                        ? (alarms ? "Despertador de las " : "Aviso de las ") + removed.get(0).timeHm + " quitado"
                        : (alarms ? "Despertadores quitados" : "Avisos quitados"),
                nameOf(elderId),
                lastOne ? "Ojo: su móvil seguirá avisando hasta que añadas otra medicina." : null);
    }

    // ==========================================================================================
    // Quiet places

    void addGeofence(Models.Geofence zone) {
        Models.Geofence g = zone;
        g.isSample = false;
        geofences.add(g);
        changed();
        upsertRow(T_GEOFENCES, g.id, payloadOrNull(g), "Lugar «" + g.name + "» guardado", nameOf(g.elderId), true);
    }

    void deleteGeofence(String geofenceId) {
        Models.Geofence zone = null;
        for (Models.Geofence g : geofences) if (g.id.equals(geofenceId)) zone = g;
        if (zone == null) return;
        geofences.remove(zone);
        pendingUpserts.remove(T_GEOFENCES + "|" + zone.id);
        changed();
        List<String> remote = new ArrayList<>();
        if (!zone.isSample) remote.add(zone.id);
        deleteRemote(T_GEOFENCES, remote, "Lugar «" + zone.name + "» quitado", nameOf(zone.elderId), null);
    }

    // ==========================================================================================
    // Writes to the cloud

    private interface Done<T> {
        void done(T result);
    }

    private interface Work<T> {
        T run();
    }

    /** Runs work on the network thread, then done on the main thread. */
    private <T> void background(Work<T> work, Done<T> done) {
        net.execute(() -> {
            T result;
            try {
                result = work.run();
            } catch (RuntimeException e) {
                result = null;
            }
            final T r = result;
            main.post(() -> done.done(r));
        });
    }

    private static JSONObject payloadOrNull(Object row) {
        try {
            if (row instanceof Models.Contact) return ((Models.Contact) row).payload();
            if (row instanceof Models.Reminder) return ((Models.Reminder) row).payload();
            if (row instanceof Models.Geofence) return ((Models.Geofence) row).payload();
        } catch (JSONException ignored) {
            // NaN coordinates only
        }
        return null;
    }

    private void upsertRow(String table, String id, JSONObject payload, String what, String elderName, boolean report) {
        upsertRow(table, id, payload, what, elderName, report, null);
    }

    /** Insert-or-update by id, so rows created offline or edited later always land. */
    private void upsertRow(String table, String id, JSONObject payload, String what, String elderName,
                           boolean report, Done<Models.Outcome> then) {
        if (!isCloudConfigured() || payload == null) {
            Models.Outcome o = payload == null ? Models.Outcome.failed("datos no válidos.") : Models.Outcome.LOCAL_ONLY;
            if (report) report(o, what, elderName);
            if (then != null) then.done(o);
            return;
        }
        String k = table + "|" + id;
        pendingUpserts.add(k);
        changed();
        String url = supabaseUrl, key = supabaseKey, body = payload.toString();
        background(() -> sendBlocking(url, key, "POST", table + "?on_conflict=id", body, UPSERT_PREFER, false),
                outcome -> {
                    if (outcome != null && !outcome.isFailed()) pendingUpserts.remove(k);
                    changed();
                    Models.Outcome o = outcome != null ? outcome : Models.Outcome.failed("error inesperado.");
                    if (report) report(o, what, elderName);
                    if (then != null) then.done(o);
                });
    }

    private void deleteRemote(String table, List<String> rows, String what, String elderName, String lastOneWarning) {
        if (!isCloudConfigured() || rows.isEmpty()) {
            showToast(what + ".", TOAST_SUCCESS);
            return;
        }
        for (String id : rows) pendingDeletes.add(table + "|" + id);
        changed();
        String url = supabaseUrl, key = supabaseKey;
        List<String> keys = new ArrayList<>();
        for (String id : rows) keys.add(table + "|" + id);
        background(() -> {
            Map<String, Models.Outcome> results = new HashMap<>();
            for (String k : keys) results.put(k, deleteBlocking(url, key, k));
            return results;
        }, results -> {
            Models.Outcome worst = Models.Outcome.OK;
            if (results == null) worst = Models.Outcome.failed("error inesperado.");
            else for (Map.Entry<String, Models.Outcome> en : results.entrySet()) {
                if (en.getValue().isFailed()) worst = en.getValue();
                else pendingDeletes.remove(en.getKey());
            }
            changed();
            if (worst.isFailed()) {
                showToast(what + " en esta app, pero la nube no lo aceptó: " + worst.why + " Se reintentará.", TOAST_WARNING);
            } else if (lastOneWarning != null) {
                showToast(what + ". " + lastOneWarning, TOAST_INFO);
            } else {
                report(worst, what, elderName);
            }
        });
    }

    /** Contacts and places are deleted; reminders are switched off (the phone only pulls active ones). */
    private static Models.Outcome deleteBlocking(String url, String key, String pendingKey) {
        int bar = pendingKey.indexOf('|');
        String table = pendingKey.substring(0, bar);
        String id = CloudClient.enc(pendingKey.substring(bar + 1));
        if (T_REMINDERS.equals(table)) {
            return sendBlocking(url, key, "PATCH", T_REMINDERS + "?id=eq." + id, "{\"active\":false}", null, false);
        }
        return sendBlocking(url, key, "DELETE", table + "?id=eq." + id, null, null, false);
    }

    /** mustMatch: a PATCH that touches no row (RLS, wrong id) counts as a failure, not as sent. */
    private static Models.Outcome sendBlocking(String url, String key, String method, String path, String body,
                                               String prefer, boolean mustMatch) {
        if (url.isEmpty() || key.isEmpty()) return Models.Outcome.LOCAL_ONLY;
        CloudClient.Response r = CloudClient.request(url, key, method, path, body,
                mustMatch ? "return=representation" : prefer);
        if (r.error != null) return Models.Outcome.failed(r.error);
        if (r.status == 401 || r.status == 403) return Models.Outcome.failed("sin permiso (HTTP " + r.status + ").");
        if (r.status < 200 || r.status >= 300) return Models.Outcome.failed("HTTP " + r.status + cloudMessage(r) + ".");
        if (mustMatch && r.rows().length() == 0) {
            return Models.Outcome.failed("la nube no encontró a esta persona (¿reglas de acceso?).");
        }
        return Models.Outcome.OK;
    }

    /**
     * ": <message>" from a PostgREST error body (e.g. "Could not find the 'x' column"), shortened,
     * or "" when the body has none. It says what is wrong instead of a bare HTTP code.
     */
    private static String cloudMessage(CloudClient.Response r) {
        String msg = "";
        try {
            String b = r.body.trim();
            if (b.startsWith("{")) msg = str(new JSONObject(b), "message", "").trim();
        } catch (JSONException ignored) {
            // not JSON
        }
        if (msg.endsWith(".")) msg = msg.substring(0, msg.length() - 1);
        if (msg.length() > 80) msg = msg.substring(0, 79) + "…";
        return msg.isEmpty() ? "" : ": " + msg;
    }

    /** Tells the family honestly where a change ended up. */
    private void report(Models.Outcome outcome, String what, String elderName) {
        if (what == null) return;
        String who = elderName == null || elderName.isEmpty() ? "su móvil" : "el móvil de " + elderName;
        String whoCap = elderName == null || elderName.isEmpty() ? "Su móvil" : "El móvil de " + elderName;
        switch (outcome.kind) {
            case Models.Outcome.LOCAL:
                showToast(what + " en esta app. Aún no llega " + (who.startsWith("el ") ? "al " + who.substring(3) : "a " + who) + ": falta conectar la nube.", TOAST_INFO);
                break;
            case Models.Outcome.SENT:
                showToast(what + ". " + whoCap + " lo recoge en unos " + PHONE_SYNC_MINUTES + " minutos.", TOAST_SUCCESS);
                break;
            default:
                showToast(what + " en esta app, pero la nube no lo aceptó: " + outcome.why, TOAST_WARNING);
        }
    }

    private String nameOf(String elderId) {
        Models.Elder e = elder(elderId);
        return e == null ? "" : e.name;
    }

    // ==========================================================================================
    // Agenda (023) y volumen mínimo (022): lectura en el refresco y escrituras

    /** Aplica la lectura de agenda; si falla, se queda con lo que tenía (docs/AGENDA.md §4). */
    private void applyAgendaRefresh(RefreshResult res) {
        CloudClient.Response events = res.agendaEvents;
        if (events == null) return;
        if (events.status == 404) {
            agendaStatus = "unavailable";
            return;
        }
        if (!events.ok()) {
            agendaStatus = "error";
            return;
        }
        agendaStatus = "loaded";
        agendaEvents.clear();
        JSONArray rows = events.rows();
        for (int i = 0; i < rows.length(); i++) {
            JSONObject row = CloudClient.Response.row(rows, i);
            AgendaCore.Event e = new AgendaCore.Event();
            e.id = str(row, "id", "");
            e.elderId = str(row, "elder_id", "");
            e.title = str(row, "title", "");
            e.place = str(row, "place", "");
            e.dateIso = str(row, "event_date", "");
            e.timeHm = AgendaCore.timeHmFromRow(row.isNull("event_time") ? null
                    : str(row, "event_time", ""));
            e.repeat = str(row, "repeat", "none");
            e.remindDayBefore = row.optBoolean("remind_day_before", true);
            e.remindSameDay = row.optBoolean("remind_same_day", true);
            e.leadMinutes = row.optInt("lead_minutes", 60);
            e.versionAt = row.optLong("version_at", 0);
            e.updatedAt = str(row, "updated_at", "");
            if (!e.id.isEmpty() && res.ids.contains(e.elderId)) agendaEvents.add(e);
        }
        agendaAcks.clear();
        if (res.agendaAcks != null && res.agendaAcks.ok()) {
            JSONArray acks = res.agendaAcks.rows();
            for (int i = 0; i < acks.length(); i++) {
                JSONObject row = CloudClient.Response.row(acks, i);
                AgendaCore.Ack ack = new AgendaCore.Ack();
                ack.eventId = str(row, "event_id", "");
                ack.elderId = str(row, "elder_id", "");
                ack.occurrenceDate = str(row, "occurrence_date", "");
                ack.dayBeforeAt = str(row, "day_before_at", "");
                ack.sameDayAt = str(row, "same_day_at", "");
                ack.spokenAt = str(row, "spoken_at", "");
                ack.seenAt = str(row, "seen_at", "");
                ack.confirmedAt = str(row, "confirmed_at", "");
                ack.confirmMethod = str(row, "confirm_method", "");
                if (!ack.eventId.isEmpty()) agendaAcks.add(ack);
            }
        }
        agendaRefusals.clear();
        if (res.agendaRefusals != null && res.agendaRefusals.ok()) {
            JSONArray refusals = res.agendaRefusals.rows();
            for (int i = 0; i < refusals.length(); i++) {
                JSONObject row = CloudClient.Response.row(refusals, i);
                AgendaCore.Refusal r = new AgendaCore.Refusal();
                r.eventId = str(row, "event_id", "");
                r.elderId = str(row, "elder_id", "");
                r.versionAt = row.optLong("version_at", 0);
                r.reason = str(row, "reason", "");
                if (!r.eventId.isEmpty()) agendaRefusals.add(r);
            }
        }
    }

    private void applyVolumeRefresh(RefreshResult res) {
        CloudClient.Response settings = res.volumeSettings;
        if (settings == null) return;
        if (settings.status == 404) {
            volumeStatus = "unavailable";
            return;
        }
        if (!settings.ok()) {
            volumeStatus = "error";
            return;
        }
        volumeStatus = "loaded";
        volumeLevels.clear();
        JSONArray rows = settings.rows();
        for (int i = 0; i < rows.length(); i++) {
            JSONObject row = CloudClient.Response.row(rows, i);
            String elderId = str(row, "elder_id", "");
            VolumeArgs.Levels levels = RemoteVolumeCard.levelsFromRow(
                    row.optInt("ring_pct", 100), row.optInt("call_pct", 100),
                    row.optInt("media_pct", 100));
            if (!elderId.isEmpty() && levels != null) volumeLevels.put(elderId, levels);
        }
        volumeNoticeTexts.clear();
        if (res.volumeNotices != null && res.volumeNotices.ok()) {
            JSONArray notices = res.volumeNotices.rows();
            for (int i = 0; i < notices.length(); i++) {
                JSONObject row = CloudClient.Response.row(notices, i);
                String elderId = str(row, "elder_id", "");
                if (elderId.isEmpty()) continue;
                List<String> texts = volumeNoticeTexts.get(elderId);
                if (texts == null) {
                    texts = new ArrayList<>();
                    volumeNoticeTexts.put(elderId, texts);
                }
                if (texts.size() < 5) {
                    texts.add(RemoteVolumeCard.forcedNoticeText(
                            str(row, "grp", ""), row.optInt("count", 1)));
                }
            }
        }
    }

    /**
     * Crear o cambiar una cita (docs/AGENDA.md §4). El cambio se apunta primero
     * en la cola de este móvil (persistida) y se intenta enviar enseguida:
     * crear es POST con ignore-duplicates (si la respuesta se perdió, no se
     * pisa); cambiar es PATCH condicionado al updated_at leído, con versión
     * estrictamente mayor que la de la nube, la pendiente y la del refusal.
     * Sin red queda pendiente y se dice tal cual: nunca se finge guardado.
     * Cero filas = la nube cambió antes: conflicto con aviso, nunca se pisa.
     */
    void saveAgendaEvent(AgendaCore.Event draft, boolean isNew) {
        if (!isCloudConfigured()) {
            showToast("Conecta la nube para apuntar citas: sin ella su móvil no las vería.",
                    TOAST_WARNING);
            return;
        }
        AgendaCore.Event event = draft.copy();
        if (isNew && (event.id == null || event.id.isEmpty())) {
            event.id = AgendaCore.newId(event.elderId);
        }
        try {
            AgendaCore.eventPayload(event, 1L);
        } catch (IllegalArgumentException e) {
            showToast(e.getMessage(), TOAST_WARNING);
            return;
        }
        List<AgendaQueue.Op> beforeSave = agendaQueueSnapshot();
        AgendaQueue.EnqueueResult result = AgendaQueue.enqueueSave(agendaQueue, event, isNew,
                System.currentTimeMillis(), knownAgendaVersion(event.id),
                new ArrayList<>(agendaInFlight), java.util.UUID.randomUUID().toString());
        if (result.action == AgendaQueue.EnqueueAction.FULL) {
            showToast("Hay demasiados cambios de agenda pendientes de enviar ("
                    + AgendaQueue.MAX_PENDING + "). Conéctate para que salgan antes de apuntar más.",
                    TOAST_WARNING);
            return;
        }
        if (!persistAgendaQueue()) {
            restoreAgendaQueue(beforeSave);
            showToast("No se pudo guardar el cambio en este móvil, así que no ha quedado apuntado.",
                    TOAST_WARNING);
            return;
        }
        changed();
        flushAgendaQueue();
    }

    /** Borrar = tombstone preparado al pulsar, encolado y enviado tal cual (§4). */
    void deleteAgendaEvent(AgendaCore.Event event) {
        if (!isCloudConfigured()) {
            showToast("Conecta la nube para borrar citas.", TOAST_WARNING);
            return;
        }
        List<AgendaQueue.Op> beforeDelete = agendaQueueSnapshot();
        AgendaQueue.EnqueueResult result = AgendaQueue.enqueueDelete(agendaQueue, event,
                System.currentTimeMillis(), knownAgendaVersion(event.id),
                new ArrayList<>(agendaInFlight), java.util.UUID.randomUUID().toString());
        if (result.action == AgendaQueue.EnqueueAction.FULL) {
            showToast("Hay demasiados cambios de agenda pendientes de enviar ("
                    + AgendaQueue.MAX_PENDING + "). Conéctate para que salgan antes de borrar más.",
                    TOAST_WARNING);
            return;
        }
        if (!persistAgendaQueue()) {
            restoreAgendaQueue(beforeDelete);
            showToast("No se pudo guardar el borrado en este móvil, así que no ha quedado apuntado.",
                    TOAST_WARNING);
            return;
        }
        changed();
        if (result.action == AgendaQueue.EnqueueAction.DROPPED_CREATE) {
            showToast("Cita descartada: aún no había salido de este móvil.", TOAST_SUCCESS);
            return;
        }
        if (result.action == AgendaQueue.EnqueueAction.ALREADY_DELETING) {
            showToast(AgendaQueue.queuedToast(AgendaQueue.Kind.DELETE), TOAST_INFO);
            return;
        }
        flushAgendaQueue();
    }

    /** Mayor version_at conocido fuera de la cola: nube y refusal (§4). */
    private long knownAgendaVersion(String eventId) {
        long known = 0;
        for (AgendaCore.Event e : agendaEvents) {
            if (e.id.equals(eventId)) known = Math.max(known, e.versionAt);
        }
        AgendaCore.Refusal refusal = agendaRefusalFor(eventId);
        if (refusal != null) known = Math.max(known, refusal.versionAt);
        return known;
    }

    private List<AgendaQueue.Op> agendaQueueSnapshot() {
        List<AgendaQueue.Op> out = new ArrayList<>();
        for (AgendaQueue.Op op : agendaQueue) out.add(op.copy());
        return out;
    }

    private void restoreAgendaQueue(List<AgendaQueue.Op> snapshot) {
        agendaQueue.clear();
        agendaQueue.addAll(snapshot);
    }

    /** Descarta un cambio pendiente (y los encadenados tras él de la misma cita). */
    void discardAgendaPending(String opId) {
        AgendaQueue.Op target = null;
        for (AgendaQueue.Op op : agendaQueue) if (op.opId.equals(opId)) target = op;
        if (target == null) return;
        if (agendaInFlight.contains(opId)) {
            showToast("Ese cambio se está enviando ahora mismo; espera a que termine.",
                    TOAST_INFO);
            return;
        }
        String eventId = target.event.id;
        boolean seen = false;
        for (java.util.Iterator<AgendaQueue.Op> it = agendaQueue.iterator(); it.hasNext(); ) {
            AgendaQueue.Op op = it.next();
            if (op.opId.equals(opId)) seen = true;
            if (seen && op.event.id.equals(eventId)) it.remove();
        }
        persistAgendaQueue();
        changed();
        showToast("Cambio pendiente descartado. No se ha enviado nada.", TOAST_INFO);
    }

    void dismissAgendaNotice(String noticeId) {
        agendaNotices.removeIf(n -> n.noticeId.equals(noticeId));
        persistAgendaQueue();
        changed();
    }

    // ------------------------------------------------------------------------------------------
    // Envío de la cola: en orden, parando al primer fallo de red (§4)

    private static final class AgendaSendOutcome {
        final String opId;
        final AgendaQueue.Kind kind;
        final String title;
        final String elderId;
        final String eventId;
        AgendaQueue.Verdict verdict = AgendaQueue.Verdict.KEEP_RETRY;
        String noticeMessage = "";
        boolean unavailable;

        AgendaSendOutcome(AgendaQueue.Op op) {
            opId = op.opId;
            kind = op.kind;
            title = op.event.title;
            elderId = op.event.elderId;
            eventId = op.event.id;
        }
    }

    /**
     * Intenta enviar los pendientes en orden. Se llama al apuntar un cambio y
     * en cada refresco (antes de leer, para que la lectura ya lo refleje; el
     * ejecutor de red es de un solo hilo y respeta el orden de envío).
     */
    void flushAgendaQueue() {
        if (agendaFlushing || agendaQueue.isEmpty() || !isCloudConfigured()) return;
        agendaFlushing = true;
        List<AgendaQueue.Op> batch = new ArrayList<>();
        for (AgendaQueue.Op op : agendaQueue) {
            // Marcar intentado antes de salir: si el proceso muere con la
            // respuesta en el aire, al volver no se fusionará encima de una
            // escritura que pudo llegar (se encadenará, §4).
            op.attempted = true;
            op.attemptedVersionAt = op.versionAt;
            batch.add(op.copy());
            agendaInFlight.add(op.opId);
        }
        persistAgendaQueue();
        String url = supabaseUrl, key = supabaseKey;
        int identity = cloudIdentityGeneration;
        background(() -> {
            List<AgendaSendOutcome> outcomes = new ArrayList<>();
            for (AgendaQueue.Op op : batch) {
                AgendaSendOutcome outcome = sendAgendaOpBlocking(url, key, op);
                outcomes.add(outcome);
                // Sin red o sin la 023, el resto esperaría lo mismo: parar aquí
                // (un solo timeout por intento, no uno por cambio).
                if (outcome.verdict == AgendaQueue.Verdict.KEEP_OFFLINE
                        || outcome.verdict == AgendaQueue.Verdict.KEEP_UNAVAILABLE) break;
            }
            return outcomes;
        }, outcomes -> {
            agendaFlushing = false;
            for (AgendaQueue.Op op : batch) agendaInFlight.remove(op.opId);
            if (outcomes == null) return;
            if (identity != cloudIdentityGeneration || !url.equals(supabaseUrl)) {
                // La nube cambió mientras se enviaba: la cola ya es de otra
                // identidad (o se limpió); no aplicar resultados viejos.
                return;
            }
            applyAgendaSendOutcomes(batch, outcomes);
        });
    }

    private void applyAgendaSendOutcomes(List<AgendaQueue.Op> batch,
                                         List<AgendaSendOutcome> outcomes) {
        boolean progress = false;
        boolean needRefresh = false;
        for (AgendaSendOutcome outcome : outcomes) {
            AgendaQueue.Op current = null;
            for (AgendaQueue.Op op : agendaQueue) {
                if (op.opId.equals(outcome.opId)) current = op;
            }
            if (current == null) continue; // descartado mientras se enviaba
            current.attempted = true;
            current.attemptedVersionAt = current.versionAt;
            switch (outcome.verdict) {
                case DONE:
                    agendaQueue.remove(current);
                    progress = true;
                    needRefresh = true;
                    showToast(AgendaQueue.sentToast(outcome.kind), TOAST_SUCCESS);
                    break;
                case REJECTED:
                    agendaQueue.remove(current);
                    progress = true;
                    needRefresh = true;
                    addAgendaNotice(outcome);
                    showToast("«" + outcome.title + "»: " + outcome.noticeMessage,
                            TOAST_WARNING);
                    break;
                case KEEP_UNAVAILABLE:
                    agendaStatus = "unavailable";
                    announcePending(current);
                    break;
                case KEEP_OFFLINE:
                case KEEP_RETRY:
                default:
                    announcePending(current);
                    break;
            }
        }
        // Todo lo que sigue pendiente merece el aviso la primera vez: también
        // lo que ni se intentó (tras parar por red/023) y lo apuntado mientras
        // este lote estaba en vuelo.
        for (AgendaQueue.Op op : agendaQueue) announcePending(op);
        persistAgendaQueue();
        changed();
        if (needRefresh && !refreshing) refresh();
        // Encadenados que esperaban a un op que acaba de salir: seguir ahora.
        if (progress && !agendaQueue.isEmpty()) flushAgendaQueue();
    }

    private void announcePending(AgendaQueue.Op op) {
        if (op.announcedPending) return;
        op.announcedPending = true;
        showToast(AgendaQueue.queuedToast(op.kind), TOAST_INFO);
    }

    private void addAgendaNotice(AgendaSendOutcome outcome) {
        AgendaQueue.Notice notice = new AgendaQueue.Notice();
        notice.noticeId = java.util.UUID.randomUUID().toString();
        notice.elderId = outcome.elderId;
        notice.eventId = outcome.eventId;
        notice.title = outcome.title;
        notice.message = outcome.noticeMessage;
        notice.atMs = System.currentTimeMillis();
        agendaNotices.add(notice);
        while (agendaNotices.size() > 50) agendaNotices.remove(0);
    }

    /** Red: manda un op y clasifica. Nunca pisa sin mirar (§4). */
    private static AgendaSendOutcome sendAgendaOpBlocking(String url, String key,
                                                          AgendaQueue.Op op) {
        AgendaSendOutcome outcome = new AgendaSendOutcome(op);
        try {
            if (op.kind == AgendaQueue.Kind.CREATE) {
                String body = AgendaCore.eventPayload(op.event, op.versionAt);
                CloudClient.Response r = CloudClient.request(url, key, "POST",
                        AgendaCore.createPath(), body, AgendaCore.CREATE_PREFER);
                outcome.verdict = AgendaQueue.classify(r.error != null ? 0 : r.status, r.body);
                if (outcome.verdict == AgendaQueue.Verdict.DONE && r.rows().length() == 0) {
                    // Ya existía (respuesta perdida): solo vale si es esta versión
                    // con este contenido; si no, conflicto honesto.
                    JSONObject row = fetchAgendaRowBlocking(url, key, op.event.id);
                    if (row == null) {
                        outcome.verdict = AgendaQueue.Verdict.KEEP_RETRY;
                    } else if (row.optLong("version_at", 0) == op.versionAt
                            && agendaRowMatches(row, op.event)) {
                        outcome.verdict = AgendaQueue.Verdict.DONE;
                    } else {
                        outcome.verdict = AgendaQueue.Verdict.REJECTED;
                        outcome.noticeMessage = AgendaQueue.conflictMessage(op.kind);
                    }
                }
                if (outcome.verdict == AgendaQueue.Verdict.REJECTED
                        && outcome.noticeMessage.isEmpty()) {
                    outcome.noticeMessage = AgendaQueue.rejectionMessage(
                            AgendaQueue.errorCode(r.body), r.status, cloudMessage(r));
                }
                return outcome;
            }
            // UPDATE / DELETE: PATCH condicionado. Encadenado (sin updated_at
            // leído): primero leer la fila y exigir la versión esperada.
            String baseUpdatedAt = op.baseUpdatedAt;
            if (baseUpdatedAt == null || baseUpdatedAt.isEmpty()) {
                JSONObject row = fetchAgendaRowBlocking(url, key, op.event.id);
                if (row == null) {
                    outcome.verdict = AgendaQueue.Verdict.KEEP_RETRY;
                    return outcome;
                }
                AgendaSendOutcome settled = settleAgainstRow(op, outcome, row);
                if (settled != null) return settled;
                if (row.optLong("version_at", 0) != op.baseVersionAt) {
                    outcome.verdict = AgendaQueue.Verdict.REJECTED;
                    outcome.noticeMessage = AgendaQueue.conflictMessage(op.kind);
                    return outcome;
                }
                baseUpdatedAt = str(row, "updated_at", "");
            }
            return patchAgendaOpBlocking(url, key, op, outcome, baseUpdatedAt, true);
        } catch (IllegalArgumentException bad) {
            outcome.verdict = AgendaQueue.Verdict.REJECTED;
            outcome.noticeMessage = "El cambio pendiente no se puede enviar: "
                    + bad.getMessage();
            return outcome;
        }
    }

    private static AgendaSendOutcome patchAgendaOpBlocking(String url, String key,
            AgendaQueue.Op op, AgendaSendOutcome outcome, String baseUpdatedAt,
            boolean mayRetryOwnWrite) {
        String body = op.kind == AgendaQueue.Kind.DELETE
                ? AgendaCore.deletePayload(op.versionAt)
                : AgendaCore.eventPayload(op.event, op.versionAt);
        String path = AgendaCore.patchPath(op.event.id, baseUpdatedAt,
                CloudClient.enc(baseUpdatedAt));
        CloudClient.Response r = CloudClient.request(url, key, "PATCH", path, body,
                "return=representation");
        outcome.verdict = AgendaQueue.classify(r.error != null ? 0 : r.status, r.body);
        if (outcome.verdict == AgendaQueue.Verdict.REJECTED) {
            outcome.noticeMessage = AgendaQueue.rejectionMessage(
                    AgendaQueue.errorCode(r.body), r.status, cloudMessage(r));
            return outcome;
        }
        if (outcome.verdict != AgendaQueue.Verdict.DONE) return outcome;
        JSONArray rows = r.rows();
        if (rows.length() == 1) {
            JSONObject row = CloudClient.Response.row(rows, 0);
            boolean deletedOk = op.kind != AgendaQueue.Kind.DELETE
                    || !row.optBoolean("active", true);
            if (row.optLong("version_at", 0) == op.versionAt && deletedOk) {
                outcome.verdict = AgendaQueue.Verdict.DONE;
            } else {
                // Respondió una fila pero no es la que mandamos: no darlo por hecho.
                outcome.verdict = AgendaQueue.Verdict.KEEP_RETRY;
            }
            return outcome;
        }
        // Cero filas: la fila cambió antes (o nuestra respuesta se perdió).
        JSONObject row = fetchAgendaRowBlocking(url, key, op.event.id);
        if (row == null) {
            outcome.verdict = AgendaQueue.Verdict.KEEP_RETRY;
            return outcome;
        }
        AgendaSendOutcome settled = settleAgainstRow(op, outcome, row);
        if (settled != null) return settled;
        if (mayRetryOwnWrite && op.attemptedVersionAt > 0
                && op.attemptedVersionAt < op.versionAt
                && row.optLong("version_at", 0) == op.attemptedVersionAt
                && row.optBoolean("active", true)) {
            // Es nuestra propia escritura anterior (se fusionó un cambio más
            // encima): reintentar condicionado a la fila que hay ahora.
            return patchAgendaOpBlocking(url, key, op, outcome,
                    str(row, "updated_at", ""), false);
        }
        outcome.verdict = AgendaQueue.Verdict.REJECTED;
        outcome.noticeMessage = AgendaQueue.conflictMessage(op.kind);
        return outcome;
    }

    /**
     * Si la fila de la nube ya refleja este op (respuesta perdida) o ya no
     * existe, devuelve el resultado cerrado; si no, null y se sigue.
     */
    private static AgendaSendOutcome settleAgainstRow(AgendaQueue.Op op,
            AgendaSendOutcome outcome, JSONObject row) {
        if (row.length() == 0) {
            outcome.verdict = AgendaQueue.Verdict.REJECTED;
            outcome.noticeMessage = AgendaQueue.goneMessage(op.kind);
            return outcome;
        }
        long rowVersion = row.optLong("version_at", 0);
        boolean active = row.optBoolean("active", true);
        if (op.kind == AgendaQueue.Kind.DELETE && !active && rowVersion >= op.versionAt) {
            outcome.verdict = AgendaQueue.Verdict.DONE;
            return outcome;
        }
        if (op.kind == AgendaQueue.Kind.UPDATE && active
                && rowVersion == op.versionAt && agendaRowMatches(row, op.event)) {
            outcome.verdict = AgendaQueue.Verdict.DONE;
            return outcome;
        }
        if (!active && op.kind == AgendaQueue.Kind.UPDATE) {
            outcome.verdict = AgendaQueue.Verdict.REJECTED;
            outcome.noticeMessage = AgendaQueue.goneMessage(op.kind);
            return outcome;
        }
        return null;
    }

    /** Lee una fila de elder_events (también borrada), o null si no se pudo. */
    private static JSONObject fetchAgendaRowBlocking(String url, String key, String eventId) {
        CloudClient.Response r = CloudClient.request(url, key, "GET",
                "elder_events?id=eq." + CloudClient.enc(eventId)
                        + "&select=id,elder_id,title,place,event_date,event_time,repeat,"
                        + "remind_day_before,remind_same_day,lead_minutes,version_at,"
                        + "updated_at,active&limit=1", null, null);
        if (r.error != null || !r.ok()) return null;
        JSONArray rows = r.rows();
        return rows.length() == 0 ? new JSONObject() : CloudClient.Response.row(rows, 0);
    }

    private static boolean agendaRowMatches(JSONObject row, AgendaCore.Event e) {
        String rowTime = row.isNull("event_time") ? null
                : AgendaCore.timeHmFromRow(str(row, "event_time", ""));
        return str(row, "elder_id", "").equals(e.elderId)
                && str(row, "title", "").equals(e.title == null ? "" : e.title.trim())
                && str(row, "place", "").equals(e.place == null ? "" : e.place.trim())
                && str(row, "event_date", "").equals(e.dateIso)
                && (rowTime == null ? e.timeHm == null : rowTime.equals(e.timeHm))
                && str(row, "repeat", "").equals(e.repeat)
                && row.optBoolean("remind_day_before", true) == e.remindDayBefore
                && row.optBoolean("remind_same_day", true) == e.remindSameDay
                && row.optInt("lead_minutes", 60) == e.leadMinutes;
    }

    // ------------------------------------------------------------------------------------------
    // Persistencia de la cola (atada a la identidad de la nube)

    private String agendaIdentity() {
        return supabaseUrl + "|" + authEmail;
    }

    /** Guarda cola y avisos ahora mismo; false si no se pudo (no fingir). */
    private boolean persistAgendaQueue() {
        try {
            JSONObject root = new JSONObject();
            root.put("identity", agendaIdentity());
            JSONArray ops = new JSONArray();
            for (AgendaQueue.Op op : agendaQueue) ops.put(agendaOpToJson(op));
            root.put("ops", ops);
            JSONArray notices = new JSONArray();
            for (AgendaQueue.Notice n : agendaNotices) {
                JSONObject o = new JSONObject();
                o.put("notice_id", n.noticeId);
                o.put("elder_id", n.elderId);
                o.put("event_id", n.eventId);
                o.put("title", n.title);
                o.put("message", n.message);
                o.put("at_ms", n.atMs);
                notices.put(o);
            }
            root.put("notices", notices);
            return prefs.edit().putString(KEY_AGENDA_QUEUE, root.toString()).commit();
        } catch (JSONException e) {
            return false;
        }
    }

    private static JSONObject agendaOpToJson(AgendaQueue.Op op) throws JSONException {
        AgendaCore.Event e = op.event;
        JSONObject o = new JSONObject();
        o.put("op_id", op.opId);
        o.put("kind", op.kind.name());
        o.put("version_at", op.versionAt);
        o.put("base_updated_at", op.baseUpdatedAt);
        o.put("base_version_at", op.baseVersionAt);
        o.put("queued_at_ms", op.queuedAtMs);
        o.put("attempted", op.attempted);
        o.put("attempted_version_at", op.attemptedVersionAt);
        o.put("announced_pending", op.announcedPending);
        JSONObject ev = new JSONObject();
        ev.put("id", e.id);
        ev.put("elder_id", e.elderId);
        ev.put("title", e.title);
        ev.put("place", e.place == null ? "" : e.place);
        ev.put("event_date", e.dateIso);
        ev.put("event_time", e.timeHm == null ? JSONObject.NULL : e.timeHm);
        ev.put("repeat", e.repeat);
        ev.put("remind_day_before", e.remindDayBefore);
        ev.put("remind_same_day", e.remindSameDay);
        ev.put("lead_minutes", e.leadMinutes);
        ev.put("version_at", e.versionAt);
        ev.put("updated_at", e.updatedAt == null ? "" : e.updatedAt);
        o.put("event", ev);
        return o;
    }

    private void loadAgendaQueue() {
        agendaQueue.clear();
        agendaNotices.clear();
        String raw = prefs.getString(KEY_AGENDA_QUEUE, null);
        if (raw == null) return;
        if (!isCloudConfigured()) {
            // Nube desconectada: los pendientes quedan guardados, ocultos,
            // para cuando se vuelva a conectar la misma cuenta.
            return;
        }
        try {
            JSONObject root = new JSONObject(raw);
            if (!agendaIdentity().equals(root.optString("identity", ""))) {
                // Otra nube u otra cuenta: esos cambios no son de esta familia.
                prefs.edit().remove(KEY_AGENDA_QUEUE).apply();
                return;
            }
            JSONArray ops = root.optJSONArray("ops");
            for (int i = 0; ops != null && i < ops.length()
                    && agendaQueue.size() < AgendaQueue.MAX_PENDING; i++) {
                AgendaQueue.Op op = agendaOpFromJson(ops.optJSONObject(i));
                if (AgendaQueue.opLooksValid(op)) agendaQueue.add(op);
            }
            JSONArray notices = root.optJSONArray("notices");
            for (int i = 0; notices != null && i < notices.length(); i++) {
                JSONObject o = notices.optJSONObject(i);
                if (o == null) continue;
                AgendaQueue.Notice n = new AgendaQueue.Notice();
                n.noticeId = str(o, "notice_id", "");
                n.elderId = str(o, "elder_id", "");
                n.eventId = str(o, "event_id", "");
                n.title = str(o, "title", "");
                n.message = str(o, "message", "");
                n.atMs = o.optLong("at_ms", 0);
                if (!n.noticeId.isEmpty() && !n.message.isEmpty()) agendaNotices.add(n);
            }
        } catch (JSONException e) {
            agendaQueue.clear();
            agendaNotices.clear();
        }
    }

    private static AgendaQueue.Op agendaOpFromJson(JSONObject o) {
        if (o == null) return null;
        AgendaQueue.Kind kind = AgendaQueue.kindFromName(str(o, "kind", ""));
        JSONObject ev = o.optJSONObject("event");
        if (kind == null || ev == null) return null;
        AgendaQueue.Op op = new AgendaQueue.Op();
        op.opId = str(o, "op_id", "");
        op.kind = kind;
        op.versionAt = o.optLong("version_at", 0);
        op.baseUpdatedAt = str(o, "base_updated_at", "");
        op.baseVersionAt = o.optLong("base_version_at", 0);
        op.queuedAtMs = o.optLong("queued_at_ms", 0);
        op.attempted = o.optBoolean("attempted", false);
        op.attemptedVersionAt = o.optLong("attempted_version_at", 0);
        op.announcedPending = o.optBoolean("announced_pending", false);
        AgendaCore.Event e = new AgendaCore.Event();
        e.id = str(ev, "id", "");
        e.elderId = str(ev, "elder_id", "");
        e.title = str(ev, "title", "");
        e.place = str(ev, "place", "");
        e.dateIso = str(ev, "event_date", "");
        e.timeHm = ev.isNull("event_time") ? null : str(ev, "event_time", null);
        e.repeat = str(ev, "repeat", "none");
        e.remindDayBefore = ev.optBoolean("remind_day_before", true);
        e.remindSameDay = ev.optBoolean("remind_same_day", true);
        e.leadMinutes = ev.optInt("lead_minutes", 60);
        e.versionAt = ev.optLong("version_at", 0);
        e.updatedAt = str(ev, "updated_at", "");
        op.event = e;
        return op;
    }

    /** Limpia cola y avisos (otra identidad de nube o vuelta a datos de ejemplo). */
    private int clearAgendaQueue() {
        int dropped = agendaQueue.size();
        agendaQueue.clear();
        agendaNotices.clear();
        prefs.edit().remove(KEY_AGENDA_QUEUE).apply();
        return dropped;
    }

    /** Guarda los mínimos de volumen (upsert elder_volume_settings, solo admin por RLS). */
    void saveVolumeLevels(String elderId, VolumeArgs.Levels levels) {
        if (!isCloudConfigured()) {
            showToast("Conecta la nube para cambiar el volumen mínimo.", TOAST_WARNING);
            return;
        }
        String body;
        try {
            body = RemoteVolumeCard.settingsPayload(elderId, levels);
        } catch (IllegalArgumentException e) {
            showToast("Esos niveles están bajo el suelo de seguridad.", TOAST_WARNING);
            return;
        }
        String url = supabaseUrl, key = supabaseKey;
        background(() -> CloudClient.request(url, key, "POST",
                "elder_volume_settings?on_conflict=elder_id", body, UPSERT_PREFER), r -> {
            if (r == null || r.error != null) {
                showToast("No se pudo guardar el volumen: "
                        + (r == null ? "error inesperado." : r.error), TOAST_WARNING);
                return;
            }
            if (r.status == 404) {
                volumeStatus = "unavailable";
                notifyOnly();
                showToast("El volumen mínimo aún no está en esta nube (falta la migración 022).",
                        TOAST_WARNING);
                return;
            }
            if (!r.ok()) {
                showToast("La nube no aceptó el volumen: HTTP " + r.status + cloudMessage(r)
                        + ". Solo un admin de la familia puede cambiarlo.", TOAST_WARNING);
                return;
            }
            showToast("Volumen mínimo guardado. Su móvil lo recoge en unos minutos.",
                    TOAST_SUCCESS);
            refresh();
        });
    }

    // ==========================================================================================
    // Acuse de avisos y datos personales (migración 015)

    /** «Me encargo» (resolve=false) o «Resolver» (resolve=true) de un aviso. */
    void acknowledgeAlert(AlertsCore.AlertMsg m, boolean resolve) {
        if (m == null || m.messageId <= 0) {
            showToast("Ese aviso no se puede marcar: la nube no le dio número.", TOAST_INFO);
            return;
        }
        if (!isCloudConfigured()) {
            showToast("Conecta la nube para avisar a la familia.", TOAST_WARNING);
            return;
        }
        if (!alertsBeingAcknowledged.add(m.messageId)) return;
        String url = supabaseUrl, key = supabaseKey;
        String body = AlertsCore.ackBody(m.messageId, resolve);
        background(() -> CloudClient.request(url, key, "POST", "rpc/lazarillo_ack_alert", body, null),
                r -> {
                    alertsBeingAcknowledged.remove(m.messageId);
                    if (r == null) {
                        showToast("error inesperado.", TOAST_WARNING);
                        return;
                    }
                    if (r.error != null) {
                        showToast(r.error, TOAST_WARNING);
                        return;
                    }
                    if (!r.ok()) {
                        showToast(rpcFailure(r), TOAST_WARNING);
                        return;
                    }
                    showToast(resolve ? "Aviso resuelto." : "Te has encargado del aviso.", TOAST_SUCCESS);
                    refresh();
                });
    }

    /**
     * Confirmación con significado (migración 022): "voy"/"llamo" detienen el
     * escalado, "no_puedo" lo acelera. Mismo patrón que acknowledgeAlert.
     */
    void confirmAlert(AlertsCore.AlertMsg m, String kind) {
        if (m == null || m.messageId <= 0) {
            showToast("Ese aviso no se puede confirmar: la nube no le dio número.", TOAST_INFO);
            return;
        }
        if (!isCloudConfigured()) {
            showToast("Conecta la nube para avisar a la familia.", TOAST_WARNING);
            return;
        }
        if (!alertsBeingAcknowledged.add(m.messageId)) return;
        String url = supabaseUrl, key = supabaseKey;
        String body = AlertsCore.confirmBody(m.messageId, kind);
        background(() -> CloudClient.request(url, key, "POST", "rpc/lazarillo_confirm_alert", body, null),
                r -> {
                    alertsBeingAcknowledged.remove(m.messageId);
                    if (r == null) {
                        showToast("error inesperado.", TOAST_WARNING);
                        return;
                    }
                    if (r.error != null) {
                        showToast(r.error, TOAST_WARNING);
                        return;
                    }
                    if (!r.ok()) {
                        showToast(rpcFailure(r), TOAST_WARNING);
                        return;
                    }
                    showToast("voy".equals(kind) ? "Confirmado: vas tú."
                            : "llamo".equals(kind) ? "Confirmado: llamas tú."
                            : "Confirmado: no puedes. Se avisa al siguiente.", TOAST_SUCCESS);
                    refresh();
                });
    }

    /**
     * Registro del token FCM (migracion 028) tras flag apagado
     * (PushTokenCore.REGISTRATION_ENABLED): con el flag apagado, sin nube,
     * sin sesion o sin token (aun no hay SDK de Firebase) no hace nada y
     * el canal sigue siendo el sondeo. Con el flag encendido sube el token
     * una vez por token y nube; el envio real exige ademas
     * PUSH_REAL_CHANNEL en el servidor.
     */
    void maybeRegisterPushToken() {
        registerPushToken(PushTokenRegistrar.currentToken());
    }

    /** Punto de entrada para onNewToken cuando exista Firebase. */
    void registerPushToken(String token) {
        String lastHash = prefs.getString(KEY_PUSH_TOKEN_HASH, "");
        if (!PushTokenCore.shouldRegister(PushTokenCore.REGISTRATION_ENABLED,
                isCloudConfigured(),
                !authEmail.isEmpty() && !authPassword.isEmpty(),
                token, lastHash)) {
            return;
        }
        String url = supabaseUrl, key = supabaseKey;
        String body = PushTokenCore.registerBody(token);
        String hash = PushTokenCore.tokenHash(token.trim());
        background(() -> CloudClient.request(url, key, "POST",
                        "rpc/lazarillo_register_push_token", body, null),
                r -> {
                    if (r != null && r.ok()) {
                        prefs.edit().putString(KEY_PUSH_TOKEN_HASH, hash).apply();
                    }
                    // Si falla (sin 028, sin red) se reintenta en el
                    // siguiente arranque: el hash no se guarda.
                });
    }

    /** Borra el token de esta nube al desconectar (solo con flag encendido). */
    private void unregisterPushToken() {
        String hash = prefs.getString(KEY_PUSH_TOKEN_HASH, "");
        prefs.edit().remove(KEY_PUSH_TOKEN_HASH).apply();
        String token = PushTokenRegistrar.currentToken();
        if (!PushTokenCore.REGISTRATION_ENABLED || hash.isEmpty()
                || !isCloudConfigured() || !PushTokenCore.isValidFcmToken(token)) {
            return;
        }
        String url = supabaseUrl, key = supabaseKey;
        String body = PushTokenCore.unregisterBody(token);
        background(() -> CloudClient.request(url, key, "POST",
                        "rpc/lazarillo_unregister_push_token", body, null),
                r -> { });
    }

    interface DataResult {
        void done(boolean ok, String body, String error);
    }

    /** Llama a rpc/lazarillo_export_my_data y devuelve el jsonb tal cual. */
    void exportMyData(DataResult cb) {
        if (!isCloudConfigured()) {
            cb.done(false, null, "conecta la nube para exportar tus datos.");
            return;
        }
        String url = supabaseUrl, key = supabaseKey;
        background(() -> CloudClient.request(url, key, "POST", "rpc/lazarillo_export_my_data", "{}", null),
                r -> {
                    if (r == null) {
                        cb.done(false, null, "error inesperado.");
                        return;
                    }
                    if (r.error != null) {
                        cb.done(false, null, r.error);
                        return;
                    }
                    if (!r.ok()) {
                        cb.done(false, null, rpcFailure(r));
                        return;
                    }
                    cb.done(true, r.body, null);
                });
    }

    interface DeleteCallback {
        void done(boolean dataDeleted, boolean accountDeleted, boolean accountUnavailable, String error);
    }

    private static final class DeleteWire {
        final CloudClient.Response data;
        final CloudClient.Response account;

        DeleteWire(CloudClient.Response data, CloudClient.Response account) {
            this.data = data;
            this.account = account;
        }
    }

    /**
     * Borra datos y membresía con lazarillo_delete_my_data y, si está desplegada,
     * la cuenta Auth con functions/v1/account-delete. La copia local solo se
     * limpia cuando el servidor confirma el borrado de datos.
     */
    void deleteMyData(DeleteCallback cb) {
        if (!isCloudConfigured()) {
            cb.done(false, false, false, "conecta la nube para borrar tus datos.");
            return;
        }
        String url = supabaseUrl, key = supabaseKey;
        background(() -> {
            CloudClient.Response data = CloudClient.request(url, key, "POST",
                    "rpc/lazarillo_delete_my_data", "{}", null);
            if (data.error != null || !data.ok()) return new DeleteWire(data, null);
            CloudClient.Response account = CloudClient.request(url, key, "POST",
                    "functions/v1/account-delete", "{}", null);
            return new DeleteWire(data, account);
        }, wire -> {
            if (wire == null || wire.data == null) {
                cb.done(false, false, false, "error inesperado.");
                return;
            }
            if (wire.data.error != null) {
                cb.done(false, false, false, wire.data.error);
                return;
            }
            if (!wire.data.ok()) {
                cb.done(false, false, false, rpcFailure(wire.data));
                return;
            }
            resetToSampleNow();
            if (wire.account == null) {
                cb.done(true, false, false, "error inesperado.");
                return;
            }
            if (wire.account.error != null) {
                cb.done(true, false, false, wire.account.error);
                return;
            }
            if (wire.account.ok()) {
                cb.done(true, true, false, null);
                return;
            }
            if (DataPrivacyCore.accountDeleteUnavailable(wire.account.status)) {
                cb.done(true, false, true, null);
                return;
            }
            cb.done(true, false, false, rpcFailure(wire.account));
        });
    }

    private static String rpcFailure(CloudClient.Response r) {
        if (r.status == 404) {
            return "la nube no tiene esa función: falta aplicar la migración 015.";
        }
        if (r.status == 429) {
            return FamilyLinkCore.describeError(429, r.body);
        }
        return FamilyLinkCore.describeError(r.status, r.body);
    }

    // ==========================================================================================
    // Cloud connection

    /**
     * Saves the Supabase address and public key, tests them and, when they work, uploads what was
     * added while testing (sample rows are dropped) and refreshes. done (may be null) runs at the end.
     */
    void saveCloudCredentials(String url, String key, Runnable done) {
        saveCloudCredentials(url, key, authEmail, authPassword, done);
    }

    /**
     * Same, plus the Supabase Auth login (mejora 2b). Email/password empty keeps legacy mode;
     * changing the login drops the stored session so the next call signs in fresh.
     */
    void saveCloudCredentials(String url, String key, String email, String password, Runnable done) {
        String u = url == null ? "" : url.trim();
        while (u.endsWith("/")) u = u.substring(0, u.length() - 1);
        if (u.endsWith("/rest/v1")) u = u.substring(0, u.length() - "/rest/v1".length());
        if (!u.isEmpty() && !u.contains("://")) u = "https://" + u;
        String e = email == null ? "" : email.trim();
        String p = password == null ? "" : password.trim();
        boolean loginChanged = !u.equals(supabaseUrl) || !e.equals(authEmail) || !p.equals(authPassword);
        String newKey = key == null ? "" : key.trim();
        if (loginChanged || !newKey.equals(supabaseKey)) clearExpiredNotices();
        if (!u.equals(supabaseUrl) || !e.equals(authEmail)) {
            // Otra nube u otra cuenta: el token push registrado era de la
            // anterior; se olvida el hash para registrar en esta (028).
            prefs.edit().remove(KEY_PUSH_TOKEN_HASH).apply();
            // Otra nube u otra cuenta: los pendientes de agenda son de la
            // familia anterior y no deben salir hacia esta.
            int droppedAgenda = clearAgendaQueue();
            if (droppedAgenda > 0) {
                showToast("Se descartaron " + droppedAgenda + " cambios de agenda pendientes "
                        + "de la cuenta anterior: no se han enviado a esta nube.", TOAST_WARNING);
            }
        }
        supabaseUrl = u;
        supabaseKey = newKey;
        cloudElderColumns = null; // puede ser otra nube: se reaprende en el próximo refresco
        authEmail = e;
        authPassword = p;
        prefs.edit().putString(KEY_URL, supabaseUrl).putString(KEY_KEY, supabaseKey)
                .putString(KEY_EMAIL, authEmail)
                .putString(KEY_PASS, SecretCrypto.encrypt(authPassword)).apply();
        // Pendientes guardados de esta misma cuenta (p. ej. tras desconectar).
        if (agendaQueue.isEmpty() && agendaNotices.isEmpty()) loadAgendaQueue();
        if (loginChanged) {
            SupabaseAuth.signOut(app);
            resetAlertBaseline();
        }
        if (!isCloudConfigured()) {
            cloudState = CLOUD_NOT_CONFIGURED;
            notifyOnly();
            if (done != null) done.run();
            return;
        }
        cloudState = CLOUD_UNTESTED;
        notifyOnly();
        maybeRegisterPushToken();
        // Con nube ya hay algo que sondear: arranca la cadena con la app cerrada.
        AlertsPollScheduler.scheduleNext(app);
        testConnection(cloudIds -> {
            if (cloudState != CLOUD_OK) {
                if (done != null) done.run();
                return;
            }
            uploadLocalWork(cloudIds, () -> refresh(done));
        });
    }

    /** Forgets the cloud address and key. The data shown stays as it is. */
    void disconnectCloud() {
        unregisterPushToken();
        clearExpiredNotices();
        supabaseUrl = "";
        supabaseKey = "";
        authEmail = "";
        authPassword = "";
        prefs.edit().remove(KEY_URL).remove(KEY_KEY).remove(KEY_EMAIL).remove(KEY_PASS).apply();
        SupabaseAuth.signOut(app);
        resetAlertBaseline();
        AlertsPollScheduler.cancel(app); // sin nube, la cadena de sondeo muere
        cloudState = CLOUD_NOT_CONFIGURED;
        cloudError = "";
        notifyOnly();
    }

    private void resetAlertBaseline() {
        knownAlertKeys.clear();
        alertsBaselineLoaded = false;
        prefs.edit().remove(KEY_ALERT_BASELINE).apply();
    }

    /** Checks address, key and access rules. done (may be null) runs on the main thread afterwards. */
    void testConnection(Runnable done) {
        testConnection(ids -> {
            if (done != null) done.run();
        });
    }

    private void testConnection(Done<Set<String>> done) {
        if (!isCloudConfigured()) {
            cloudState = CLOUD_NOT_CONFIGURED;
            notifyOnly();
            done.done(new HashSet<>());
            return;
        }
        String url = supabaseUrl, key = supabaseKey;
        background(() -> CloudClient.request(url, key, "GET", "elders?select=id", null, null), r -> {
            Set<String> ids = new LinkedHashSet<>();
            if (r == null) {
                setFailed("error inesperado.");
            } else if (r.error != null) {
                setFailed(r.error);
            } else if (r.status == 401 || r.status == 403) {
                setFailed("la clave no es válida (HTTP " + r.status + ").");
            } else if (r.status == 404) {
                setFailed("no existe la tabla «elders»: falta aplicar la migración.");
            } else if (r.status < 200 || r.status >= 300) {
                setFailed("HTTP " + r.status + cloudMessage(r) + ".");
            } else {
                JSONArray rows = r.rows();
                for (int i = 0; i < rows.length(); i++) {
                    String id = str(CloudClient.Response.row(rows, i), "id", "");
                    if (!id.isEmpty()) ids.add(id);
                }
                if (ids.isEmpty()) {
                    setFailed("conecta, pero no ve a ningún mayor. Faltan las reglas de acceso (RLS) en Supabase.");
                } else {
                    setOk();
                }
            }
            done.done(ids);
        });
    }

    private void setFailed(String why) {
        alertProfilesRead.clear();
        boolean same = cloudState == CLOUD_FAILED && why.equals(cloudError);
        cloudState = CLOUD_FAILED;
        cloudError = why;
        if (same) notifyChrome(); else notifyOnly();
    }

    private void setOk() {
        boolean same = cloudState == CLOUD_OK;
        cloudState = CLOUD_OK;
        cloudCheckedAt = System.currentTimeMillis();
        cloudError = "";
        if (same) notifyChrome(); else notifyOnly();
    }

    /**
     * On first connection: the example rows never existed in the cloud, so they go away; whatever
     * the family added while testing is uploaded so the phone gets it. Rows that belong to example
     * grandparents the cloud does not have cannot be uploaded and are dropped.
     */
    private void uploadLocalWork(Set<String> cloudIds, Runnable then) {
        int dropped = 0;
        for (Iterator<Models.Contact> it = contacts.iterator(); it.hasNext(); ) {
            Models.Contact c = it.next();
            if (c.isSample) it.remove();
            else if (!cloudIds.contains(c.elderId)) { it.remove(); dropped++; }
        }
        for (Iterator<Models.Reminder> it = reminders.iterator(); it.hasNext(); ) {
            Models.Reminder r = it.next();
            if (r.isSample) it.remove();
            else if (!cloudIds.contains(r.elderId)) { it.remove(); dropped++; }
        }
        for (Iterator<Models.Geofence> it = geofences.iterator(); it.hasNext(); ) {
            Models.Geofence g = it.next();
            if (g.isSample) it.remove();
            else if (!cloudIds.contains(g.elderId)) { it.remove(); dropped++; }
        }
        Map<String, String> bodies = new java.util.LinkedHashMap<>();
        for (Models.Contact c : contacts) putBody(bodies, T_CONTACTS, c.id, payloadOrNull(c));
        for (Models.Reminder r : reminders) putBody(bodies, T_REMINDERS, r.id, payloadOrNull(r));
        for (Models.Geofence g : geofences) putBody(bodies, T_GEOFENCES, g.id, payloadOrNull(g));
        pendingUpserts.addAll(bodies.keySet());
        changed();
        List<String> deletes = new ArrayList<>(pendingDeletes);
        String url = supabaseUrl, key = supabaseKey;
        final int droppedCount = dropped;
        background(() -> {
            Map<String, Models.Outcome> res = new HashMap<>();
            for (Map.Entry<String, String> en : bodies.entrySet()) {
                String table = en.getKey().substring(0, en.getKey().indexOf('|'));
                res.put("U" + en.getKey(), sendBlocking(url, key, "POST", table + "?on_conflict=id",
                        en.getValue(), UPSERT_PREFER, false));
            }
            for (String d : deletes) res.put("D" + d, deleteBlocking(url, key, d));
            return res;
        }, res -> {
            int failures = 0;
            if (res != null) {
                for (Map.Entry<String, Models.Outcome> en : res.entrySet()) {
                    boolean upsert = en.getKey().charAt(0) == 'U';
                    String k = en.getKey().substring(1);
                    if (en.getValue().isFailed()) {
                        if (upsert) failures++;
                    } else if (upsert) {
                        pendingUpserts.remove(k);
                    } else {
                        pendingDeletes.remove(k);
                    }
                }
            }
            changed();
            if (failures > 0) {
                showToast("Conectado, pero " + failures + (failures == 1 ? " cosa no se pudo" : " cosas no se pudieron")
                        + " subir. Revisa las reglas de acceso de Supabase.", TOAST_WARNING);
            } else if (droppedCount > 0) {
                showToast("Conectado. Se quitaron los datos de ejemplo, también lo que añadiste a los mayores "
                        + "de ejemplo, que no existen en la nube.", TOAST_INFO);
            } else {
                showToast("Conectado. Se quitaron los datos de ejemplo y se subió lo que añadiste.", TOAST_SUCCESS);
            }
            if (then != null) then.run();
        });
    }

    private static void putBody(Map<String, String> bodies, String table, String id, JSONObject payload) {
        if (payload != null) bodies.put(table + "|" + id, payload.toString());
    }

    // ==========================================================================================
    // Refresh

    void refresh() {
        refresh(null);
    }

    /**
     * Pulls what the phones and other family members wrote: the list of grandparents (it replaces
     * the example family), their settings and telemetry, reminders, contacts and quiet places.
     * First retries deletes and saves that did not reach the cloud. Never deletes local data on a
     * failed answer and leaves alone what is still waiting to be sent. done (may be null) runs on
     * the main thread at the end. Asked while another refresh runs, it runs once more afterwards.
     */
    void refresh(Runnable done) {
        if (!isCloudConfigured()) {
            if (cloudState != CLOUD_NOT_CONFIGURED) {
                cloudState = CLOUD_NOT_CONFIGURED;
                notifyOnly();
            }
            if (done != null) done.run();
            return;
        }
        if (refreshing) {
            // Run once more when the current one ends, so nothing asked for now is missed.
            refreshAgain = true;
            if (done != null) afterRefresh.add(done);
            return;
        }
        refreshing = true;
        notifyChrome();
        // Pendientes de agenda primero: el ejecutor de red es de un solo hilo,
        // así que el envío sale antes que la lectura y esta ya lo refleja.
        flushAgendaQueue();

        // Settings that did not reach the cloud (failed push, or saved before a restart) go first:
        // the executor runs them before fetchAll, and they stay blocked until they land.
        for (String elderId : new ArrayList<>(pendingElderFields.keySet())) {
            Models.Elder e = elder(elderId);
            if (e == null || e.isSample) continue;
            Runnable t = elderPushTasks.remove(elderId);
            if (t != null) main.removeCallbacks(t);
            pushElderFields(elderId);
        }

        String url = supabaseUrl, key = supabaseKey;
        int identity = cloudIdentityGeneration;
        String before = fingerprint();
        List<String> deletes = new ArrayList<>(pendingDeletes);
        Map<String, String> upserts = new java.util.LinkedHashMap<>();
        for (String k : new ArrayList<>(pendingUpserts)) {
            String table = k.substring(0, k.indexOf('|'));
            String id = k.substring(k.indexOf('|') + 1);
            JSONObject body = null;
            if (T_CONTACTS.equals(table)) { Models.Contact c = contact(id); if (c != null) body = payloadOrNull(c); }
            else if (T_REMINDERS.equals(table)) { Models.Reminder r = reminder(id); if (r != null) body = payloadOrNull(r); }
            else if (T_GEOFENCES.equals(table)) { Models.Geofence g = geofence(id); if (g != null) body = payloadOrNull(g); }
            if (body != null) upserts.put(k, body.toString());
            else pendingUpserts.remove(k);
        }

        background(() -> fetchAll(url, key, deletes, upserts), res -> {
            refreshing = false;
            if (identity == cloudIdentityGeneration && url.equals(supabaseUrl) && key.equals(supabaseKey)) {
                if (res != null) applyRefresh(res);
                else setFailed("error inesperado.");
            }
            // else: the cloud was changed or disconnected meanwhile; this answer is stale.
            if (fingerprint().equals(before)) {
                // Nothing new: only the spinner goes away, the screens stay as they are.
                scheduleSave();
                notifyChrome();
            } else {
                changed();
            }
            if (done != null) done.run();
            if (refreshAgain) {
                refreshAgain = false;
                List<Runnable> waiting = new ArrayList<>(afterRefresh);
                afterRefresh.clear();
                refresh(() -> {
                    for (Runnable r : waiting) r.run();
                });
            }
        });
    }

    /** Everything the screens draw from, to tell whether a refresh brought anything new. */
    private String fingerprint() {
        return Models.toArray(elders).toString() + Models.toArray(contacts) + Models.toArray(reminders)
                + Models.toArray(geofences) + Models.toArray(bandStates) + alertsFingerprint()
                + expiredNotices + expiredNoticesStatus + agendaEvents.size() + agendaStatus
                + agendaQueueFingerprint() + volumeLevels + volumeStatus + pendingDeletes + pendingUpserts + selectedElderId;
    }

    private String agendaQueueFingerprint() {
        StringBuilder sb = new StringBuilder();
        for (AgendaQueue.Op op : agendaQueue) {
            sb.append(op.opId).append('|').append(op.kind).append('|')
                    .append(op.versionAt).append('|').append(op.event.title).append('\n');
        }
        for (AgendaQueue.Notice n : agendaNotices) sb.append(n.noticeId).append('\n');
        return sb.toString();
    }

    private String alertsFingerprint() {
        StringBuilder sb = new StringBuilder().append(alertProfilesRead).append('|');
        for (AlertsCore.AlertMsg m : alertMessages) {
            sb.append(m.elderId).append('|').append(m.alertaId).append('|')
                    .append(m.nivel).append('|').append(m.occurredAt).append('|').append(m.texto).append('|')
                    .append(m.messageId).append('|').append(m.acknowledgedAt).append('|')
                    .append(m.acknowledgedBy).append('|').append(m.resolvedAt).append('|')
                    .append(m.resolvedBy).append('\n');
        }
        return sb.toString();
    }

    /** Identidad estable de un aviso: alerta_id si la trae; si no, su instante y texto. */
    private static String alertKey(AlertsCore.AlertMsg m) {
        if (!m.alertaId.isEmpty()) return m.elderId + "|" + m.alertaId;
        return m.elderId + "|" + m.occurredAt + "|" + m.texto;
    }

    private Models.Geofence geofence(String id) {
        for (Models.Geofence g : geofences) if (g.id.equals(id)) return g;
        return null;
    }

    private static final class RefreshResult {
        final Set<String> deletesDone = new HashSet<>();
        final Set<String> upsertsDone = new HashSet<>();
        String error;
        CloudClient.Response elders, telemetry, reminders, contacts, geofences, band, alerts, expiredNotices, secretWords;
        CloudClient.Response agendaEvents, agendaAcks, agendaRefusals, volumeSettings, volumeNotices;
        boolean bandTableMissing;
        boolean alertsTableMissing;
        final List<String> ids = new ArrayList<>();
    }

    /** Network thread only. */
    private static RefreshResult fetchAll(String url, String key, List<String> deletes, Map<String, String> upserts) {
        RefreshResult res = new RefreshResult();
        for (String d : deletes) {
            if (!deleteBlocking(url, key, d).isFailed()) res.deletesDone.add(d);
        }
        for (Map.Entry<String, String> en : upserts.entrySet()) {
            String table = en.getKey().substring(0, en.getKey().indexOf('|'));
            if (!sendBlocking(url, key, "POST", table + "?on_conflict=id", en.getValue(), UPSERT_PREFER, false).isFailed()) {
                res.upsertsDone.add(en.getKey());
            }
        }
        // Columnas explicitas (migracion 025): secret_family_word ya no viaja
        // en la fila; se lee por RPC solo si somos admin (viewer recibe {}).
        res.elders = CloudClient.request(url, key, "GET",
                "elders?select=id,family_id,name,age,device_user_id,show_radio_tile,show_bank_tile,show_whatsapp_tile,auto_speakerphone,block_unknown_callers,doctor_window_until,created_at,profile,profile_overrides,profile_chosen_at,profile_version,consent_at,consent_text_version,return_home_mode,return_home_delay_min,whatsapp_open_mode,allow_elder_alarms,max_elder_alarms,med_escalation_enabled&order=created_at.asc,id.asc", null, null);
        res.secretWords = CloudClient.request(url, key, "POST",
                "rpc/lazarillo_secret_family_words", "{}", null);
        if (res.elders.error != null) {
            res.error = res.elders.error;
            return res;
        }
        if (res.elders.status == 401 || res.elders.status == 403) {
            res.error = "la clave no es válida (HTTP " + res.elders.status + ").";
            return res;
        }
        if (!res.elders.ok()) {
            res.error = "HTTP " + res.elders.status + " al leer los mayores.";
            return res;
        }
        JSONArray rows = res.elders.rows();
        for (int i = 0; i < rows.length(); i++) {
            String id = str(CloudClient.Response.row(rows, i), "id", "");
            if (!id.isEmpty()) res.ids.add(id);
        }
        if (res.ids.isEmpty()) {
            res.error = "conecta, pero no ve a ningún mayor. Faltan las reglas de acceso (RLS) en Supabase.";
            return res;
        }
        StringBuilder in = new StringBuilder("in.(");
        for (int i = 0; i < res.ids.size(); i++) {
            if (i > 0) in.append(',');
            in.append(CloudClient.enc(res.ids.get(i)));
        }
        in.append(')');
        String ids = in.toString();
        res.telemetry = CloudClient.request(url, key, "GET", "elder_telemetry?elder_id=" + ids, null, null);
        if (res.telemetry.error != null) {
            res.error = res.telemetry.error;
            return res;
        }
        res.reminders = CloudClient.request(url, key, "GET",
                "elder_reminders?elder_id=" + ids + "&active=eq.true&order=time_hm.asc", null, null);
        res.contacts = CloudClient.request(url, key, "GET",
                "elder_contacts?elder_id=" + ids + "&order=sort_order.asc", null, null);
        res.geofences = CloudClient.request(url, key, "GET", "elder_geofences?elder_id=" + ids, null, null);
        // Mejora 6: estado de la pulsera. Una nube sin la migración 005 responde 404 y no
        // debe romper el refresco: simplemente no hay datos de pulsera.
        res.band = CloudClient.request(url, key, "GET", "elder_band_state?elder_id=" + ids, null, null);
        res.bandTableMissing = res.band != null && res.band.status == 404;
        // Avisos del AlertEngine (006). Una nube sin la migración responde 404
        // y no debe romper el refresco, pero tampoco confirma que no haya avisos.
        res.alerts = CloudClient.request(url, key, "GET",
                "elder_alert_messages?elder_id=" + ids
                        + "&select=id,elder_id,alerta_id,nivel,accion,destinatarios,texto,certeza,"
                        + "prioridad_csi,fall,evidencia_origen,occurred_at,received_at,"
                        + "acknowledged_at,acknowledged_by,resolved_at,resolved_by"
                        + "&order=occurred_at.desc&limit=50", null, null);
        res.alertsTableMissing = res.alerts != null && res.alerts.status == 404;
        res.expiredNotices = CloudClient.request(url, key, "GET",
                "elder_expired_notices?elder_id=" + ids + "&select=" + ExpiredNotice.COLUMNS
                + "&order=expired_at.desc,id.asc", null, null);
        // Agenda (023) y volumen (022): sin la migración, 404 y se sigue (como la pulsera).
        res.agendaEvents = CloudClient.request(url, key, "GET",
                "elder_events?elder_id=" + ids + "&active=is.true"
                + "&select=id,elder_id,title,place,event_date,event_time,repeat,"
                + "remind_day_before,remind_same_day,lead_minutes,version_at,updated_at"
                + "&order=event_date.asc,id.asc&limit=1000", null, null);
        res.agendaAcks = CloudClient.request(url, key, "GET",
                "elder_event_acks?elder_id=" + ids
                + "&select=event_id,elder_id,occurrence_date,day_before_at,same_day_at,"
                + "spoken_at,seen_at,confirmed_at,confirm_method"
                + "&order=occurrence_date.desc&limit=1000", null, null);
        res.agendaRefusals = CloudClient.request(url, key, "GET",
                "elder_event_refusals?elder_id=" + ids
                + "&select=event_id,elder_id,version_at,reason&order=refused_at.desc&limit=1000",
                null, null);
        res.volumeSettings = CloudClient.request(url, key, "GET",
                "elder_volume_settings?elder_id=" + ids
                + "&select=elder_id,ring_pct,call_pct,media_pct,updated_at", null, null);
        res.volumeNotices = CloudClient.request(url, key, "GET",
                "elder_volume_notices?elder_id=" + ids + "&kind=eq.forced"
                + "&select=elder_id,kind,grp,day,count&order=day.desc&limit=60", null, null);
        if (!res.telemetry.ok()) res.error = "HTTP " + res.telemetry.status + " al leer el estado.";
        else if (!res.reminders.ok()) res.error = listError(res.reminders, "las medicinas");
        else if (!res.contacts.ok()) res.error = listError(res.contacts, "los contactos");
        else if (!res.geofences.ok()) res.error = listError(res.geofences, "los lugares");
        else if (!res.bandTableMissing && res.band != null && !res.band.ok())
            res.error = listError(res.band, "la pulsera");
        else if (!res.alertsTableMissing && res.alerts != null && !res.alerts.ok())
            res.error = listError(res.alerts, "los avisos");
        return res;
    }

    /** Reason for a list that could not be read (the lists that did load are still applied). */
    private static String listError(CloudClient.Response r, String what) {
        if (r.error != null) return r.error;
        return "HTTP " + r.status + " al leer " + what + cloudMessage(r) + ".";
    }

    private void applyRefresh(RefreshResult res) {
        pendingDeletes.removeAll(res.deletesDone);
        pendingUpserts.removeAll(res.upsertsDone);
        expiredNotices.clear();
        CloudClient.Response history = res.expiredNotices;
        if (history != null && history.ok()) {
            expiredNoticesStatus = "loaded";
            JSONArray rows = history.rows();
            for (int i = 0; i < rows.length(); i++) {
                ExpiredNotice item = ExpiredNotice.fromRow(CloudClient.Response.row(rows, i));
                if (item != null && res.ids.contains(item.elderId)) expiredNotices.add(item);
            }
        } else {
            expiredNoticesStatus = history != null && history.status == 404 ? "unavailable" : "error";
        }
        applyAgendaRefresh(res);
        applyVolumeRefresh(res);
        if (res.elders == null || !res.elders.ok() || res.ids.isEmpty()) {
            setFailed(res.error != null ? res.error : "error inesperado.");
            return;
        }

        // 1. Grandparents: the cloud list replaces the example family.
        Set<String> cloudIds = new LinkedHashSet<>(res.ids);
        JSONArray rows = res.elders.rows();
        if (rows.length() > 0) {
            Set<String> columns = new HashSet<>();
            Iterator<String> names = CloudClient.Response.row(rows, 0).keys();
            while (names.hasNext()) columns.add(names.next());
            // La palabra secreta no viene en la fila (025) pero sigue siendo
            // escribible por PATCH de admin: no debe parecer columna ausente.
            columns.add("secret_family_word");
            cloudElderColumns = columns;
        }
        List<Models.Elder> ordered = new ArrayList<>();
        for (int i = 0; i < rows.length(); i++) {
            JSONObject row = CloudClient.Response.row(rows, i);
            String id = str(row, "id", "");
            if (id.isEmpty()) continue;
            Models.Elder e = elder(id);
            if (e == null) {
                e = new Models.Elder();
                e.id = id;
                e.name = str(row, "name", id);
                e.locationName = "";
                e.telemetryIsSample = true;
            }
            e.isSample = false;
            mergeElderRow(e, row);
            // Palabra secreta por RPC (025): solo admin la recibe; si la RPC
            // no existe aun (nube sin 025) se conserva el valor local.
            if (res.secretWords != null && res.secretWords.ok()
                    && !blockedColumns(e.id).contains("secret_family_word")) {
                try {
                    JSONObject words = new JSONObject(res.secretWords.body);
                    if (words.has(e.id)) e.secretFamilyWord = words.optString(e.id, "");
                    else e.secretFamilyWord = "";
                } catch (Exception ignored) {
                    // Respuesta inesperada: no pisar el valor local.
                }
            }
            ordered.add(e);
        }
        // Grandparents only known here (not sample, not in the cloud) are kept at the end.
        for (Models.Elder e : elders) if (!cloudIds.contains(e.id) && !e.isSample) ordered.add(e);
        elders.clear();
        elders.addAll(ordered);
        if (elder(selectedElderId) == null && !elders.isEmpty()) selectedElderId = elders.get(0).id;
        pendingElderFields.keySet().retainAll(new HashSet<>(idsOf(elders)));

        // Example rows never belong to a connected cloud.
        removeSampleRows();

        // 2. Telemetry
        if (res.telemetry != null && res.telemetry.ok()) {
            JSONArray tele = res.telemetry.rows();
            for (int i = 0; i < tele.length(); i++) mergeTelemetry(CloudClient.Response.row(tele, i));
        }

        // 3. Reminders (only active ones)
        if (res.reminders != null && res.reminders.ok()) mergeReminders(res.reminders.rows(), cloudIds);
        // 4. Contacts
        if (res.contacts != null && res.contacts.ok()) mergeContacts(res.contacts.rows(), cloudIds);
        // 5. Quiet places
        if (res.geofences != null && res.geofences.ok()) mergeGeofences(res.geofences.rows(), cloudIds);
        // 6. Band states (mejora 6): the cloud list replaces what we had for those elders.
        if (res.band != null && res.band.ok()) {
            bandStates.clear();
            JSONArray rows6 = res.band.rows();
            for (int i = 0; i < rows6.length(); i++) {
                Models.BandState b = Models.BandState.fromJson(CloudClient.Response.row(rows6, i));
                if (!b.elderId.isEmpty()) bandStates.add(b);
            }
        }
        // 7. Alert messages (escudo anti-estafa, SOS, pulsera, bienestar). En la primera
        // carga solo se aprende la lista; a partir de ahí, lo nuevo se avisa con una
        // notificación local (sin FCM ni dependencias).
        alertProfilesRead.clear();
        if (res.alerts != null && res.alerts.ok()) {
            alertProfilesRead.addAll(res.ids);
            List<AlertsCore.AlertMsg> fresh = AlertsCore.parse(res.alerts.rows());
            List<AlertsCore.AlertMsg> nuevos = new ArrayList<>();
            if (alertsBaselineLoaded) {
                for (AlertsCore.AlertMsg m : fresh) {
                    if (!knownAlertKeys.contains(alertKey(m))) nuevos.add(m);
                }
            }
            knownAlertKeys.clear();
            for (AlertsCore.AlertMsg m : fresh) knownAlertKeys.add(alertKey(m));
            alertsBaselineLoaded = true;
            // Tope: se recuerdan las más recientes (primeras de la lista desc).
            if (knownAlertKeys.size() > AlertsCore.MAX_KNOWN_KEYS) {
                List<String> cap = new ArrayList<>(knownAlertKeys)
                        .subList(0, AlertsCore.MAX_KNOWN_KEYS);
                knownAlertKeys.clear();
                knownAlertKeys.addAll(cap);
            }
            // Persistida: el sondeo con la app cerrada arranca procesos nuevos
            // y tienen que saber qué avisos ya se notificaron.
            prefs.edit().putString(KEY_ALERT_BASELINE, AlertsCore.encodeBaseline(
                    new ArrayList<>(knownAlertKeys), true)).apply();
            alertMessages.clear();
            alertMessages.addAll(fresh);
            if (!nuevos.isEmpty()) AlertsNotifier.notifyNewAlerts(app, nuevos);
        }

        if (res.error != null) setFailed(res.error);
        else setOk();
    }

    private static List<String> idsOf(List<Models.Elder> list) {
        List<String> ids = new ArrayList<>();
        for (Models.Elder e : list) ids.add(e.id);
        return ids;
    }

    private void removeSampleRows() {
        for (Iterator<Models.Contact> it = contacts.iterator(); it.hasNext(); ) if (it.next().isSample) it.remove();
        for (Iterator<Models.Reminder> it = reminders.iterator(); it.hasNext(); ) if (it.next().isSample) it.remove();
        for (Iterator<Models.Geofence> it = geofences.iterator(); it.hasNext(); ) if (it.next().isSample) it.remove();
        for (Iterator<Models.BandState> it = bandStates.iterator(); it.hasNext(); ) if (it.next().isSample) it.remove();
        Set<String> ids = new HashSet<>();
        for (Models.Elder e : elders) ids.add(e.id);
        for (Iterator<Models.Contact> it = contacts.iterator(); it.hasNext(); ) if (!ids.contains(it.next().elderId)) it.remove();
        for (Iterator<Models.Reminder> it = reminders.iterator(); it.hasNext(); ) if (!ids.contains(it.next().elderId)) it.remove();
        for (Iterator<Models.Geofence> it = geofences.iterator(); it.hasNext(); ) if (!ids.contains(it.next().elderId)) it.remove();
    }

    private void mergeElderRow(Models.Elder e, JSONObject row) {
        Set<String> blocked = blockedColumns(e.id);
        if (has(row, "name", blocked)) e.name = str(row, "name", e.name);
        if (has(row, "age", blocked)) e.age = row.optInt("age", e.age);
        if (has(row, "secret_family_word", blocked)) e.secretFamilyWord = str(row, "secret_family_word", "");
        if (has(row, "show_radio_tile", blocked)) e.showRadioTile = row.optBoolean("show_radio_tile", e.showRadioTile);
        if (has(row, "show_bank_tile", blocked)) e.showBankTile = row.optBoolean("show_bank_tile", e.showBankTile);
        if (has(row, "show_whatsapp_tile", blocked)) e.showWhatsappTile = row.optBoolean("show_whatsapp_tile", e.showWhatsappTile);
        if (has(row, "auto_speakerphone", blocked)) e.autoSpeakerphone = row.optBoolean("auto_speakerphone", e.autoSpeakerphone);
        if (has(row, "block_unknown_callers", blocked)) e.blockUnknownCallers = row.optBoolean("block_unknown_callers", e.blockUnknownCallers);
        // Si el backend no tiene la migración 017 estos valores se quedan como están.
        if (has(row, "return_home_mode", blocked)) e.returnHomeMode = str(row, "return_home_mode", e.returnHomeMode);
        if (has(row, "return_home_delay_min", blocked)) e.returnHomeDelayMin = row.optInt("return_home_delay_min", e.returnHomeDelayMin);
        if (has(row, "whatsapp_open_mode", blocked)) e.whatsappOpenMode = str(row, "whatsapp_open_mode", e.whatsappOpenMode);
        if (!blocked.contains("doctor_window_until")) {
            e.doctorWindowUntil = row.isNull("doctor_window_until") ? 0
                    : Models.parseTimestamp(row.optString("doctor_window_until", ""));
        }
        // Perfil de simplificación (migración 007).
        if (has(row, "profile", blocked)) e.profile = str(row, "profile", e.profile);
        if (row.has("profile_overrides") && !row.isNull("profile_overrides")
                && !blocked.contains("profile_overrides")) {
            JSONObject po = row.optJSONObject("profile_overrides");
            if (po != null) e.profileOverrides = po;
        }
        if (has(row, "profile_version", blocked)) {
            e.profileVersion = row.optInt("profile_version", e.profileVersion);
        }
        if (!blocked.contains("profile_chosen_at")) {
            e.profileChosenAt = row.isNull("profile_chosen_at") ? 0
                    : Models.parseTimestamp(row.optString("profile_chosen_at", ""));
        }
        // Missing on a backend without migración 018: the values here stay as they are.
        if (has(row, "allow_elder_alarms", blocked)) e.allowElderAlarms = row.optBoolean("allow_elder_alarms", e.allowElderAlarms);
        if (has(row, "max_elder_alarms", blocked)) e.maxElderAlarms = row.optInt("max_elder_alarms", e.maxElderAlarms);
        if (has(row, "med_escalation_enabled", blocked)) e.medEscalationEnabled = row.optBoolean("med_escalation_enabled", e.medEscalationEnabled);
    }

    /**
     * Text column that may be JSON null. Android's optString(k, def) returns the word "null" for a
     * null value (def is only used when the key is missing), which must never reach the screen.
     */
    static String str(JSONObject o, String k, String def) {
        return o.isNull(k) ? def : o.optString(k, def);
    }

    /** The row has a non-null value for column and nothing local is waiting for it. */
    private static boolean has(JSONObject row, String column, Set<String> blocked) {
        return row.has(column) && !row.isNull(column) && !blocked.contains(column);
    }

    private void mergeTelemetry(JSONObject row) {
        Models.Elder e = elder(str(row, "elder_id", ""));
        if (e == null) return;
        e.readPhoneValues(row);
        e.morningCheckinDate = str(row, "morning_checkin_date", "");
        // A2 (migración 021): modo de posición declarado por el móvil; NULL (app
        // anterior) se trata como 'casa_uwb', es decir, comportamiento de siempre.
        // El rótulo de "Fuera de casa" se decide al mostrar (exteriorFresco), no
        // aquí: una telemetría vieja no puede esconder el estado de la pulsera.
        e.positionMode = str(row, "position_mode", "");
        if (!row.isNull("latitude") && !row.isNull("longitude") && row.has("latitude") && row.has("longitude")) {
            e.latitude = row.optDouble("latitude", e.latitude);
            e.longitude = row.optDouble("longitude", e.longitude);
            e.locationName = "Última posición de su móvil";
            e.hasLiveLocation = true;
        } else {
            // The phone clears its position when it has none from the last 30 minutes.
            e.hasLiveLocation = false;
        }
        e.telemetryUpdatedAt = row.isNull("updated_at") ? 0 : Models.parseTimestamp(row.optString("updated_at", ""));
        e.telemetryIsSample = false;
    }

    private boolean isPendingDelete(String table, String id) {
        return pendingDeletes.contains(table + "|" + id);
    }

    private boolean isPendingUpsert(String table, String id) {
        return pendingUpserts.contains(table + "|" + id);
    }

    private void mergeReminders(JSONArray rows, Set<String> cloudIds) {
        Set<String> seen = new HashSet<>();
        for (int i = 0; i < rows.length(); i++) {
            JSONObject row = CloudClient.Response.row(rows, i);
            String id = str(row, "id", "");
            String eid = str(row, "elder_id", "");
            if (id.isEmpty() || eid.isEmpty() || isPendingDelete(T_REMINDERS, id)) continue;
            seen.add(id);
            String confirmed = str(row, "confirmed_date", "");
            Models.Reminder r = reminder(id);
            if (r == null) {
                r = new Models.Reminder();
                r.id = id;
                reminders.add(r);
            } else if (isPendingUpsert(T_REMINDERS, id)) {
                r.confirmedDate = confirmed;
                r.confirmedAt = row.isNull("confirmed_at") ? 0 : Models.parseTimestamp(row.optString("confirmed_at", ""));
                continue;
            }
            r.elderId = eid;
            r.timeHm = str(row, "time_hm", "--:--");
            r.title = str(row, "title", "Medicina");
            r.isFastingAlert = row.optBoolean("is_fasting_alert", false);
            r.confirmedDate = confirmed;
            r.isSample = false;
            // Antes de la migración 018 toda fila es una medicina puesta por la familia.
            r.kind = str(row, "kind", Models.KIND_MEDICATION);
            r.createdBy = str(row, "created_by", "family");
            r.confirmedAt = row.isNull("confirmed_at") ? 0 : Models.parseTimestamp(row.optString("confirmed_at", ""));
            // Ventana 30/60/120 (027); sin la columna, defecto 60.
            r.medWindowMin = MedConfirmPolicy.normalizeWindow(
                    row.optInt("med_window_min", MedConfirmPolicy.DEFAULT_WINDOW_MIN));
        }
        // Switched off or deleted by another family member (or the phone): gone here too.
        for (Iterator<Models.Reminder> it = reminders.iterator(); it.hasNext(); ) {
            Models.Reminder r = it.next();
            if (cloudIds.contains(r.elderId) && !seen.contains(r.id) && !isPendingUpsert(T_REMINDERS, r.id)) {
                removeImage("box-" + r.id);
                it.remove();
            }
        }
    }

    private void mergeContacts(JSONArray rows, Set<String> cloudIds) {
        Set<String> seen = new HashSet<>();
        for (int i = 0; i < rows.length(); i++) {
            JSONObject row = CloudClient.Response.row(rows, i);
            String id = str(row, "id", "");
            String eid = str(row, "elder_id", "");
            if (id.isEmpty() || eid.isEmpty() || isPendingDelete(T_CONTACTS, id)) continue;
            seen.add(id);
            if (isPendingUpsert(T_CONTACTS, id) && contact(id) != null) continue;
            Models.Contact c = contact(id);
            if (c == null) {
                // e.g. a contact the grandparent saved by voice on the phone
                c = new Models.Contact();
                c.id = id;
                contacts.add(c);
            }
            c.elderId = eid;
            c.name = str(row, "name", "Contacto");
            c.relation = str(row, "relation", "");
            c.phone = str(row, "phone", "");
            c.isSpeedDial = row.optBoolean("is_speed_dial", false);
            c.autoAnswer = row.optBoolean("auto_answer", false);
            c.sortOrder = row.optInt("sort_order", 99);
            c.photoUrl = str(row, "photo_url", "");
            c.isSample = false;
        }
        for (Iterator<Models.Contact> it = contacts.iterator(); it.hasNext(); ) {
            Models.Contact c = it.next();
            if (cloudIds.contains(c.elderId) && !seen.contains(c.id) && !isPendingUpsert(T_CONTACTS, c.id)) {
                removeImage("contact-" + c.id);
                it.remove();
            }
        }
    }

    private void mergeGeofences(JSONArray rows, Set<String> cloudIds) {
        Set<String> seen = new HashSet<>();
        for (int i = 0; i < rows.length(); i++) {
            JSONObject row = CloudClient.Response.row(rows, i);
            String id = str(row, "id", "");
            String eid = str(row, "elder_id", "");
            if (id.isEmpty() || eid.isEmpty() || isPendingDelete(T_GEOFENCES, id)) continue;
            if (row.isNull("latitude") || row.isNull("longitude") || !row.has("latitude") || !row.has("longitude")) continue;
            seen.add(id);
            if (isPendingUpsert(T_GEOFENCES, id) && geofence(id) != null) continue;
            Models.Geofence g = geofence(id);
            if (g == null) {
                g = new Models.Geofence();
                g.id = id;
                geofences.add(g);
            }
            g.elderId = eid;
            g.name = str(row, "name", "Lugar");
            g.kind = str(row, "kind", "church");
            g.latitude = row.optDouble("latitude", 0);
            g.longitude = row.optDouble("longitude", 0);
            g.radiusMeters = row.optDouble("radius_m", 90);
            g.isSample = false;
        }
        for (Iterator<Models.Geofence> it = geofences.iterator(); it.hasNext(); ) {
            Models.Geofence g = it.next();
            if (cloudIds.contains(g.elderId) && !seen.contains(g.id) && !isPendingUpsert(T_GEOFENCES, g.id)) it.remove();
        }
    }

    // ==========================================================================================
    // Photos kept on this device

    /** Face photo of a contact (only on this device), or null. */
    Bitmap contactPhoto(Models.Contact c) {
        return c != null && c.hasPhoto ? image("contact-" + c.id) : null;
    }

    /** Photo of the medicine box (only on this device), or null. */
    Bitmap boxPhoto(Models.Reminder r) {
        return r != null && r.hasBoxPhoto ? image("box-" + r.id) : null;
    }

    private File imageFile(String key) {
        File dir = new File(app.getFilesDir(), "images");
        if (!dir.exists()) dir.mkdirs();
        return new File(dir, key.replaceAll("[^A-Za-z0-9_.-]", "_") + ".jpg");
    }

    private Bitmap image(String key) {
        Bitmap cached = imageCache.get(key);
        if (cached != null) return cached;
        File f = imageFile(key);
        if (!f.exists()) return null;
        Bitmap b = BitmapFactory.decodeFile(f.getAbsolutePath());
        if (b != null) imageCache.put(key, b);
        return b;
    }

    private void storeImage(Bitmap bmp, String key) {
        Bitmap resized = scaleToFit(bmp, 720);
        imageCache.put(key, resized);
        try (FileOutputStream out = new FileOutputStream(imageFile(key))) {
            resized.compress(Bitmap.CompressFormat.JPEG, 85, out);
        } catch (Exception ignored) {
            // the photo stays in memory for this session
        }
    }

    private void removeImage(String key) {
        imageCache.remove(key);
        File f = imageFile(key);
        if (f.exists()) f.delete();
    }

    static Bitmap scaleToFit(Bitmap b, int maxSide) {
        int longest = Math.max(b.getWidth(), b.getHeight());
        if (longest <= maxSide) return b;
        float s = maxSide / (float) longest;
        return Bitmap.createScaledBitmap(b, Math.max(1, Math.round(b.getWidth() * s)),
                Math.max(1, Math.round(b.getHeight() * s)), true);
    }

    // ==========================================================================================
    // Persistence

    private void loadSample() {
        elders.clear();
        elders.addAll(Models.Seed.elders());
        contacts.clear();
        contacts.addAll(Models.Seed.contacts());
        reminders.clear();
        reminders.addAll(Models.Seed.reminders());
        geofences.clear();
        geofences.addAll(Models.Seed.geofences());
        bandStates.clear();
        bandStates.addAll(Models.Seed.bandStates());
        selectedElderId = Models.Seed.SELECTED;
        pendingDeletes.clear();
        pendingUpserts.clear();
    }

    private boolean loadSnapshot() {
        String raw = prefs.getString(KEY_SNAPSHOT, null);
        if (raw == null) return false;
        try {
            JSONObject o = new JSONObject(raw);
            if (o.optInt("version", 0) != SNAPSHOT_VERSION) return false;
            JSONArray el = o.optJSONArray("elders");
            if (el == null || el.length() == 0) return false;
            elders.clear();
            for (int i = 0; i < el.length(); i++) {
                JSONObject e = el.optJSONObject(i);
                if (e != null && !e.optString("id", "").isEmpty()) elders.add(Models.Elder.fromJson(e));
            }
            if (elders.isEmpty()) return false;
            contacts.clear();
            JSONArray a = o.optJSONArray("contacts");
            for (int i = 0; a != null && i < a.length(); i++) {
                JSONObject x = a.optJSONObject(i);
                if (x != null) contacts.add(Models.Contact.fromJson(x));
            }
            reminders.clear();
            a = o.optJSONArray("reminders");
            for (int i = 0; a != null && i < a.length(); i++) {
                JSONObject x = a.optJSONObject(i);
                if (x != null) reminders.add(Models.Reminder.fromJson(x));
            }
            geofences.clear();
            a = o.optJSONArray("geofences");
            for (int i = 0; a != null && i < a.length(); i++) {
                JSONObject x = a.optJSONObject(i);
                if (x != null) geofences.add(Models.Geofence.fromJson(x));
            }
            bandStates.clear();
            a = o.optJSONArray("band_states");
            for (int i = 0; a != null && i < a.length(); i++) {
                JSONObject x = a.optJSONObject(i);
                if (x != null && !x.optString("elder_id", "").isEmpty())
                    bandStates.add(Models.BandState.fromJson(x));
            }
            pendingDeletes.clear();
            a = o.optJSONArray("pending_deletes");
            for (int i = 0; a != null && i < a.length(); i++) {
                String s = a.optString(i, "");
                if (s.contains("|")) pendingDeletes.add(s);
            }
            pendingUpserts.clear();
            a = o.optJSONArray("pending_upserts");
            for (int i = 0; a != null && i < a.length(); i++) {
                String s = a.optString(i, "");
                if (s.contains("|")) pendingUpserts.add(s);
            }
            pendingElderFields.clear();
            JSONObject pf = o.optJSONObject("pending_elder_fields");
            if (pf != null) {
                Iterator<String> it = pf.keys();
                while (it.hasNext()) {
                    String id = it.next();
                    JSONObject f = pf.optJSONObject(id);
                    if (f != null && f.length() > 0 && elder(id) != null) pendingElderFields.put(id, f);
                }
            }
            selectedElderId = o.optString("selected_elder_id", elders.get(0).id);
            if (elder(selectedElderId) == null) selectedElderId = elders.get(0).id;
            return true;
        } catch (JSONException e) {
            return false;
        }
    }

    private void saveSnapshotNow() {
        try {
            JSONObject o = new JSONObject();
            o.put("version", SNAPSHOT_VERSION);
            o.put("selected_elder_id", selectedElderId);
            o.put("elders", Models.toArray(elders));
            o.put("contacts", Models.toArray(contacts));
            o.put("reminders", Models.toArray(reminders));
            o.put("geofences", Models.toArray(geofences));
            o.put("band_states", Models.toArray(bandStates));
            o.put("pending_deletes", new JSONArray(pendingDeletes));
            o.put("pending_upserts", new JSONArray(pendingUpserts));
            o.put("pending_elder_fields", unsentElderFields());
            prefs.edit().putString(KEY_SNAPSHOT, o.toString()).apply();
        } catch (JSONException ignored) {
            // keep the previous snapshot
        }
    }

    /** Waiting + being sent right now, per grandparent (waiting wins: it is newer). */
    private JSONObject unsentElderFields() throws JSONException {
        JSONObject all = new JSONObject();
        for (Map<String, JSONObject> m : java.util.Arrays.asList(inFlightElderFields, pendingElderFields)) {
            for (Map.Entry<String, JSONObject> en : m.entrySet()) {
                JSONObject f = all.optJSONObject(en.getKey());
                if (f == null) {
                    f = new JSONObject();
                    all.put(en.getKey(), f);
                }
                Iterator<String> it = en.getValue().keys();
                while (it.hasNext()) {
                    String k = it.next();
                    f.put(k, en.getValue().opt(k));
                }
            }
        }
        return all;
    }

    /** Puts the example family back (keeps the cloud connection; the next refresh loads the cloud). */
    void resetToSample() {
        resetToSampleNow();
        showToast("Datos de ejemplo restaurados", TOAST_INFO);
    }

    private void resetToSampleNow() {
        clearExpiredNotices();
        clearAgendaQueue();
        for (Runnable r : elderPushTasks.values()) main.removeCallbacks(r);
        elderPushTasks.clear();
        pendingElderFields.clear();
        inFlightElderFields.clear();
        alertsBeingAcknowledged.clear();
        File dir = new File(app.getFilesDir(), "images");
        File[] files = dir.listFiles();
        if (files != null) for (File f : files) f.delete();
        imageCache.clear();
        alertMessages.clear();
        resetAlertBaseline();
        loadSample();
        lastElderSync = null;
        changed();
        saveSnapshotNow();
    }

    /** "dentro de / hace" text for an epoch ms, in Spanish ("ahora mismo", "hace 5 minutos"...). */
    static String relative(long ms) {
        long diff = System.currentTimeMillis() - ms;
        if (diff < 45_000) return "ahora mismo";
        long min = diff / 60_000;
        if (min < 1) return "hace menos de un minuto";
        if (min < 60) return min == 1 ? "hace 1 minuto" : String.format(Locale.ROOT, "hace %d minutos", min);
        long h = min / 60;
        if (h < 24) return h == 1 ? "hace 1 hora" : String.format(Locale.ROOT, "hace %d horas", h);
        long d = h / 24;
        return d == 1 ? "hace 1 día" : String.format(Locale.ROOT, "hace %d días", d);
    }
}
