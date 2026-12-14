package org.lazarillo.os;

import android.content.Context;
import android.content.res.AssetFileDescriptor;
import android.media.AudioAttributes;
import android.media.AudioManager;
import android.media.MediaPlayer;
import android.os.Handler;
import android.os.Looper;
import android.os.LocaleList;
import android.os.SystemClock;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.speech.tts.Voice;
import android.util.Log;

import java.io.IOException;
import java.util.Locale;
import java.util.Set;

/**
 * Dice frases en voz alta en español o italiano, sin conexión siempre que se pueda:
 *
 * <ol>
 *   <li>En español, si la frase exacta está en el banco local de grabaciones
 *       ({@link VoiceBank}, voces de AbueloOS 3.4, MIT), suena la grabación.</li>
 *   <li>Si no, o si la grabación falla, sintetiza el TTS del teléfono
 *       prefiriendo una voz instalada del idioma elegido. Si el motor no admite
 *       italiano ni tiene una voz italiana disponible, usa el español de respaldo.</li>
 * </ol>
 *
 * Una sola locución cada vez: hablar de nuevo o {@link #stop()} corta la
 * anterior y cancela su aviso de fin.
 */
public final class VoiceSpeaker {
    private static final String TAG = "LazarilloVoice";
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    /** Si la grabación no arranca en este plazo, se pasa al TTS. */
    private static final long PLAYER_PREPARE_TIMEOUT_MS = 3_000L;

    private static TextToSpeech tts;
    private static boolean ttsReady = false;
    private static boolean ttsSpeaking = false;
    private static String pendingText = null;
    private static Locale pendingLocale;
    /** Aviso al terminar la frase (agenda: spoken_at solo si la voz acabó, §3). */
    private static Runnable pendingDone = null;
    private static long utteranceSeq = 0L;
    /** Invalida callbacks de locuciones ya cortadas o sustituidas. */
    private static long generation = 0L;
    private static MediaPlayer player = null;
    private static Runnable playerDone = null;
    private static Runnable playerTimeout = null;

    private VoiceSpeaker() {}

    public static synchronized void speak(Context c, String text) {
        speakWithCallback(c, text, null);
    }

    /**
     * Como speak, pero {@code onDone} solo se llama si la frase terminó de
     * decirse entera (grabación completa o TTS completo). Si ni la grabación
     * ni el TTS arrancan, o la frase se corta, no se llama: nadie marca
     * «dicho en voz alta» sin que sonara.
     */
    public static synchronized void speakWithCallback(Context c, String text, Runnable onDone) {
        if (text == null || text.trim().isEmpty()) return;
        LocaleList locales = c.getResources().getConfiguration().getLocales();
        if (!locales.isEmpty()) Language.select(locales.get(0));
        Locale wanted = Language.locale();
        Context app = c.getApplicationContext();
        long gen = ++generation;
        stopCurrentLocked();
        String recording = Language.italian() ? null : VoiceBank.find(app.getAssets(), text);
        if (recording != null) {
            LazarilloCoreService.enforceSafeState(app, "tts_speak");
            if (playRecordingLocked(app, recording, text, onDone, gen, wanted)) return;
            // La grabación ni abrió: se sigue con el TTS de siempre.
        }
        speakViaTtsLocked(app, text, onDone, wanted);
    }

    /** Corta la locución en curso (grabación o TTS) y cancela su aviso de fin. */
    public static synchronized void stop() {
        generation++;
        stopCurrentLocked();
    }

    public static synchronized boolean isSpeaking() {
        return player != null || ttsSpeaking || pendingText != null;
    }

    /** Para la clase llamante: ya se posee el monitor de VoiceSpeaker. */
    private static void stopCurrentLocked() {
        pendingText = null;
        pendingLocale = null;
        pendingDone = null;
        doneUtteranceId = null;
        doneCallback = null;
        releasePlayerLocked();
        if (tts != null && ttsReady) {
            try { tts.stop(); } catch (RuntimeException ignored) {}
        }
        ttsSpeaking = false;
    }

