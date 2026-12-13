package org.lazarillo.familia;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.UUID;

/**
 * Plain data of the family app. Same fields as the iPhone app (ios/Sources/Models.swift).
 * Every object is mutated on the main thread only (FamilyStore owns them).
 */
final class Models {
    private Models() {}

    static String newId() {
        return UUID.randomUUID().toString().toLowerCase(Locale.ROOT);
    }

    /** Today as "yyyy-MM-dd" in the local time zone (the phone writes morning_checkin_date like this). */
    static String todayString() {
        return new SimpleDateFormat("yyyy-MM-dd", Locale.US).format(new Date());
    }

    /** "HH:mm" of the given epoch ms, local time. */
    static String hourMinute(long ms) {
        return new SimpleDateFormat("HH:mm", Locale.US).format(new Date(ms));
    }

    /** PostgREST timestamptz ("2026-12-07T18:41:19.52+00:00") to epoch ms; 0 when empty or invalid. */
    static long parseTimestamp(String ts) {
        if (ts == null || ts.isEmpty() || "null".equals(ts)) return 0L;
        try {
            return OffsetDateTime.parse(ts).toInstant().toEpochMilli();
        } catch (RuntimeException e) {
            try {
                return OffsetDateTime.parse(ts.replace(' ', 'T')).toInstant().toEpochMilli();
            } catch (RuntimeException e2) {
                return 0L;
            }
        }
    }

    /** Epoch ms to ISO-8601 UTC ("2026-12-07T18:41:19Z"). */
    static String isoUtc(long ms) {
        return java.time.Instant.ofEpochMilli(ms).truncatedTo(java.time.temporal.ChronoUnit.SECONDS).toString();
    }

    // ------------------------------------------------------------------------------------------
    // Grandparent

    /** La conexión pertenece a la familia; la procedencia y la fecha, a cada móvil. */
    enum PhoneData {
        EXAMPLE("Ejemplo"), MISSING("Sin datos"), SAVED("Copia guardada"), RECENT("");

        final String label;
        PhoneData(String label) { this.label = label; }

        String batteryPlaceholder() {
            return this == RECENT ? "Batería sin dato" : label;
        }
    }

    static final class Elder {
        String id = "";
        String name = "";
        int age;
        /** Their phone number, only on this device (no column in the cloud). */
        String phone = "";
        /** Free text such as "Móvil de ejemplo", only on this device. */
        String deviceName = "";
        String secretFamilyWord = "";
        boolean showRadioTile = true;
        boolean showBankTile = false;
        boolean showWhatsappTile = true;
        boolean autoSpeakerphone = true;
        boolean blockUnknownCallers = true;
        /** Shows the DESPERTADOR button so she sets her own wake-up alarms (migración 018). */
        boolean allowElderAlarms = true;
        /** How many alarms she may set herself (1..5). */
        int maxElderAlarms = 2;
        /**
         * Escalado de medicinas sin confirmar (migración 027): APAGADO por
         * defecto. Solo un admin lo enciende; con él apagado el móvil del
         * mayor no reavisa a los 30 min ni avisa a la familia al pasar la
         * ventana de cada toma.
         */
        boolean medEscalationEnabled = false;
        /** Epoch ms until which unknown callers are let through; 0 = closed. */
        long doctorWindowUntil;
        /** Back to the home screen when the screen turns off: "off", "immediate" or "delayed". */
        String returnHomeMode = "immediate";
        /** Minutes with the screen off for "delayed" (1..60). */
        int returnHomeDelayMin = 5;
        /** WhatsApp button: "resume" (where she left it) or "home" (always the chat list). */
        String whatsappOpenMode = "resume";

        // ---- Perfil de simplificación (diseño v2.5, migración 007) ----
        /** esencial | medio | avanzado. Lo elige la familia una vez, en el alta. */
        String profile = "esencial";
        /** Overrides de la familia sobre el perfil (jsonb elders.profile_overrides). */
        JSONObject profileOverrides = new JSONObject();
        int profileVersion = 1;
        /** Epoch ms de cuándo se eligió el perfil; 0 = aún sin elegir (asistente del alta). */
        long profileChosenAt;

