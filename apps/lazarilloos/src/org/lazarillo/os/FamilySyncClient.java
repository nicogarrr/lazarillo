package org.lazarillo.os;

import android.content.Context;
import android.content.Intent;
import android.location.Location;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.LocalTime;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * Lightweight zero-dependency HTTPS client connecting the elder's phone with the Multi-Tenant
 * Supabase backend (shared with the LazarilloOS Familia iPhone app).
 */
public final class FamilySyncClient {
    private static final String TAG = "LazarilloSync";
    /** Sent only to this app after each sync, so an open home screen shows the family's changes. */
    static final String ACTION_SYNCED = "org.lazarillo.os.SYNCED";

    private FamilySyncClient() {}

    private static final int[] CONTACT_COLORS = {0xFF1D4ED8, 0xFF047857, 0xFFB45309, 0xFFBE123C, 0xFF6D28D9};
    private static final Object SYNC_LOCK = new Object();
    /** Supabase Auth bearer for the current operation (mejora 2b); null = legacy anon mode. */
    private static volatile String sessionBearer;

    /**
     * Periodic background sync: pushes GPS/battery/check-in and anything created on the phone,
     * then pulls the elder profile, call firewall, contacts, reminders and quiet places.
     * Returns a one-line outcome (also logged under the LazarilloSync tag) for provisioning checks.
     *
     * A2: positionMode llega decidido por el servicio en el tick, EMPAREJADO con
     * el fix (loc) que lo justifica; aquí no se relee el modo del almacén, para
     * que este hilo nunca combine un fix viejo con un modo nuevo.
     */
    public static String syncAll(Context c, Location loc, String positionMode) {
        synchronized (SYNC_LOCK) {
            String outcome = syncAllLocked(c, loc, positionMode);
            Log.i(TAG, outcome);
            return outcome;
        }
    }