    private static void releasePlayerLocked() {
        if (playerTimeout != null) {
            MAIN.removeCallbacks(playerTimeout);
            playerTimeout = null;
        }
        playerDone = null;
        if (player != null) {
            try { player.release(); } catch (RuntimeException ignored) {}
            player = null;
        }
    }

    /**
     * Reproduce la grabación; si falla en cualquier punto y la locución sigue
     * siendo la vigente, cae al TTS con el mismo aviso de fin.
     *
     * @return false solo si ni siquiera se pudo preparar (el llamante sigue
     *         con el TTS en el acto).
     */
    private static boolean playRecordingLocked(Context app, String assetPath, String text,
                                               Runnable onDone, long gen, Locale wanted) {
        MediaPlayer mp = new MediaPlayer();
        try {
            mp.setAudioAttributes(new AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                    .build());
            try (AssetFileDescriptor fd = app.getAssets().openFd(assetPath)) {
                mp.setDataSource(fd.getFileDescriptor(), fd.getStartOffset(), fd.getLength());
            }
        } catch (IOException | RuntimeException failed) {
            Log.w(TAG, "Grabación no disponible, se usa TTS: " + assetPath);
            try { mp.release(); } catch (RuntimeException ignored) {}
            return false;
        }
        player = mp;
        playerDone = onDone;
        mp.setOnPreparedListener(prepared -> {
            synchronized (VoiceSpeaker.class) {
                if (gen != generation || player != prepared) return;
                if (playerTimeout != null) MAIN.removeCallbacks(playerTimeout);
                long limit = Math.max(10_000L, (long) prepared.getDuration() + 4_000L);
                playerTimeout = () -> fallbackToTts(app, text, gen, wanted);
                MAIN.postDelayed(playerTimeout, limit);
                try {
                    prepared.start();
                } catch (RuntimeException failed) {
                    fallbackLocked(app, text, gen, wanted);
                }
            }
        });
        mp.setOnCompletionListener(done -> {
            Runnable callback;
            synchronized (VoiceSpeaker.class) {
                if (gen != generation || player != done) return;
                callback = playerDone;
                releasePlayerLocked();
            }
            if (callback != null) callback.run();
        });
        mp.setOnErrorListener((failed, what, extra) -> {
            fallbackToTts(app, text, gen, wanted);
            return true;
        });
        playerTimeout = () -> fallbackToTts(app, text, gen, wanted);
        MAIN.postDelayed(playerTimeout, PLAYER_PREPARE_TIMEOUT_MS);
        try {
            mp.prepareAsync();
        } catch (RuntimeException failed) {
            releasePlayerLocked();
            return false;
        }
        return true;
    }

    private static void fallbackToTts(Context app, String text, long gen, Locale wanted) {
        synchronized (VoiceSpeaker.class) {
            fallbackLocked(app, text, gen, wanted);
        }
    }

    /** Para la clase llamante: ya se posee el monitor de VoiceSpeaker. */
    private static void fallbackLocked(Context app, String text, long gen, Locale wanted) {
        if (gen != generation || player == null) return;
        Runnable onDone = playerDone;
        releasePlayerLocked();
        Log.w(TAG, "La grabación falló, se usa TTS");
        speakViaTtsLocked(app, text, onDone, wanted);
    }