        // Live telemetry written by the phone (elder_telemetry)
        Integer batteryPercent; // null = sin lectura; 0 y 100 son porcentajes válidos
        boolean isCharging;
        Boolean inQuietMode;
        String morningCheckinDate = "";
        String locationName = "";
        double latitude;
        double longitude;
        /** Epoch ms of the phone's last report; 0 = never. */
        long telemetryUpdatedAt;
        /** True once the phone has sent a real position (false = it has none from the last 30 min). */
        boolean hasLiveLocation;
        /** A2 (migración 021): modo de posición declarado por el móvil del mayor
         *  ("casa_uwb"/"exterior_gps"); "" = app anterior a la 021, se trata como casa. */
        String positionMode = "";
        /** A2: margen de frescura de la telemetría para creer el modo exterior
         *  (el móvil sincroniza cada ~1 min en exterior; 10 min de margen). */
        static final long EXTERIOR_FRESCO_MS = 10 * 60_000L;
        /** A2: desfase de reloj tolerado móvil/nube; una fecha FUTURA mayor
         *  no es frescura, es un dato inválido (auditoría 10 dic 2026). */
        static final long FUTURO_SKEW_MS = 2 * 60_000L;
        /** True until real telemetry from the phone has been received. */
        boolean telemetryIsSample = true;
        /** Part of the built-in example family; dropped when the cloud lists the real grandparents. */
        boolean isSample;

        /**
         * Extra cloud columns of the elders table that this class does not model as fields.
         * Values are JSON scalars (String / Boolean / Number). Persisted in the snapshot.
         */
        JSONObject extras = new JSONObject();

        void readPhoneValues(JSONObject row) {
            double pct = row.optDouble("battery_percent", -1);
            batteryPercent = pct >= 0 && pct <= 100 && pct == (int) pct ? (int) pct : null;
            isCharging = row.optBoolean("is_charging", false);
            Object quiet = row.opt("in_quiet_mode");
            inQuietMode = quiet instanceof Boolean ? (Boolean) quiet : null;
        }

        boolean reliableReportTime(long nowMs) {
            return telemetryUpdatedAt > 0 && telemetryUpdatedAt - nowMs <= FUTURO_SKEW_MS;
        }

        PhoneData phoneData(boolean cloudOk, long nowMs) {
            if (isSample) return PhoneData.EXAMPLE;
            if (telemetryIsSample) return PhoneData.MISSING;
            // Una nube accesible no garantiza que el móvil haya informado recientemente.
            if (!cloudOk || !reliableReportTime(nowMs) || nowMs - telemetryUpdatedAt > EXTERIOR_FRESCO_MS)
                return PhoneData.SAVED;
            return PhoneData.RECENT;
        }

        boolean morningCheckinDone() {
            return todayString().equals(morningCheckinDate);
        }

        boolean doctorWindowOpen() {
            return doctorWindowUntil > System.currentTimeMillis();
        }

        int tint() {
            return Ui.tintFor(id);
        }

        /** An extra column as text ("" when missing). */
        String extra(String column) {
            Object v = extras.opt(column);
            return (v == null || v == JSONObject.NULL) ? "" : String.valueOf(v);
        }

        JSONObject toJson() throws JSONException {
            JSONObject o = new JSONObject();
            o.put("id", id);
            o.put("name", name);
            o.put("age", age);
            o.put("phone", phone);
            o.put("device_name", deviceName);
            o.put("secret_family_word", secretFamilyWord);
            o.put("show_radio_tile", showRadioTile);
            o.put("show_bank_tile", showBankTile);
            o.put("show_whatsapp_tile", showWhatsappTile);
            o.put("auto_speakerphone", autoSpeakerphone);
            o.put("block_unknown_callers", blockUnknownCallers);
            o.put("allow_elder_alarms", allowElderAlarms);
            o.put("max_elder_alarms", maxElderAlarms);
            o.put("med_escalation_enabled", medEscalationEnabled);
            o.put("doctor_window_until", doctorWindowUntil);
            o.put("profile", profile);
            o.put("profile_overrides", profileOverrides);
            o.put("profile_version", profileVersion);
            o.put("profile_chosen_at", profileChosenAt);
            o.put("return_home_mode", returnHomeMode);
            o.put("return_home_delay_min", returnHomeDelayMin);
            o.put("whatsapp_open_mode", whatsappOpenMode);
            o.put("battery_percent", batteryPercent);
            o.put("is_charging", isCharging);
            o.put("in_quiet_mode", inQuietMode);
            o.put("morning_checkin_date", morningCheckinDate);
            o.put("location_name", locationName);
            o.put("latitude", latitude);
            o.put("longitude", longitude);
            o.put("telemetry_updated_at", telemetryUpdatedAt);
            o.put("has_live_location", hasLiveLocation);
            o.put("position_mode", positionMode);
            o.put("telemetry_is_sample", telemetryIsSample);
            o.put("is_sample", isSample);
            o.put("extras", extras);
            return o;
        }

