package org.lazarillo.os;

/**
 * Llamada-alarma (función C de las capturas de X, 9 dic 2026): una llamada
 * entrante de un contacto de CONFIANZA (familia) suena como alarma aunque el
 * móvil esté en silencio por la zona iglesia/clínica o el modo quiet de 1 h.
 *
 * Decisión pura y testable; el Android de alrededor (AudioManager) vive en
 * LazarilloCallScreeningService (romper el silencio al filtrar la llamada) y en
 * LazarilloCoreService (no re-silenciar durante el aviso y restaurar al terminar).
 */
public final class LlamadaAlarmaCore {

    private LlamadaAlarmaCore() {}

    /**
     * true si la llamada entrante debe romper el silencio.
     * Reglas:
     * - Solo un contacto de confianza rompe el silencio: un desconocido NUNCA
     *   (sería un altavoz gratis para el estafador en plena iglesia).
     * - Si no hay silencio activo no hay nada que romper: el móvil ya suena
     *   al máximo por enforceSafeState.
     */
    public static boolean debeRomperSilencio(boolean esContactoConfianza, boolean silencioActivo) {
        return esContactoConfianza && silencioActivo;
    }

    /**
     * Al terminar la llamada-alarma: true si hay que volver al silencio
     * (el modo quiet o la zona siguen activos); false si ya no y el móvil
     * vuelve a sonar normal.
     */
    public static boolean restaurarSilencio(boolean silencioSigueActivo) {
        return silencioSigueActivo;
    }
}
