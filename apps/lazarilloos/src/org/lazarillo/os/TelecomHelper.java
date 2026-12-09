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

    private TelecomHelper() {}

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
