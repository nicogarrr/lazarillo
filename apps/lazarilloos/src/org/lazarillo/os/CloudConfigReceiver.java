package org.lazarillo.os;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

/**
 * Connects the phone to the family's Supabase project over USB, without typing anything on it:
 *
 *   adb shell am broadcast -n org.lazarillo.os/.CloudConfigReceiver \
 *       -a org.lazarillo.os.SET_CLOUD --es url https://xxxx.supabase.co \
 *       --es key <anon key> --es elder_id carmen-a1b2c3 --es elder_name Carmen \
 *       --es email <device user email> --es password <device user password>
 *
 * Since migration 004 the anon key alone reads and writes nothing, so provisioning
 * also carries the phone's 'device' user (Supabase Auth email + password). Both come
 * together or not at all: without them the phone stays in legacy mode (pre-004 cloud).
 *
 * Since 9 dic 2026 the receiver also accepts a PIN-only broadcast (what
 * provision_phone.sh sends even when the phone has no cloud configured): the
 * cloud fields are required ONLY when the broadcast actually carries cloud
 * configuration. Optional extras (band_mac, alert_webhook_url,
 * alert_webhook_token, alert_ntfy_topic) travel the same way.
 *
 * The manifest protects it with android.permission.DUMP, which the ADB shell holds and normal
 * apps cannot get, so no other app on the phone can point it at another server.
 * scripts/connect_cloud.sh sends it with the values from .env (never committed).
 */
public final class CloudConfigReceiver extends BroadcastReceiver {
    public static final String ACTION_SET = "org.lazarillo.os.SET_CLOUD";
    public static final String ACTION_CLEAR = "org.lazarillo.os.CLEAR_CLOUD";
    private static final String TAG = "LazarilloSync";
    /** MAC BLE con separadores ':' (se acepta también minúscula). */
    private static final String MAC_REGEX = "([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}";
    /** Tema ntfy: caracteres seguros, sin barras ni espacios. */
    private static final String NTFY_REGEX = "[A-Za-z0-9_-]{1,64}";

