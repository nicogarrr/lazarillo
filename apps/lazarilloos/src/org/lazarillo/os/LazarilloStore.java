package org.lazarillo.os;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/**
 * Local persistent state for the elder's phone, synchronized with Supabase & the iOS LazarilloOS Familia app.
 * Pre-loaded with sensible defaults so the phone works 100% offline out of the box.
 */
public final class LazarilloStore {
    private static final String PREFS = "lazarillo_os_v2";

    public static final class ContactItem {
        public final String id;
        public final String name;
        public final String relation;
        public final String phone;
        public final String photoPath;
        public final int colorHex;
        public final boolean speedDial;
        public final boolean autoAnswer;

        public ContactItem(String id, String name, String relation, String phone,
                           String photoPath, int colorHex, boolean speedDial, boolean autoAnswer) {
            this.id = id;
            this.name = name;
            this.relation = relation;
            this.phone = phone;
            this.photoPath = photoPath;
            this.colorHex = colorHex;
            this.speedDial = speedDial;
            this.autoAnswer = autoAnswer;
        }

        public String initials() {
            String trimmed = name == null ? "?" : name.trim();
            if (trimmed.isEmpty()) return "?";
            String[] parts = trimmed.split("\\s+");
            if (parts.length >= 2) {
                return ("" + parts[0].charAt(0) + parts[1].charAt(0)).toUpperCase();
            }
            return trimmed.substring(0, Math.min(2, trimmed.length())).toUpperCase();
        }
    }

    public static final class ReminderItem {
        public final String id;
        public final String timeHm;      // "15:00"
        public final String title;       // "Pastilla de la tensión"
        public final String boxPhotoPath;// Optional real photo of pharmacy box
        public final String voicePath;   // Optional real voice audio recorded by daughter/grandson
        public final boolean fastingAlert; // "Analítica en ayunas - no desayunar"
        public final String confirmedDate; // "2026-12-07" if already confirmed today
        /** "" = every day; "YYYY-MM-DD" = only that day (fasting lab alerts). */
        public final String dateIso;
        /** KIND_MEDICATION (medicine / fasting reminder) or KIND_ALARM (wake-up alarm). */
        public final String kind;
        /** "family" (LazarilloOS Familia) or "elder" (set by her on this phone). */
        public final String createdBy;
        /** family_voice_audio_url: a recording played after the alarm greeting ("" = none). */
        public final String voiceUrl;
        /** Ventana de escalado a la familia en minutos (30/60/120, migración 027). */
        public final int medWindowMin;

        public ReminderItem(String id, String timeHm, String title, String boxPhotoPath,
                            String voicePath, boolean fastingAlert, String confirmedDate) {
            this(id, timeHm, title, boxPhotoPath, voicePath, fastingAlert, confirmedDate, "");
        }

        public ReminderItem(String id, String timeHm, String title, String boxPhotoPath,
                            String voicePath, boolean fastingAlert, String confirmedDate,
                            String dateIso) {
            this(id, timeHm, title, boxPhotoPath, voicePath, fastingAlert, confirmedDate, dateIso,
                    KIND_MEDICATION, "family", "", MedEscalation.DEFAULT_WINDOW_MIN);
        }

        public ReminderItem(String id, String timeHm, String title, String boxPhotoPath,
                            String voicePath, boolean fastingAlert, String confirmedDate,
                            String dateIso, String kind, String createdBy, String voiceUrl) {
            this(id, timeHm, title, boxPhotoPath, voicePath, fastingAlert, confirmedDate, dateIso,
                    kind, createdBy, voiceUrl, MedEscalation.DEFAULT_WINDOW_MIN);
        }

        public ReminderItem(String id, String timeHm, String title, String boxPhotoPath,
                            String voicePath, boolean fastingAlert, String confirmedDate,
                            String dateIso, String kind, String createdBy, String voiceUrl,
                            int medWindowMin) {
            this.id = id;
            this.timeHm = timeHm;
            this.title = title;
            this.boxPhotoPath = boxPhotoPath;
            this.voicePath = voicePath;
            this.fastingAlert = fastingAlert;
            this.confirmedDate = confirmedDate;
            this.dateIso = dateIso == null ? "" : dateIso;
            this.kind = KIND_ALARM.equals(kind) ? KIND_ALARM : KIND_MEDICATION;
            this.createdBy = "elder".equals(createdBy) ? "elder" : "family";
            this.voiceUrl = voiceUrl == null ? "" : voiceUrl;
            this.medWindowMin = MedEscalation.normalizeWindow(medWindowMin);
        }

        public boolean isOneDayOnly() {
            return !dateIso.isEmpty();
        }

        public boolean isAlarm() {
            return KIND_ALARM.equals(kind);
        }

        public boolean isSetByElder() {
            return "elder".equals(createdBy);
        }

        // La misma id puede conservarse al editar la toma o cambiar el tipo de aviso.
        boolean sameReminder(ReminderItem other) {
            return other != null && id.equals(other.id) && timeHm.equals(other.timeHm)
                    && title.equals(other.title) && kind.equals(other.kind) && dateIso.equals(other.dateIso)
                    && fastingAlert == other.fastingAlert && createdBy.equals(other.createdBy)
                    && medWindowMin == other.medWindowMin && confirmedDate.equals(other.confirmedDate)
                    && boxPhotoPath.equals(other.boxPhotoPath) && voicePath.equals(other.voicePath)
                    && voiceUrl.equals(other.voiceUrl);
        }

        ReminderItem withConfirmedDate(String date) {
            return new ReminderItem(id, timeHm, title, boxPhotoPath, voicePath, fastingAlert, date, dateIso,
                    kind, createdBy, voiceUrl, medWindowMin);
        }
    }

    public static final String KIND_MEDICATION = "medication";
    public static final String KIND_ALARM = "alarm";

    public static final class GeofenceZone {
        public final String name;
        public final String kind; // "church", "clinic", "home"
        public final double lat;
        public final double lon;
        public final float radiusMeters;

        public GeofenceZone(String name, String kind, double lat, double lon, float radiusMeters) {
            this.name = name;
            this.kind = kind;
            this.lat = lat;
            this.lon = lon;
            this.radiusMeters = radiusMeters;
        }
    }

    /** Parada de bus EMTUSA elegida por la familia (mejora F, migración 012). */
    public static final class BusStop {
        public final int idparada;
        public final String descripcion;

        public BusStop(int idparada, String descripcion) {
            this.idparada = idparada;
            this.descripcion = descripcion;
        }
    }

    private LazarilloStore() {}

