package org.abueloos.os;

import org.abueloos.os.alerts.AlertEngine;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/**
 * Teleasistencia (E, 9 dic 2026): número del centro de teleasistencia que
 * la familia guarda a mano en el panel técnico (con PIN). Vive en las
 * prefs locales del móvil: SIN migración ni nube. Dos efectos:
 *
 *  - Acceso directo: la ficha TELEASISTENCIA del inicio llama al número
 *    con el dialer de siempre (TelecomHelper); nada automático.
 *  - Último escalón del AlertEngine: con número guardado, la cadena
 *    CRITICO añade un paso final que incluye el rol teleasistencia. El
 *    motor sigue sin inferir nada y los destinatarios son etiquetas
 *    simbólicas ("teleasistencia"), NUNCA el número; la cola es SIMULADO.
 *
 * 112 sigue OFF: ningún escalado por defecto usa ROL_112.
 */
public final class TeleasistenciaCore {
    private TeleasistenciaCore() {}

    /** Normaliza el número (dígitos con un '+' inicial opcional); null si no vale. */
    public static String normalizaNumero(String raw) {
        if (raw == null) return null;
        String limpio = raw.trim().replaceAll("[\\s\\-().]", "");
        if (!limpio.matches("\\+?[0-9]{3,15}")) return null;
        return limpio;
    }

    /**
     * Cadena CRITICO con teleasistencia como ÚLTIMO escalón cuando hay
     * número. Medido en el motor: tras cada paso el siguiente fuego es
     * +trasS del paso siguiente (relativo), así que la familia recibe en
     * los MISMOS instantes con o sin el paso extra, y teleasistencia
     * entra ~10 min después del aviso a familia 1+2+3, repitiendo con
     * ellos cada 10 min. Sin número, la cadena es la de siempre, intacta.
     * Timings SUPUESTO a calibrar, como el resto del escalado.
     */
    public static List<AlertEngine.Step> pasosCritico(boolean conTeleasistencia) {
        List<AlertEngine.Step> pasos = new ArrayList<>(
                AlertEngine.Config.defaultEscalation().get(AlertEngine.CRITICO));
        if (conTeleasistencia) {
            pasos.add(new AlertEngine.Step(600, Arrays.asList(
                    AlertEngine.ROL_FAMILIA_1, AlertEngine.ROL_FAMILIA_2,
                    AlertEngine.ROL_FAMILIA_3, AlertEngine.ROL_TELEASISTENCIA), 600L));
        }
        return pasos;
    }
}