    @Override
    public void onReceive(Context context, Intent intent) {
        String action = intent == null ? null : intent.getAction();
        if (ACTION_CLEAR.equals(action)) {
            LazarilloStore.setSupabaseConfig(context, "", "");
            LazarilloStore.setDeviceCredentials(context, "", "");
            Log.i(TAG, "cloud config cleared over ADB");
            setResultCode(1);
            setResultData("cleared");
            return;
        }
        if (!ACTION_SET.equals(action)) return;

        String url = intent.getStringExtra("url");
        String key = intent.getStringExtra("key");
        String elderId = intent.getStringExtra("elder_id");
        String elderName = intent.getStringExtra("elder_name");
        String familyPin = intent.getStringExtra("family_pin");
        String email = intent.getStringExtra("email");
        String password = intent.getStringExtra("password");
        String bandMac = intent.getStringExtra("band_mac");
        String webhookUrl = intent.getStringExtra("alert_webhook_url");
        String webhookToken = intent.getStringExtra("alert_webhook_token");
        String ntfyTopic = intent.getStringExtra("alert_ntfy_topic");

        boolean hasEmail = email != null && !email.trim().isEmpty();
        boolean hasPassword = password != null && !password.isEmpty();
        // Configuración de nube = cualquiera de sus campos presente. Un
        // broadcast SOLO-PIN (provision_phone.sh) no trae ninguno y no debe
        // exigirlos: antes se rechazaba y el PIN nunca se guardaba offline.
        boolean hasCloud = url != null || key != null || elderId != null || elderName != null
                || email != null || password != null;
        boolean hasAnything = hasCloud || familyPin != null || bandMac != null
                || webhookUrl != null || webhookToken != null || ntfyTopic != null;

        String problem = null;
        if (!hasAnything) {
            problem = "nothing to configure";
        } else if (familyPin != null && !familyPin.trim().isEmpty()
                && !FamilyPinCore.validPin(familyPin.trim())) {
            // A1: PIN del panel, 4-8 dígitos (misma longitud que FamilyPinCore).
            problem = "family_pin invalid (4-8 digits)";
        } else if (bandMac != null && !bandMac.trim().isEmpty()
                && !bandMac.trim().matches(MAC_REGEX)) {
            problem = "band_mac invalid (AA:BB:CC:DD:EE:FF)";
        } else if (webhookUrl != null && !webhookUrl.trim().isEmpty()
                && !webhookUrl.trim().startsWith("https://")) {
            problem = "alert_webhook_url must start with https://";
        } else if (ntfyTopic != null && !ntfyTopic.trim().isEmpty()
                && !ntfyTopic.trim().matches(NTFY_REGEX)) {
            problem = "alert_ntfy_topic invalid (letters, digits, _ or -)";
        } else if (hasCloud) {
            if (url == null || !url.trim().startsWith("https://")) {
                problem = "url must start with https://";
            } else if (key == null || key.trim().length() < 20) {
                problem = "key missing or too short";
            } else if (elderId == null || !elderId.trim().matches("[a-z0-9_-]{1,40}")) {
                problem = "elder_id missing or invalid";
            // A2 (9 dic): el nombre viaja en el provisionado; sin él el móvil
            // decía "Lazarillo" hasta la primera sincronización.
            } else if (elderName == null || elderName.trim().length() < 2
                    || elderName.trim().length() > 60) {
                problem = "elder_name missing or invalid (2-60 chars)";
            } else if (hasEmail != hasPassword) {
                problem = "email and password must come together";
            } else if (hasEmail && !email.trim().matches("[^@\\s]+@[^@\\s]+\\.[^@\\s]+")) {
                problem = "device email invalid";
            } else if (hasPassword && password.length() < 6) {
                problem = "device password too short";
            }
        }
        if (problem != null) {
            Log.w(TAG, "config rejected: " + problem);
            setResultCode(0);
            setResultData("rejected: " + problem);
            return;
        }

        boolean savedSomething = false;
        if (hasCloud) {
            LazarilloStore.setSupabaseConfig(context, url, key);
            // setElderProfile (no setElderId): guarda id + nombre y re-aplica la
            // identidad al AlertEngine (aplicarIdentidad). La palabra secreta se
            // conserva: el provisionado no la conoce, la pone la familia.
            LazarilloStore.setElderProfile(context, elderId, elderName.trim(),
                    LazarilloStore.secretFamilyWord(context));
            if (hasEmail) {
                LazarilloStore.setDeviceCredentials(context, email, password);
                Log.i(TAG, "device auth user saved over ADB (password never logged)");
            } else {
                LazarilloStore.setDeviceCredentials(context, "", "");
            }
            savedSomething = true;
        }
        if (familyPin != null) {
            LazarilloStore.setFamilyPin(context, familyPin.trim());
            savedSomething = true;
        }
        if (bandMac != null) {
            LazarilloStore.setBandMac(context, bandMac.trim());
            try {
                org.lazarillo.os.band.BandManager.ensureStarted(context);
            } catch (RuntimeException e) {
                Log.w(TAG, "band manager no pudo arrancar", e);
            }
            savedSomething = true;
        }
        if (webhookUrl != null || webhookToken != null || ntfyTopic != null) {
            // null = conservar el valor actual; "" = limpiarlo.
            LazarilloStore.setAlertWebhook(context,
                    webhookUrl == null ? null : webhookUrl.trim(),
                    webhookToken == null ? null : webhookToken.trim(),
                    ntfyTopic == null ? null : ntfyTopic.trim());
            savedSomething = true;
        }

        if (!savedSomething) {
            setResultCode(0);
            setResultData("rejected: nothing saved");
            return;
        }
        Log.i(TAG, hasCloud
                ? "cloud config saved over ADB for elder " + elderId.trim()
                : "local config saved over ADB (no cloud fields)");
        if (hasCloud) LazarilloCoreService.requestSyncNow(context);
        setResultCode(1);
        setResultData(hasCloud
                ? "saved for " + elderId.trim() + "; first sync started (adb logcat -s LazarilloSync)"
                : "saved over ADB (controller local: PIN/pulsera/canal)");
    }
}
