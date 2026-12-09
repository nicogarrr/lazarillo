package org.lazarillo.os;

import java.util.ArrayList;
import java.util.List;

final class SetupFlow {
    static final String MODE_SIMPLE = "simple";
    static final String MODE_KIOSK = "kiosk";
    static final String PREFS_KEY_COMPLETED = "setup_completed";
    static final String PREFS_KEY_MODE = "setup_mode";

    private static final String[] PERMISSIONS_API_28 = {
            "android.permission.CALL_PHONE",
            "android.permission.READ_CONTACTS",
            "android.permission.CAMERA",
            "android.permission.ACCESS_FINE_LOCATION",
            "android.permission.RECEIVE_SMS",
            "android.permission.READ_SMS"
    };

    private SetupFlow() {}

    static String normalizeMode(String mode) {
        return MODE_KIOSK.equals(mode) ? MODE_KIOSK : MODE_SIMPLE;
    }

    static String modeFor(boolean deviceOwner) {
        return deviceOwner ? MODE_KIOSK : MODE_SIMPLE;
    }

    static boolean isKioskAvailable(boolean deviceOwner) {
        return deviceOwner;
    }

    static boolean shouldShowFirstRun(boolean setupCompleted, boolean deviceOwner) {
        return !setupCompleted && !deviceOwner;
    }

    static boolean showSimpleLimitBanner(boolean deviceOwner) {
        return !deviceOwner;
    }

    static boolean useRoleRequest(int sdkInt) {
        return sdkInt >= 29;
    }

    static List<String> essentialPermissions(int sdkInt) {
        List<String> out = new ArrayList<>();
        for (String permission : PERMISSIONS_API_28) out.add(permission);
        if (sdkInt >= 31) {
            out.add("android.permission.BLUETOOTH_SCAN");
            out.add("android.permission.BLUETOOTH_CONNECT");
        }
        if (sdkInt >= 33) {
            out.add("android.permission.POST_NOTIFICATIONS");
        }
        return out;
    }

    static boolean validSupabaseUrl(String url) {
        if (url == null) return false;
        String value = url.trim();
        return value.matches("https://[A-Za-z0-9.-]+(:[0-9]{1,5})?/?");
    }

    static boolean validPublicAnonKey(String key) {
        if (key == null) return false;
        String value = key.trim();
        if (value.length() < 20 || value.matches(".*\\s.*")) return false;
        String lower = value.toLowerCase(java.util.Locale.ROOT);
        return !lower.contains("service_role") && !lower.contains("private_key");
    }

    static String modeLabel(String mode) {
        return MODE_KIOSK.equals(normalizeMode(mode)) ? "kiosco" : "simple";
    }

    static String limitsBannerText() {
        return "MODO SIMPLE · SIN BLOQUEO DE APPS · TOCA PARA CONFIGURAR";
    }

    static String limitsExplanation() {
        return "En modo simple LazarilloOS es una pantalla de inicio normal: el mayor puede salir "
                + "a otras apps y nadie bloquea Ajustes ni la Play Store. Sirve para empezar sin "
                + "cable; el kiosco necesita Device Owner y un móvil preparado por USB.";
    }
}
