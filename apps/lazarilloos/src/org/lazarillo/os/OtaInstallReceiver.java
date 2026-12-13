package org.lazarillo.os;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInstaller;
import android.util.Log;

/**
 * Resultado de la sesión PackageInstaller de la OTA (OtaUpdater). Receptor
 * NO exportado: solo lo despierta el PendingIntent explícito de la sesión.
 *
 * Si Android pide confirmación (no somos device-owner o es Android < 12),
 * se lanza la actividad de confirmación del sistema; cualquier otro estado
 * se registra en OtaUpdater, que bloquea reintentar la misma versionCode.
 */
public final class OtaInstallReceiver extends BroadcastReceiver {
    static final String ACTION_RESULT = "org.lazarillo.os.OTA_INSTALL_RESULT";
    static final String EXTRA_VERSION_CODE = "version_code";
    private static final String TAG = "LazarilloOta";

    @Override
    @SuppressWarnings("deprecation") // getParcelableExtra sin clase: Android < 13
    public void onReceive(Context context, Intent intent) {
        if (intent == null || !ACTION_RESULT.equals(intent.getAction())) return;
        int status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS,
                PackageInstaller.STATUS_FAILURE);
        long versionCode = intent.getLongExtra(EXTRA_VERSION_CODE, 0);
        if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            Intent confirm = android.os.Build.VERSION.SDK_INT >= 33
                    ? intent.getParcelableExtra(Intent.EXTRA_INTENT, Intent.class)
                    : intent.getParcelableExtra(Intent.EXTRA_INTENT);
            if (confirm != null) {
                confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                try {
                    context.startActivity(confirm);
                    Log.i(TAG, "OTA esperando confirmación del sistema");
                    return;
                } catch (RuntimeException e) {
                    Log.w(TAG, "no se pudo mostrar la confirmación OTA", e);
                }
            }
            OtaUpdater.onInstallResult(context, versionCode,
                    PackageInstaller.STATUS_FAILURE,
                    "confirmación del sistema no disponible");
            return;
        }
        String message = intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE);
        OtaUpdater.onInstallResult(context, versionCode, status,
                message == null ? "" : message);
    }
}