        static Elder fromJson(JSONObject o) {
            Elder e = new Elder();
            e.id = o.optString("id", "");
            e.name = o.optString("name", "");
            e.age = o.optInt("age", 0);
            e.phone = o.optString("phone", "");
            e.deviceName = o.optString("device_name", "");
            e.secretFamilyWord = o.optString("secret_family_word", "");
            e.showRadioTile = o.optBoolean("show_radio_tile", true);
            e.showBankTile = o.optBoolean("show_bank_tile", false);
            e.showWhatsappTile = o.optBoolean("show_whatsapp_tile", true);
            e.autoSpeakerphone = o.optBoolean("auto_speakerphone", true);
            e.blockUnknownCallers = o.optBoolean("block_unknown_callers", true);
            e.allowElderAlarms = o.optBoolean("allow_elder_alarms", true);
            e.maxElderAlarms = o.optInt("max_elder_alarms", 2);
            e.medEscalationEnabled = o.optBoolean("med_escalation_enabled", false);
            e.doctorWindowUntil = o.optLong("doctor_window_until", 0);
            e.profile = o.optString("profile", "esencial");
            JSONObject po = o.optJSONObject("profile_overrides");
            e.profileOverrides = po != null ? po : new JSONObject();
            e.profileVersion = o.optInt("profile_version", 1);
            e.profileChosenAt = o.optLong("profile_chosen_at", 0);
            e.returnHomeMode = o.optString("return_home_mode", "immediate");
            e.returnHomeDelayMin = o.optInt("return_home_delay_min", 5);
            e.whatsappOpenMode = o.optString("whatsapp_open_mode", "resume");
            e.readPhoneValues(o);
            e.morningCheckinDate = o.optString("morning_checkin_date", "");
            e.locationName = o.optString("location_name", "");
            e.latitude = o.optDouble("latitude", 0);
            e.longitude = o.optDouble("longitude", 0);
            e.telemetryUpdatedAt = o.optLong("telemetry_updated_at", 0);
            e.hasLiveLocation = o.optBoolean("has_live_location", false);
            e.positionMode = o.optString("position_mode", "");
            e.telemetryIsSample = o.optBoolean("telemetry_is_sample", true);
            e.isSample = o.optBoolean("is_sample", false);
            JSONObject x = o.optJSONObject("extras");
            e.extras = x != null ? x : new JSONObject();
            return e;
        }

        /**
         * A2: true si el móvil declara modo exterior con telemetría FRESCA y
         * posición publicada. Una telemetría vieja (móvil apagado fuera, sync
         * caído), un "sin_posicion" o una fecha FUTURA (reloj desviado) no
         * son evidencia de exterior y no esconden el estado de la pulsera.
         */
        boolean exteriorFresco(long nowMs) {
            return "exterior_gps".equals(positionMode)
                    && hasLiveLocation
                    && telemetryUpdatedAt > 0
                    && nowMs - telemetryUpdatedAt <= EXTERIOR_FRESCO_MS
                    && telemetryUpdatedAt - nowMs <= FUTURO_SKEW_MS;
        }
    }

    // ------------------------------------------------------------------------------------------
    // Contact (elder_contacts)

    static final class Contact {
        String id = newId();
        String elderId = "";
        String name = "";
        String relation = "";
        String phone = "";
        boolean isSpeedDial = true;
        boolean autoAnswer;
        int sortOrder;
        /** A face photo stored only on this device (FamilyStore.contactPhoto). */
        boolean hasPhoto;
        /** Ruta del objeto en el bucket contact-photos (elder_contacts.photo_url), o "". */
        String photoUrl = "";
        /** Example row that only exists on this device; dropped when the cloud connects. */
        boolean isSample;

        Contact copy() {
            Contact c = new Contact();
            c.id = id; c.elderId = elderId; c.name = name; c.relation = relation; c.phone = phone;
            c.isSpeedDial = isSpeedDial; c.autoAnswer = autoAnswer; c.sortOrder = sortOrder;
            c.hasPhoto = hasPhoto; c.isSample = isSample; c.photoUrl = photoUrl;
            return c;
        }

        /** Body sent to the cloud (POST elder_contacts?on_conflict=id). */
        JSONObject payload() throws JSONException {
            JSONObject o = new JSONObject();
            o.put("id", id);
            o.put("elder_id", elderId);
            o.put("name", name);
            o.put("relation", relation);
            o.put("phone", phone);
            o.put("is_speed_dial", isSpeedDial);
            o.put("auto_answer", autoAnswer);
            o.put("sort_order", sortOrder);
            // Solo si hay ruta: sin la clave el upsert no toca photo_url en la nube.
            if (photoUrl != null && !photoUrl.isEmpty()) o.put("photo_url", photoUrl);
            return o;
        }

