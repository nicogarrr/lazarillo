package org.lazarillo.os;

import android.content.Context;
import android.media.AudioManager;
import android.os.Handler;
import android.os.LocaleList;
import android.os.Looper;
import android.os.SystemClock;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.speech.tts.Voice;
import android.util.Log;

import java.util.Locale;

/**
 * Speaks aloud with the warmest voice installed on the phone for the app
 * language (Android TextToSpeech): Spanish, or Italian when the phone is
 * in Italian (AbueloOS 3.4.1). Spanish is the fallback.
 */
public final class VoiceSpeaker {
    private static final String TAG = "LazarilloVoice";
    private static TextToSpeech tts;
    private static boolean ttsReady = false;
    private static String pendingText = null;
    /** Aviso al terminar la frase (agenda: spoken_at solo si la voz acabó, §3). */
    private static Runnable pendingDone = null;
    private static long utteranceSeq = 0L;

    private VoiceSpeaker() {}

    public static synchronized void speak(Context c, String text) {
        speakWithCallback(c, text, null);
    }

    /**
     * Como speak, pero {@code onDone} solo se llama si la frase terminó de
     * decirse entera. Si el TTS no arranca o la frase se corta, no se
     * llama: nadie marca «dicho en voz alta» sin que sonara.
     */
    public static synchronized void speakWithCallback(Context c, String text, Runnable onDone) {
        if (text == null || text.trim().isEmpty()) return;
        Context app = c.getApplicationContext();
        LocaleList locales = app.getResources().getConfiguration().getLocales();
        if (!locales.isEmpty()) Language.select(locales.get(0));
        if (tts == null) {
            pendingText = humanizePhoneNumbersForSpeech(text);
            pendingDone = onDone;
            LazarilloCoreService.enforceSafeState(app, "tts_init");
            tts = new TextToSpeech(app, status -> {
                synchronized (VoiceSpeaker.class) {
                    if (status == TextToSpeech.SUCCESS && tts != null) {
                        tts.setLanguage(Language.locale());
                        selectWarmestVoice(tts, Language.locale());
                        tts.setSpeechRate(0.91f);
                        tts.setPitch(0.98f);
                        tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                            @Override public void onStart(String id) {}
                            @Override public void onDone(String id) { fireDone(id); }
                            @Override public void onError(String id) { dropDone(id); }
                        });
                        ttsReady = true;
                        if (pendingText != null) {
                            String textToSpeak = pendingText;
                            Runnable done = pendingDone;
                            pendingText = null;
                            pendingDone = null;
                            speakNow(textToSpeak, done);
                        }
                    }
                }
            });
        } else if (ttsReady) {
            tts.setLanguage(Language.locale());
            selectWarmestVoice(tts, Language.locale());
            LazarilloCoreService.enforceSafeState(app, "tts_speak");
            speakNow(humanizePhoneNumbersForSpeech(text), onDone);
        } else {
            pendingText = humanizePhoneNumbersForSpeech(text);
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
            if (id == null || !id.equals(doneUtteranceId)) return;
            done = doneCallback;
            doneUtteranceId = null;
            doneCallback = null;
        }
        if (done != null) done.run();
    }

    private static synchronized void dropDone(String id) {
        if (id != null && id.equals(doneUtteranceId)) {
            doneUtteranceId = null;
            doneCallback = null;
        }
    }

    public static synchronized void stop() {
        if (tts != null && ttsReady) {
            tts.stop();
        }
    }

    // ---- Voz ambiental (avisos que llegan solos) -------------------------------------------------

    private static final long AMBIENT_POLL_MS = 2_000L;
    /** Si la llamada dura más que esto, el aviso hablado se descarta. */
    private static final long AMBIENT_MAX_WAIT_MS = 2 * 60_000L;
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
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

    private static void selectWarmestVoice(TextToSpeech engine, Locale wanted) {
        try {
            if (engine.getVoices() == null) return;
            Voice best = null;
            int bestScore = -1;
            for (Voice v : engine.getVoices()) {
                Locale loc = v.getLocale();
                if (loc != null && wanted.getLanguage().equalsIgnoreCase(loc.getLanguage())) {
                    int score = v.getQuality();
                    if (wanted.getCountry().equalsIgnoreCase(loc.getCountry())) score += 200;
                    if (v.getName().toLowerCase().contains("network")
                            || v.getName().toLowerCase().contains("wavenet")
                            || v.getName().toLowerCase().contains("neural")) {
                        score += 150;
                    }
                    if (score > bestScore) {
                        bestScore = score;
                        best = v;
                    }
                }
            }
            if (best != null) {
                engine.setVoice(best);
            }
        } catch (RuntimeException ignored) {}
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
     * Converts any 6..13 digit phone number (e.g. "622 331 204") into natural Spanish blocks of three
     * ("seis dos dos, tres tres uno, dos cero cuatro") so TTS never says "seiscientos millones...".
     */
    public static String humanizePhoneNumbersForSpeech(String text) {
        if (text == null || text.isEmpty()) return "";
        java.util.regex.Matcher m = PHONE_IN_SPEECH.matcher(text);
        StringBuffer out = new StringBuffer();
        while (m.find()) {
            String digits = m.group(1).replaceAll("[^0-9]", "");
            if (digits.length() == 11 && digits.startsWith("34")) {
                digits = digits.substring(2);
            }
            String[] digitWords = Language.italian() ? ITALIAN_DIGITS : SPANISH_DIGITS;
            if (digits.length() >= 6 && digits.length() <= 13) {
                StringBuilder words = new StringBuilder();
                for (int i = 0; i < digits.length(); i++) {
                    int d = digits.charAt(i) - '0';
                    words.append(digitWords[d]);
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