    private static String syncAllLocked(Context c, Location loc, String positionMode) {
        String base = LazarilloStore.supabaseUrl(c);
        String key = LazarilloStore.supabaseAnonKey(c);
        String elderId = LazarilloStore.elderId(c);
        // Agenda (§6.1): en cada sincronización, antes de la red, se mira
        // el reloj local. Con el flag apagado esto solo cancela la alarma.
        AgendaScheduler.reschedule(c);
        if (base.isEmpty() || key.isEmpty() || elderId.isEmpty()) {
            return "sync skipped: cloud not configured (url/key/elder_id)";
        }
        try {
            sessionBearer = SupabaseAuth.bearerToken(c);
        } catch (SupabaseAuth.AuthException e) {
            return "sync failed: device auth (" + e.getMessage() + ")";
        }
        if (sessionBearer == null) {
            Log.w(TAG, "no device user configured: with post-004 RLS the cloud returns nothing");
        }
        String eid = enc(elderId);

        try {
            // 1. Push live telemetry (Battery, Charging, GPS, Morning Check-in). updated_at is
            //    sent too (the 002 trigger also sets it) so "last seen" moves on every sync.
            JSONObject tele = new JSONObject();
            tele.put("elder_id", elderId);
            tele.put("battery_percent", LazarilloCoreService.currentBatteryPercent(c));
            tele.put("is_charging", LazarilloCoreService.isCharging(c));
            tele.put("in_quiet_mode", LazarilloStore.isTemporaryQuietActive(c));
            tele.put("morning_checkin_date", LazarilloStore.lastMorningCheckin(c));
            tele.put("updated_at", nowIsoUtc());
            if (loc != null) {
                tele.put("latitude", loc.getLatitude());
                tele.put("longitude", loc.getLongitude());
                tele.put("accuracy_m", loc.getAccuracy());
            } else {
                // No recent position: clear it, so the family map never shows an old one as current.
                tele.put("latitude", JSONObject.NULL);
                tele.put("longitude", JSONObject.NULL);
                tele.put("accuracy_m", JSONObject.NULL);
            }
            // A2 (migración 021): el móvil declara el modo de posición oficial.
            // Lo decidió el servicio en el tick, emparejado con ESTE loc (misma
            // puerta de aptitud que la geocerca de exterior: fresco Y preciso).
            // Defensa en profundidad: exterior_gps sin coordenadas se degrada a
            // sin_posicion, para que la familia no rotule "Fuera de casa" ni
            // esconda la pulsera sin una posición exterior apta.
            // NOTA DE DESPLIEGUE: la 021 tiene que estar aplicada en la nube antes
            // de publicar esta app; sin la columna, PostgREST rechaza el push entero.
            String modo = positionMode;
            if (OutdoorCore.MODO_EXTERIOR_GPS.equals(modo) && loc == null) {
                modo = OutdoorCore.MODO_SIN_POSICION;
            }
            if (modo == null || modo.isEmpty()) modo = OutdoorCore.MODO_CASA_UWB;
            tele.put("position_mode", modo);
            boolean teleOk = httpJson(base + "/rest/v1/elder_telemetry?on_conflict=elder_id", "POST", key,
                    tele.toString(), "resolution=merge-duplicates,return=minimal") != null;

            // A2: cachea el estado de pulsera que ve la nube (elder_band_state,
            // RLS 011: el móvil asignado lee el de su mayor). Lo usa OutdoorCore.
            // Si la lectura falla la caché se VACÍA: conservar un valor viejo
            // lo presentaría como pérdida/señal confirmada cuando no lo es.
            String bandRaw = httpJson(base + "/rest/v1/elder_band_state?elder_id=eq." + eid
                    + "&select=zone_state,updated_at", "GET", key, null, null);
            if (bandRaw != null) {
                JSONArray band = new JSONArray(bandRaw);
                if (band.length() > 0) {
                    JSONObject b = band.getJSONObject(0);
                    LazarilloStore.setBandCloudState(c,
                            b.optString("zone_state", ""), b.optString("updated_at", ""));
                } else {
                    // Sin pulsera registrada: no hay verdad indoor.
                    LazarilloStore.setBandCloudState(c, "", "");
                }
            } else {
                LazarilloStore.setBandCloudState(c, "", "");
            }

            // 2. Upload what was created on the phone and the cloud has not accepted yet.
            uploadPendingContacts(c);
            uploadPendingReminders(c);
            uploadExpiredNotices(c, base, key, elderId);
            int alertsSent = uploadAlertMessages(c);
            // Acuses/resoluciones de la familia: dejan de escalar en el móvil.
            int acksApplied = pullAlertAcks(c);
            switchOffRemovedReminders(c);

            // 3. Pull elder profile, modular screen flags and call firewall
            // Columnas explicitas (025): la palabra secreta no viaja en la fila.
            String elderRaw = httpJson(base + "/rest/v1/elders?id=eq." + eid
                            + "&select=id,family_id,name,age,device_user_id,show_radio_tile,show_bank_tile,show_whatsapp_tile,auto_speakerphone,block_unknown_callers,doctor_window_until,created_at,profile,profile_overrides,profile_chosen_at,profile_version,consent_at,consent_text_version,return_home_mode,return_home_delay_min,whatsapp_open_mode,allow_elder_alarms,max_elder_alarms,med_escalation_enabled",
                    "GET", key, null, null);
            if (elderRaw == null) return "sync failed: could not read elders (see HTTP log above)";
            JSONArray elders = new JSONArray(elderRaw);
            if (elders.length() == 0) {
                return "sync failed: elder_id '" + elderId + "' not visible (wrong id or RLS policies missing)";
            }
            JSONObject e = elders.getJSONObject(0);
            // Palabra secreta por RPC (025): el device de este mayor la
            // recibe; si la RPC no existe (nube sin 025) se conserva la
            // guardada, nunca se borra por un fallo de red.
            String secretWord = LazarilloStore.secretFamilyWord(c);
            String wordsRaw = httpJson(base + "/rest/v1/rpc/lazarillo_secret_family_words",
                    "POST", key, "{}", null);
            if (wordsRaw != null) {
                JSONObject words = new JSONObject(wordsRaw);
                if (words.has(elderId)) secretWord = words.optString(elderId, "");
            }
            LazarilloStore.setElderProfile(c, elderId,
                    e.optString("name", LazarilloStore.elderName(c)),
                    secretWord);
            // Perfil de simplificación (migración 007, diseño v2.5): gana la versión
            // más alta. La copia del servidor solo se aplica si su profile_version es
            // mayor que la última aplicada; un dato antiguo nunca pisa uno nuevo.
            // Compatibilidad pre-007: si el servidor aún no tiene las columnas de
            // perfil (versión 0 por defecto al no existir), se siguen aplicando los
            // show_*_tile de siempre como overrides locales.
            int serverVersion = e.optInt("profile_version", 0);
            if (serverVersion > LazarilloStore.appliedProfileVersion(c)) {
                JSONObject overrides = e.optJSONObject("profile_overrides");
                if (overrides == null) overrides = new JSONObject();
                try {
                    JSONObject tiles = overrides.optJSONObject("tiles");
                    if (tiles == null) tiles = new JSONObject();
                    // Apps Familia antiguas solo escriben show_*_tile: rellenan los huecos.
                    if (!tiles.has("radio")) tiles.put("radio", e.optBoolean("show_radio_tile", true));
                    if (!tiles.has("bank")) tiles.put("bank", e.optBoolean("show_bank_tile", false));
                    if (!tiles.has("whatsapp")) tiles.put("whatsapp", e.optBoolean("show_whatsapp_tile", true));
                    overrides.put("tiles", tiles);
                } catch (org.json.JSONException ignored) {
                    // inalcanzable con claves y booleanos
                }
                LazarilloStore.setProfile(c, e.optString("profile", "esencial"));
                LazarilloStore.setProfileOverrides(c, overrides);
                LazarilloStore.setAppliedProfileVersion(c, serverVersion);
                // La lista del kiosk sigue a la lista blanca de la familia en cuanto sincroniza
                // (extra_apps entra/sale del LockTask y se desoculta/oculta). No-op si no somos DO.
                LazarilloDeviceAdminReceiver.enforceKioskShield(c);
            } else if (serverVersion == 0) {
                // Nube sin migración 007: comportamiento heredado, fichas por show_*_tile.
                LazarilloStore.setTileEnabled(c, "radio", e.optBoolean("show_radio_tile", true));
                LazarilloStore.setTileEnabled(c, "bank", e.optBoolean("show_bank_tile", false));
                LazarilloStore.setTileEnabled(c, "whatsapp", e.optBoolean("show_whatsapp_tile", true));
            }
            LazarilloStore.setAutoSpeakerOnCall(c, e.optBoolean("auto_speakerphone", true));
            // Si el backend no tiene la migración 017: the defaults keep the phone working.
            LazarilloStore.setReturnHomeSettings(c,
                    e.optString("return_home_mode", LazarilloStore.RETURN_HOME_IMMEDIATE),
                    e.optInt("return_home_delay_min", 5),
                    e.optString("whatsapp_open_mode", "resume"));
            LazarilloStore.setCallFirewall(c,
                    e.optBoolean("block_unknown_callers", false),
                    parseTimestampMs(e.isNull("doctor_window_until") ? "" : e.optString("doctor_window_until", "")));
            // Si el backend no tiene la migración 018 los defaults dejan el móvil funcionando.
            LazarilloStore.setElderAlarmSettings(c,
                    e.optBoolean("allow_elder_alarms", true),
                    e.optInt("max_elder_alarms", 2));
            // Escalado de medicinas (027): flag de familia, apagado por
            // defecto. Sin la columna en la nube, optBoolean da false y el
            // escalado queda apagado (fail-closed).
            LazarilloStore.setMedEscalationEnabled(c,
                    e.optBoolean("med_escalation_enabled", false));

            // Volumen mínimo remoto (PR3, migración 026, tras flag en el
            // móvil): baja los mínimos de la familia y sube los avisos de
            // forzado encolados. Sin la 026 en la nube, PostgREST devuelve
            // error y httpJson da null: se conserva el último estado bueno
            // y el sync sigue (fail-closed, sin romper nada).
            pullVolumeSettings(c, base, key, eid);
            uploadVolumeNotices(c, base, key, elderId);

            // 4. Pull remote contacts. An empty answer keeps the phone's list while the cloud has
            //    never had any (a brand-new cloud must not wipe her phonebook); once it has, an
            //    empty answer means the family removed them all. Contacts waiting to upload stay.
            int contactCount = -1;
            String contactsRaw = httpJson(
                    base + "/rest/v1/elder_contacts?elder_id=eq." + eid + "&order=sort_order.asc,created_at.asc",
                    "GET", key, null, null);
            if (contactsRaw != null) {
                JSONArray arr = new JSONArray(contactsRaw);
                String elderKey = LazarilloStore.elderId(c);
                if (arr.length() > 0) LazarilloStore.setCloudContactsSeen(c, elderKey);
                if (arr.length() > 0 || LazarilloStore.cloudContactsSeen(c, elderKey)) {
                    List<LazarilloStore.ContactItem> list = new ArrayList<>();
                    Set<String> seen = new HashSet<>();
                    Set<String> fotosUsadas = new HashSet<>();
                    int[] fotoEstado = new int[]{0, 0}; // [descargas intentadas, fallos]
                    for (int i = 0; i < arr.length(); i++) {
                        JSONObject o = arr.getJSONObject(i);
                        seen.add(o.optString("id"));
                        String fotoPath = contactPhoto(c, base, elderKey,
                                o.isNull("photo_url") ? "" : o.optString("photo_url", ""),
                                fotosUsadas, fotoEstado);
                        list.add(new LazarilloStore.ContactItem(
                                o.optString("id"),
                                o.optString("name"),
                                o.optString("relation", "Familia"),
                                o.optString("phone"),
                                fotoPath,
                                CONTACT_COLORS[i % CONTACT_COLORS.length],
                                o.optBoolean("is_speed_dial", i < 3),
                                o.optBoolean("auto_answer", false)
                        ));
                    }
                    Set<String> pending = LazarilloStore.pendingUploads(c, "elder_contacts");
                    for (LazarilloStore.ContactItem local : LazarilloStore.contacts(c)) {
                        if (pending.contains(local.id) && !seen.contains(local.id)) list.add(local);
                    }
                    LazarilloStore.saveContacts(c, list);
                    contactCount = list.size();
                    // Fotos que ya no usa ningún contacto. Si alguna descarga falló no se limpia:
                    // la foto anterior de ese contacto sigue en disco hasta el próximo intento.
                    if (fotoEstado[1] == 0) cleanContactPhotos(c, fotosUsadas);
                }
            }

            // 5. Pull active reminders. The cloud list is the truth, empty included: a reminder
            //    deleted in LazarilloOS Familia (active=false) disappears here and its alarm is cancelled.
            //    Reminders still waiting to upload are kept.
            int reminderCount = -1;
            String remRaw = httpJson(
                    base + "/rest/v1/elder_reminders?elder_id=eq." + eid + "&active=eq.true&order=time_hm.asc",
                    "GET", key, null, null);
            if (remRaw != null) {
                reminderCount = applyReminderRows(c, elderId, new JSONArray(remRaw));
                if (reminderCount >= 0) ReminderScheduler.rescheduleAll(c);
            }

            // 6. Pull church/clinic quiet geofences
            int zoneCount = -1;
            String geoRaw = httpJson(
                    base + "/rest/v1/elder_geofences?elder_id=eq." + eid,
                    "GET", key, null, null);
            if (geoRaw != null) {
                JSONArray arr = new JSONArray(geoRaw);
                List<LazarilloStore.GeofenceZone> zones = new ArrayList<>();
                for (int i = 0; i < arr.length(); i++) {
                    JSONObject o = arr.getJSONObject(i);
                    zones.add(new LazarilloStore.GeofenceZone(
                            o.optString("name", "Iglesia"),
                            o.optString("kind", "church"),
                            o.optDouble("latitude", 0),
                            o.optDouble("longitude", 0),
                            (float) o.optDouble("radius_m", 90.0)
                    ));
                }
                LazarilloStore.saveGeofences(c, zones);
                zoneCount = zones.size();
            }

            // 7. Pull paradas de bus EMTUSA (mejora F, migración 012). La nube manda:
            //    las elige la familia en la app Familia; el móvil nunca las crea.
            int busCount = -1;
            String busRaw = httpJson(
                    base + "/rest/v1/elder_bus_stops?elder_id=eq." + eid + "&order=position.asc",
                    "GET", key, null, null);
            if (busRaw != null) {
                JSONArray arr = new JSONArray(busRaw);
                List<LazarilloStore.BusStop> stops = new ArrayList<>();
                for (int i = 0; i < arr.length(); i++) {
                    JSONObject o = arr.getJSONObject(i);
                    stops.add(new LazarilloStore.BusStop(
                            o.optInt("idparada", 0),
                            o.optString("descripcion", "Parada")));
                }
                LazarilloStore.saveBusStops(c, stops);
                busCount = stops.size();
            }
            // 8. Agenda del mayor (023, docs/AGENDA.md §6.2): después de
            //    lo demás y solo con el flag encendido en su móvil. Con el
            //    flag apagado no se descarga ni se sube nada de agenda.
            int agendaCount = syncAgenda(c, base, key, elderId, eid);
            c.sendBroadcast(new Intent(ACTION_SYNCED).setPackage(c.getPackageName()));
            return "sync ok: elder=" + elderId + " telemetry=" + (teleOk ? "sent" : "FAILED")
                    + " contacts=" + contactCount + " reminders=" + reminderCount + " places=" + zoneCount
                    + " bus=" + busCount + " agenda=" + agendaCount
                    + " alerts=" + alertsSent
                    + " acks=" + acksApplied
                    + " pendingUploads=" + (LazarilloStore.pendingUploads(c, "elder_contacts").size()
                    + LazarilloStore.pendingUploads(c, "elder_reminders").size()
                    + LazarilloStore.pendingUploads(c, LazarilloStore.PENDING_REMINDER_OFF).size());
        } catch (Exception e) {
            return "sync failed: " + e.getClass().getSimpleName() + ": " + e.getMessage();
        }
    }

