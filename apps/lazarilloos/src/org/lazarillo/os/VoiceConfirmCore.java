package org.lazarillo.os;

import java.text.Normalizer;
import java.util.List;
import java.util.Locale;

/**
 * Confirmación por voz «TOCA Y DI QUE SÍ»: lógica pura, sin Android, para
 * poder probarla en el host (VoiceConfirmCoreTest). El pegamento con
 * SpeechRecognizer vive en VoiceConfirm.
 *
 * <p>Reglas de seguridad, en este orden:
 * <ul>
 *   <li>Sin toque no hay escucha: el único camino a LISTENING es
 *       tap() con permiso de micrófono ya concedido (o concedido justo
 *       después de ese toque). Nunca hay escucha continua ni reinicio
 *       automático: un turno = una escucha, y al terminar (resultado,
 *       error, timeout o cancelación) el reconocedor se destruye.</li>
 *   <li>La negación gana siempre: si cualquier hipótesis contiene «no»
 *       (o un «luego»/«después»/«avísame»), el veredicto es NO aunque
 *       también se oiga un «sí». Una medicina nunca se marca por una
 *       frase ambigua; ante la duda, UNCLEAR y quedan los botones.</li>
 *   <li>Tras un SÍ la sesión queda FINISHED: no se puede confirmar dos
 *       veces por voz en la misma pantalla.</li>
 * </ul>
 */
final class VoiceConfirmCore {

    private VoiceConfirmCore() {}

    /** Tope duro de un turno de escucha; el watchdog de VoiceConfirm lo impone. */
    static final long MAX_LISTEN_MS = 10_000L;

    enum Verdict { YES, NO, UNCLEAR }

    enum State { IDLE, WAITING_PERMISSION, LISTENING, FINISHED }

    enum Action {
        NONE,
        REQUEST_PERMISSION,
        START_LISTENING,
        STOP_LISTENING,
        CONFIRM_YES,
        ANSWER_NO,
        ANSWER_UNCLEAR,
        ANSWER_DENIED,
        ANSWER_UNAVAILABLE
    }

    // Códigos de error de android.speech.SpeechRecognizer, espejados como
    // enteros para que este núcleo no dependa de Android.
    static final int ERROR_NETWORK_TIMEOUT = 1;
    static final int ERROR_NETWORK = 2;
    static final int ERROR_AUDIO = 3;
    static final int ERROR_SERVER = 4;
    static final int ERROR_CLIENT = 5;
    static final int ERROR_SPEECH_TIMEOUT = 6;
    static final int ERROR_NO_MATCH = 7;
    static final int ERROR_RECOGNIZER_BUSY = 8;
    static final int ERROR_INSUFFICIENT_PERMISSIONS = 9;
    static final int ERROR_TOO_MANY_REQUESTS = 10;
    static final int ERROR_SERVER_DISCONNECTED = 11;
    static final int ERROR_LANGUAGE_NOT_SUPPORTED = 12;
    static final int ERROR_LANGUAGE_UNAVAILABLE = 13;

    /** El reconocedor en el dispositivo no tiene español: cabe reintentar
     *  una vez con el reconocedor por defecto dentro del mismo turno. */
    static boolean isLanguageError(int errorCode) {
        return errorCode == ERROR_LANGUAGE_NOT_SUPPORTED
                || errorCode == ERROR_LANGUAGE_UNAVAILABLE;
    }

    // ---- Interpretación de lo oído -------------------------------------

    private static final String[] NO_PHRASES = {
            "todavia no", "aun no", "no me la", "no la he", "no he",
            "mas tarde", "en un rato", "avisame", "recuerdamelo",
    };
    private static final String[] NO_TOKENS = {
            "no", "luego", "despues", "espera", "esperate", "nunca",
    };
    private static final String[] YES_PHRASES = {
            "ya me la tome", "ya la tome", "me la he tomado", "ya me la he tomado",
            "ya esta", "ya me he levantado", "me he levantado", "de acuerdo",
    };
    private static final String[] YES_TOKENS = {
            "si", "tomada", "hecho", "vale", "claro", "entendido",
            "levantada", "levantado", "despierta", "despierto",
    };