        JSONObject toJson() throws JSONException {
            JSONObject o = payload();
            o.put("has_photo", hasPhoto);
            o.put("is_sample", isSample);
            return o;
        }

        static Contact fromJson(JSONObject o) {
            Contact c = new Contact();
            c.id = o.optString("id", c.id);
            c.elderId = o.optString("elder_id", "");
            c.name = o.optString("name", "Contacto");
            c.relation = o.optString("relation", "");
            c.phone = o.optString("phone", "");
            c.isSpeedDial = o.optBoolean("is_speed_dial", false);
            c.autoAnswer = o.optBoolean("auto_answer", false);
            c.sortOrder = o.optInt("sort_order", 99);
            c.hasPhoto = o.optBoolean("has_photo", false);
            c.photoUrl = o.isNull("photo_url") ? "" : o.optString("photo_url", "");
            c.isSample = o.optBoolean("is_sample", false);
            return c;
        }
    }

    // ------------------------------------------------------------------------------------------
    // Medicine reminder or wake-up alarm (elder_reminders)

    static final String KIND_MEDICATION = "medication";
    static final String KIND_ALARM = "alarm";

    static final int STATUS_TAKEN = 0;
    static final int STATUS_LATE = 1;
    static final int STATUS_UPCOMING = 2;

    static final class Reminder {
        String id = newId();
        String elderId = "";
        /** "HH:mm", 24 h. */
        String timeHm = "09:00";
        String title = "";
        boolean isFastingAlert;
        /** A photo of the box stored only on this device (FamilyStore.boxPhoto). */
        boolean hasBoxPhoto;
        /** "yyyy-MM-dd" of the last time the grandparent tapped SÍ on the phone. */
        String confirmedDate = "";
        boolean isSample;
        /** KIND_MEDICATION or KIND_ALARM (alarma de despertar, migración 018). */
        String kind = KIND_MEDICATION;
        /** "family" (set here) or "elder" (she set it on her phone). */
        String createdBy = "family";
        /** Epoch ms when she switched the alarm off (confirmed_at); 0 = unknown. */
        long confirmedAt;
        /** Ventana de escalado a la familia en minutos: 30/60/120 (027). */
        int medWindowMin = MedConfirmPolicy.DEFAULT_WINDOW_MIN;

        boolean isAlarm() {
            return KIND_ALARM.equals(kind);
        }

        boolean isSetByElder() {
            return "elder".equals(createdBy);
        }

        /**
         * For an alarm she switched off today: the time she did ("8:31"), or "" when unknown.
         * null when she has not switched it off today.
         */
        String stoppedTodayAt() {
            if (!todayString().equals(confirmedDate)) return null;
            if (confirmedAt > 0 && todayString().equals(
                    new SimpleDateFormat("yyyy-MM-dd", Locale.US).format(new Date(confirmedAt)))) {
                return new SimpleDateFormat("H:mm", Locale.US).format(new Date(confirmedAt));
            }
            return "";
        }

        /** STATUS_TAKEN (confirmed today), STATUS_LATE (time passed, not confirmed) or STATUS_UPCOMING. */
        int status() {
            if (todayString().equals(confirmedDate)) return STATUS_TAKEN;
            String now = hourMinute(System.currentTimeMillis());
            return timeHm.compareTo(now) < 0 ? STATUS_LATE : STATUS_UPCOMING;
        }

        Reminder copy() {
            Reminder r = new Reminder();
            r.id = id; r.elderId = elderId; r.timeHm = timeHm; r.title = title;
            r.isFastingAlert = isFastingAlert; r.hasBoxPhoto = hasBoxPhoto;
            r.confirmedDate = confirmedDate; r.isSample = isSample;
            r.kind = kind; r.createdBy = createdBy; r.confirmedAt = confirmedAt;
            r.medWindowMin = medWindowMin;
            return r;
        }

        /**
         * A new row for the same medicine at another time (several times a day, «Copiar a otra
         * hora»): new id, not confirmed yet, no box photo of its own until one is set for it.
         * Each time confirms and escalates on its own (MedConfirmPolicy).
         */
        Reminder newRowAt(String otherTimeHm) {
            Reminder r = new Reminder();
            r.elderId = elderId; r.timeHm = otherTimeHm; r.title = title;
            r.isFastingAlert = isFastingAlert;
            r.kind = kind; r.createdBy = createdBy;
            r.medWindowMin = medWindowMin;
            return r;
        }