    /** HTTP real o falso inyectado por tests; null = httpJson de verdad. */
    interface Http {
        String json(String url, String method, String apiKey, String jsonBody, String prefer) throws Exception;
    }
    private static volatile Http httpHook;
    static void setHttpHookForTests(Http h) { httpHook = h; }

    /**
     * Sube el log del motor de alertas (mejora 5) a public.elder_alert_messages (migración 006).
     * Drena la cola local simulada desde el último mensaje aceptado por la nube
     * (offset en LazarilloStore); ante un fallo HTTP se para y reintenta en el próximo
     * sync. La restricción unique (elder_id, alerta_id, accion, occurred_at) hace el
     * reintento idempotente. Nunca avisa a nadie: solo registra lo que el motor ya
     * encoló en la cola local SIMULADA, con su marca y sus etiquetas simbólicas.
     * Devuelve cuántos mensajes nuevos aceptó la nube en esta pasada.
     */
    public static int uploadAlertMessages(Context c) {
        String base = LazarilloStore.supabaseUrl(c);
        String key = LazarilloStore.supabaseAnonKey(c);
        String elderId = LazarilloStore.elderId(c);
        if (base.isEmpty() || key.isEmpty() || elderId.isEmpty()) return 0;
        // Copia consistente bajo el lock de AlertCenter: nunca iterar la
        // lista viva que el motor puede estar llenando desde SOS/servicio.
        java.util.List<org.lazarillo.os.alerts.AlertEngine.Message> outbox =
                org.lazarillo.os.alerts.AlertCenter.snapshotMessages(c);
        int offset = LazarilloStore.alertUploadOffset(c);
        // Tras un reinicio del proceso la cola en memoria empieza de cero: un offset
        // mayor que la cola pertenece a mensajes que ya no existen; se reinicia.
        if (offset > outbox.size()) {
            offset = 0;
            LazarilloStore.setAlertUploadOffset(c, 0);
        }
        int sent = 0;
        for (int i = offset; i < outbox.size(); i++) {
            org.lazarillo.os.alerts.AlertEngine.Message m = outbox.get(i);
            try {
                JSONObject body = new JSONObject();
                body.put("elder_id", elderId);
                body.put("alerta_id", m.alertaId);
                body.put("nivel", m.nivel);
                body.put("accion", m.accion);
                JSONArray dest = new JSONArray();
                for (String d : m.destinatarios) dest.put(d);
                body.put("destinatarios", dest);
                body.put("texto", m.texto);
                body.put("certeza", m.certeza);
                body.put("prioridad_csi", m.prioridadCsi);
                body.put("fall", m.fall);
                if (m.evidenciaOrigen != null) body.put("evidencia_origen", m.evidenciaOrigen);
                body.put("occurred_at", Instant.ofEpochSecond(m.t).toString());
                String url = base + "/rest/v1/elder_alert_messages?on_conflict=elder_id,alerta_id,accion,occurred_at";
                // ignore-duplicates: la tabla es append-only (sin grant de
                // update, 006/025); merge-duplicates exigiria UPDATE y el
                // reintento idempotente fallaria en un Supabase real.
                String resp = httpHook != null
                        ? httpHook.json(url, "POST", key, body.toString(), "resolution=ignore-duplicates,return=minimal")
                        : httpJson(url, "POST", key, body.toString(), "resolution=ignore-duplicates,return=minimal");
                if (resp == null) break;  // HTTP no-2xx: reintento en el próximo sync
                LazarilloStore.setAlertUploadOffset(c, i + 1);
                sent++;
            } catch (Exception e) {
                Log.w(TAG, "alert message upload failed, will retry: " + e.getMessage());
                break;
            }
        }
        return sent;
    }

