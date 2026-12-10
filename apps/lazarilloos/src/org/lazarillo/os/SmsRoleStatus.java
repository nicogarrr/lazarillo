package org.lazarillo.os;

import android.app.role.RoleManager;
import android.content.Context;
import android.os.Build;

/**
 * Estado honesto del rol SMS (9 dic 2026). Sin ROLE_SMS Android puede no
 * entregar todos los SMS a esta app: el escudo anti-estafa solo ve los que
 * el sistema le pasa, así que NUNCA se promete filtrar todos. La UI y el
 * aprovisionamiento muestran el estado real en vez de una promesa.
 */
public final class SmsRoleStatus {
    public static final String CONCEDIDO = "concedido";
    public static final String NO_CONCEDIDO = "no concedido";

    private SmsRoleStatus() {}

    public static boolean isHeld(Context c) {
        if (c == null || Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) return false;
        RoleManager rm = c.getSystemService(RoleManager.class);
        if (rm == null) return false;
        try {
            return rm.isRoleAvailable(RoleManager.ROLE_SMS)
                    && rm.isRoleHeld(RoleManager.ROLE_SMS);
        } catch (RuntimeException e) {
            return false;
        }
    }

    public static String estado(Context c) {
        return isHeld(c) ? CONCEDIDO : NO_CONCEDIDO;
    }

    /** Texto de tarjeta: estado + límite real, sin prometer un filtro total. */
    public static String textoHonesto(Context c) {
        return "SMS: rol " + estado(c)
                + "; el filtro no está garantizado (solo ve los SMS que Android le entrega).";
    }

    /** Variante pura para tests/UI sin Context. */
    public static String textoHonesto(boolean concedido) {
        return "SMS: rol " + (concedido ? CONCEDIDO : NO_CONCEDIDO)
                + "; el filtro no está garantizado (solo ve los SMS que Android le entrega).";
    }
}