    /** Para la clase llamante: ya se posee el monitor de VoiceSpeaker. */
    private static void speakViaTtsLocked(Context app, String text, Runnable onDone, Locale wanted) {
        if (tts == null) {
            pendingText = text;
            pendingLocale = wanted;
            pendingDone = onDone;
            LazarilloCoreService.enforceSafeState(app, "tts_init");
            tts = new TextToSpeech(app, status -> {
                synchronized (VoiceSpeaker.class) {
                    if (status == TextToSpeech.SUCCESS && tts != null) {
                        tts.setSpeechRate(0.91f);
                        tts.setPitch(0.98f);
                        tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                            @Override public void onStart(String id) {
                                synchronized (VoiceSpeaker.class) { ttsSpeaking = true; }
                            }
                            @Override public void onDone(String id) { fireDone(id); }
                            @Override public void onError(String id) { dropDone(id); }
                            @Override public void onError(String id, int code) { dropDone(id); }
                            @Override public void onStop(String id, boolean interrupted) {
                                dropDone(id);
                            }
                        });
                        ttsReady = true;
                        if (pendingText != null) {
                            String textToSpeak = pendingText;
                            Locale localeToSpeak = pendingLocale;
                            Runnable done = pendingDone;
                            pendingText = null;
                            pendingLocale = null;
                            pendingDone = null;
                            speakLocalized(textToSpeak, done, localeToSpeak);
                        }
                    } else {
                        // Motor que no arranca: se descarta para poder
                        // reintentarlo en la próxima frase, en vez de dejar
                        // todas las frases pendientes para siempre.
                        Log.w(TAG, "El motor TTS no arrancó");
                        if (tts != null) {
                            try { tts.shutdown(); } catch (RuntimeException ignored) {}
                            tts = null;
                        }
                        ttsReady = false;
                        pendingText = null;
                        pendingLocale = null;
                        pendingDone = null;
                    }
                }
            });
        } else if (ttsReady) {
            LazarilloCoreService.enforceSafeState(app, "tts_speak");
            speakLocalized(text, onDone, wanted);
        } else {
            pendingText = text;
            pendingLocale = wanted;
            pendingDone = onDone;
        }
    }

    /** Última locución con callback: solo su onDone cuenta. */
    private static String doneUtteranceId = null;
    private static Runnable doneCallback = null;

    private static synchronized void speakNow(String text, Runnable onDone) {
        String id = "lazarillo_utt_" + (++utteranceSeq);
        doneUtteranceId = onDone == null ? null : id;
        doneCallback = onDone;
        int result = tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, id);
        if (result != TextToSpeech.SUCCESS) {
            doneUtteranceId = null;
            doneCallback = null;
        }
    }

    private static void fireDone(String id) {
        Runnable done;
        synchronized (VoiceSpeaker.class) {
            ttsSpeaking = false;
            if (id == null || !id.equals(doneUtteranceId)) return;
            done = doneCallback;
            doneUtteranceId = null;
            doneCallback = null;
        }
        if (done != null) done.run();
    }

    private static synchronized void dropDone(String id) {
        ttsSpeaking = false;
        if (id != null && id.equals(doneUtteranceId)) {
            doneUtteranceId = null;
            doneCallback = null;
        }
    }

    // ---- Voz ambiental (avisos que llegan solos) -------------------------------------------------

    private static final long AMBIENT_POLL_MS = 2_000L;
    /** Si la llamada dura más que esto, el aviso hablado se descarta. */
    private static final long AMBIENT_MAX_WAIT_MS = 2 * 60_000L;
    private static final Runnable CHECK_AMBIENT = VoiceSpeaker::checkAmbient;
    private static String ambientText;
    private static long ambientQueuedAt;
    private static Context ambientContext;

    /**
     * Voz que nadie pidió tocando nada (aviso de llamada perdida o SMS). Con una llamada en curso
     * o un turno de micrófono abierto (MicBusy, importado de AbueloOS v0.3.0) espera a que
     * termine; si espera más de AMBIENT_MAX_WAIT_MS se descarta. Solo se guarda la frase más
     * reciente.
     */
    public static synchronized void speakAmbient(Context c, String text) {
        if (text == null || text.trim().isEmpty()) return;
        Context app = c.getApplicationContext();
        if (LazarilloInCallService.currentCall() == null && !MicBusy.now()) {
            ambientText = null;
            ambientContext = null;
            MAIN.removeCallbacks(CHECK_AMBIENT);
            if (allowsAmbient(app)) speak(app, text);
            return;
        }
        boolean polling = ambientText != null;
        ambientText = text;
        ambientQueuedAt = SystemClock.uptimeMillis();
        ambientContext = app;
        if (!polling) MAIN.postDelayed(CHECK_AMBIENT, AMBIENT_POLL_MS);
    }

    private static synchronized void checkAmbient() {
        if (ambientText == null || ambientContext == null) return;
        boolean fresh = SystemClock.uptimeMillis() - ambientQueuedAt <= AMBIENT_MAX_WAIT_MS;
        if (fresh && (LazarilloInCallService.currentCall() != null || MicBusy.now())) {
            MAIN.postDelayed(CHECK_AMBIENT, AMBIENT_POLL_MS);
            return;
        }
        String text = ambientText;
        Context app = ambientContext;
        ambientText = null;
        ambientContext = null;
        if (fresh && allowsAmbient(app)) speak(app, text);
    }

    private static boolean allowsAmbient(Context c) {
        AudioManager am = c.getSystemService(AudioManager.class);
        return !NoticeActivity.isShowing() && !LazarilloStore.isTemporaryQuietActive(c)
                && (am == null || am.getRingerMode() == AudioManager.RINGER_MODE_NORMAL);
    }

    // ---- Elección de voz TTS: primero sin conexión ----------------------------------------------

    /**
     * Puntuación pura de una voz candidata; -1 si no es española. Una voz
     * instalada (sin red) siempre gana a una de red, por buena que sea esta:
     * el móvil de la persona mayor puede no tener conexión. Solo si no hay
     * ninguna local se acepta una de red, como hasta ahora.
     */
    static int spanishVoiceScore(String language, String country, boolean networkRequired,
                                 boolean notInstalled, int quality, String name) {
        if (language == null || !"es".equalsIgnoreCase(language)) return -1;
        int score = quality;
        if (!networkRequired && !notInstalled) score += 10_000;
        if ("ES".equalsIgnoreCase(country)) score += 200;
        String lower = name == null ? "" : name.toLowerCase(Locale.ROOT);
        if (lower.contains("wavenet") || lower.contains("neural")) score += 150;
        return score;
    }

    private static int score(Voice voice) {
        Locale loc = voice.getLocale();
        Set<String> features = voice.getFeatures();
        boolean notInstalled = features != null
                && features.contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED);
        return spanishVoiceScore(
                loc == null ? null : loc.getLanguage(),
                loc == null ? null : loc.getCountry(),
                voice.isNetworkConnectionRequired(), notInstalled,
                voice.getQuality(), voice.getName());
    }

    /** True si la voz es española, local y está instalada (sin conexión). */
    static boolean isOfflineSpanishVoice(Voice voice) {
        if (voice == null) return false;
        Locale loc = voice.getLocale();
        Set<String> features = voice.getFeatures();
        boolean notInstalled = features != null
                && features.contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED);
        return VoiceCheck.isOfflineSpanish(
                loc == null ? null : loc.getLanguage(),
                voice.isNetworkConnectionRequired(), notInstalled);
    }

    /**
     * Elige la mejor voz española sin conexión; false (sin tocar la voz
     * actual) si no hay ninguna. Lo usa {@link VoiceCheck}.
     */
    static boolean selectOfflineSpanishVoice(TextToSpeech engine) {
        try {
            if (engine.getVoices() == null) return isOfflineSpanishVoice(engine.getVoice());
            Voice best = null;
            int bestScore = -1;
            for (Voice voice : engine.getVoices()) {
                if (!isOfflineSpanishVoice(voice)) continue;
                int score = score(voice);
                if (score > bestScore) {
                    bestScore = score;
                    best = voice;
                }
            }
            return best != null && engine.setVoice(best) == TextToSpeech.SUCCESS
                    && isOfflineSpanishVoice(engine.getVoice());
        } catch (RuntimeException ignored) {
            return false;
        }
    }

    private static void speakLocalized(String text, Runnable onDone, Locale wanted) {
        Locale spoken = wanted;
        boolean selected = tts.setLanguage(wanted) >= TextToSpeech.LANG_AVAILABLE;
        boolean hasVoice = selectWarmestVoice(tts, wanted);
        if (wanted.equals(Locale.ITALY) && !selected && !hasVoice) {
            spoken = new Locale("es", "ES");
            tts.setLanguage(spoken);
            selectWarmestVoice(tts, spoken);
        }
        speakNow(humanizePhoneNumbersForSpeech(text, spoken.equals(Locale.ITALY)), onDone);
    }

    private static boolean selectWarmestVoice(TextToSpeech engine, Locale wanted) {
        try {
            if (engine.getVoices() == null) return false;
            Voice best = null;
            int bestScore = -1;
            for (Voice v : engine.getVoices()) {
                Locale locale = v.getLocale();
                if (locale == null || !wanted.getLanguage().equalsIgnoreCase(locale.getLanguage())) continue;
                int value = Locale.ITALY.equals(wanted) ? v.getQuality() : score(v);
                if (Locale.ITALY.equals(wanted)) {
                    if (!v.isNetworkConnectionRequired() && (v.getFeatures() == null
                            || !v.getFeatures().contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED))) value += 10_000;
                    if ("IT".equalsIgnoreCase(locale.getCountry())) value += 200;
                }
                if (value > bestScore) {
                    bestScore = value;
                    best = v;
                }
            }
            return best != null && engine.setVoice(best) == TextToSpeech.SUCCESS;
        } catch (RuntimeException ignored) {
            return false;
        }
    }

    private static final String[] SPANISH_DIGITS = {
            "cero", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve"
    };

    private static final String[] ITALIAN_DIGITS = {
            "zero", "uno", "due", "tre", "quattro", "cinque", "sei", "sette", "otto", "nove"
    };

    private static final java.util.regex.Pattern PHONE_IN_SPEECH = java.util.regex.Pattern.compile(
            "(?<![0-9:])(?:\\+(?:34|39)[\\s-]*)?([0-9][0-9\\s-]{5,16}[0-9])(?![0-9:])");

    /**
     * Converts any 6..13 digit phone number (e.g. "622 331 204") into blocks of three in the selected language
     * ("seis dos dos, tres tres uno, dos cero cuatro") so TTS never says "seiscientos millones...".
     */
    public static String humanizePhoneNumbersForSpeech(String text) {
        return humanizePhoneNumbersForSpeech(text, Language.italian());
    }

    private static String humanizePhoneNumbersForSpeech(String text, boolean italian) {
        String[] wordsForDigits = italian ? ITALIAN_DIGITS : SPANISH_DIGITS;
        if (text == null || text.isEmpty()) return "";
        java.util.regex.Matcher m = PHONE_IN_SPEECH.matcher(text);
        StringBuffer out = new StringBuffer();
        while (m.find()) {
            String digits = m.group(1).replaceAll("[^0-9]", "");
            if (digits.length() == 11 && digits.startsWith("34")) {
                digits = digits.substring(2);
            }
            if (digits.length() >= 6 && digits.length() <= 13) {
                StringBuilder words = new StringBuilder();
                for (int i = 0; i < digits.length(); i++) {
                    int d = digits.charAt(i) - '0';
                    words.append(wordsForDigits[d]);
                    if (i < digits.length() - 1) {
                        words.append(((i + 1) % 3 == 0) ? ", " : " ");
                    }
                }
                m.appendReplacement(out, java.util.regex.Matcher.quoteReplacement(words.toString()));
            }
        }
        m.appendTail(out);
        return out.toString();
    }
}