        /** Body sent to the cloud (POST elder_reminders?on_conflict=id). */
        JSONObject payload() throws JSONException {
            JSONObject o = new JSONObject();
            o.put("id", id);
            o.put("elder_id", elderId);
            o.put("time_hm", timeHm);
            o.put("title", title);
            o.put("is_fasting_alert", isFastingAlert);
            o.put("active", true);
            // Only alarms send the 005 columns, so medicines still save on an older backend.
            if (isAlarm()) {
                o.put("kind", kind);
                o.put("created_by", createdBy);
            }
            // Ventana 30/60/120 (027): viaja siempre en medicinas, también
            // al volver a 60 (omitirla en un upsert no resetearía la nube).
            // Exige la 027 aplicada, como el select de elders con el flag.
            if (!isAlarm() && !isFastingAlert) {
                o.put("med_window_min", MedConfirmPolicy.normalizeWindow(medWindowMin));
            }
            return o;
        }

        JSONObject toJson() throws JSONException {
            JSONObject o = payload();
            o.remove("active");
            o.put("has_box_photo", hasBoxPhoto);
            o.put("confirmed_date", confirmedDate);
            o.put("is_sample", isSample);
            o.put("kind", kind);
            o.put("created_by", createdBy);
            o.put("confirmed_at", confirmedAt);
            o.put("med_window_min", MedConfirmPolicy.normalizeWindow(medWindowMin));
            return o;
        }

        static Reminder fromJson(JSONObject o) {
            Reminder r = new Reminder();
            r.id = o.optString("id", r.id);
            r.elderId = o.optString("elder_id", "");
            r.timeHm = o.optString("time_hm", "--:--");
            r.title = o.optString("title", "Medicina");
            r.isFastingAlert = o.optBoolean("is_fasting_alert", false);
            r.hasBoxPhoto = o.optBoolean("has_box_photo", false);
            r.confirmedDate = o.isNull("confirmed_date") ? "" : o.optString("confirmed_date", "");
            r.isSample = o.optBoolean("is_sample", false);
            r.kind = o.optString("kind", KIND_MEDICATION);
            r.createdBy = o.optString("created_by", "family");
            r.confirmedAt = o.optLong("confirmed_at", 0);
            r.medWindowMin = MedConfirmPolicy.normalizeWindow(
                    o.optInt("med_window_min", MedConfirmPolicy.DEFAULT_WINDOW_MIN));
            return r;
        }
    }

    // ------------------------------------------------------------------------------------------
    // Quiet place (elder_geofences)

    static final class Geofence {
        String id = newId();
        String elderId = "";
        String name = "";
        /** "church" | "clinic" */
        String kind = "church";
        double latitude;
        double longitude;
        double radiusMeters = 90;
        boolean isSample;

        boolean isClinic() {
            return "clinic".equals(kind);
        }

        String kindLabel() {
            return isClinic() ? "Médico" : "Iglesia";
        }

        /** R.drawable icon for the kind. */
        int iconRes() {
            return isClinic() ? R.drawable.ic_clinic : R.drawable.ic_church;
        }

        /** Body sent to the cloud (POST elder_geofences?on_conflict=id). */
        JSONObject payload() throws JSONException {
            JSONObject o = new JSONObject();
            o.put("id", id);
            o.put("elder_id", elderId);
            o.put("name", name);
            o.put("kind", kind);
            o.put("latitude", latitude);
            o.put("longitude", longitude);
            o.put("radius_m", radiusMeters);
            return o;
        }

        JSONObject toJson() throws JSONException {
            JSONObject o = payload();
            o.put("is_sample", isSample);
            return o;
        }

        static Geofence fromJson(JSONObject o) {
            Geofence g = new Geofence();
            g.id = o.optString("id", g.id);
            g.elderId = o.optString("elder_id", "");
            g.name = o.optString("name", "Lugar");
            g.kind = o.optString("kind", "church");
            g.latitude = o.optDouble("latitude", 0);
            g.longitude = o.optDouble("longitude", 0);
            g.radiusMeters = o.optDouble("radius_m", 90);
            g.isSample = o.optBoolean("is_sample", false);
            return g;
        }
    }

    // ------------------------------------------------------------------------------------------
    // BandState: última habitación/zona, batería y última caída de la pulsera (mejora 6;
    // tabla public.elder_band_state, migración 005). Dato ausente = null, nunca 0 inventado.

    static final class BandState {
        String elderId = "";
        Integer tagId;
        String room = "UNKNOWN";          // id de zona del plan o UNKNOWN
        String zoneState = "unknown";     // ok | no_fix | unknown | offline
        Integer bandBattery;              // null = no recibido
        String lastFallAt;                // ISO o null
        String lastFallCertainty = "NOT_INFERRED";
        String updatedAt;
        boolean isSample;