    private static SharedPreferences prefs(Context c) {
        Context storage = c.isDeviceProtectedStorage() ? c : c.createDeviceProtectedStorageContext();
        return storage.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    // ---- Secretos en reposo (auditoría 9-dic, P1): cifrado + migración de planos ----

    /**
     * Lee un secreto cifrado. Si encuentra un valor plano heredado lo
     * reescribe cifrado en la misma lectura (migración transparente).
     */
    private static String getSecret(Context c, String key) {
        SharedPreferences p = prefs(c);
        String raw = p.getString(key, "");
        if (raw == null || raw.isEmpty()) return "";
        String plain = SecretCrypto.decrypt(raw);
        if (!SecretCrypto.isEncrypted(raw)) {
            String enc = SecretCrypto.encrypt(plain);
            if (SecretCrypto.isEncrypted(enc)) {
                p.edit().putString(key, enc).apply();
            }
        }
        return plain;
    }

    private static void putSecret(Context c, String key, String value) {
        String v = value == null ? "" : value;
        prefs(c).edit().putString(key, v.isEmpty() ? "" : SecretCrypto.encrypt(v)).apply();
    }

    public static String elderName(Context c) {
        return prefs(c).getString("elder_name", "Mayor");
    }

    /** Fallos del tick del motor de alertas (C3b): contador persistente para diagnóstico. */
    public static int alertTickErrors(Context c) {
        return prefs(c).getInt("alert_tick_errors", 0);
    }

    public static void incrAlertTickErrors(Context c) {
        prefs(c).edit().putInt("alert_tick_errors", alertTickErrors(c) + 1).apply();
    }

    public static void setElderProfile(Context c, String elderId, String name, String secretWord) {
        if (!elderId(c).equals(elderId)) NoticeCenter.resetForIdentityChange(c);
        synchronized (LazarilloStore.class) {
            prefs(c).edit()
                    .putString("elder_id", elderId)
                    .putString("elder_name", name)
                    .putString("secret_word",
                            secretWord == null || secretWord.isEmpty() ? "" : SecretCrypto.encrypt(secretWord))
                    .apply();
        }
        // Si el AlertEngine ya existía (p. ej. un aviso antes de provisionar),
        // que el siguiente salga ya con este tag y nombre (D3, 9 dic).
        try {
            org.lazarillo.os.alerts.AlertCenter.aplicarIdentidad(c);
        } catch (RuntimeException ignored) {
            // La identidad se aplicará en el próximo arranque del motor.
        }
    }

    public static String elderId(Context c) {
        return prefs(c).getString("elder_id", "");
    }

    public static String secretFamilyWord(Context c) {
        return getSecret(c, "secret_word");
    }

    public static boolean autoSpeakerOnCall(Context c) {
        return prefs(c).getBoolean("auto_speaker", true);
    }

    public static void setAutoSpeakerOnCall(Context c, boolean enabled) {
        prefs(c).edit().putBoolean("auto_speaker", enabled).apply();
    }

    // ---- Back to the home screen when the screen turns off (elders.return_home_*) ----

    public static final String RETURN_HOME_OFF = "off";
    public static final String RETURN_HOME_IMMEDIATE = "immediate";
    public static final String RETURN_HOME_DELAYED = "delayed";

    /** "off", "immediate" (default, like the column) or "delayed". */
    public static String returnHomeMode(Context c) {
        return prefs(c).getString("return_home_mode", RETURN_HOME_IMMEDIATE);
    }

    /** Minutes with the screen off before going home in "delayed" mode (1..60). */
    public static int returnHomeDelayMin(Context c) {
        return prefs(c).getInt("return_home_delay_min", 5);
    }

    /** "resume" (default: WhatsApp reopens where she left it) or "home" (always the chat list). */
    public static String whatsappOpenMode(Context c) {
        return prefs(c).getString("whatsapp_open_mode", "resume");
    }

    /** From LazarilloOS Familia. Unknown values fall back to the defaults. */
    public static void setReturnHomeSettings(Context c, String mode, int delayMin, String whatsappMode) {
        if (!RETURN_HOME_OFF.equals(mode) && !RETURN_HOME_DELAYED.equals(mode)) mode = RETURN_HOME_IMMEDIATE;
        prefs(c).edit()
                .putString("return_home_mode", mode)
                .putInt("return_home_delay_min", Math.max(1, Math.min(60, delayMin)))
                .putString("whatsapp_open_mode", "home".equals(whatsappMode) ? "home" : "resume")
                .apply();
    }

    public static boolean blockUnknownCallers(Context c) {
        if (System.currentTimeMillis() < prefs(c).getLong("doctor_window_until", 0L)) {
            return false; // Temporarily open for an expected call from the doctor or hospital
        }
        return prefs(c).getBoolean("block_unknown_callers", false);
    }

    public static void openDoctorWindowHours(Context c, int hours) {
        long until = System.currentTimeMillis() + hours * 3600_000L;
        prefs(c).edit().putLong("doctor_window_until", until).apply();
    }

    /** From LazarilloOS Familia: "Bloquear desconocidos" and the doctor window end (0 = closed). */
    public static void setCallFirewall(Context c, boolean blockUnknown, long doctorWindowUntilMs) {
        prefs(c).edit()
                .putBoolean("block_unknown_callers", blockUnknown)
                .putLong("doctor_window_until", Math.max(0L, doctorWindowUntilMs))
                .apply();
    }

    /**
     * Llamada-alarma (C): hora (ms) hasta la que la marca está viva. La pone
     * el screening al romper el silencio para un contacto de confianza y la
     * limpia LazarilloCoreService al restaurar el modo. El margen (~45 s) cubre
     * el hueco entre romper el silencio y que Telecom ponga el modo de audio
     * RINGTONE: sin él, enforceSafeState vería modo NORMAL justo después del
     * screening y devolvería el móvil a vibración ANTES del primer timbre
     * (auditoría 9 dic, medido).
     */
    public static long llamadaAlarmaHasta(Context c) {
        return prefs(c).getLong("llamada_alarma_hasta_ms", 0L);
    }

    /** true si el móvil ya llegó a sonar/en llamada con la marca viva. */
    public static boolean llamadaAlarmaSono(Context c) {
        return prefs(c).getBoolean("llamada_alarma_sono", false);
    }

    public static void setLlamadaAlarmaSono(Context c, boolean sono) {
        prefs(c).edit().putBoolean("llamada_alarma_sono", sono).apply();
    }

    /** Teleasistencia (E): número guardado por la familia en el panel (con
     *  PIN). Local a este móvil: sin migración ni nube. "" = sin configurar. */
    public static String teleasistenciaNumero(Context c) {
        String n = prefs(c).getString("teleasistencia_numero", "");
        return n == null ? "" : n;
    }

    /** Guarda el número normalizado; null/vacío limpia. Lanza si no es válido. */
    public static void setTeleasistenciaNumero(Context c, String raw) {
        if (raw == null || raw.trim().isEmpty()) {
            prefs(c).edit().putString("teleasistencia_numero", "").apply();
            return;
        }
        String limpio = TeleasistenciaCore.normalizaNumero(raw);
        if (limpio == null) throw new IllegalArgumentException("número de teleasistencia no válido");
        prefs(c).edit().putString("teleasistencia_numero", limpio).apply();
    }

    /** Marca viva hasta hastaMs (0 = limpia); al marcar, "sonó" se reinicia. */
    public static void setLlamadaAlarma(Context c, long hastaMs) {
        prefs(c).edit()
                .putLong("llamada_alarma_hasta_ms", Math.max(0L, hastaMs))
                .putBoolean("llamada_alarma_sono", false)
                .apply();
    }

    public static boolean isTemporaryQuietActive(Context c) {
        return System.currentTimeMillis() < prefs(c).getLong("quiet_until_ms", 0L)
                || prefs(c).getBoolean("in_church_geofence", false);
    }

    public static void setTemporaryQuietMinutes(Context c, int minutes) {
        long until = minutes <= 0 ? 0L : (System.currentTimeMillis() + minutes * 60_000L);
        prefs(c).edit().putLong("quiet_until_ms", until).apply();
    }

    // ---- Volumen mínimo remoto (PR3, migración 026) ----
    // Tras flag APAGADO por defecto: con el flag apagado el móvil sigue
    // poniendo todo al 100 % como hasta ahora. Encenderlo exige la 026
    // aplicada en la nube y prueba en un móvil real (docs/VOLUMEN_REMOTO.md).

    public static boolean remoteVolumeEnabled(Context c) {
        return prefs(c).getBoolean("remote_volume_enabled", false);
    }

    public static void setRemoteVolumeEnabled(Context c, boolean enabled) {
        prefs(c).edit().putBoolean("remote_volume_enabled", enabled).apply();
    }

    // ---- Escalado de medicinas sin confirmar (migración 027) ----
    // Tras flag APAGADO por defecto: lo enciende solo un admin de la familia
    // (elders.med_escalation_enabled) y baja por FamilySyncClient. Con el
    // flag apagado MedEscalationRunner no hace nada: ni reaviso ni aviso a
    // la familia, el móvil se comporta como antes de este frente.

    public static boolean medEscalationEnabled(Context c) {
        return prefs(c).getBoolean("med_escalation_enabled", false);
    }

    public static void setMedEscalationEnabled(Context c, boolean enabled) {
        prefs(c).edit().putBoolean("med_escalation_enabled", enabled).apply();
    }

    /**
     * Etapa de escalado ya ejecutada por toma (clave de ocurrencia
     * id|fecha|hora, la misma de MedConfirmPolicy en Familia):
     * 0 = nada, 1 = reavisada en el móvil, 2 = avisada la familia,
     * 3 = cerrada (confirmada tarde o caducada). Persistida para que un
     * reinicio no repita el reaviso ni duplique el aviso a la familia.
     */
    public static int medEscalationStage(Context c, String occurrenceKey) {
        try {
            return new org.json.JSONObject(prefs(c).getString("med_esc_stages", "{}"))
                    .optInt(occurrenceKey, 0);
        } catch (org.json.JSONException e) {
            return 0;
        }
    }

    public static void setMedEscalationStage(Context c, String occurrenceKey, int stage) {
        try {
            org.json.JSONObject stages =
                    new org.json.JSONObject(prefs(c).getString("med_esc_stages", "{}"));
            stages.put(occurrenceKey, stage);
            prefs(c).edit().putString("med_esc_stages", stages.toString()).apply();
        } catch (org.json.JSONException ignored) {
            // clave y entero: no debería ocurrir
        }
    }

    /** Olvida etapas de tomas anteriores a keepFromDateIso (yyyy-MM-dd). */
    public static void pruneMedEscalationStages(Context c, String keepFromDateIso) {
        try {
            org.json.JSONObject stages =
                    new org.json.JSONObject(prefs(c).getString("med_esc_stages", "{}"));
            java.util.List<String> drop = new java.util.ArrayList<>();
            java.util.Iterator<String> keys = stages.keys();
            while (keys.hasNext()) {
                String key = keys.next();
                String[] parts = key.split("\\|", -1);
                if (parts.length < 2 || parts[1].compareTo(keepFromDateIso) < 0) drop.add(key);
            }
            if (drop.isEmpty()) return;
            for (String key : drop) stages.remove(key);
            prefs(c).edit().putString("med_esc_stages", stages.toString()).apply();
        } catch (org.json.JSONException ignored) {
            // un estado corrupto no puede tumbar el tick; se reescribe al marcar
        }
    }

    /** Mínimos guardados (último estado bueno); sin fila de la familia, 100/100/100. */
    public static VolumeLevels volumeLevels(Context c) {
        SharedPreferences p = prefs(c);
        VolumeLevels levels = VolumeLevels.of(
                p.getInt("volume_ring_pct", 100),
                p.getInt("volume_call_pct", 100),
                p.getInt("volume_media_pct", 100));
        return levels != null ? levels : VolumeLevels.DEFAULTS;
    }

    /**
     * Guarda unos mínimos de la nube solo si son más nuevos que los últimos
     * vistos; devuelve true si son nuevos (quedan pendientes de aplicar
     * exactos una vez, también tras un reinicio o un silencio temporal).
     */
    public static boolean setVolumeLevelsIfNewer(Context c, VolumeLevels levels, long updatedAtMs) {
        if (levels == null) return false;
        SharedPreferences p = prefs(c);
        if (updatedAtMs <= p.getLong("volume_updated_at_ms", 0L)) return false;
        p.edit()
                .putInt("volume_ring_pct", levels.ring)
                .putInt("volume_call_pct", levels.call)
                .putInt("volume_media_pct", levels.media)
                .putLong("volume_updated_at_ms", updatedAtMs)
                .putBoolean("volume_apply_pending", true)
                .apply();
        return true;
    }

    public static long volumeUpdatedAtMs(Context c) {
        return prefs(c).getLong("volume_updated_at_ms", 0L);
    }

    public static boolean volumeApplyPending(Context c) {
        return prefs(c).getBoolean("volume_apply_pending", false);
    }

    public static void setVolumeApplyPending(Context c, boolean pending) {
        prefs(c).edit().putBoolean("volume_apply_pending", pending).apply();
    }

    /**
     * Registra un forzado de un grupo hoy y lo encola para subirlo como
     * aviso (elder_volume_notices). Devuelve el contador del día: 1 la
     * primera vez, más si se repite (un solo aviso por grupo y día).
     */
    public static int recordVolumeForced(Context c, int group, String dayIso, String timeHm) {
        SharedPreferences p = prefs(c);
        String key = RemoteVolume.GROUP_KEYS[group];
        int count = dayIso.equals(p.getString("volume_forced_" + key + "_day", ""))
                ? p.getInt("volume_forced_" + key + "_count", 0) + 1 : 1;
        String queue = p.getString("volume_notice_queue", "");
        String entry = "forced|" + key + "|" + dayIso + "|" + count + "|" + timeHm;
        StringBuilder next = new StringBuilder();
        for (String e : queue.split(";")) {
            if (!e.isEmpty() && !e.startsWith("forced|" + key + "|" + dayIso + "|")) {
                if (next.length() > 0) next.append(';');
                next.append(e);
            }
        }
        if (next.length() > 0) next.append(';');
        next.append(entry);
        p.edit()
                .putString("volume_forced_" + key + "_day", dayIso)
                .putInt("volume_forced_" + key + "_count", count)
                .putString("volume_notice_queue", next.toString())
                .apply();
        return count;
    }

    /** Avisos de volumen pendientes de subir: "forced|grupo|día|contador|HH:MM" separados por ;. */
    public static String pendingVolumeNotices(Context c) {
        return prefs(c).getString("volume_notice_queue", "");
    }

    public static void clearVolumeNotice(Context c, String entry) {
        SharedPreferences p = prefs(c);
        StringBuilder next = new StringBuilder();
        for (String e : p.getString("volume_notice_queue", "").split(";")) {
            if (!e.isEmpty() && !e.equals(entry)) {
                if (next.length() > 0) next.append(';');
                next.append(e);
            }
        }
        p.edit().putString("volume_notice_queue", next.toString()).apply();
    }

    /** True while a family technician unlocked the phone via the 4-second clock hold (auto-relocks after timeout). */
    public static boolean isMaintenanceModeActive(Context c) {
        return System.currentTimeMillis() < prefs(c).getLong("maintenance_until_ms", 0L);
    }

    public static void setMaintenanceMinutes(Context c, int minutes) {
        long until = minutes <= 0 ? 0L : (System.currentTimeMillis() + minutes * 60_000L);
        prefs(c).edit().putLong("maintenance_until_ms", until).apply();
    }

    public static void setInChurchGeofence(Context c, boolean inside, String placeName) {
        prefs(c).edit()
                .putBoolean("in_church_geofence", inside)
                .putString("quiet_place_name", inside ? placeName : "")
                .apply();
    }

    // ---- Modo exterior (A2, 10 dic 2026, migración 021) ----
    // Estado persistido de OutdoorCore: sobrevive al reinicio del servicio.

    /**
     * Persiste el estado de OutdoorCore. bootCount (Settings.Global.BOOT_COUNT,
     * como en AlertCenter) identifica el arranque: las marcas y temporizadores
     * monotónicos solo son comparables dentro del mismo arranque.
     */
    public static void setOutdoorState(Context c, OutdoorCore core, int bootCount) {
        prefs(c).edit()
                .putBoolean("outdoor_exterior", core.esExterior())
                .putLong("outdoor_exterior_desde_ms", core.exteriorDesdeMs())
                .putInt("outdoor_dentro_casa", core.dentroCasa())
                .putLong("outdoor_fuera_desde_mono_ms", core.fueraDesdeMonoMs())
                .putInt("outdoor_obs_fuera", core.obsFuera())
                .putLong("outdoor_ultimo_fix_mono_ms", core.ultimoFixMonoMs())
                .putLong("outdoor_ultima_obs_mono_ms", core.ultimaObsMonoMs())
                .putLong("outdoor_tag_perdida_desde_mono_ms", core.tagPerdidaDesdeMonoMs())
                .putInt("outdoor_boot_count", bootCount)
                .apply();
    }

    /**
     * Restaura el estado de OutdoorCore. Si el dispositivo se reinició desde
     * la última persistencia (BOOT_COUNT distinto), NINGÚN cronómetro de
     * evidencia lo sobrevive: se descartan las marcas monotónicas de fix, la
     * evidencia de "fuera sostenido" (fueraDesde/obsFuera) Y el reloj de
     * pérdida confirmada; un reinicio es un hueco de observación no medible
     * y ni los cinco minutos de fuera ni los de pérdida pueden heredarse. El
     * modo exterior activo SÍ sobrevive (histéresis: lo apagan entrada,
     * pulsera ok o retirada de la zona home, nunca la duda).
     */
    public static void loadOutdoorState(Context c, OutdoorCore core, int bootCount) {
        android.content.SharedPreferences p = prefs(c);
        boolean mismaBoot = OutdoorCore.mismaBoot(
                p.getInt("outdoor_boot_count", -1), bootCount);
        core.restaurar(
                p.getInt("outdoor_dentro_casa", -1),
                mismaBoot ? p.getLong("outdoor_fuera_desde_mono_ms", -1L) : -1L,
                mismaBoot ? p.getInt("outdoor_obs_fuera", 0) : 0,
                mismaBoot ? p.getLong("outdoor_ultimo_fix_mono_ms", -1L) : -1L,
                mismaBoot ? p.getLong("outdoor_ultima_obs_mono_ms", -1L) : -1L,
                mismaBoot ? p.getLong("outdoor_tag_perdida_desde_mono_ms", -1L) : -1L,
                p.getBoolean("outdoor_exterior", false),
                p.getLong("outdoor_exterior_desde_ms", -1L));
    }

    /** True mientras el móvil declara posición oficial = GPS del móvil (el mayor está fuera). */
    public static boolean outdoorExterior(Context c) {
        return prefs(c).getBoolean("outdoor_exterior", false);
    }

    /** Último estado de pulsera leído de la nube (elder_band_state), cacheado en cada sync. */
    public static void setBandCloudState(Context c, String zoneState, String updatedAtIso) {
        prefs(c).edit()
                .putString("band_cloud_zone_state", zoneState == null ? "" : zoneState)
                .putString("band_cloud_updated_at", updatedAtIso == null ? "" : updatedAtIso)
                .apply();
    }

    public static String bandCloudZoneState(Context c) {
        return prefs(c).getString("band_cloud_zone_state", "");
    }

    public static String bandCloudUpdatedAt(Context c) {
        return prefs(c).getString("band_cloud_updated_at", "");
    }

    // ---- Perfil de simplificación (Esencial/Medio/Avanzado, diseño v2.5, migración 007) ----

    /** Perfil elegido por la familia (una sola vez, en el alta). Desconocido/vacío = esencial. */
    public static String profile(Context c) {
        return ProfileDefaults.normalize(prefs(c).getString("profile", ProfileDefaults.ESENCIAL));
    }

    public static void setProfile(Context c, String profile) {
        prefs(c).edit().putString("profile", ProfileDefaults.normalize(profile)).apply();
    }

    /** Overrides de la familia sobre el perfil (jsonb elders.profile_overrides). */
    public static org.json.JSONObject profileOverrides(Context c) {
        try {
            return new org.json.JSONObject(prefs(c).getString("profile_overrides", "{}"));
        } catch (org.json.JSONException e) {
            return new org.json.JSONObject();
        }
    }

    public static void setProfileOverrides(Context c, org.json.JSONObject overrides) {
        prefs(c).edit().putString("profile_overrides",
                overrides == null ? "{}" : overrides.toString()).apply();
    }

    /**
     * Última profile_version del servidor ya aplicada. La copia del servidor solo se aplica
     * cuando su versión es MAYOR: gana la versión más alta y un dato antiguo nunca pisa uno nuevo.
     */
    public static int appliedProfileVersion(Context c) {
        return prefs(c).getInt("profile_version_applied", 0);
    }

    public static void setAppliedProfileVersion(Context c, int version) {
        prefs(c).edit().putInt("profile_version_applied", Math.max(0, version)).apply();
    }

    /** Configuración efectiva del perfil (fichas, columnas, letra, antirrebote). */
    public static ProfileDefaults.Config profileConfig(Context c) {
        return ProfileDefaults.resolve(profile(c), profileOverrides(c));
    }

    /**
     * Modular home screen: whether optional tiles are shown for this elder.
     * Orden de precedencia: override explícito de la familia (profile_overrides.tiles) >
     * preferencia local heredada (tile_<key>, pre-perfiles) > valor del perfil > defaultVal.
     */
    public static boolean isTileEnabled(Context c, String key, boolean defaultVal) {
        org.json.JSONObject tiles = profileOverrides(c).optJSONObject("tiles");
        if (tiles != null && tiles.has(key)) return tiles.optBoolean(key, defaultVal);
        android.content.SharedPreferences p = prefs(c);
        if (p.contains("tile_" + key)) return p.getBoolean("tile_" + key, defaultVal);
        Boolean fromProfile = ProfileDefaults.defaultTile(profile(c), key);
        return fromProfile != null ? fromProfile : defaultVal;
    }

    /** Cambio local (menú de familia en el propio móvil): queda como override explícito. */
    public static void setTileEnabled(Context c, String key, boolean enabled) {
        org.json.JSONObject overrides = profileOverrides(c);
        org.json.JSONObject tiles = overrides.optJSONObject("tiles");
        if (tiles == null) tiles = new org.json.JSONObject();
        try {
            tiles.put(key, enabled);
            overrides.put("tiles", tiles);
        } catch (org.json.JSONException ignored) {
            // inalcanzable con claves y booleanos
        }
        setProfileOverrides(c, overrides);
    }

    // ---- Navegador INTERNET (AbueloOS v0.3.0, mejora LazarilloOs) ----
    // APAGADO por defecto siempre (instalación nueva y dispositivo desplegado):
    // solo lo enciende la familia en el panel con PIN. Clave propia, fuera de
    // tile_/perfiles, para que ningún perfil remoto lo encienda.

    public static boolean internetEnabled(Context c) {
        return prefs(c).getBoolean("internet_enabled", false);
    }

    public static void setInternetEnabled(Context c, boolean enabled) {
        prefs(c).edit().putBoolean("internet_enabled", enabled).apply();
    }

    // ---- Pictogramas y accesos opcionales (AbueloOS 3.4, MIT) ----
    // APAGADOS por defecto siempre (instalación nueva y dispositivo ya
    // desplegado): solo los enciende la familia en el panel con PIN.
    // Claves propias, fuera de tile_/perfiles, para que ningún perfil ni
    // override remoto cambie el Inicio de un mayor sin pasar por el panel.

    /** Inicio con pictogramas y minúsculas en vez de fotos y MAYÚSCULAS. */
    public static boolean plainLabelsEnabled(Context c) {
        return prefs(c).getBoolean("plain_labels", false);
    }

    public static void setPlainLabelsEnabled(Context c, boolean enabled) {
        prefs(c).edit().putBoolean("plain_labels", enabled).apply();
    }

    /** Acceso opcional a YouTube en Inicio (solo si la app está instalada). */
    public static boolean youtubeEnabled(Context c) {
        return prefs(c).getBoolean("youtube_enabled", false);
    }

    public static void setYoutubeEnabled(Context c, boolean enabled) {
        prefs(c).edit().putBoolean("youtube_enabled", enabled).apply();
    }

    /** Modo lista blanca familiar (opcional, además del antibanco). */
    public static boolean webAllowlistMode(Context c) {
        return prefs(c).getBoolean("web_allowlist_mode", false);
    }

    public static void setWebAllowlistMode(Context c, boolean on) {
        prefs(c).edit().putBoolean("web_allowlist_mode", on).apply();
    }

    public static java.util.Set<String> webAllowlist(Context c) {
        java.util.Set<String> parsed = WebAllowlist.parse(
                prefs(c).getString("web_allowlist", ""));
        return parsed == null ? new java.util.LinkedHashSet<>() : parsed;
    }

    public static void setWebAllowlist(Context c, java.util.Set<String> entries) {
        prefs(c).edit().putString("web_allowlist", WebAllowlist.join(entries)).apply();
    }

    /** Registro local de bloqueos sin contenido (WebBlockLog); nunca sale del móvil. */
    public static String webBlockLog(Context c) {
        return prefs(c).getString("web_block_log", "");
    }

    public static void setWebBlockLog(Context c, String encoded) {
        prefs(c).edit().putString("web_block_log", encoded == null ? "" : encoded).apply();
    }

    public static String supabaseUrl(Context c) {
        return prefs(c).getString("supabase_url", "");
    }

    public static String supabaseAnonKey(Context c) {
        return prefs(c).getString("supabase_anon_key", "");
    }

    public static void setSupabaseConfig(Context c, String url, String anonKey) {
        String u = url == null ? "" : url.trim();
        while (u.endsWith("/")) u = u.substring(0, u.length() - 1);
        if (!supabaseUrl(c).equals(u)) NoticeCenter.resetForIdentityChange(c);
        prefs(c).edit()
                .putString("supabase_url", u)
                .putString("supabase_anon_key", anonKey == null ? "" : anonKey.trim())
                .apply();
    }

    // ---- Supabase Auth (mejora 2b): usuario 'device' del móvil del mayor ----

    public static String deviceEmail(Context c) {
        return prefs(c).getString("device_email", "");
    }

    /** Estado serializado del AlertEngine (C3); "" si nunca se ha guardado. */
    public static String alertEngineState(Context c) {
        return prefs(c).getString("alert_engine_state", "");
    }

    public static void setAlertEngineState(Context c, String state) {
        prefs(c).edit().putString("alert_engine_state", state == null ? "" : state).apply();
    }

    public static String devicePassword(Context c) {
        return getSecret(c, "device_password");
    }

    /** Written by provisioning (ADB / .env). Clearing the password also drops the session. */
    public static void setDeviceCredentials(Context c, String email, String password) {
        prefs(c).edit()
                .putString("device_email", email == null ? "" : email.trim())
                .putString("device_password",
                        password == null || password.isEmpty() ? "" : SecretCrypto.encrypt(password))
                .apply();
        clearAuthSession(c);
    }

    public static String authAccessToken(Context c) {
        return getSecret(c, "auth_access_token");
    }

    public static String authRefreshToken(Context c) {
        return getSecret(c, "auth_refresh_token");
    }

    public static long authExpiresAt(Context c) {
        return prefs(c).getLong("auth_expires_at", 0L);
    }

    public static void setAuthSession(Context c, String accessToken, String refreshToken, long expiresAt) {
        String access = accessToken == null ? "" : accessToken;
        String refresh = refreshToken == null ? "" : refreshToken;
        prefs(c).edit()
                .putString("auth_access_token", access.isEmpty() ? "" : SecretCrypto.encrypt(access))
                .putString("auth_refresh_token", refresh.isEmpty() ? "" : SecretCrypto.encrypt(refresh))
                .putLong("auth_expires_at", expiresAt)
                .apply();
    }

    public static void clearAuthSession(Context c) {
        prefs(c).edit()
                .remove("auth_access_token")
                .remove("auth_refresh_token")
                .remove("auth_expires_at")
                .apply();
    }

    /**
     * Whether the cloud has ever sent this elder's contacts. Until it has, an empty cloud list
     * means "nobody set them up yet" and the phone keeps its own; afterwards it means the
     * family removed them all.
     */
    public static boolean cloudContactsSeen(Context c, String elderId) {
        return prefs(c).getBoolean("cloud_contacts_seen_" + elderId, false);
    }

    public static void setCloudContactsSeen(Context c, String elderId) {
        prefs(c).edit().putBoolean("cloud_contacts_seen_" + elderId, true).apply();
    }

    /** Which row of public.elders this phone is. Written by CloudConfigReceiver (ADB). */
    public static void setElderId(Context c, String elderId) {
        String id = elderId == null ? "" : elderId.trim();
        if (!elderId(c).equals(id)) NoticeCenter.resetForIdentityChange(c);
        synchronized (LazarilloStore.class) {
            prefs(c).edit().putString("elder_id", id).apply();
        }
    }

    // ---- Rows created on the phone that the cloud has not accepted yet ----
    // Sync keeps them locally until their upload succeeds, so a pull never erases them.

    public static java.util.Set<String> pendingUploads(Context c, String table) {
        return new java.util.HashSet<>(prefs(c).getStringSet("pending_up_" + table,
                java.util.Collections.emptySet()));
    }

    /** PIN del panel técnico (A1). "" = aún no puesto: Home NO abre el panel. */
    public static String familyPin(Context c) {
        return getSecret(c, "family_pin");
    }

    public static void setFamilyPin(Context c, String pin) {
        putSecret(c, "family_pin", pin == null ? "" : pin.trim());
    }

    // ---- SOS fuera de pantalla (P0, 9 dic 2026): deadline persistido ----
    // La alarma exacta y el receptor usan la hora de pared (RTC_WAKEUP); la
    // activity sigue contando con elapsedRealtime. Si el mayor sale de la
    // pantalla antes de los 30 s, SosAlarmReceiver procesa el SOS igual.

    public static long sosDeadlineWallMs(Context c) {
        return prefs(c).getLong("sos_deadline_wall_ms", 0L);
    }

    public static void setSosDeadlineWallMs(Context c, long wallMs) {
        if (wallMs <= 0) {
            prefs(c).edit().remove("sos_deadline_wall_ms").apply();
        } else {
            prefs(c).edit().putLong("sos_deadline_wall_ms", wallMs).apply();
        }
    }

    /** true = el receptor ya disparó el SOS (la activity solo lo muestra). */
    public static boolean sosTriggered(Context c) {
        return prefs(c).getBoolean("sos_triggered", false);
    }

    public static void setSosTriggered(Context c, boolean triggered) {
        prefs(c).edit().putBoolean("sos_triggered", triggered).apply();
    }

    // ---- Pulsera BLE (mejora 4): MAC opcional del aprovisionamiento ----

    public static String bandMac(Context c) {
        String mac = prefs(c).getString("band_mac", "");
        return mac == null ? "" : mac;
    }

    public static void setBandMac(Context c, String mac) {
        prefs(c).edit().putString("band_mac", mac == null ? "" : mac.trim()).apply();
    }

    // ---- Canal real configurable de avisos (webhook / ntfy) ----

    public static String alertWebhookUrl(Context c) {
        return prefs(c).getString("alert_webhook_url", "");
    }

    public static String alertWebhookToken(Context c) {
        return getSecret(c, "alert_webhook_token");
    }

    public static String alertNtfyTopic(Context c) {
        return prefs(c).getString("alert_ntfy_topic", "");
    }

    /** Guarda el canal real; null mantiene el valor actual, "" lo limpia. */
    public static void setAlertWebhook(Context c, String url, String token, String ntfyTopic) {
        SharedPreferences.Editor e = prefs(c).edit();
        if (url != null) e.putString("alert_webhook_url", url.trim());
        if (ntfyTopic != null) e.putString("alert_ntfy_topic", ntfyTopic.trim());
        e.apply();
        if (token != null) putSecret(c, "alert_webhook_token", token.trim());
    }

    /** Cola de alertas local: sufijo aún no aceptado por la nube, serializado (A4-integridad). */
    public static String alertOutboxState(Context c) {
        return prefs(c).getString("alert_outbox_state", "");
    }

    public static void setAlertOutboxState(Context c, String state) {
        prefs(c).edit().putString("alert_outbox_state", state == null ? "" : state).apply();
    }

    /** Messages of the local alert queue (mejora 5) already accepted by the cloud (006). */
    public static int alertUploadOffset(Context c) {
        return prefs(c).getInt("alert_upload_offset", 0);
    }

    public static void setAlertUploadOffset(Context c, int offset) {
        prefs(c).edit().putInt("alert_upload_offset", Math.max(0, offset)).apply();
    }

    public static void setPendingUpload(Context c, String table, String id, boolean pending) {
        java.util.Set<String> s = pendingUploads(c, table);
        if (pending ? s.add(id) : s.remove(id)) {
            prefs(c).edit().putStringSet("pending_up_" + table, s).apply();
        }
    }

    // ---- Medication alarms currently armed in AlarmManager (so removed ones can be cancelled) ----

    public static java.util.Set<String> armedAlarmIds(Context c) {
        return new java.util.HashSet<>(prefs(c).getStringSet("armed_alarm_ids",
                java.util.Collections.emptySet()));
    }

    public static void setAlarmArmed(Context c, String id, boolean armed) {
        java.util.Set<String> s = armedAlarmIds(c);
        if (armed ? s.add(id) : s.remove(id)) {
            prefs(c).edit().putStringSet("armed_alarm_ids", s).apply();
        }
    }

    public static long snoozedUntil(Context c, String reminderId) {
        return prefs(c).getLong("snooze_" + reminderId, 0L);
    }

    public static void setSnoozedUntil(Context c, String reminderId, long untilMs) {
        if (untilMs <= 0) {
            prefs(c).edit().remove("snooze_" + reminderId).apply();
        } else {
            prefs(c).edit().putLong("snooze_" + reminderId, untilMs).apply();
        }
    }

    public static void recordMorningActivity(Context c, String todayIso) {
        SharedPreferences p = prefs(c);
        if (!todayIso.equals(p.getString("last_morning_checkin", ""))) {
            p.edit().putString("last_morning_checkin", todayIso).apply();
        }
    }

    public static String lastMorningCheckin(Context c) {
        return prefs(c).getString("last_morning_checkin", "");
    }

    public static List<ContactItem> contacts(Context c) {
        String raw = prefs(c).getString("contacts_json", "");
        List<ContactItem> list = new ArrayList<>();
        if (!raw.isEmpty()) {
            try {
                JSONArray arr = new JSONArray(raw);
                for (int i = 0; i < arr.length(); i++) {
                    JSONObject o = arr.getJSONObject(i);
                    list.add(new ContactItem(
                            o.optString("id", String.valueOf(i)),
                            o.optString("name", "Familiar"),
                            o.optString("relation", "Familia"),
                            o.optString("phone", ""),
                            o.optString("photoPath", ""),
                            o.optInt("colorHex", 0xFF1D4ED8),
                            o.optBoolean("speedDial", i < 3),
                            o.optBoolean("autoAnswer", false)
                    ));
                }
            } catch (JSONException ignored) {}
        }
        if (list.isEmpty()) {
            list.add(new ContactItem("1", "Hijos", "Familia", "", "", 0xFF1D4ED8, true, false));
            list.add(new ContactItem("2", "Nietos", "Familia", "", "", 0xFF047857, true, false));
            list.add(new ContactItem("3", "Casa", "Familia", "", "", 0xFFB45309, true, false));
        }
        return list;
    }

    public static void saveContacts(Context c, List<ContactItem> items) {
        JSONArray arr = new JSONArray();
        for (ContactItem it : items) {
            try {
                JSONObject o = new JSONObject();
                o.put("id", it.id);
                o.put("name", it.name);
                o.put("relation", it.relation);
                o.put("phone", it.phone);
                o.put("photoPath", it.photoPath);
                o.put("colorHex", it.colorHex);
                o.put("speedDial", it.speedDial);
                o.put("autoAnswer", it.autoAnswer);
                arr.put(o);
            } catch (JSONException ignored) {}
        }
        prefs(c).edit().putString("contacts_json", arr.toString()).apply();
    }

    /**
     * Adds a contact on the phone. The id is a UUID so the same
     * row can be upserted to elder_contacts; it stays marked as pending until the upload succeeds.
     */
    public static ContactItem addOrUpdateContact(Context c, String name, String phone, String relation) {
        List<ContactItem> cur = new ArrayList<>(contacts(c));
        // Remove empty placeholder slots if real contacts are added
        cur.removeIf(item -> item.phone.isEmpty() && item.name.startsWith("Familia "));
        int[] palette = {0xFF1D4ED8, 0xFF047857, 0xFFB45309, 0xFFBE123C, 0xFF6D28D9};
        int color = palette[cur.size() % palette.length];
        ContactItem item = new ContactItem(java.util.UUID.randomUUID().toString(),
                name, relation, phone, "", color, cur.size() < 3, false);
        cur.add(item);
        saveContacts(c, cur);
        setPendingUpload(c, "elder_contacts", item.id, true);
        return item;
    }

    public static ContactItem findContactByNumber(Context c, String number) {
        if (number == null || number.isEmpty()) return null;
        String clean = number.replaceAll("[^0-9]", "");
        if (clean.length() > 9) clean = clean.substring(clean.length() - 9);
        if (clean.isEmpty()) return null;
        for (ContactItem it : contacts(c)) {
            String p = it.phone.replaceAll("[^0-9]", "");
            if (p.length() > 9) p = p.substring(p.length() - 9);
            if (!p.isEmpty() && p.equals(clean)) return it;
        }
        return null;
    }

    public static List<ReminderItem> reminders(Context c) {
        String raw = prefs(c).getString("reminders_json", "");
        List<ReminderItem> list = new ArrayList<>();
        if (!raw.isEmpty()) {
            try {
                JSONArray arr = new JSONArray(raw);
                for (int i = 0; i < arr.length(); i++) {
                    JSONObject o = arr.getJSONObject(i);
                    list.add(new ReminderItem(
                            o.optString("id", String.valueOf(i)),
                            o.optString("timeHm", "15:00"),
                            o.optString("title", "Medicina"),
                            o.optString("boxPhotoPath", ""),
                            o.optString("voicePath", ""),
                            o.optBoolean("fastingAlert", false),
                            o.optString("confirmedDate", ""),
                            o.optString("dateIso", ""),
                            o.optString("kind", KIND_MEDICATION),
                            o.optString("createdBy", "family"),
                            o.optString("voiceUrl", ""),
                            o.optInt("medWindowMin", MedEscalation.DEFAULT_WINDOW_MIN)
                    ));
                }
            } catch (JSONException ignored) {}
        }
        return list;
    }

    public static ReminderItem findReminder(Context c, String id) {
        if (id == null) return null;
        for (ReminderItem r : reminders(c)) {
            if (r.id.equals(id)) return r;
        }
        return null;
    }

    /** Saves the list and says whether it differs from what was stored. */
    public static synchronized boolean saveReminders(Context c, List<ReminderItem> items) {
        JSONArray arr = new JSONArray();
        for (ReminderItem it : items) {
            try {
                JSONObject o = new JSONObject();
                o.put("id", it.id);
                o.put("timeHm", it.timeHm);
                o.put("title", it.title);
                o.put("boxPhotoPath", it.boxPhotoPath);
                o.put("voicePath", it.voicePath);
                o.put("fastingAlert", it.fastingAlert);
                o.put("confirmedDate", it.confirmedDate);
                o.put("dateIso", it.dateIso);
                o.put("kind", it.kind);
                o.put("createdBy", it.createdBy);
                o.put("voiceUrl", it.voiceUrl);
                o.put("medWindowMin", it.medWindowMin);
                arr.put(o);
            } catch (JSONException ignored) {}
        }
        String json = arr.toString();
        boolean changed = !json.equals(prefs(c).getString("reminders_json", ""));
        if (changed) prefs(c).edit().putString("reminders_json", json).apply();
        return changed;
    }

    /**
     * Adds a reminder on the phone. The id is a UUID so the same row
     * can be upserted to elder_reminders; it stays marked as pending until the upload succeeds.
     */
    public static ReminderItem addReminder(Context c, String timeHm, String title, boolean fasting) {
        List<ReminderItem> list = new ArrayList<>(reminders(c));
        ReminderItem item = new ReminderItem(
                java.util.UUID.randomUUID().toString(),
                timeHm, title, "", "", fasting, "");
        list.add(item);
        saveReminders(c, list);
        setPendingUpload(c, "elder_reminders", item.id, true);
        return item;
    }

    // ---- Wake-up alarms she sets herself (elders.allow_elder_alarms / max_elder_alarms) ----

    /** Whether the DESPERTADOR button shows on her home screen (default true, like the column). */
    public static boolean allowElderAlarms(Context c) {
        return prefs(c).getBoolean("allow_elder_alarms", true);
    }

    /** How many alarms she may set herself (1..5, default 2). */
    public static int maxElderAlarms(Context c) {
        return prefs(c).getInt("max_elder_alarms", 2);
    }

    public static void setElderAlarmSettings(Context c, boolean allow, int max) {
        prefs(c).edit()
                .putBoolean("allow_elder_alarms", allow)
                .putInt("max_elder_alarms", Math.max(1, Math.min(5, max)))
                .apply();
    }

    /** Wake-up alarms she set herself on this phone, by time. */
    public static List<ReminderItem> elderAlarms(Context c) {
        List<ReminderItem> list = new ArrayList<>();
        for (ReminderItem r : reminders(c)) if (r.isAlarm() && r.isSetByElder()) list.add(r);
        list.sort((a, b) -> a.timeHm.compareTo(b.timeHm));
        return list;
    }

    /**
     * Adds a daily wake-up alarm she set herself. Like addReminder, it waits as a pending upload
     * (kind = alarm, created_by = elder) until the cloud accepts it; it rings in any case.
     */
    public static ReminderItem addElderAlarm(Context c, String timeHm, String title) {
        List<ReminderItem> list = new ArrayList<>(reminders(c));
        ReminderItem item = new ReminderItem(java.util.UUID.randomUUID().toString(),
                timeHm, title, "", "", false, "", "", KIND_ALARM, "elder", "");
        list.add(item);
        saveReminders(c, list);
        setPendingUpload(c, "elder_reminders", item.id, true);
        return item;
    }

    /**
     * Removes a reminder from this phone. If the cloud already has it, it is switched off there
     * (active=false) on the next sync; until then a pull must not bring it back.
     */
    public static void removeReminder(Context c, String reminderId) {
        List<ReminderItem> list = new ArrayList<>(reminders(c));
        list.removeIf(r -> r.id.equals(reminderId));
        saveReminders(c, list);
        if (pendingUploads(c, "elder_reminders").contains(reminderId)) {
            setPendingUpload(c, "elder_reminders", reminderId, false); // never reached the cloud
        } else {
            setPendingUpload(c, PENDING_REMINDER_OFF, reminderId, true);
        }
    }

    /** Pending-upload "table" of reminders removed on the phone and still active in the cloud. */
    public static final String PENDING_REMINDER_OFF = "elder_reminders_off";

    private static int matchReminder(Context c, List<ReminderItem> items, ReminderItem shown,
                                     String owner, String day) {
        if (shown == null || shown.id == null || shown.id.isEmpty() || "demo".equals(shown.id)
                || !elderId(c).equals(owner) || !reminderDay().equals(day)
                || (shown.isOneDayOnly() && !day.equals(shown.dateIso))
                || day.compareTo(shown.confirmedDate) <= 0) return -1;
        int found = -1;
        for (int i = 0; i < items.size(); i++) {
            ReminderItem current = items.get(i);
            if (!shown.id.equals(current.id)) continue;
            if (found != -1 || !current.sameReminder(shown)) return -1;
            found = i;
        }
        return found;
    }

    /** Comparar y guardar en la misma sección crítica que los cambios de perfil y de lista. */
    static synchronized boolean confirmIfCurrent(Context c, ReminderItem shown,
                                                  String owner, String day) {
        List<ReminderItem> items = reminders(c);
        int found = matchReminder(c, items, shown, owner, day);
        if (found == -1) return false;
        items.set(found, items.get(found).withConfirmedDate(day));
        return saveReminders(c, items);
    }

    static synchronized boolean stillPending(Context c, ReminderItem shown, String owner, String day) {
        return matchReminder(c, reminders(c), shown, owner, day) >= 0;
    }

    static String reminderDay() {
        return new java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US)
                .format(new java.util.Date());
    }