    /**
     * Acuses de la familia (9 dic 2026): elder_alert_messages guarda
     * acknowledged_at y resolved_at. Al leerlos, el motor deja de escalar
     * (ack) o cierra la alerta (resolver). Idempotente: cada sync puede
     * releer las mismas filas sin efectos duplicados. Devuelve cuántas
     * alertas cambiaron. Sin nube configurada no llama a nadie.
     */
    static int pullAlertAcks(Context c) {
        String base = LazarilloStore.supabaseUrl(c);
        String key = LazarilloStore.supabaseAnonKey(c);
        String elderId = LazarilloStore.elderId(c);
        if (base.isEmpty() || key.isEmpty() || elderId.isEmpty()) return 0;
        try {
            String url = base + "/rest/v1/elder_alert_messages?elder_id=eq."
                    + enc(elderId)
                    + "&select=alerta_id,acknowledged_at,resolved_at"
                    + "&order=occurred_at.desc&limit=50";
            String raw = httpHook != null
                    ? httpHook.json(url, "GET", key, null, null)
                    : httpJson(url, "GET", key, null, null);
            if (raw == null) return 0;
            JSONArray arr = new JSONArray(raw);
            int applied = 0;
            for (int i = 0; i < arr.length(); i++) {
                JSONObject o = arr.getJSONObject(i);
                String alertaId = o.optString("alerta_id", "");
                if (alertaId.isEmpty()) continue;
                long ackT = o.isNull("acknowledged_at")
                        ? 0L : parseTimestampMs(o.optString("acknowledged_at", "")) / 1000L;
                long resolvedT = o.isNull("resolved_at")
                        ? 0L : parseTimestampMs(o.optString("resolved_at", "")) / 1000L;
                if (ackT > 0 && org.lazarillo.os.alerts.AlertCenter.ack(
                        c, alertaId, ackT, "familia-app")) applied++;
                if (resolvedT > 0 && org.lazarillo.os.alerts.AlertCenter.resolver(
                        c, alertaId, resolvedT, "familia-app")) applied++;
            }
            return applied;
        } catch (Exception e) {
            Log.w(TAG, "no se pudieron leer los acuses: " + e.getClass().getSimpleName());
            return 0;
        }
    }

    /**
     * Bus EMTUSA (mejora F): próximos buses de las paradas del mayor vía la Edge
     * Function emtusa-bus (el móvil no habla con EMTUSA ni guarda credenciales).
     * Devuelve el JSON de la función o null si la red falló (la UI enseña entonces
     * el último dato bueno con su hora). Llamar SIEMPRE desde un hilo de fondo.
     */
    public static String fetchBusArrivals(Context c) {
        String base = LazarilloStore.supabaseUrl(c);
        String key = LazarilloStore.supabaseAnonKey(c);
        String elderId = LazarilloStore.elderId(c);
        if (base.isEmpty() || key.isEmpty() || elderId.isEmpty()) return null;
        try {
            sessionBearer = SupabaseAuth.bearerToken(c);
        } catch (SupabaseAuth.AuthException e) {
            return null;
        }
        if (sessionBearer == null) return null; // post-004 la función exige sesión
        try {
            JSONObject body = new JSONObject();
            body.put("action", "arrivals");
            body.put("elder_id", elderId);
            String url = base + "/functions/v1/emtusa-bus";
            return httpHook != null
                    ? httpHook.json(url, "POST", key, body.toString(), null)
                    : httpJson(url, "POST", key, body.toString(), null);
        } catch (Exception e) {
            Log.w(TAG, "bus arrivals failed: " + e.getMessage());
            return null;
        }
    }

    /** La descarga y una confirmación local no pueden pisarse entre leer y guardar la lista. */
    static int applyReminderRows(Context c, String owner, JSONArray rows) throws Exception {
        synchronized (LazarilloStore.class) {
            if (!owner.equals(LazarilloStore.elderId(c))) return -1;
            Map<String, LazarilloStore.ReminderItem> local = new HashMap<>();
            for (LazarilloStore.ReminderItem r : LazarilloStore.reminders(c)) local.put(r.id, r);
            List<LazarilloStore.ReminderItem> list = new ArrayList<>();
            Set<String> seen = new HashSet<>();
            Set<String> removed = LazarilloStore.pendingUploads(c, LazarilloStore.PENDING_REMINDER_OFF);
            for (int i = 0; i < rows.length(); i++) {
                JSONObject o = rows.getJSONObject(i);
                if (!owner.equals(o.optString("elder_id", owner))) return -1;
                String id = o.optString("id");
                if (removed.contains(id)) continue;
                seen.add(id);
                LazarilloStore.ReminderItem mine = local.get(id);
                String time = o.optString("time_hm", "15:00");
                boolean fasting = o.optBoolean("is_fasting_alert", false);
                String confirmed = o.isNull("confirmed_date") ? "" : o.optString("confirmed_date", "");
                LazarilloStore.ReminderItem pulled = new LazarilloStore.ReminderItem(
                        id, time, o.optString("title", "Medicina"),
                        mine != null ? mine.boxPhotoPath : "", mine != null ? mine.voicePath : "",
                        fasting, confirmed, fasting ? fastingDay(o, time) : "",
                        o.isNull("kind") ? LazarilloStore.KIND_MEDICATION : o.optString("kind"),
                        o.isNull("created_by") ? "family" : o.optString("created_by"),
                        o.isNull("family_voice_audio_url") ? "" : o.optString("family_voice_audio_url"),
                        o.optInt("med_window_min", MedEscalation.DEFAULT_WINDOW_MIN));
                // No deshacer una confirmación pendiente, pero tampoco heredarla
                // tras editar la toma conservando el id. Solo puede variar la fecha.
                boolean keep = mine != null && mine.confirmedDate.compareTo(confirmed) > 0
                        && mine.sameReminder(pulled.withConfirmedDate(mine.confirmedDate));
                list.add(keep ? mine : pulled);
            }
            Set<String> pending = LazarilloStore.pendingUploads(c, "elder_reminders");
            for (LazarilloStore.ReminderItem r : local.values()) {
                if (pending.contains(r.id) && !seen.contains(r.id)) list.add(r);
            }
            LazarilloStore.saveReminders(c, list);
            return list.size();
        }
    }

    /** El hilo no recalcula la fecha ni adopta al usuario que haya iniciado sesión después. */
    static String confirmationPath(Context c, LazarilloStore.ReminderItem confirmed, String owner) {
        if (owner == null || owner.isEmpty() || !owner.equals(LazarilloStore.elderId(c))
                || confirmed == null || confirmed.id == null || confirmed.id.isEmpty()
                || "demo".equals(confirmed.id) || confirmed.confirmedDate == null
                || !confirmed.confirmedDate.matches("[0-9]{4}-[0-9]{2}-[0-9]{2}")) return null;
        int matches = 0;
        for (LazarilloStore.ReminderItem item : LazarilloStore.reminders(c)) {
            if (!item.id.equals(confirmed.id)) continue;
            if (++matches > 1 || !item.sameReminder(confirmed)) return null;
        }
        if (matches != 1) return null;
        return "/rest/v1/elder_reminders?id=eq." + enc(confirmed.id)
                + "&elder_id=eq." + enc(owner) + "&time_hm=eq." + enc(confirmed.timeHm)
                + "&active=eq.true&kind=eq." + enc(confirmed.kind)
                + "&created_by=eq." + enc(confirmed.createdBy)
                + "&is_fasting_alert=eq." + confirmed.fastingAlert
                + (confirmed.isOneDayOnly() ? "&fasting_date=eq." + enc(confirmed.dateIso) : "");
    }

