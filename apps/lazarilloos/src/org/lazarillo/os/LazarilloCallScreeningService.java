package org.lazarillo.os;

import android.content.Context;
import android.database.Cursor;
import android.media.AudioManager;
import android.net.Uri;
import android.provider.ContactsContract;
import android.telecom.Call;
import android.telecom.CallScreeningService;
import android.util.Log;

/**
 * Anti-Scam Call Firewall:
 * When "Bloquear desconocidos" is active in LazarilloOS Familia (and no temporary 3h Doctor Window is open),
 * silently rejects commercial/scam calls from numbers outside family favorites & system Contacts.
 * Both values come from public.elders (block_unknown_callers, doctor_window_until): FamilySyncClient
 * stores them every sync, and LazarilloStore.blockUnknownCallers() returns false until the window ends.
 */
public final class LazarilloCallScreeningService extends CallScreeningService {
    @Override
    public void onScreenCall(Call.Details callDetails) {
        if (callDetails.getCallDirection() != Call.Details.DIRECTION_INCOMING) {
            respondToCall(callDetails, new CallResponse.Builder().build());
            return;
        }

        Uri handle = callDetails.getHandle();
        String number = handle == null ? "" : handle.getSchemeSpecificPart();
        boolean trusted = isTrustedCaller(number);

        // Llamada-alarma (C): un contacto de confianza rompe el silencio
        // (zona iglesia/clínica o modo quiet de 1 h) y suena como alarma.
        // Un desconocido NUNCA lo rompe (LlamadaAlarmaCore).
        if (LlamadaAlarmaCore.debeRomperSilencio(trusted, LazarilloStore.isTemporaryQuietActive(this))) {
            romperSilencio();
        }

        if (!LazarilloStore.blockUnknownCallers(this)) {
            respondToCall(callDetails, new CallResponse.Builder().build());
            return;
        }

        if (trusted) {
            respondToCall(callDetails, new CallResponse.Builder().build());
        } else {
            // Aviso a la familia (escudo anti-estafa): la llamada se
            // rechaza igual, pero queda registrada en elder_alert_messages.
            ScamShieldCore.reportar(this, ScamShieldCore.T_LLAMADA);
            respondToCall(callDetails, new CallResponse.Builder()
                    .setDisallowCall(true)
                    .setRejectCall(true)
                    .setSkipCallLog(false)
                    .setSkipNotification(true)
                    .build());
        }
    }

    /** Sube el tono al máximo aunque el móvil esté en silencio; nunca lanza. */
    private void romperSilencio() {
        try {
            AudioManager audio = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
            if (audio == null) return;
            // La marca va PRIMERO: si la guardia corre en la ventana entre
            // el screening y setRingerMode, la encuentra viva y no devuelve
            // el móvil a vibración (la misma carrera de v1, en pequeño).
            LazarilloStore.setLlamadaAlarma(this,
                    System.currentTimeMillis() + LazarilloCoreService.LLAMADA_ALARMA_MARGEN_MS);
            audio.setRingerMode(AudioManager.RINGER_MODE_NORMAL);
            int max = audio.getStreamMaxVolume(AudioManager.STREAM_RING);
            audio.setStreamVolume(AudioManager.STREAM_RING, max, 0);
        } catch (RuntimeException e) {
            // Si no se puede romper el silencio, la llamada sigue su curso.
            Log.w("LazarilloCallScreening", "llamada-alarma: no se pudo romper el silencio", e);
        }
    }

    private boolean isTrustedCaller(String number) {
        if (number == null || number.isEmpty()) return false;
        if (LazarilloStore.findContactByNumber(this, number) != null) return true;
        try {
            Uri lookup = Uri.withAppendedPath(
                    ContactsContract.PhoneLookup.CONTENT_FILTER_URI, Uri.encode(number));
            try (Cursor c = getContentResolver().query(
                    lookup, new String[]{ContactsContract.PhoneLookup._ID}, null, null, null)) {
                return c != null && c.moveToFirst();
            }
        } catch (RuntimeException e) {
            return true; // Fail-open if Contacts permission missing so we never miss a legitimate call
        }
    }
}