    public static synchronized void markReminderConfirmed(Context c, String reminderId, String todayIso) {
        confirmIfCurrent(c, findReminder(c, reminderId), elderId(c), todayIso);
    }

    public static List<GeofenceZone> geofences(Context c) {
        String raw = prefs(c).getString("geofences_json", "");
        List<GeofenceZone> list = new ArrayList<>();
        if (!raw.isEmpty()) {
            try {
                JSONArray arr = new JSONArray(raw);
                for (int i = 0; i < arr.length(); i++) {
                    JSONObject o = arr.getJSONObject(i);
                    list.add(new GeofenceZone(
                            o.optString("name", "Parroquia"),
                            o.optString("kind", "church"),
                            o.optDouble("lat", 0),
                            o.optDouble("lon", 0),
                            (float) o.optDouble("radius", 90.0)
                    ));
                }
            } catch (JSONException ignored) {}
        }
        return list;
    }

    public static void saveGeofences(Context c, List<GeofenceZone> zones) {
        JSONArray arr = new JSONArray();
        for (GeofenceZone z : zones) {
            try {
                JSONObject o = new JSONObject();
                o.put("name", z.name);
                o.put("kind", z.kind);
                o.put("lat", z.lat);
                o.put("lon", z.lon);
                o.put("radius", z.radiusMeters);
                arr.put(o);
            } catch (JSONException ignored) {}
        }
        prefs(c).edit().putString("geofences_json", arr.toString()).apply();
    }

    /** Paradas de bus del mayor (mejora F). La nube manda: la familia las elige
     *  en la app Familia y el sync las guarda aquí; el móvil nunca las crea. */
    public static List<BusStop> busStops(Context c) {
        String raw = prefs(c).getString("bus_stops_json", "");
        List<BusStop> list = new ArrayList<>();
        if (!raw.isEmpty()) {
            try {
                JSONArray arr = new JSONArray(raw);
                for (int i = 0; i < arr.length(); i++) {
                    JSONObject o = arr.getJSONObject(i);
                    list.add(new BusStop(
                            o.optInt("idparada", 0),
                            o.optString("descripcion", "Parada")));
                }
            } catch (JSONException ignored) {}
        }
        return list;
    }

    public static void saveBusStops(Context c, List<BusStop> stops) {
        JSONArray arr = new JSONArray();
        for (BusStop s : stops) {
            try {
                JSONObject o = new JSONObject();
                o.put("idparada", s.idparada);
                o.put("descripcion", s.descripcion);
                arr.put(o);
            } catch (JSONException ignored) {}
        }
        prefs(c).edit().putString("bus_stops_json", arr.toString()).apply();
    }
}
