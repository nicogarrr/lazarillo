package org.lazarillo.os;

import android.content.Context;
import android.content.pm.PackageManager;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/**
 * Lista dinámica del kiosk (LockTask): los paquetes que pueden estar en
 * pantalla cuando el móvil está blindado. Java puro, sin Android, para
 * probarlo en la JVM.
 *
 * Antes la lista era fija (LOCK_TASK_PACKAGES en LazarilloDeviceAdminReceiver) y
 * se había desincronizado de la lista blanca de la familia: Facebook estaba en
 * extra_apps del perfil Avanzado y en "Más apps", pero fuera del kiosk y
 * oculta como bloatware, así que su fila no la abría (inconsistencia vista el
 * 9 dic 2026). Ahora el kiosk se calcula SIEMPRE como:
 *
 *   BASE (sistema y banca, igual que antes)
 *   + extra_apps de profile_overrides (lo que la familia permite; es lo que
 *     muestra "Más apps" vía ProfileDefaults.Config.whitelist)
 *   - DENIED (paquetes que NUNCA entran en el kiosk aunque la familia los
 *     añada por error: Play Store, Ajustes, instaladores de APK y launchers
 *     OEM, porque son las puertas de escape del blindaje)
 */
final class KioskPackages {

    /** Igual que la antigua lista fija LOCK_TASK_PACKAGES: sistema, llamadas y banca. */
    static final String[] BASE = {
            "org.lazarillo.os",
            "com.whatsapp",
            "com.whatsapp.w4b",
            "es.lacaixa.mobile.android.newwapicon",
            "com.bbva.bbvacontigo",
            "es.bancosantander.apps",
            "com.kutxabank.android",
            "com.ing.mobile",
            "com.android.phone",
            "com.android.server.telecom",
            "com.google.android.dialer",
            "com.android.dialer",
            "com.android.incallui",
            "com.google.android.apps.safetyhub",
            "com.google.android.permissioncontroller",
            "com.android.permissioncontroller",
            "com.google.android.documentsui",
            "com.android.documentsui",
            "com.google.android.providers.media.module",
            "com.android.providers.media.module",
            "com.google.android.tts"
    };

    static final String PKG_PLAY_STORE = "com.android.vending";

    /**
     * Nunca dentro del kiosk, aunque la familia los añada a extra_apps: son las
     * puertas de escape del blindaje (tienda, Ajustes, instaladores de APK y
     * launchers OEM). "Más apps" es para apps del día a día, no para el sistema.
     */
    static final String[] DENIED = {
            PKG_PLAY_STORE,
            "com.android.settings",
            "com.android.packageinstaller",
            "com.google.android.packageinstaller",
            "com.android.launcher3",
            "com.miui.home",
            "com.sec.android.app.launcher"
    };

    private KioskPackages() {}

    static boolean isDenied(String pkg) {
        for (String d : DENIED) {
            if (d.equals(pkg)) return true;
        }
        return false;
    }

    /** Nombre de paquete Android razonable ("es.ejemplo.app"); ni URLs, ni rutas, ni texto libre. */
    static boolean isValidPackageName(String pkg) {
        return pkg != null && pkg.matches("[A-Za-z][A-Za-z0-9_]*(\\.[A-Za-z0-9_]+)+");
    }

    /** Consulta de instalación inyectable (PackageManager en producción). */
    interface InstalledPackages {
        boolean isInstalled(String pkg);
    }

    /**
     * Lista efectiva del kiosk: BASE + extra_apps válidas de la familia,
     * sin duplicados y sin DENIED. overrides es el jsonb elders.profile_overrides.
     */
    static List<String> resolve(JSONObject profileOverrides) {
        return resolve(profileOverrides, null);
    }

    /**
     * Igual, filtrando por paquetes realmente instalados. Pasar a
     * setLockTaskPackages un paquete ausente puede invalidar la lista del
     * kiosk (y bloquear el blindaje); con filtro solo entran los presentes.
     */
    static List<String> resolve(JSONObject profileOverrides, InstalledPackages installed) {
        List<String> out = new ArrayList<>();
        for (String pkg : BASE) {
            if (installed == null || installed.isInstalled(pkg)) out.add(pkg);
        }
        JSONArray extra = profileOverrides == null ? null : profileOverrides.optJSONArray("extra_apps");
        if (extra != null) {
            for (int i = 0; i < extra.length(); i++) {
                String pkg = extra.optString(i, "").trim();
                if (!isValidPackageName(pkg) || isDenied(pkg) || out.contains(pkg)) continue;
                if (installed != null && !installed.isInstalled(pkg)) continue;
                out.add(pkg);
            }
        }
        return out;
    }

    /** Lista del kiosk con la consulta real de paquetes instalados del móvil. */
    static List<String> resolve(Context c, JSONObject profileOverrides) {
        final PackageManager pm = c.getPackageManager();
        return resolve(profileOverrides, pkg -> {
            try {
                pm.getPackageInfo(pkg, 0);
                return true;
            } catch (PackageManager.NameNotFoundException e) {
                return false;
            } catch (RuntimeException e) {
                // Visibilidad de paquetes u otro fallo del sistema: no se
                // arriesga meterlo en el kiosk.
                return false;
            }
        });
    }
}
