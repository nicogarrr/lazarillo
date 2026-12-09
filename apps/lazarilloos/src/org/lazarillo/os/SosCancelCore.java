package org.lazarillo.os;

/**
 * Cancelación del aviso AYUDA DESPUÉS de pulsar NECESITO AYUDA ("me equivoqué").
 * Lógica pura y testable; la pantalla solo ejecuta lo que decide.
 *
 * Es una acción PELIGROSA (cancelar una emergencia real por un toque
 * despistado), así que lleva dos salvaguardas:
 *   1. DOBLE TOQUE: el primer toque solo pide confirmar; el segundo, entre
 *      MIN_TAP_GAP_MS y CONFIRM_WINDOW_MS después, cancela. Un toque suelto nunca
 *      cancela y dos toques casi simultáneos (temblor, rebote) tampoco.
 *   2. SALVAGUARDA DE LLAMADA (como en C, margen ~45 s): si el mayor acaba de
 *      llamar a su familia o al 112 desde esta pantalla, la situación parece
 *      real: NO se puede cancelar mientras dure el margen (CALL_GUARD_MS) y el
 *      aviso sigue su curso. Pasado el margen vuelve a poder cancelar.
 * Los tiempos son de reloj monótono (elapsedRealtime, ms): ni un cambio de
 * hora ni un reloj de pared raro adelantan ni retrasan las salvaguardas.
 */
final class SosCancelCore {
    private SosCancelCore() {}

    static final long CALL_GUARD_MS = 45_000L;
    static final long CONFIRM_WINDOW_MS = 5_000L;
    /**
     * Separación mínima entre el primer y el segundo toque. Un temblor o un rebote del
     * dedo da dos toques casi a la vez: eso NO es una decisión de cancelar. El segundo
     * toque debe llegar entre MIN_TAP_GAP_MS y CONFIRM_WINDOW_MS después del primero.
     */
    static final long MIN_TAP_GAP_MS = 800L;
    static final long NONE = -1L;

    enum Decision { PEDIR_CONFIRMACION, CANCELAR, BLOQUEADA_POR_LLAMADA, IGNORAR_REBOTE }

    /**
     * @param nowMono       ahora (elapsedRealtime ms)
     * @param lastCallMono  cuándo pulsó una llamada real desde esta pantalla (NONE si nunca)
     * @param firstTapMono  cuándo fue el primer toque de cancelar (NONE si no hay)
     */
    static Decision onCancelTap(long nowMono, long lastCallMono, long firstTapMono) {
        if (lastCallMono != NONE && nowMono - lastCallMono >= 0 && nowMono - lastCallMono < CALL_GUARD_MS) {
            return Decision.BLOQUEADA_POR_LLAMADA;
        }
        // Mono que retrocede (no debería): lado seguro = no cancelar, pedir de nuevo.
        if (firstTapMono == NONE || nowMono < firstTapMono || nowMono - firstTapMono > CONFIRM_WINDOW_MS) {
            return Decision.PEDIR_CONFIRMACION;
        }
        if (nowMono - firstTapMono < MIN_TAP_GAP_MS) {
            return Decision.IGNORAR_REBOTE; // demasiado seguido: no cancela y no reinicia la espera
        }
        return Decision.CANCELAR;
    }
}
