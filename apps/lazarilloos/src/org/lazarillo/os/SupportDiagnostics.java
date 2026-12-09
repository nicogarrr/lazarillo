package org.lazarillo.os;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.TimeZone;

final class SupportDiagnostics {
    static final class Fields {
        final boolean deviceOwner;
        final boolean setupCompleted;
        final String setupMode;
        final String profile;
        final String smsRole;
        final String bandState;
        final String alertChannel;
        final int alertTickErrors;
        final String deviceModel;
        final String androidVersion;
        final String appVersion;
        final boolean cloudConfigured;
        final boolean familyPinSet;

        Fields(boolean deviceOwner, boolean setupCompleted, String setupMode, String profile,
               String smsRole, String bandState, String alertChannel, int alertTickErrors,
               String deviceModel, String androidVersion, String appVersion,
               boolean cloudConfigured, boolean familyPinSet) {
            this.deviceOwner = deviceOwner;
            this.setupCompleted = setupCompleted;
            this.setupMode = setupMode;
            this.profile = profile;
            this.smsRole = smsRole;
            this.bandState = bandState;
            this.alertChannel = alertChannel;
            this.alertTickErrors = Math.max(0, alertTickErrors);
            this.deviceModel = deviceModel;
            this.androidVersion = androidVersion;
            this.appVersion = appVersion;
            this.cloudConfigured = cloudConfigured;
            this.familyPinSet = familyPinSet;
        }
    }

    private SupportDiagnostics() {}

    static String build(Fields f, long nowMs) {
        StringBuilder b = new StringBuilder();
        b.append("Diagnóstico LazarilloOS\n");
        b.append("Generado: ").append(date(nowMs)).append("\n");
        b.append("Este texto se comparte a mano desde el panel familiar. No se sube a ningún servidor "
                + "y no permite controlar el móvil.\n");
        b.append("No incluye nombres, teléfonos, contactos, mensajes, ubicación, URLs, claves, "
                + "contraseñas ni PIN.\n\n");
        b.append("Device Owner: ").append(yesNo(f.deviceOwner)).append('\n');
        b.append("Kiosco disponible: ").append(yesNo(f.deviceOwner)).append('\n');
        b.append("setup_completed: ").append(yesNo(f.setupCompleted)).append('\n');
        b.append("setup_mode: ").append(SetupFlow.modeLabel(f.setupMode)).append('\n');
        b.append("Perfil: ").append(safe(f.profile)).append('\n');
        b.append("Rol SMS: ").append(safe(f.smsRole)).append('\n');
        b.append("Pulsera: ").append(safe(f.bandState)).append('\n');
        b.append("Canal de avisos: ").append(safe(f.alertChannel)).append('\n');
        b.append("Errores del motor de alertas: ").append(f.alertTickErrors).append('\n');
        b.append("Nube configurada: ").append(yesNo(f.cloudConfigured)).append('\n');
        b.append("PIN familiar configurado: ").append(yesNo(f.familyPinSet)).append('\n');
        b.append("Modelo: ").append(safe(f.deviceModel)).append('\n');
        b.append("Android: ").append(safe(f.androidVersion)).append('\n');
        b.append("Versión de la app: ").append(safe(f.appVersion)).append('\n');
        return b.toString();
    }

    static String safe(String raw) {
        if (raw == null) return "";
        String value = raw.replace('\r', ' ').replace('\n', ' ');
        value = value.replaceAll("https?://\\S+", "[url omitida]");
        value = value.replaceAll("[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}", "[email omitido]");
        value = value.replaceAll("\\beyJ[A-Za-z0-9._-]+", "[credencial omitida]");
        value = value.replaceAll("\\b[0-9]{9,}\\b", "[número omitido]");
        value = value.trim();
        return value.length() > 160 ? value.substring(0, 160) : value;
    }

    private static String yesNo(boolean value) {
        return value ? "sí" : "no";
    }

    private static String date(long nowMs) {
        SimpleDateFormat f = new SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.US);
        f.setTimeZone(TimeZone.getDefault());
        return f.format(new Date(nowMs));
    }
}