    static void reportReminderConfirmed(Context c, LazarilloStore.ReminderItem confirmed, String owner) {
        String base = LazarilloStore.supabaseUrl(c);
        String key = LazarilloStore.supabaseAnonKey(c);
        if (base.isEmpty() || key.isEmpty() || confirmationPath(c, confirmed, owner) == null) return;
        try {
            sessionBearer = SupabaseAuth.bearerToken(c);
            sendConfirmation(c, confirmed, owner, base, key, FamilySyncClient::httpJson);
        } catch (Exception ignored) {}
    }

    static void sendConfirmation(Context c, LazarilloStore.ReminderItem confirmed, String owner,
                                 String base, String key, Http http) throws Exception {
        String path = confirmationPath(c, confirmed, owner);
        if (path == null) return;
        // confirmed_date es TEXT NOT NULL: '' sin confirmar, o una fecha ISO.
        // La comparación se aplica en el PATCH, no solo en la lectura previa.
        String date = enc(confirmed.confirmedDate);
        String url = base + path + "&confirmed_date=lt." + date;
        // El título puede revelar información privada: se compara en memoria,
        // nunca como parámetro de la URL. Sin revisión en la tabla no es un CAS
        // para una edición del título entre el GET y el PATCH.
        String raw = http.json(url + "&select=title", "GET", key, null, null);
        if (raw == null) return;
        JSONArray rows = new JSONArray(raw);
        if (rows.length() != 1 || !confirmed.title.equals(rows.getJSONObject(0).optString("title"))
                || !path.equals(confirmationPath(c, confirmed, owner))) return;
        JSONObject body = new JSONObject().put("confirmed_date", confirmed.confirmedDate);
        boolean alarm = confirmed.isAlarm();
        String updated = http.json(url + (alarm ? "&select=id" : ""), "PATCH", key, body.toString(),
                alarm ? "return=representation" : "return=minimal");
        if (!alarm || updated == null) return;
        // confirmed_at es opcional: solo tras actualizar esa fila, y nunca
        // cambiar la hora de otra fecha ni volver a escribir confirmed_date.
        JSONArray changed = new JSONArray(updated);
        if (changed.length() != 1 || !confirmed.id.equals(changed.getJSONObject(0).optString("id"))
                || !path.equals(confirmationPath(c, confirmed, owner))) return;
        JSONObject stopped = new JSONObject().put("confirmed_at", nowIsoUtc());
        http.json(base + path + "&confirmed_date=eq." + date, "PATCH", key, stopped.toString(),
                "return=minimal");
    }

    /** Switches off (active=false) in the cloud the reminders she removed on the phone. */
    private static void switchOffRemovedReminders(Context c) {
        String base = LazarilloStore.supabaseUrl(c);
        String key = LazarilloStore.supabaseAnonKey(c);
        Set<String> pending = LazarilloStore.pendingUploads(c, LazarilloStore.PENDING_REMINDER_OFF);
        if (base.isEmpty() || key.isEmpty() || pending.isEmpty()) return;
        for (String id : pending) {
            try {
                if (httpJson(base + "/rest/v1/elder_reminders?id=eq." + enc(id), "PATCH", key,
                        "{\"active\":false}", "return=minimal") != null) {
                    LazarilloStore.setPendingUpload(c, LazarilloStore.PENDING_REMINDER_OFF, id, false);
                }
            } catch (Exception e) {
                Log.w(TAG, "reminder switch-off failed, will retry: " + e.getMessage());
            }
        }
    }

    /**
     * Mínimos de volumen de la familia (elder_volume_settings, 026): el
     * device de este mayor los lee por RLS; una fila bajo el suelo de
     * emergencia se rechaza entera y se conserva el último estado bueno.
     * Si son nuevos quedan pendientes de aplicar exactos una vez (el
     * servicio los aplica fuera de silencio temporal).
     */
    private static void pullVolumeSettings(Context c, String base, String key, String eid) {
        try {
            String raw = httpJson(base + "/rest/v1/elder_volume_settings?elder_id=eq." + eid
                    + "&select=ring_pct,call_pct,media_pct,updated_at", "GET", key, null, null);
            if (raw == null) return; // sin migración 026 o sin red: último estado bueno
            JSONArray rows = new JSONArray(raw);
            if (rows.length() == 0) return; // la familia nunca fijó mínimos: 100/100/100
            JSONObject r = rows.getJSONObject(0);
            long updatedAtMs = parseTimestampMs(r.optString("updated_at", ""));
            RemoteVolume.Row row = RemoteVolume.fromRow(
                    r.optInt("ring_pct", -1), r.optInt("call_pct", -1),
                    r.optInt("media_pct", -1), updatedAtMs, LazarilloStore.volumeUpdatedAtMs(c));
            if (row.levels == null) {
                Log.w(TAG, "volume settings rejected: " + row.error);
                return;
            }
            if (LazarilloStore.setVolumeLevelsIfNewer(c, row.levels, updatedAtMs)) {
                LazarilloCoreService.enforceSafeState(c, "remote_volume");
            }
        } catch (Exception ex) {
            Log.w(TAG, "volume settings pull failed: " + ex.getMessage());
        }
    }

    /**
     * Avisos de volumen encolados (forzado a la baja) a
     * elder_volume_notices (026): upsert por (elder, kind, grupo, día), un
     * aviso por grupo y día con contador. Lo que la nube acepta sale de la
     * cola; lo demás se reintenta en el próximo sync (offline-safe).
     */
    private static void uploadVolumeNotices(Context c, String base, String key, String elderId) {
        String queue = LazarilloStore.pendingVolumeNotices(c);
        if (queue.isEmpty()) return;
        for (String entry : queue.split(";")) {
            if (entry.isEmpty()) continue;
            String[] f = entry.split("\\|", -1);
            if (f.length != 5) {
                LazarilloStore.clearVolumeNotice(c, entry); // entrada corrupta: no bloquear la cola
                continue;
            }
            try {
                JSONObject body = new JSONObject();
                body.put("elder_id", elderId);
                body.put("kind", f[0]);
                body.put("grp", f[1]);
                body.put("day", f[2]);
                body.put("count", Integer.parseInt(f[3]));
                body.put("detail", f[4]);
                body.put("updated_at", nowIsoUtc());
                String resp = httpJson(base
                                + "/rest/v1/elder_volume_notices?on_conflict=elder_id,kind,grp,day",
                        "POST", key, body.toString(),
                        "resolution=merge-duplicates,return=minimal");
                if (resp != null) LazarilloStore.clearVolumeNotice(c, entry);
            } catch (Exception ex) {
                Log.w(TAG, "volume notice upload failed: " + ex.getMessage());
                return; // reintento en el próximo sync, sin perder la cola
            }
        }
    }

