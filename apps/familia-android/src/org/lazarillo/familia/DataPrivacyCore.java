package org.lazarillo.familia;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.TimeZone;

/**
 * Lógica pura de «Exportar mis datos» y «Borrar mis datos» (GDPR):
 * formato del JSON exportado, nombre del fichero y mensajes del borrado.
 * Sin Android ni red: los tests de host la cubren entera.
 */
final class DataPrivacyCore {
    private DataPrivacyCore() {}

    /** Nombre del fichero que se comparte/guarda, con la fecha del dispositivo. */
    static String exportFileName(long epochMs, TimeZone tz) {
        SimpleDateFormat f = new SimpleDateFormat("yyyy-MM-dd", Locale.US);
        f.setTimeZone(tz);
        return "lazarilloos-mis-datos-" + f.format(new Date(epochMs)) + ".json";
    }

    /** JSON legible (2 espacios); si el cuerpo no es JSON, se devuelve tal cual. */
    static String prettyJson(String raw) {
        if (raw == null) return "";
        String b = raw.trim();
        if (b.isEmpty()) return "";
        try {
            if (b.startsWith("{")) return new JSONObject(b).toString(2);
            if (b.startsWith("[")) return new JSONArray(b).toString(2);
        } catch (JSONException ignored) {
            // no era JSON: se comparte el texto original
        }
        return b;
    }

    /** La Edge Function account-delete no está desplegada en esta nube. */
    static boolean accountDeleteUnavailable(int status) {
        return status == 404 || status == 405 || status == 501;
    }

    /** Mensaje final del borrado: distingue datos, cuenta Auth y cuenta aún viva. */
    static String deletionMessage(boolean accountDeleted, boolean accountUnavailable) {
        if (accountDeleted) return "Tus datos y tu cuenta se han borrado.";
        if (accountUnavailable) {
            return "Tus datos se han borrado. La cuenta de acceso (email) sigue existiendo: "
                    + "para borrarla, escribe a soporte.";
        }
        return "Tus datos se han borrado, pero la cuenta de acceso no se pudo borrar.";
    }
}
