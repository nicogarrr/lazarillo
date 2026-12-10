package org.lazarillo.os;

import org.lazarillo.os.alerts.AlertEngine;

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

    /** Emergencias de España: NUNCA son teleasistencia. La regla de Nico es
     *  112 OFF y SIMULADO siempre, así que el campo no los acepta ni con
     *  prefijo (reserva de auditoría 9 dic: antes "112" literal pasaba). */
    private static final java.util.Set<String> EMERGENCIAS = new java.util.HashSet<>(
            Arrays.asList("112", "061", "091", "092", "062", "080", "085"));

    /** Normaliza el número (dígitos con un '+' inicial opcional); null si no
     *  vale o si es un número de emergencias. */
    public static String normalizaNumero(String raw) {
        if (raw == null) return null;
        String limpio = raw.trim().replaceAll("[\\s\\-().]", "");
        if (!limpio.matches("\\+?[0-9]{3,15}")) return null;
        String sinMas = limpio.startsWith("+") ? limpio.substring(1) : limpio;
        String nacional = sinMas;
        if (nacional.startsWith("0034") && nacional.length() == 7) {
            nacional = nacional.substring(4);
        } else if (nacional.startsWith("34") && nacional.length() == 5) {
            nacional = nacional.substring(2);
        }
        if (EMERGENCIAS.contains(nacional)) return null;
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