        /** Nombre legible de la zona (ids del plan de zonas Lazarillo). */
        String roomLabel() {
            if (room == null || "UNKNOWN".equals(room)) return "Sin señal de zonas";
            switch (room) {
                case "dormitorio": return "Dormitorio";
                case "cama": return "Cama";
                case "salon": return "Salón";
                case "sofa": return "Sofá";
                case "bano": return "Baño";
                case "cocina": return "Cocina";
                default: return room;
            }
        }

        String zoneStateLabel() {
            if (zoneState == null) return "sin datos";
            switch (zoneState) {
                case "ok": return "con señal";
                case "no_fix": return "sin posición";
                case "offline": return "sin conexión";
                default: return "sin datos";
            }
        }

        JSONObject toJson() throws JSONException {
            JSONObject o = new JSONObject();
            o.put("elder_id", elderId);
            o.put("tag_id", tagId == null ? JSONObject.NULL : tagId);
            o.put("room", room);
            o.put("zone_state", zoneState);
            o.put("band_battery", bandBattery == null ? JSONObject.NULL : bandBattery);
            o.put("last_fall_at", lastFallAt == null ? JSONObject.NULL : lastFallAt);
            o.put("last_fall_certainty", lastFallCertainty);
            o.put("updated_at", updatedAt == null ? JSONObject.NULL : updatedAt);
            o.put("is_sample", isSample);
            return o;
        }

        static BandState fromJson(JSONObject o) {
            BandState b = new BandState();
            b.elderId = o.optString("elder_id", "");
            b.tagId = o.has("tag_id") && !o.isNull("tag_id") ? o.optInt("tag_id") : null;
            b.room = o.optString("room", "UNKNOWN");
            b.zoneState = o.optString("zone_state", "unknown");
            b.bandBattery = o.has("band_battery") && !o.isNull("band_battery") ? o.optInt("band_battery") : null;
            b.lastFallAt = o.has("last_fall_at") && !o.isNull("last_fall_at") ? o.optString("last_fall_at") : null;
            b.lastFallCertainty = o.optString("last_fall_certainty", "NOT_INFERRED");
            b.updatedAt = o.has("updated_at") && !o.isNull("updated_at") ? o.optString("updated_at") : null;
            b.isSample = o.optBoolean("is_sample", false);
            return b;
        }
    }

    // ------------------------------------------------------------------------------------------
    // Outcome of a change sent (or not) to the cloud

    static final class Outcome {
        static final int LOCAL = 0;   // no cloud configured: stays on this device
        static final int SENT = 1;    // the cloud accepted it
        static final int FAILED = 2;  // the cloud refused it or did not answer

        final int kind;
        /** Spanish reason for FAILED, ending with a period. "" otherwise. */
        final String why;

        Outcome(int kind, String why) {
            this.kind = kind;
            this.why = why == null ? "" : why;
        }

        static final Outcome LOCAL_ONLY = new Outcome(LOCAL, "");
        static final Outcome OK = new Outcome(SENT, "");

        static Outcome failed(String why) {
            return new Outcome(FAILED, why);
        }

        boolean isFailed() {
            return kind == FAILED;
        }
    }

    // ------------------------------------------------------------------------------------------
    // Home screen preview of the grandparent's phone (mirrors lazarilloos Tile.homeTiles)

    static final class HomeTile {
        final String key;
        final String label;
        /** R.drawable art (art_tile_*), or 0 to draw an icon instead (WhatsApp). */
        final int artRes;
        /** R.drawable fallback icon (ic_*) used when artRes is 0. */
        final int iconRes;
        final int color;

        HomeTile(String key, String label, int artRes, int iconRes, int color) {
            this.key = key;
            this.label = label;
            this.artRes = artRes;
            this.iconRes = iconRes;
            this.color = color;
        }
    }

    /**
     * Effective visibility of one home tile: explicit family override first
     * (profile_overrides.tiles), then the legacy show_*_tile columns, then the
     * profile default (diseño v2.5).
     */
    static boolean tileVisible(Elder e, String key) {
        JSONObject tiles = e.profileOverrides.optJSONObject("tiles");
        if (tiles != null && tiles.has(key)) return tiles.optBoolean(key, false);
        switch (key) {
            case "radio": return e.showRadioTile;
            case "bank": return e.showBankTile;
            case "whatsapp": return e.showWhatsappTile;
        }
        Boolean d = profileDefaultTile(e.profile, key);
        return d != null && d;
    }

