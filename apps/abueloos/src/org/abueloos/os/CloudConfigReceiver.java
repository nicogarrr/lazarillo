package org.abueloos.os;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

/**
 * Connects the phone to the family's Supabase project over USB, without typing anything on it:
 *
 *   adb shell am broadcast -n org.abueloos.os/.CloudConfigReceiver \
 *       -a org.abueloos.os.SET_CLOUD --es url https://xxxx.supabase.co \
 *       --es key <anon key> --es elder_id carmen-a1b2c3 --es elder_name Carmen \
 *       --es email <device user email> --es password <device user password>
 *
 * Since migration 004 the anon key alone reads and writes nothing, so provisioning
 * also carries the phone's 'device' user (Supabase Auth email + password). Both come
 * together or not at all: without them the phone stays in legacy mode (pre-004 cloud).
 *
 * The manifest protects it with android.permission.DUMP, which the ADB shell holds and normal
 * apps cannot get, so no other app on the phone can point it at another server.
 * scripts/connect_cloud.sh sends it with the values from .env (never committed).
 */
public final class CloudConfigReceiver extends BroadcastReceiver {
    public static final String ACTION_SET = "org.abueloos.os.SET_CLOUD";
    public static final String ACTION_CLEAR = "org.abueloos.os.CLEAR_CLOUD";
    private static final String TAG = "AbueloSync";

    @Override
    public void onReceive(Context context, Intent intent) {
        String action = intent == null ? null : intent.getAction();
        if (ACTION_CLEAR.equals(action)) {
            AbueloStore.setSupabaseConfig(context, "", "");
            AbueloStore.setDeviceCredentials(context, "", "");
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
        boolean hasEmail = email != null && !email.trim().isEmpty();
        boolean hasPassword = password != null && !password.isEmpty();
        String problem = null;
        if (url == null || !url.trim().startsWith("https://")) problem = "url must start with https://";
        else if (key == null || key.trim().length() < 20) problem = "key missing or too short";
        else if (elderId == null || !elderId.trim().matches("[a-z0-9_-]{1,40}")) problem = "elder_id missing or invalid";
        // A2 (9 dic): el nombre viaja en el provisionado; sin él el móvil
        // decía "Abuelo" hasta la primera sincronización.
        else if (elderName == null || elderName.trim().length() < 2 || elderName.trim().length() > 60)
            problem = "elder_name missing or invalid (2-60 chars)";
        // A1: opcional; si viaja debe ser un PIN válido (4-8 dígitos).
        else if (familyPin != null && !FamilyPinCore.validPin(familyPin.trim()))
            problem = "family_pin invalid (4-8 digits)";
        else if (hasEmail != hasPassword) problem = "email and password must come together";
        else if (hasEmail && !email.trim().matches("[^@\\s]+@[^@\\s]+\\.[^@\\s]+")) problem = "device email invalid";
        else if (hasPassword && password.length() < 6) problem = "device password too short";
        if (problem != null) {
            Log.w(TAG, "cloud config rejected: " + problem);
            setResultCode(0);
            setResultData("rejected: " + problem);
            return;
        }

        AbueloStore.setSupabaseConfig(context, url, key);
        // setElderProfile (no setElderId): guarda id + nombre y re-aplica la
        // identidad al AlertEngine (aplicarIdentidad). La palabra secreta se
        // conserva: el provisionado no la conoce, la pone la familia.
        AbueloStore.setElderProfile(context, elderId, elderName.trim(),
                AbueloStore.secretFamilyWord(context));
        if (familyPin != null) {
            AbueloStore.setFamilyPin(context, familyPin.trim());
        }
        if (hasEmail) {
            AbueloStore.setDeviceCredentials(context, email, password);
            Log.i(TAG, "device auth user saved over ADB (password never logged)");
        } else {
            AbueloStore.setDeviceCredentials(context, "", "");
        }
        Log.i(TAG, "cloud config saved over ADB for elder " + elderId.trim());
        AbueloCoreService.requestSyncNow(context);
        setResultCode(1);
        setResultData("saved for " + elderId.trim() + "; first sync started (adb logcat -s AbueloSync)");
    }
}
