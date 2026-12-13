package org.lazarillo.os;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

/**
 * Enciende/apaga la OTA del kiosco y dispara una comprobación, solo por USB:
 *
 *   adb shell am broadcast -n org.lazarillo.os/.OtaConfigReceiver \
 *       -a org.lazarillo.os.SET_OTA --ez enabled true \
 *       --es manifest_url https://ejemplo.es/lazarillo/ota.json
 *   adb shell am broadcast -n org.lazarillo.os/.OtaConfigReceiver \
 *       -a org.lazarillo.os.CHECK_OTA
 *
 * El manifiesto lo protege con android.permission.DUMP, que el shell de ADB
 * tiene y las apps normales no pueden obtener (mismo patrón que
 * CloudConfigReceiver): ninguna app del móvil puede encender la OTA ni
 * apuntarla a otro servidor. Por defecto el flag está APAGADO y
 * CHECK_OTA no hace nada; encenderla es decisión del provisionado tras
 * firmar la checklist del piloto (docs/PILOTO-ACTUALIZACION-ROLLBACK.md).
 */
public final class OtaConfigReceiver extends BroadcastReceiver {
    public static final String ACTION_SET = "org.lazarillo.os.SET_OTA";
    public static final String ACTION_CHECK = "org.lazarillo.os.CHECK_OTA";
    private static final String TAG = "LazarilloOta";

    @Override
    public void onReceive(Context context, Intent intent) {
        String action = intent == null ? null : intent.getAction();
        if (ACTION_CHECK.equals(action)) {
            if (!OtaUpdater.enabled(context)) {
                setResultCode(0);
                setResultData("rejected: OTA disabled (flag off)");
                return;
            }
            OtaUpdater.checkAsync(context);
            setResultCode(1);
            setResultData("check started (adb logcat -s LazarilloOta)");
            return;
        }
        if (!ACTION_SET.equals(action)) return;
        if (!intent.hasExtra("enabled")) {
            setResultCode(0);
            setResultData("rejected: enabled extra required (true/false)");
            return;
        }
        boolean enable = intent.getBooleanExtra("enabled", false);
        String problem = OtaUpdater.configure(context, enable,
                intent.getStringExtra("manifest_url"));
        if (problem != null) {
            Log.w(TAG, "config OTA rechazada: " + problem);
            setResultCode(0);
            setResultData("rejected: " + problem);
            return;
        }
        setResultCode(1);
        setResultData(enable ? "OTA enabled" : "OTA disabled");
    }
}