    /** Visibilidad base por perfil; null si la tecla no existe. Espejo de ProfileDefaults del móvil. */
    static Boolean profileDefaultTile(String profile, String key) {
        if ("medio".equals(profile)) {
            switch (key) {
                case "phone": case "photos": case "camera":
                case "radio": case "whatsapp": case "messages": return Boolean.TRUE;
                case "bank": case "maps": case "more_apps": return Boolean.FALSE;
                default: return null;
            }
        }
        if ("avanzado".equals(profile)) {
            switch (key) {
                case "phone": case "photos": case "camera": case "radio":
                case "whatsapp": case "messages": case "bank": case "maps":
                case "more_apps": return Boolean.TRUE;
                default: return null;
            }
        }
        // esencial (y cualquier valor desconocido)
        switch (key) {
            case "phone": case "photos": case "radio": return Boolean.TRUE;
            case "camera": case "whatsapp": case "messages":
            case "bank": case "maps": case "more_apps": return Boolean.FALSE;
            default: return null;
        }
    }

    /**
     * Same order and rules as Tile.homeTiles() on the phone (diseño v2.5):
     * profile-driven fixed order, and AYUDA always last, whatever the profile.
     */
    static List<HomeTile> homeTiles(Elder e) {
        List<HomeTile> list = new ArrayList<>();
        for (String key : new String[]{"phone", "photos", "camera", "radio", "whatsapp",
                "messages", "bank", "maps", "more_apps"}) {
            if (!tileVisible(e, key)) continue;
            switch (key) {
                case "phone":
                    list.add(new HomeTile("phone", "LLAMAR", R.drawable.art_tile_phone, R.drawable.ic_call, Ui.CALL_GREEN));
                    break;
                case "photos":
                    list.add(new HomeTile("photos", "FOTOS", R.drawable.art_tile_photos, R.drawable.ic_smartphone, Ui.PHOTOS_BLUE));
                    break;
                case "camera":
                    list.add(new HomeTile("camera", "CÁMARA", R.drawable.art_tile_camera, R.drawable.ic_smartphone, Ui.CAMERA_SLATE));
                    break;
                case "radio":
                    list.add(new HomeTile("radio", "RADIO", R.drawable.art_tile_radio, R.drawable.ic_speaker, Ui.RADIO_WARM));
                    break;
                case "whatsapp":
                    // The phone shows WhatsApp's own installed icon; here a bubble in WhatsApp green.
                    list.add(new HomeTile("whatsapp", "WHATSAPP", 0, R.drawable.ic_message, Ui.WHATSAPP_GREEN));
                    break;
                case "messages":
                    list.add(new HomeTile("messages", "MENSAJES", R.drawable.art_tile_messages, R.drawable.ic_message, Ui.MESSAGES_TEAL));
                    break;
                case "bank":
                    list.add(new HomeTile("bank", "MI BANCO", R.drawable.art_tile_bank, R.drawable.ic_church, Ui.BANK_NAVY));
                    break;
                case "maps":
                    list.add(new HomeTile("maps", "MAPAS", R.drawable.art_tile_maps, R.drawable.ic_location, Ui.MAPS_LEAF));
                    break;
                case "more_apps":
                    list.add(new HomeTile("more_apps", "MÁS APPS", R.drawable.art_tile_more_apps, R.drawable.ic_add, Ui.MORE_APPS_GRAY));
                    break;
                default:
                    break;
            }
        }
        // DESPERTADOR: igual que en el móvil (Tile.homeTiles), solo si la familia
        // lo permite; va delante de AYUDA sin desplazarla.
        if (e.allowElderAlarms) {
            list.add(new HomeTile("alarm", "DESPERTADOR", 0, R.drawable.ic_clock, Ui.ORANGE));
        }
        // AYUDA es siempre la última ficha, en los tres perfiles (regla fija del diseño).
        list.add(new HomeTile("sos", "AYUDA", R.drawable.art_tile_sos, R.drawable.ic_clinic, Ui.DANGER));
        return list;
    }

    // ------------------------------------------------------------------------------------------
    // Sample family (shown until the cloud sends real data). Same as the public LazarilloOS demo.

    static final class Seed {
        private Seed() {}

        static List<Elder> elders() {
            List<Elder> list = new ArrayList<>();
            list.add(elder("carmen", "Carmen", 78, "", 88, false, false, "En casa", 40.4153, -3.7074));
            list.add(elder("paco", "Paco", 81, "", 94, true, false, "En casa", 40.4166, -3.7029));
            list.add(elder("manolo", "Manolo", 83, "Móvil de ejemplo", 100, true, false, "En casa", 40.4161, -3.7046));
            list.add(elder("pilar", "Pilar", 80, "", 79, false, true, "En la parroquia (modo misa)", 40.4180, -3.7061));
            return list;
        }