    private static void uploadPendingContacts(Context c) {
        String base = LazarilloStore.supabaseUrl(c);
        String key = LazarilloStore.supabaseAnonKey(c);
        String elderId = LazarilloStore.elderId(c);
        Set<String> pending = LazarilloStore.pendingUploads(c, "elder_contacts");
        if (base.isEmpty() || key.isEmpty() || elderId.isEmpty() || pending.isEmpty()) return;
        List<LazarilloStore.ContactItem> all = LazarilloStore.contacts(c);
        for (LazarilloStore.ContactItem it : all) {
            if (!pending.contains(it.id)) continue;
            try {
                JSONObject body = new JSONObject();
                body.put("id", it.id);
                body.put("elder_id", elderId);
                body.put("name", it.name);
                body.put("phone", it.phone);
                body.put("relation", it.relation);
                body.put("is_speed_dial", it.speedDial);
                body.put("auto_answer", it.autoAnswer);
                body.put("sort_order", nextContactSortOrder(base, key, elderId, all.indexOf(it)));
                if (httpJson(base + "/rest/v1/elder_contacts?on_conflict=id", "POST", key, body.toString(),
                        "resolution=merge-duplicates,return=minimal") != null) {
                    LazarilloStore.setPendingUpload(c, "elder_contacts", it.id, false);
                }
            } catch (Exception e) {
                Log.w(TAG, "contact upload failed, will retry: " + e.getMessage());
            }
        }
        // A pending id whose contact no longer exists locally has nothing left to send.
        Set<String> ids = new HashSet<>();
        for (LazarilloStore.ContactItem it : all) ids.add(it.id);
        for (String id : pending) if (!ids.contains(id)) LazarilloStore.setPendingUpload(c, "elder_contacts", id, false);
    }

    private static void uploadPendingReminders(Context c) {
        String base = LazarilloStore.supabaseUrl(c);
        String key = LazarilloStore.supabaseAnonKey(c);
        String elderId = LazarilloStore.elderId(c);
        Set<String> pending = LazarilloStore.pendingUploads(c, "elder_reminders");
        if (base.isEmpty() || key.isEmpty() || elderId.isEmpty() || pending.isEmpty()) return;
        Set<String> ids = new HashSet<>();
        for (LazarilloStore.ReminderItem r : LazarilloStore.reminders(c)) {
            ids.add(r.id);
            if (!pending.contains(r.id)) continue;
            try {
                JSONObject body = new JSONObject();
                body.put("id", r.id);
                body.put("elder_id", elderId);
                body.put("time_hm", r.timeHm);
                body.put("title", r.title);
                body.put("is_fasting_alert", r.fastingAlert);
                body.put("confirmed_date", r.confirmedDate);
                body.put("active", true);
                if (r.isOneDayOnly()) body.put("fasting_date", r.dateIso);
                // Only alarms send the 005 columns, so medicines still upload to an older backend.
                // An alarm waits here (and rings anyway) until the cloud has them.
                if (r.isAlarm()) {
                    body.put("kind", r.kind);
                    body.put("created_by", r.createdBy);
                }
                // Ventana 30/60/120 (027): viaja siempre en medicinas (un
                // upsert que la omite no resetearía un 120 anterior a 60).
                if (!r.isAlarm() && !r.fastingAlert) {
                    body.put("med_window_min", r.medWindowMin);
                }
                if (httpJson(base + "/rest/v1/elder_reminders?on_conflict=id", "POST", key, body.toString(),
                        "resolution=merge-duplicates,return=minimal") != null) {
                    LazarilloStore.setPendingUpload(c, "elder_reminders", r.id, false);
                }
            } catch (Exception e) {
                Log.w(TAG, "reminder upload failed, will retry: " + e.getMessage());
            }
        }
        for (String id : pending) if (!ids.contains(id)) LazarilloStore.setPendingUpload(c, "elder_reminders", id, false);
    }

    // ---- Agenda del mayor (migración 023, docs/AGENDA.md §6) -----------------------------

    /**
     * Baja las citas activas de su mayor y sube acks/refusals encolados.
     * Solo con el flag de agenda encendido en su móvil (apagado por
     * defecto): con el flag apagado devuelve -1 sin tocar la red.
     * Sin la 023 en la nube (404) o con cualquier error se queda con lo
     * que tenía: nunca se borra una cita por una descarga fallida.
     */
    private static int syncAgenda(Context c, String base, String key,
                                  String elderId, String eid) {
        if (!AgendaStore.enabled(c)) return -1;
        AgendaStore.bindElder(c, elderId);
        try {
            String raw = httpJson(base + "/rest/v1/elder_events"
                            + "?select=id,title,place,event_date,event_time,repeat,"
                            + "remind_day_before,remind_same_day,lead_minutes,"
                            + "schedule_changed_at,version_at"
                            + "&elder_id=eq." + eid + "&active=is.true"
                            + "&order=event_date.asc,id.asc&limit=301",
                    "GET", key, null, null);
            if (raw == null) {
                // Sin la 023 o sin red: conserva lo local y reintenta en
                // el próximo sync; los acks encolados tampoco se pierden.
                uploadAgendaQueues(c, base, key);
                return AgendaStore.events(c).size();
            }
            JSONArray arr = new JSONArray(raw);
            boolean complete = arr.length() < 301;
            Map<String, AgendaRules.Event> previous = new HashMap<>();
            for (AgendaRules.Event e : AgendaStore.events(c)) previous.put(e.id, e);
            List<AgendaRules.Event> accepted = new ArrayList<>();
            Set<String> seenIds = new HashSet<>();
            for (int i = 0; i < arr.length(); i++) {
                AgendaRules.Event e = AgendaStore.fromJson(arr.getJSONObject(i));
                if (e == null || e.id.isEmpty()) continue;
                seenIds.add(e.id);
                if (AgendaRules.rowProblem(e, elderId) != null) {
                    AgendaStore.queueRefusal(c, e.id, e.versionAt, "invalid");
                    AgendaRules.Event kept = previous.get(e.id);
                    if (kept != null) accepted.add(kept);
                    continue;
                }
                long deletedAt = AgendaStore.deletedVersion(c, e.id);
                long seenAt = Math.max(AgendaStore.seenVersion(c, e.id),
                        previous.containsKey(e.id) ? previous.get(e.id).versionAt : 0L);
                if (deletedAt > 0 && e.versionAt <= deletedAt) {
                    AgendaStore.queueRefusal(c, e.id, e.versionAt, "deleted");
                    continue;
                }
                if (e.versionAt < seenAt) {
                    AgendaStore.queueRefusal(c, e.id, e.versionAt, "older");
                    AgendaRules.Event kept = previous.get(e.id);
                    if (kept != null) accepted.add(kept);
                    continue;
                }
                accepted.add(e);
                AgendaStore.rememberVersion(c, e.id, e.versionAt, false);
                // Aceptada una que antes rechazó y aún está en cola:
                // refusal limpio con version_at = 0 para la familia (§6.4).
                JSONArray queued = AgendaStore.refusalQueue(c);
                for (int q = 0; q < queued.length(); q++) {
                    JSONObject r = queued.optJSONObject(q);
                    if (r != null && e.id.equals(r.optString("event_id", ""))
                            && r.optLong("version_at", 0L) != 0L) {
                        AgendaStore.queueRefusal(c, e.id, 0L, "invalid");
                        break;
                    }
                }
            }
            if (complete) {
                // Ausente en una descarga completa = borrada por la
                // familia: sale de su móvil y su versión queda recordada
                // para que una copia vieja no resucite (§6.3).
                for (AgendaRules.Event old : previous.values()) {
                    if (!seenIds.contains(old.id)) {
                        AgendaStore.rememberVersion(c, old.id, old.versionAt, true);
                    }
                }
            } else {
                // 301 filas: respuesta incompleta, ninguna ausencia
                // cuenta; se conservan las locales no vistas (§6.2).
                for (AgendaRules.Event old : previous.values()) {
                    if (!seenIds.contains(old.id)) accepted.add(old);
                }
            }
            AgendaStore.saveEvents(c, accepted);
            uploadAgendaQueues(c, base, key);
            AgendaScheduler.reschedule(c);
            return accepted.size();
        } catch (Exception e) {
            Log.w(TAG, "agenda sync failed, keeping local: " + e.getMessage());
            return AgendaStore.events(c).size();
        }
    }

