package org.lazarillo.os;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;

import java.util.ArrayList;

/**
 * Pegamento Android de «TOCA Y DI QUE SÍ» (lógica en VoiceConfirmCore).
 *
 * <p>Sin escucha continua, por construcción:
 * <ul>
 *   <li>El SpeechRecognizer se crea en el toque (con permiso de micrófono
 *       concedido) y se destruye al primer resultado, error, timeout del
 *       watchdog ({@link VoiceConfirmCore#MAX_LISTEN_MS}) o al salir de la
 *       pantalla. No hay servicio en segundo plano ni reinicio en bucle:
 *       cada escucha exige un toque nuevo.</li>
 *   <li>Sin resultados parciales: solo se interpreta la frase final.</li>
 *   <li>Mientras escucha marca MicBusy, para que la voz ambiente no hable
 *       encima; la pantalla además calla su propio audio antes de escuchar
 *       (que no se oiga a sí misma decir «sí» en una grabación familiar).</li>
 *   <li>Se prefiere el reconocedor en el dispositivo (API 31+, si tiene
 *       español): el audio no sale del móvil. Si no está o no tiene el
 *       idioma, se usa el reconocedor por defecto del sistema, que puede
 *       procesar el audio en el proveedor del dispositivo; la app no
 *       guarda ni sube ninguna grabación. Ver docs/MICROFONO-CONFIRMACION.md.</li>
 * </ul>
 */
final class VoiceConfirm {

    interface Listener {
        /** Va a empezar a escuchar: callar el audio propio y pintar el estado. */
        void onListening();
        void onYes();
        void onNo();
        /** No se oyó claro / error / timeout: quedan los botones de siempre. */
        void onUnclear();
        /** Sin permiso de micrófono: no se ha escuchado nada. */
        void onDenied();
        void onUnavailable();
    }

    static final int REQUEST_RECORD_AUDIO = 4711;

    private final Activity activity;
    private final Listener listener;
    private final VoiceConfirmCore.Prompt prompt;
    private final VoiceConfirmCore.Session session = new VoiceConfirmCore.Session();
    private final Handler handler = new Handler(Looper.getMainLooper());
    private SpeechRecognizer recognizer;
    private boolean onDevice;
    private boolean retriedWithDefault;

    VoiceConfirm(Activity activity, VoiceConfirmCore.Prompt prompt, Listener listener) {
        this.activity = activity;
        this.listener = listener;
        this.prompt = prompt;
    }

    /** ¿Hay algún reconocedor de voz en este móvil? Si no, ni botón. */
    static boolean available(Activity activity) {
        try {
            return SpeechRecognizer.isRecognitionAvailable(activity);
        } catch (RuntimeException e) {
            return false;
        }
    }

    boolean isListening() {
        return session.isListening();
    }

    /** Toque en el botón: pedir permiso si falta; escuchar solo con permiso. */
    void tap() {
        boolean granted = activity.checkSelfPermission(Manifest.permission.RECORD_AUDIO)
                == PackageManager.PERMISSION_GRANTED;
        VoiceConfirmCore.Action action = session.tap(granted, available(activity));
        switch (action) {
            case REQUEST_PERMISSION:
                activity.requestPermissions(
                        new String[]{Manifest.permission.RECORD_AUDIO},
                        REQUEST_RECORD_AUDIO);
                break;
            case START_LISTENING:
                startListening();
                break;
            case ANSWER_UNAVAILABLE:
                listener.onUnavailable();
                break;
            default:
                break; // ya hay un turno en marcha o ya se confirmó
        }
    }

    /** La Activity reenvía aquí su onRequestPermissionsResult. */
    void onPermissionResult(boolean granted) {
        VoiceConfirmCore.Action action = session.permissionResult(granted);
        if (action == VoiceConfirmCore.Action.START_LISTENING) {
            startListening(); // el turno que ella pidió con el toque
        } else if (action == VoiceConfirmCore.Action.ANSWER_DENIED) {
            listener.onDenied();
        }
    }

    /** Salir de la pantalla o confirmar por botón: micrófono cerrado ya. */
    void close() {
        session.cancel();
        teardown();
    }