        static final String SELECTED = "manolo";

        private static Elder elder(String id, String name, int age, String device, int battery,
                                   boolean charging, boolean quiet, String place, double lat, double lon) {
            Elder e = new Elder();
            e.id = id;
            e.name = name;
            e.age = age;
            e.deviceName = device;
            e.showRadioTile = true;
            e.showBankTile = false;
            e.showWhatsappTile = true;
            e.autoSpeakerphone = true;
            e.blockUnknownCallers = true;
            e.batteryPercent = battery;
            e.isCharging = charging;
            e.inQuietMode = quiet;
            e.morningCheckinDate = todayString();
            e.locationName = place;
            e.latitude = lat;
            e.longitude = lon;
            e.telemetryIsSample = true;
            e.isSample = true;
            return e;
        }

        static List<Contact> contacts() {
            List<Contact> list = new ArrayList<>();
            list.add(contact("manolo", "Hijos", "Hijos", "+34 600 000 001", true, 0));
            list.add(contact("manolo", "Nietos", "Nietos", "+34 600 000 002", false, 1));
            list.add(contact("manolo", "Casa", "Fijo de casa", "+34 910 000 003", false, 2));
            return list;
        }

        private static Contact contact(String elderId, String name, String relation, String phone,
                                       boolean autoAnswer, int order) {
            Contact c = new Contact();
            c.elderId = elderId;
            c.name = name;
            c.relation = relation;
            c.phone = phone;
            c.isSpeedDial = true;
            c.autoAnswer = autoAnswer;
            c.sortOrder = order;
            c.isSample = true;
            return c;
        }

        static List<Reminder> reminders() {
            List<Reminder> list = new ArrayList<>();
            list.add(reminder("manolo", "08:00", "Pastilla del colesterol", false));
            list.add(reminder("manolo", "20:00", "Pastilla de la tensión", false));
            list.add(reminder("carmen", "09:30", "Revisión en el centro de salud", true));
            return list;
        }

        private static Reminder reminder(String elderId, String time, String title, boolean fasting) {
            Reminder r = new Reminder();
            r.elderId = elderId;
            r.timeHm = time;
            r.title = title;
            r.isFastingAlert = fasting;
            r.isSample = true;
            return r;
        }

        /** Estados de pulsera de ejemplo (mejora 6): uno con batería y otro sin ella (null). */
        static List<BandState> bandStates() {
            List<BandState> list = new ArrayList<>();
            BandState a = new BandState();
            a.elderId = "manolo";
            a.tagId = 7;
            a.room = "cocina";
            a.zoneState = "ok";
            a.bandBattery = 82;
            a.isSample = true;
            list.add(a);
            BandState b = new BandState();
            b.elderId = "carmen";
            b.tagId = 8;
            b.room = "UNKNOWN";
            b.zoneState = "no_fix";
            b.bandBattery = null;   // no recibida: nunca un 0 inventado
            b.isSample = true;
            list.add(b);
            return list;
        }

        static List<Geofence> geofences() {
            List<Geofence> list = new ArrayList<>();
            list.add(geofence("manolo", "Parroquia del barrio", "church", 40.4180, -3.7061, 90));
            list.add(geofence("manolo", "Centro de salud", "clinic", 40.4137, -3.7008, 110));
            return list;
        }

        private static Geofence geofence(String elderId, String name, String kind,
                                         double lat, double lon, double radius) {
            Geofence g = new Geofence();
            g.elderId = elderId;
            g.name = name;
            g.kind = kind;
            g.latitude = lat;
            g.longitude = lon;
            g.radiusMeters = radius;
            g.isSample = true;
            return g;
        }
    }

    // ------------------------------------------------------------------------------------------
    // JSON helpers

    static JSONArray toArray(List<?> items) {
        JSONArray a = new JSONArray();
        try {
            for (Object it : items) {
                if (it instanceof Elder) a.put(((Elder) it).toJson());
                else if (it instanceof Contact) a.put(((Contact) it).toJson());
                else if (it instanceof Reminder) a.put(((Reminder) it).toJson());
                else if (it instanceof Geofence) a.put(((Geofence) it).toJson());
                else if (it instanceof BandState) a.put(((BandState) it).toJson());
                else a.put(it);
            }
        } catch (JSONException ignored) {
            // put() of plain values never throws in practice.
        }
        return a;
    }
}