    /**
     * Sube acks y refusals encolados (§6.4): lote primero y, si el lote
     * falla, fila a fila. Una fila sale de la cola solo con 2xx; sin red
     * o con error todo se queda para el próximo sync. La confirmación
     * sin cobertura se sube al volver la red, una sola vez por cita+día.
     */
    private static void uploadAgendaQueues(Context c, String base, String key) {
        try {
            JSONArray acks = AgendaStore.ackQueue(c);
            if (acks.length() > 0) {
                String url = base + "/rest/v1/elder_event_acks"
                        + "?on_conflict=event_id,occurrence_date";
                String resp = httpJson(url, "POST", key, acks.toString(),
                        "resolution=merge-duplicates,return=minimal");
                if (resp != null) {
                    Set<String> sent = new HashSet<>();
                    for (int i = 0; i < acks.length(); i++) {
                        JSONObject o = acks.optJSONObject(i);
                        if (o != null) {
                            sent.add(o.optString("event_id", "") + "|"
                                    + o.optString("occurrence_date", ""));
                        }
                    }
                    AgendaStore.clearQueuedAcks(c, sent);
                } else if (acks.length() > 1) {
                    Set<String> sent = new HashSet<>();
                    for (int i = 0; i < acks.length(); i++) {
                        JSONObject o = acks.optJSONObject(i);
                        if (o == null) continue;
                        JSONArray one = new JSONArray().put(o);
                        if (httpJson(url, "POST", key, one.toString(),
                                "resolution=merge-duplicates,return=minimal") != null) {
                            sent.add(o.optString("event_id", "") + "|"
                                    + o.optString("occurrence_date", ""));
                        }
                    }
                    AgendaStore.clearQueuedAcks(c, sent);
                }
            }
            JSONArray refusals = AgendaStore.refusalQueue(c);
            if (refusals.length() > 0) {
                String url = base + "/rest/v1/elder_event_refusals?on_conflict=event_id";
                String resp = httpJson(url, "POST", key, refusals.toString(),
                        "resolution=merge-duplicates,return=minimal");
                if (resp != null) {
                    Set<String> sent = new HashSet<>();
                    for (int i = 0; i < refusals.length(); i++) {
                        JSONObject o = refusals.optJSONObject(i);
                        if (o != null) sent.add(o.optString("event_id", ""));
                    }
                    AgendaStore.clearQueuedRefusals(c, sent);
                } else if (refusals.length() > 1) {
                    Set<String> sent = new HashSet<>();
                    for (int i = 0; i < refusals.length(); i++) {
                        JSONObject o = refusals.optJSONObject(i);
                        if (o == null) continue;
                        JSONArray one = new JSONArray().put(o);
                        if (httpJson(url, "POST", key, one.toString(),
                                "resolution=merge-duplicates,return=minimal") != null) {
                            sent.add(o.optString("event_id", ""));
                        }
                    }
                    AgendaStore.clearQueuedRefusals(c, sent);
                }
            }
        } catch (Exception e) {
            Log.w(TAG, "agenda upload failed, will retry: " + e.getMessage());
        }
    }

    // ---- Avisos caducados: historial de 7 días para la familia (migración 019) -----------------

    private static final String EXPIRED_NOTICES_PATH = "/rest/v1/elder_expired_notices?on_conflict=elder_id,id";

    /**
     * Sube los avisos que salieron de sus pantallas en los últimos 7 días (D27), cada uno una
     * sola vez. Solo se comparte el nombre si sigue en sus contactos. Nunca se suben el texto
     * del SMS ni su número.
     */
    private static void uploadExpiredNotices(Context c, String base, String key, String elderId) {
        if (sessionBearer == null || !base.equals(LazarilloStore.supabaseUrl(c))
                || !elderId.equals(LazarilloStore.elderId(c))) return;
        NoticeCenter.expirePendingNotices(c); // caduca pendientes incluso si Inicio no está abierto
        List<NoticeCenter.NoticeItem> history = NoticeCenter.expiredHistory(c);
        if (history.isEmpty()) return;
        Set<String> sent = NoticeCenter.noticesUploaded(c);
        Set<String> current = new HashSet<>();
        for (NoticeCenter.NoticeItem it : history) current.add(it.id);
        sent.retainAll(current); // olvida ids que ya no están en el historial local
        for (NoticeCenter.NoticeItem it : history) {
            if (!base.equals(LazarilloStore.supabaseUrl(c)) || !elderId.equals(LazarilloStore.elderId(c))) return;
            if (sent.contains(it.id) || it.expiredAtMs <= 0) continue;
            try {
                boolean known = it.known
                        && LazarilloStore.findContactByNumber(c, it.phone) != null;
                JSONObject o = new JSONObject();
                o.put("elder_id", elderId);
                o.put("id", it.id);
                o.put("kind", it.isMissedCall() ? "call" : "sms");
                String label = known ? NoticeCenter.senderLabel(c, it) : "número desconocido";
                int length = label.codePointCount(0, label.length());
                o.put("sender", label.substring(0, label.offsetByCodePoints(0, Math.min(60, length))));
                o.put("known", known);
                o.put("call_count", Math.max(1, Math.min(99, it.count)));
                o.put("happened_at", Instant.ofEpochMilli(
                        Math.min(it.timestampMs, it.expiredAtMs)).toString());
                o.put("seen_at", it.seenAtMs > 0
                        ? Instant.ofEpochMilli(it.seenAtMs).toString() : JSONObject.NULL);
                o.put("expired_at", Instant.ofEpochMilli(it.expiredAtMs).toString());
                if (httpJson(base + EXPIRED_NOTICES_PATH, "POST", key, o.toString(),
                        "resolution=merge-duplicates,return=minimal") != null) {
                    sent.add(it.id);
                }
            } catch (Exception e) {
                Log.w(TAG, "aviso caducado no subido, se reintenta: " + e.getMessage());
            }
        }
        if (base.equals(LazarilloStore.supabaseUrl(c)) && elderId.equals(LazarilloStore.elderId(c))) {
            NoticeCenter.setNoticesUploaded(c, sent);
        }
    }

    /** Puts a contact added on the phone after the family's own list instead of at sort_order 0. */
    private static int nextContactSortOrder(String base, String key, String elderId, int localIndex) {
        try {
            String raw = httpJson(base + "/rest/v1/elder_contacts?elder_id=eq." + enc(elderId)
                    + "&select=sort_order&order=sort_order.desc&limit=1", "GET", key, null, null);
            if (raw != null) {
                JSONArray arr = new JSONArray(raw);
                return arr.length() == 0 ? 1 : arr.getJSONObject(0).optInt("sort_order", 0) + 1;
            }
        } catch (Exception ignored) {}
        return Math.max(1, localIndex + 1);
    }