    /**
     * Veredicto sobre las hipótesis del reconocedor (la primera es la más
     * probable). La negación en CUALQUIER hipótesis gana: son lecturas
     * alternativas del mismo audio, y marcar una medicina exige certeza.
     */
    static Verdict parse(List<String> hypotheses) {
        if (hypotheses == null || hypotheses.isEmpty()) return Verdict.UNCLEAR;
        boolean yes = false;
        for (String h : hypotheses) {
            String norm = normalize(h);
            if (norm.isEmpty()) continue;
            if (containsAny(norm, NO_PHRASES) || hasToken(norm, NO_TOKENS)) {
                return Verdict.NO;
            }
            if (containsAny(norm, YES_PHRASES) || hasToken(norm, YES_TOKENS)) {
                yes = true;
            }
        }
        return yes ? Verdict.YES : Verdict.UNCLEAR;
    }

    /** Minúsculas, sin acentos ni puntuación: «¡Sí, ya me la tomé!» → «si ya me la tome». */
    static String normalize(String text) {
        if (text == null) return "";
        String stripped = Normalizer.normalize(text, Normalizer.Form.NFD)
                .replaceAll("\\p{M}+", "")
                .toLowerCase(Locale.ROOT)
                .replaceAll("[^a-z0-9 ]+", " ")
                .trim()
                .replaceAll(" +", " ");
        return stripped;
    }

    private static boolean containsAny(String norm, String[] phrases) {
        String padded = " " + norm + " ";
        for (String p : phrases) {
            if (padded.contains(" " + p + " ")) return true;
        }
        return false;
    }

    private static boolean hasToken(String norm, String[] tokens) {
        for (String token : norm.split(" ")) {
            for (String t : tokens) {
                if (token.equals(t)) return true;
            }
        }
        return false;
    }

    // ---- Máquina de estados de un turno --------------------------------

    /**
     * Un turno de escucha. Solo se entra en LISTENING desde un toque con
     * permiso; todo final (resultado/error/timeout/cancelar) sale de
     * LISTENING y exige un toque nuevo para volver a escuchar.
     */
    static final class Session {
        private State state = State.IDLE;

        State state() {
            return state;
        }

        boolean isListening() {
            return state == State.LISTENING;
        }

        /** Toque en «TOCA Y DI QUE SÍ». Sin permiso: pedirlo, sin escuchar. */
        Action tap(boolean permissionGranted, boolean recognizerAvailable) {
            if (state != State.IDLE) return Action.NONE; // ya en un turno o confirmado
            if (!recognizerAvailable) return Action.ANSWER_UNAVAILABLE;
            if (!permissionGranted) {
                state = State.WAITING_PERMISSION;
                return Action.REQUEST_PERMISSION;
            }
            state = State.LISTENING;
            return Action.START_LISTENING;
        }

        /** Respuesta al diálogo de permiso que pidió el toque anterior. */
        Action permissionResult(boolean granted) {
            if (state != State.WAITING_PERMISSION) return Action.NONE;
            if (!granted) {
                state = State.IDLE;
                return Action.ANSWER_DENIED;
            }
            state = State.LISTENING;
            return Action.START_LISTENING;
        }

        /** Resultado final del reconocedor: el turno se cierra siempre. */
        Action result(Verdict verdict) {
            if (state != State.LISTENING) return Action.NONE;
            switch (verdict) {
                case YES:
                    state = State.FINISHED;
                    return Action.CONFIRM_YES;
                case NO:
                    state = State.IDLE;
                    return Action.ANSWER_NO;
                default:
                    state = State.IDLE;
                    return Action.ANSWER_UNCLEAR;
            }
        }

        /** Error del reconocedor: el turno se cierra siempre, sin reintento
         *  automático (salvo el cambio de reconocedor por idioma, que
         *  gestiona VoiceConfirm sin salir de LISTENING). */
        Action error(int errorCode) {
            if (state != State.LISTENING) return Action.NONE;
            state = State.IDLE;
            return errorCode == ERROR_INSUFFICIENT_PERMISSIONS
                    ? Action.ANSWER_DENIED
                    : Action.ANSWER_UNCLEAR;
        }

        /** Watchdog: nadie escucha más de MAX_LISTEN_MS seguidos. */
        Action timeout() {
            if (state != State.LISTENING) return Action.NONE;
            state = State.IDLE;
            return Action.ANSWER_UNCLEAR;
        }

        /** La pantalla se va (o se confirma por botón): parar y olvidar. */
        Action cancel() {
            Action action = state == State.LISTENING
                    ? Action.STOP_LISTENING
                    : Action.NONE;
            if (state != State.FINISHED) state = State.IDLE;
            return action;
        }
    }
}
