package org.lazarillo.os;

import android.content.Context;
import android.os.Handler;
import android.os.Looper;
import android.speech.tts.TextToSpeech;
import android.speech.tts.Voice;

import java.util.Set;
import java.util.function.Consumer;

/**
 * Comprobación silenciosa de la voz sin conexión, importada de AbueloOS 3.4
 * ({@code htsecurity/movil-abuelos}, commit {@code ec3ff0d}, licencia MIT;
 * ver el NOTICE de la raíz) y adaptada a LazarilloOs: el original era un
 * diálogo del panel de familia de AbueloOS (con sus textos e idioma
 * italiano, que aquí no se importan); esta versión es el núcleo de
 * diagnóstico sin interfaz, listo para que la pantalla de familia lo
 * muestre cuando toque. No sintetiza, no descarga nada y no cambia ajustes
 * del teléfono: crea un motor TTS de sondeo, cuenta las voces españolas
 * que funcionan sin conexión, comprueba si se puede elegir una y se apaga.
 */
final class VoiceCheck {
    private static final long TIMEOUT_MS = 8_000L;

    private VoiceCheck() {}

    /**
     * Sondea en segundo plano y entrega un resumen en castellano en el hilo
     * principal. Siempre llama a {@code onResult} una sola vez (también si
     * el motor no arranca o tarda más de {@link #TIMEOUT_MS}).
     */
    static void probe(Context context, Consumer<String> onResult) {
        Context app = context.getApplicationContext();
        Handler main = new Handler(Looper.getMainLooper());
        boolean[] delivered = {false};
        TextToSpeech[] engine = {null};
        Runnable timeout = () -> deliver(main, delivered, engine, onResult,
                "No se pudo comprobar la voz: el motor de voz no respondió.");
        main.postDelayed(timeout, TIMEOUT_MS);
        try {
            engine[0] = new TextToSpeech(app, status -> main.post(() -> {
                main.removeCallbacks(timeout);
                if (status != TextToSpeech.SUCCESS || engine[0] == null) {
                    deliver(main, delivered, engine, onResult,
                            "La voz no está disponible en este móvil.");
                    return;
                }
                String summary;
                try {
                    summary = summarize(engine[0], VoiceBank.count(app.getAssets()));
                } catch (RuntimeException failed) {
                    summary = "No se pudo comprobar la voz de este móvil.";
                }
                deliver(main, delivered, engine, onResult, summary);
            }));
        } catch (RuntimeException failed) {
            main.removeCallbacks(timeout);
            deliver(main, delivered, engine, onResult,
                    "La voz no está disponible en este móvil.");
        }
    }

    private static void deliver(Handler main, boolean[] delivered, TextToSpeech[] engine,
                                Consumer<String> onResult, String text) {
        main.post(() -> {
            synchronized (delivered) {
                if (delivered[0]) return;
                delivered[0] = true;
            }
            if (engine[0] != null) {
                try { engine[0].shutdown(); } catch (RuntimeException ignored) {}
                engine[0] = null;
            }
            onResult.accept(text);
        });
    }

    private static String summarize(TextToSpeech probe, int recordedSentences) {
        int preferred = 0;
        int other = 0;
        Set<Voice> voices = probe.getVoices();
        if (voices != null) {
            for (Voice voice : voices) {
                if (!VoiceSpeaker.isOfflineSpanishVoice(voice)) continue;
                if (voice.getLocale() != null
                        && "ES".equalsIgnoreCase(voice.getLocale().getCountry())) {
                    preferred++;
                } else {
                    other++;
                }
            }
        }
        String chosenTag = null;
        if (VoiceSpeaker.selectOfflineSpanishVoice(probe) && probe.getVoice() != null
                && probe.getVoice().getLocale() != null) {
            chosenTag = probe.getVoice().getLocale().toLanguageTag();
        }
        return describe(preferred, other, chosenTag, recordedSentences,
                voices == null);
    }

    // ---- Reglas puras (probables sin Android) --------------------------------

    /** Una voz sirve sin conexión si es española, local y está instalada. */
    static boolean isOfflineSpanish(String language, boolean networkRequired,
                                    boolean notInstalled) {
        return language != null && "es".equalsIgnoreCase(language)
                && !networkRequired && !notInstalled;
    }

    static String describe(int offlineEs, int offlineOther, String chosenTag,
                           int recordedSentences, boolean voicesUnknown) {
        StringBuilder out = new StringBuilder();
        if (voicesUnknown) {
            out.append("No se pudieron listar las voces del móvil.");
        } else {
            out.append("Voces en español sin conexión: ")
                    .append(offlineEs).append(" de España y ")
                    .append(offlineOther).append(" de otros países.");
        }
        if (chosenTag != null && !chosenTag.isEmpty()) {
            out.append(" Voz elegida sin conexión: ").append(chosenTag).append('.');
        } else if (!voicesUnknown) {
            out.append(" No hay voz española sin conexión instalada: "
                    + "instala una voz en español en los ajustes de voz del móvil.");
        }
        out.append(" Frases grabadas en el móvil: ").append(recordedSentences).append('.');
        return out.toString();
    }
}
