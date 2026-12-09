package org.abueloos.os;

import android.content.Context;
import android.util.Log;

import org.abueloos.os.alerts.AlertCenter;
import org.abueloos.os.alerts.AlertEngine;

/**
 * Escudo anti-estafa (repaso LazarilloOS, 9-dic-2026): el móvil del mayor
 * registra en el AlertEngine lo que sus propios escudos bloquean, para que
 * la familia lo vea en elder_alert_messages (migración 006):
 *
 *  - SMS con enlace de remitente desconocido (bloqueado por NoticeCenter).
 *  - Llamada de número desconocido rechazada por el CallScreeningService.
 *  - Intento de abrir una app externa durante una llamada activa: la pauta
 *    típica de la estafa telefónica guiada ("abra su banco mientras habla").
 *
 * Reglas heredadas del AlertEngine: los mensajes llevan la marca
 * "[Lazarillo SIMULADO]" mientras el canal no esté autorizado, los
 * destinatarios son etiquetas simbólicas (familia-1) y la certeza es
 * NOT_INFERRED: el móvil NO decide qué es estafa; solo informa de que su
 * escudo actuó. La decisión de bloquear aperturas en llamada es lógica
 * pura testable en JVM (bloquearApertura).
 */
public final class ScamShieldCore {
    private static final String TAG = "ScamShield";

    private ScamShieldCore() {}

    public static final String SRC = "escudo";
    public static final String T_SMS = "sms_bloqueado";
    public static final String T_LLAMADA = "llamada_rechazada";
    public static final String T_APP = "app_en_llamada";

    /**
     * Durante una llamada activa el kiosk no abre apps externas. Las
     * pantallas internas del kiosk (Llamada, Avisos, AYUDA, Recordatorios)
     * siguen disponibles: AYUDA nunca se bloquea.
     */
    public static boolean bloquearApertura(boolean enLlamada, boolean esInternaDelKiosk) {
        return enLlamada && !esInternaDelKiosk;
    }

    /** Evento ya mapeado para AlertEngine.procesar; tag NUNCA adivinado. */
    public static AlertEngine.Event evento(String tipo, String tag, long evidenceT) {
        AlertEngine.Event e = new AlertEngine.Event();
        e.source = SRC;
        e.type = tipo;
        e.tag = tag;
        e.evidenceT = evidenceT;
        e.certainty = "NOT_INFERRED"; // el móvil no infiere estafas; literal del vocabulario del motor
        return e;
    }

    /**
     * Registra un bloqueo del escudo. NUNCA lanza: un fallo aquí no puede
     * tumbar el filtro de SMS ni el de llamadas que lo invoca.
     */
    public static void reportar(Context c, String tipo) {
        try {
            long t = System.currentTimeMillis() / 1000L;
            long mono = android.os.SystemClock.elapsedRealtime() / 1000L;
            AlertCenter.engine(c).procesar(evento(tipo, AlertCenter.sosTag(c), t), t, mono,
                    AlertCenter.bootCount(c));
            AlertCenter.guardar(c);
        } catch (RuntimeException ex) {
            Log.w(TAG, "no se pudo registrar el bloqueo " + tipo, ex);
        }
    }
}
