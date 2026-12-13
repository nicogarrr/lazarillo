package org.lazarillo.os;

import android.app.Activity;
import android.app.KeyguardManager;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.media.AudioAttributes;
import android.media.MediaPlayer;
import android.media.Ringtone;
import android.media.RingtoneManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.WindowManager;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.io.File;
import java.io.IOException;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/**
 * Full-Screen Zero-Scroll Medication & Task Reminder:
 * - Shows real photo of the pharmacy pillbox (if uploaded by family)
 * - Plays real audio recorded by daughter/grandson (or warm spoken voice)
 * - Only 2 unmistakable giant buttons: "SÍ, YA ME LA TOMÉ" / "AVÍSAME EN 15 MIN".
 * Wake-up alarms (kind = alarm) get their own screen instead: good morning with today's date,
 * the alarm sound and a single "¡YA ME HE LEVANTADO!" (see showWakeUpAlarm).
 */
public final class ReminderActivity extends Activity {
    public static final String EXTRA_POST_CALL = "post_call";
    public static final String EXTRA_LOUD_ALARM = "loud_alarm";

    private MediaPlayer voicePlayer;
    private Ringtone chime;

    /** A wake-up alarm stops ringing by itself after this long. */
    private static final long ALARM_RING_MS = 10 * 60_000L;
    /** Alarm cycle: the alarm sound for a while, then a pause with the spoken greeting. */
    private static final long ALARM_SOUND_MS = 20_000L;
    private static final long ALARM_VOICE_MS = 9_000L;
    /** Time the greeting takes before the family recording starts. */
    private static final long GREETING_MS = 6_500L;
    private static final Locale SPANISH = new Locale("es", "ES");
    private final Handler alarmHandler = new Handler(Looper.getMainLooper());
    private boolean alarmRinging;
    private boolean familyVoicePlayed;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O_MR1) {
            setShowWhenLocked(true);
            setTurnScreenOn(true);
            KeyguardManager km = getSystemService(KeyguardManager.class);
            if (km != null) km.requestDismissKeyguard(this, null);
        }
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);

        String id = getIntent() != null ? getIntent().getStringExtra(MedicationAlarmReceiver.EXTRA_REMINDER_ID) : null;
        boolean loud = getIntent() != null && getIntent().getBooleanExtra(EXTRA_LOUD_ALARM, false);
        LazarilloStore.ReminderItem item = findById(id);
        if (item == null) {
            item = new LazarilloStore.ReminderItem("demo", "15:00", "Medicina de hoy", "", "", false, "");
        }
        if (item.isAlarm()) {
            showWakeUpAlarm(item, loud);
            return;
        }

        if (loud) {
            LazarilloCoreService.enforceSafeState(this, "medication_alarm");
            playGentleChime();
        }
        playFamilyVoiceOrSpeak(item);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(getColor(R.color.amber_bg));
        Ui.applySafeInsets(root, 20, 14, 16);

        TextView header = Ui.text(this, "💊 RECORDATORIO (" + item.timeHm + ")",
                22, R.color.amber_ink, Ui.WEIGHT_HEAVY);
        header.setGravity(Gravity.CENTER);
        root.addView(header);

        LinearLayout center = new LinearLayout(this);
        center.setOrientation(LinearLayout.VERTICAL);
        center.setGravity(Gravity.CENTER);

        // Real pillbox photo if family photographed the box, otherwise clear pill symbol
        Bitmap boxBmp = loadBitmapIfExists(item.boxPhotoPath);
        if (boxBmp != null) {
            ImageView boxImg = new ImageView(this);
            boxImg.setImageBitmap(boxBmp);
            boxImg.setScaleType(ImageView.ScaleType.FIT_CENTER);
            center.addView(boxImg, new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, Ui.dp(this, 190)));
        } else {
            TextView icon = Ui.text(this, item.fastingAlert ? "🩸" : "💊", 68, R.color.ink, Ui.WEIGHT_BOLD);
            icon.setGravity(Gravity.CENTER);
            center.addView(icon);
        }

        TextView titleCard = Ui.text(this, item.title.toUpperCase(), 30, R.color.ink, Ui.WEIGHT_HEAVY);
        titleCard.setBackground(Ui.rounded(this, R.color.card, 20));
        int tp = Ui.dp(this, 18);
        titleCard.setPadding(tp, tp, tp, tp);
        titleCard.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        tlp.topMargin = Ui.dp(this, 14);
        center.addView(titleCard, tlp);

        TextView question = Ui.text(this,
                item.fastingAlert ? "Recuerda no desayunar antes de ir." : "¿Te la has tomado ya?",
                24, R.color.amber_ink, Ui.WEIGHT_BOLD);
        question.setGravity(Gravity.CENTER);
        question.setPadding(0, Ui.dp(this, 14), 0, 0);
        center.addView(question);

        root.addView(center, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        final LazarilloStore.ReminderItem target = item;
        TextView yesBtn = Ui.text(this,
                item.fastingAlert ? "✅  ENTENDIDO" : "✅  SÍ, YA ME LA TOMÉ",
                25, R.color.on_green, Ui.WEIGHT_HEAVY);
        yesBtn.setGravity(Gravity.CENTER);
        yesBtn.setMinHeight(Ui.dp(this, 92));
        Ui.styleColoredCard(yesBtn, R.color.call_green, R.color.call_green, 24f, () -> {
            stopAudio();
            String today = new SimpleDateFormat("yyyy-MM-dd", Locale.US).format(new Date());
            if (!"demo".equals(target.id)) { // the family menu's test screen is not a real reminder
                LazarilloStore.markReminderConfirmed(this, target.id, today);
                ReminderScheduler.scheduleNext(this, target.withConfirmedDate(today), true);
                // Si la familia ya recibió el aviso de sin confirmar (027),
                // la confirmación tardía lo cierra por la misma vía; sin flag
                // o sin aviso previo es un no-op.
                MedEscalationRunner.onConfirmed(getApplicationContext(), target);
                new Thread(() -> FamilySyncClient.reportReminderConfirmed(getApplicationContext(), target.id),
                        "confirm-med").start();
            }
            finish();
        });
        root.addView(yesBtn, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        TextView snoozeBtn = Ui.text(this, "⏰  AVÍSAME EN 15 MINUTOS", 21, R.color.ink, Ui.WEIGHT_HEAVY);
        snoozeBtn.setGravity(Gravity.CENTER);
        snoozeBtn.setMinHeight(Ui.dp(this, 72));
        Ui.styleCard(v -> {
            stopAudio();
            if (!"demo".equals(target.id)) ReminderScheduler.snoozeMinutes(this, target.id, 15);
            finish();
        }, snoozeBtn, 20f);
        LinearLayout.LayoutParams slp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        slp.topMargin = Ui.dp(this, 12);
        root.addView(snoozeBtn, slp);

        setContentView(root);

        Ui.darkSystemBarIcons(this);
    }

    @Override
    protected void onDestroy() {
        alarmRinging = false;
        alarmHandler.removeCallbacksAndMessages(null);
        stopAudio();
        super.onDestroy();
    }

    // ---- Wake-up alarm -----------------------------------------------------------------------

    /**
     * "Buenos días, Carmen. Hoy es martes, 8 de diciembre": the alarm sound and the greeting take
     * turns (then the family recording, if the alarm has one) until she taps the only button, or
     * for 10 minutes at most. Tapping it fills confirmed_date so the family sees she switched it off.
     */
    private void showWakeUpAlarm(LazarilloStore.ReminderItem item, boolean loud) {
        String day = new SimpleDateFormat("EEEE, d 'de' MMMM", SPANISH).format(new Date());
        String greeting = getString(R.string.alarm_greeting, LazarilloStore.elderName(this), day);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(getColor(R.color.amber_bg));
        Ui.applySafeInsets(root, 20, 14, 16);

        LinearLayout center = new LinearLayout(this);
        center.setOrientation(LinearLayout.VERTICAL);
        center.setGravity(Gravity.CENTER);
        TextView sun = Ui.text(this, "☀️", 96, R.color.ink, Ui.WEIGHT_BOLD);
        sun.setGravity(Gravity.CENTER);
        center.addView(sun);
        TextView text = Ui.text(this, greeting, 34, R.color.amber_ink, Ui.WEIGHT_HEAVY);
        text.setGravity(Gravity.CENTER);
        text.setPadding(0, Ui.dp(this, 18), 0, 0);
        center.addView(text);
        root.addView(center, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        TextView upBtn = Ui.text(this, getString(R.string.alarm_stop), 30, R.color.on_green, Ui.WEIGHT_HEAVY);
        upBtn.setGravity(Gravity.CENTER);
        upBtn.setMinHeight(Ui.dp(this, 132));
        Ui.styleColoredCard(upBtn, R.color.call_green, R.color.call_green_dark, 28f, () -> {
            stopWakeUpAlarm();
            String today = new SimpleDateFormat("yyyy-MM-dd", Locale.US).format(new Date());
            LazarilloStore.markReminderConfirmed(this, item.id, today);
            ReminderScheduler.scheduleNext(this, item.withConfirmedDate(today), true);
            new Thread(() -> FamilySyncClient.reportAlarmStopped(getApplicationContext(), item.id),
                    "alarm-stopped").start();
            finish();
        });
        root.addView(upBtn, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        setContentView(root);
        Ui.darkSystemBarIcons(this);

        if (!loud) { // opened by hand, not by the alarm: just the greeting
            VoiceSpeaker.speak(this, greeting);
            return;
        }
        LazarilloCoreService.enforceSafeState(this, "wake_up_alarm");
        alarmRinging = true;
        alarmSoundPhase(greeting, item.voiceUrl);
        alarmHandler.postDelayed(() -> {
            // Ten minutes without an answer: silence. The screen stays so she can still tap it,
            // but may turn off again; the family sees the alarm was not switched off.
            stopWakeUpAlarm();
            getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        }, ALARM_RING_MS);
    }

    private void alarmSoundPhase(String greeting, String voiceUrl) {
        if (!alarmRinging) return;
        playLoopingAlarm();
        alarmHandler.postDelayed(() -> alarmVoicePhase(greeting, voiceUrl), ALARM_SOUND_MS);
    }

    private void alarmVoicePhase(String greeting, String voiceUrl) {
        if (!alarmRinging) return;
        stopAudio();
        VoiceSpeaker.speak(this, greeting);
        Runnable next = () -> alarmSoundPhase(greeting, voiceUrl);
        if (!familyVoicePlayed && voiceUrl != null && !voiceUrl.isEmpty()) {
            familyVoicePlayed = true; // once: a recording on every cycle would be too much
            alarmHandler.postDelayed(() -> playFamilyRecording(voiceUrl, next), GREETING_MS);
        } else {
            alarmHandler.postDelayed(next, ALARM_VOICE_MS);
        }
    }

    /** family_voice_audio_url, streamed (needs internet; without it the cycle just goes on). */
    private void playFamilyRecording(String url, Runnable then) {
        if (!alarmRinging) return;
        Runnable fallback = () -> {
            if (alarmRinging) then.run();
        };
        alarmHandler.postDelayed(fallback, 45_000L); // a recording that never loads or ends
        try {
            voicePlayer = new MediaPlayer();
            voicePlayer.setAudioAttributes(new AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_ALARM)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                    .build());
            voicePlayer.setDataSource(url);
            voicePlayer.setOnPreparedListener(MediaPlayer::start);
            MediaPlayer.OnCompletionListener done = mp -> {
                alarmHandler.removeCallbacks(fallback);
                alarmHandler.postDelayed(fallback, 2_000L);
            };
            voicePlayer.setOnCompletionListener(done);
            voicePlayer.setOnErrorListener((mp, what, extra) -> {
                done.onCompletion(mp);
                return true;
            });
            voicePlayer.prepareAsync();
        } catch (IOException | RuntimeException e) {
            alarmHandler.removeCallbacks(fallback);
            alarmHandler.post(fallback);
        }
    }

    /** The same alarm sound as the medicine alarms, repeating until it is stopped. */
    private void playLoopingAlarm() {
        playGentleChime();
        try {
            if (chime != null) chime.setLooping(true);
        } catch (RuntimeException ignored) {}
    }

    private void stopWakeUpAlarm() {
        alarmRinging = false;
        alarmHandler.removeCallbacksAndMessages(null);
        stopAudio();
        VoiceSpeaker.stop();
    }

    private LazarilloStore.ReminderItem findById(String id) {
        if ("demo".equals(id)) return null; // family menu test: always the sample medicine
        if (id != null) {
            for (LazarilloStore.ReminderItem r : LazarilloStore.reminders(this)) {
                if (id.equals(r.id)) return r;
            }
        }
        return ReminderScheduler.findContextualDueReminder(this);
    }

    private Bitmap loadBitmapIfExists(String path) {
        if (path == null || path.isEmpty()) return null;
        File f = new File(path);
        return f.exists() ? BitmapFactory.decodeFile(f.getAbsolutePath()) : null;
    }

    private void playGentleChime() {
        try {
            Uri uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM);
            if (uri == null) uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION);
            chime = RingtoneManager.getRingtone(this, uri);
            if (chime != null) {
                chime.setAudioAttributes(new AudioAttributes.Builder()
                        .setUsage(AudioAttributes.USAGE_ALARM)
                        .build());
                chime.play();
            }
        } catch (RuntimeException ignored) {}
    }

    private void playFamilyVoiceOrSpeak(LazarilloStore.ReminderItem item) {
        if (item.voicePath != null && !item.voicePath.isEmpty() && new File(item.voicePath).exists()) {
            try {
                voicePlayer = new MediaPlayer();
                voicePlayer.setAudioAttributes(new AudioAttributes.Builder()
                        .setUsage(AudioAttributes.USAGE_ALARM)
                        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                        .build());
                voicePlayer.setDataSource(item.voicePath);
                voicePlayer.prepare();
                voicePlayer.start();
                return;
            } catch (IOException | RuntimeException ignored) {}
        }
        String elder = LazarilloStore.elderName(this);
        String msg = item.fastingAlert
                ? (elder + ", recuerda que hoy tienes analítica en ayunas. No desayunes antes de ir.")
                : (elder + ", son las " + item.timeHm + ". Te toca " + item.title + ". ¿Te la has tomado ya?");
        VoiceSpeaker.speak(this, msg);
    }

    private void stopAudio() {
        try {
            if (chime != null && chime.isPlaying()) chime.stop();
        } catch (RuntimeException ignored) {}
        try {
            if (voicePlayer != null) {
                voicePlayer.stop();
                voicePlayer.release();
            }
        } catch (RuntimeException ignored) {}
        voicePlayer = null;
    }

    @Override
    public boolean dispatchKeyEvent(android.view.KeyEvent event) {
        return Ui.blockVolumeKeys(this, event) || super.dispatchKeyEvent(event);
    }
}