    private void startListening() {
        retriedWithDefault = false;
        onDevice = Build.VERSION.SDK_INT >= Build.VERSION_CODES.S
                && SpeechRecognizer.isOnDeviceRecognitionAvailable(activity);
        listener.onListening(); // callar TTS/grabación antes de abrir el micrófono
        if (!openRecognizer()) {
            finish(session.error(VoiceConfirmCore.ERROR_CLIENT));
            return;
        }
        MicBusy.on(this);
        handler.postDelayed(this::onWatchdog, VoiceConfirmCore.MAX_LISTEN_MS);
        try {
            recognizer.startListening(recognizeIntent());
        } catch (RuntimeException e) {
            finish(session.error(VoiceConfirmCore.ERROR_CLIENT));
        }
    }

    private boolean openRecognizer() {
        try {
            recognizer = onDevice
                    ? SpeechRecognizer.createOnDeviceSpeechRecognizer(activity)
                    : SpeechRecognizer.createSpeechRecognizer(activity);
        } catch (RuntimeException e) {
            recognizer = null;
        }
        if (recognizer == null) return false;
        // El reconocedor anterior aún puede entregar callbacks tras cancelar
        // o cambiar de motor. No deben confirmar ni cerrar un turno posterior.
        final SpeechRecognizer source = recognizer;
        source.setRecognitionListener(new RecognitionListener() {
            @Override public void onResults(Bundle results) {
                if (source != recognizer) return;
                ArrayList<String> heard = results != null
                        ? results.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                        : null;
                finish(session.result(VoiceConfirmCore.parse(prompt, heard)));
            }

            @Override public void onError(int error) {
                if (source != recognizer) return;
                // En el dispositivo sin español: un único reintento con el
                // reconocedor por defecto, dentro del mismo turno tocado.
                if (onDevice && !retriedWithDefault
                        && VoiceConfirmCore.isLanguageError(error)
                        && session.isListening()) {
                    retriedWithDefault = true;
                    onDevice = false;
                    destroyRecognizer();
                    if (openRecognizer()) {
                        try {
                            recognizer.startListening(recognizeIntent());
                            return;
                        } catch (RuntimeException ignored) {
                            // cae al cierre de abajo
                        }
                    }
                }
                finish(session.error(error));
            }

            @Override public void onReadyForSpeech(Bundle params) {}
            @Override public void onBeginningOfSpeech() {}
            @Override public void onRmsChanged(float rmsdB) {}
            @Override public void onBufferReceived(byte[] buffer) {}
            @Override public void onEndOfSpeech() {}
            @Override public void onPartialResults(Bundle partialResults) {}
            @Override public void onEvent(int eventType, Bundle params) {}
        });
        return true;
    }

    private Intent recognizeIntent() {
        Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,
                RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "es-ES");
        intent.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 5);
        intent.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, false);
        if (onDevice) {
            intent.putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true);
        }
        // Hablar despacio no es haber terminado: silencio completo generoso.
        intent.putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS,
                1_500L);
        intent.putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS,
                900L);
        return intent;
    }

    private void onWatchdog() {
        finish(session.timeout());
    }

    /** Cierra el turno (micrófono destruido) y avisa a la pantalla. */
    private void finish(VoiceConfirmCore.Action action) {
        teardown();
        switch (action) {
            case CONFIRM_YES:
                listener.onYes();
                break;
            case ANSWER_NO:
                listener.onNo();
                break;
            case ANSWER_DENIED:
                listener.onDenied();
                break;
            case ANSWER_UNCLEAR:
                listener.onUnclear();
                break;
            default:
                break;
        }
    }

    private void teardown() {
        handler.removeCallbacksAndMessages(null);
        MicBusy.off(this);
        destroyRecognizer();
    }

    private void destroyRecognizer() {
        SpeechRecognizer previous = recognizer;
        recognizer = null;
        if (previous != null) {
            try {
                previous.cancel();
            } catch (RuntimeException ignored) {}
            try {
                previous.destroy();
            } catch (RuntimeException ignored) {}
        }
    }
}
