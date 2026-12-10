package org.lazarillo.os;

import android.annotation.SuppressLint;
import android.app.role.RoleManager;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.telecom.TelecomManager;
import android.util.Log;

/** Helper to place direct phone calls without extra confirmation taps and request default Dialer role. */
public final class TelecomHelper {
    private static final String TAG = "LazarilloTelecom";

    /**
     * Numeros de emergencia que NUNCA se marcan automaticamente desde esta app.
     * La guarda vive aqui para que ningun camino pueda usar placeDirectCall con
     * ellos: se abre el marcador (ACTION_DIAL) y la persona decide.
     */
    private static final java.util.Set<String> EMERGENCIAS =
            new java.util.HashSet<>(java.util.Arrays.asList(
                    "112", "061", "062", "080", "085", "091", "092"));

    private TelecomHelper() {}

    static boolean esNumeroEmergencia(String clean) {
        if (clean == null) return false;
        String n = clean.replaceAll("[^0-9+]", "");
        if (n.startsWith("+34")) n = n.substring(3);
        else if (n.startsWith("34") && n.length() > 9) n = n.substring(2);
        return EMERGENCIAS.contains(n);
    }

    /**
     * Abre el marcador del sistema con el número escrito, sin intentar iniciar
     * la llamada. Es el único camino admitido para el 112 en una app normal:
     * la persona revisa y pulsa llamar. No uses placeDirectCall con el 112.
     */
    public static void dialOnly(Context c, String rawPhone) {
        if (rawPhone == null || rawPhone.trim().isEmpty()) return;
        String clean = rawPhone.replaceAll("[^0-9+]", "");
        if (clean.isEmpty()) return;
        NoticeCenter.clearMissedCallsForNumber(c, clean);
        Intent dial = new Intent(Intent.ACTION_DIAL, Uri.fromParts("tel", clean, null))
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        c.startActivity(dial);
    }

    @SuppressLint("MissingPermission")
    public static void placeDirectCall(Context c, String rawPhone) {
        if (rawPhone == null || rawPhone.trim().isEmpty()) return;
        String clean = rawPhone.replaceAll("[^0-9+]", "");
        if (clean.isEmpty()) return;
        // Guarda dura: una app normal no puede llamar sola a emergencias. Si
        // algun camino futuro intenta placeDirectCall("112"), se degrada a
        // ACTION_DIAL; nunca se llama automaticamente.
        if (esNumeroEmergencia(clean)) {
            Log.w(TAG, "placeDirectCall rechazo un numero de emergencia; se abre el marcador");
            dialOnly(c, clean);
            return;
        }
        NoticeCenter.clearMissedCallsForNumber(c, clean);
        Uri uri = Uri.fromParts("tel", clean, null);
        try {
            TelecomManager tm = (TelecomManager) c.getSystemService(Context.TELECOM_SERVICE);
            if (tm != null) {
                tm.placeCall(uri, null);
                return;
            }
        } catch (RuntimeException e) {
            Log.w(TAG, "TelecomManager.placeCall fallback to ACTION_CALL", e);
        }
        try {
            Intent call = new Intent(Intent.ACTION_CALL, uri).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            c.startActivity(call);
        } catch (RuntimeException e) {
            Intent dial = new Intent(Intent.ACTION_DIAL, uri).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            c.startActivity(dial);
        }
    }

    public static Intent buildDefaultDialerRequestIntent(Context c) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            RoleManager rm = c.getSystemService(RoleManager.class);
            if (rm != null && rm.isRoleAvailable(RoleManager.ROLE_DIALER)
                    && !rm.isRoleHeld(RoleManager.ROLE_DIALER)) {
                return rm.createRequestRoleIntent(RoleManager.ROLE_DIALER);
            }
            return null;
        } else {
            TelecomManager tm = (TelecomManager) c.getSystemService(Context.TELECOM_SERVICE);
            if (tm != null && !c.getPackageName().equals(tm.getDefaultDialerPackage())) {
                return new Intent(TelecomManager.ACTION_CHANGE_DEFAULT_DIALER)
                        .putExtra(TelecomManager.EXTRA_CHANGE_DEFAULT_DIALER_PACKAGE_NAME, c.getPackageName());
            }
            return null;
        }
    }
}