    /**
     * The single day a fasting alert is for: fasting_date when the family set it, otherwise the
     * first time_hm after the reminder was created (created at 20:00 for 08:00 = tomorrow).
     */
    static String fastingDay(JSONObject o, String timeHm) {
        String explicit = o.isNull("fasting_date") ? "" : o.optString("fasting_date", "");
        if (explicit.length() >= 10) return explicit.substring(0, 10);
        long created = parseTimestampMs(o.isNull("created_at") ? "" : o.optString("created_at", ""));
        if (created <= 0) created = System.currentTimeMillis();
        LocalDateTime createdLocal = LocalDateTime.ofInstant(Instant.ofEpochMilli(created), ZoneId.systemDefault());
        LocalTime at;
        try {
            String[] p = timeHm.trim().split(":");
            at = LocalTime.of(Integer.parseInt(p[0]), Integer.parseInt(p[1]));
        } catch (RuntimeException e) {
            at = LocalTime.of(8, 0);
        }
        LocalDate day = createdLocal.toLocalTime().isBefore(at)
                ? createdLocal.toLocalDate() : createdLocal.toLocalDate().plusDays(1);
        return day.toString();
    }

    /** PostgREST timestamptz ("2026-12-07T18:41:19.52+00:00") to epoch ms; 0 when empty or invalid. */
    static long parseTimestampMs(String ts) {
        if (ts == null || ts.isEmpty()) return 0L;
        try {
            return OffsetDateTime.parse(ts).toInstant().toEpochMilli();
        } catch (DateTimeParseException e) {
            try {
                return OffsetDateTime.parse(ts.replace(' ', 'T')).toInstant().toEpochMilli();
            } catch (DateTimeParseException e2) {
                Log.w(TAG, "unreadable timestamp: " + ts);
                return 0L;
            }
        }
    }

    private static String nowIsoUtc() {
        return Instant.now().toString();
    }

    private static String enc(String v) {
        try {
            return URLEncoder.encode(v, "UTF-8");
        } catch (java.io.UnsupportedEncodingException e) {
            return v;
        }
    }

    // ---- Fotos de contactos editadas a distancia (mejora G, migración 013) ----

    private static final int MAX_PHOTO_DOWNLOADS_PER_SYNC = 6;

    private static java.io.File photosDir(Context c) {
        return new java.io.File(c.getFilesDir(), "contact-photos");
    }

    /**
     * Ruta local de la foto de un contacto, o "" (iniciales). Solo descarga rutas válidas de la
     * carpeta del propio mayor y nunca más de 6 por sincronización. Cualquier fallo es "sin foto".
     * estado = {descargas intentadas, fallos}.
     */
    private static String contactPhoto(Context c, String base, String elderId, String photoUrl,
                                       Set<String> usadas, int[] estado) {
        if (!PhotoCore.rutaValida(elderId, photoUrl)) return "";
        java.io.File dir = photosDir(c);
        java.io.File f = PhotoCore.ficheroLocal(dir, photoUrl);
        if (f.isFile()) {
            usadas.add(f.getName());
            return f.getAbsolutePath();
        }
        if (estado[0] >= MAX_PHOTO_DOWNLOADS_PER_SYNC) {
            estado[1]++; // pendiente para la próxima sincronización
            return "";
        }
        estado[0]++;
        byte[] bytes = downloadPhoto(PhotoCore.urlDescarga(base, photoUrl), LazarilloStore.supabaseAnonKey(c));
        if (!PhotoCore.esImagen(bytes)) {
            estado[1]++;
            return "";
        }
        try {
            if (!dir.isDirectory() && !dir.mkdirs()) { estado[1]++; return ""; }
            java.io.File tmp = new java.io.File(dir, f.getName() + ".tmp");
            try (java.io.FileOutputStream os = new java.io.FileOutputStream(tmp)) {
                os.write(bytes);
            }
            if (!tmp.renameTo(f)) { tmp.delete(); estado[1]++; return ""; }
            usadas.add(f.getName());
            return f.getAbsolutePath();
        } catch (java.io.IOException e) {
            estado[1]++;
            return "";
        }
    }

    private static void cleanContactPhotos(Context c, Set<String> usadas) {
        java.io.File dir = photosDir(c);
        for (String name : PhotoCore.huerfanas(dir.list(), usadas)) {
            new java.io.File(dir, name).delete();
        }
    }

    /** GET binario con la sesión del dispositivo (el bucket es privado). null si falla o pesa de más. */
    private static byte[] downloadPhoto(String urlStr, String apiKey) {
        if (sessionBearer == null) return null;
        try {
            HttpURLConnection conn = (HttpURLConnection) new URL(urlStr).openConnection();
            conn.setConnectTimeout(8000);
            conn.setReadTimeout(18000);
            conn.setRequestMethod("GET");
            conn.setRequestProperty("apikey", apiKey);
            conn.setRequestProperty("Authorization", "Bearer " + sessionBearer);
            int code = conn.getResponseCode();
            if (code < 200 || code >= 300) {
                Log.w(TAG, "GET photo -> HTTP " + code);
                return null;
            }
            try (InputStream is = conn.getInputStream()) {
                java.io.ByteArrayOutputStream bo = new java.io.ByteArrayOutputStream();
                byte[] buf = new byte[8192];
                int n;
                while ((n = is.read(buf)) > 0) {
                    bo.write(buf, 0, n);
                    if (bo.size() > PhotoCore.MAX_BYTES) return null;
                }
                return bo.toByteArray();
            }
        } catch (Exception e) {
            Log.w(TAG, "photo download failed: " + e.getClass().getSimpleName());
            return null;
        }
    }

    private static String httpJson(String urlStr, String method, String apiKey, String jsonBody, String prefer)
            throws Exception {
        HttpURLConnection conn = (HttpURLConnection) new URL(urlStr).openConnection();
        conn.setConnectTimeout(8000);
        conn.setReadTimeout(18000);
        conn.setRequestMethod(method);
        conn.setRequestProperty("apikey", apiKey);
        // Mejora 2b: with a device session the access token is the bearer. Without one,
        // legacy anon JWTs go in both headers; new publishable keys in apikey only.
        if (sessionBearer != null) {
            conn.setRequestProperty("Authorization", "Bearer " + sessionBearer);
        } else if (apiKey.startsWith("eyJ")) {
            conn.setRequestProperty("Authorization", "Bearer " + apiKey);
        }
        conn.setRequestProperty("Content-Type", "application/json");
        if (prefer != null) conn.setRequestProperty("Prefer", prefer);

        if (jsonBody != null) {
            conn.setDoOutput(true);
            try (OutputStream os = conn.getOutputStream()) {
                os.write(jsonBody.getBytes(StandardCharsets.UTF_8));
            }
        }
        int code = conn.getResponseCode();
        if (code < 200 || code >= 300) {
            // Log the table path only: never the key, the host or the filter values.
            String path = new URL(urlStr).getPath();
            Log.w(TAG, method + " " + path + " -> HTTP " + code);
        }
        InputStream is = (code >= 200 && code < 300) ? conn.getInputStream() : conn.getErrorStream();
        if (is == null) return null;
        StringBuilder sb = new StringBuilder();
        try (BufferedReader br = new BufferedReader(new InputStreamReader(is, StandardCharsets.UTF_8))) {
            String line;
            while ((line = br.readLine()) != null) sb.append(line);
        }
        return (code >= 200 && code < 300) ? sb.toString() : null;
    }
}
