package org.lazarillo.os;

import android.app.Activity;
import android.app.KeyguardManager;
import android.content.Intent;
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
 * - Only 2 unmistakable giant buttons: "SÍ, YA ME LA TOMÉ" / "AVÍSAME EN 15 MIN",
 *   plus, when the phone has a speech recognizer, "TOCA Y DI: YA ME LA TOMÉ": one
 *   tapped, permission-gated listening turn that confirms by voice through
 *   the very same path as the giant button (VoiceConfirm; never continuous).
 * Wake-up alarms (kind = alarm) get their own screen instead: good morning with today's date,
 * the alarm sound and a single "¡YA ME HE LEVANTADO!" (see showWakeUpAlarm),
 * with the same voice button when available.
 */
public final class ReminderActivity extends Activity {
    public static final String EXTRA_POST_CALL = "post_call";
    public static final String EXTRA_LOUD_ALARM = "loud_alarm";

    private MediaPlayer voicePlayer;
    private Ringtone chime;
    private VoiceConfirm voiceConfirm;
    private TextView voiceBtn;
    private String voiceIdle;
    private LazarilloStore.ReminderItem displayed;
    private String displayedOwner;
    private String displayedDay;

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
        showReminder();
    }

    // singleTop: un aviso entrante no puede aprovechar la escucha del anterior.
    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        closeVoice();
        stopWakeUpAlarm();
        familyVoicePlayed = false;
        setIntent(intent);
        showReminder();
    }

    @Override protected void onPause() {
        // El diálogo de permiso puede pausar la actividad antes de empezar a escuchar.
        if (voiceConfirm != null && voiceConfirm.isListening()) {
            closeVoice();
            voiceBtn.setText(voiceIdle);
        }
        super.onPause();
    }

    @Override protected void onStop() {
        closeVoice();
        super.onStop();
    }

    private void showReminder() {
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        String id = getIntent() != null ? getIntent().getStringExtra(MedicationAlarmReceiver.EXTRA_REMINDER_ID) : null;
        boolean loud = getIntent() != null && getIntent().getBooleanExtra(EXTRA_LOUD_ALARM, false);
        synchronized (LazarilloStore.class) {
            displayedOwner = LazarilloStore.elderId(this);
            displayedDay = LazarilloStore.reminderDay();
            // Nunca sustituir una id retirada por otra toma que esté cerca en el tiempo.
            displayed = "demo".equals(id)
                    ? new LazarilloStore.ReminderItem("demo", "15:00", "Medicina de hoy", "", "", false, "")
                    : LazarilloStore.findReminder(this, id);
        }
        LazarilloStore.ReminderItem item = displayed;
        if (item == null || item.id.isEmpty() || displayedDay.compareTo(item.confirmedDate) <= 0
                || (item.isOneDayOnly() && !displayedDay.equals(item.dateIso))) {
            finish();
            return;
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
                    LinearLayout.LayoutParams.MATCH_PARENT, Ui.dp(this, 160)));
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
        Ui.styleColoredCard(yesBtn, R.color.call_green, R.color.call_green, 24f,
                () -> confirm(target));
        root.addView(yesBtn, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        addVoiceButton(root, target, target.fastingAlert ? "Vale, no lo marco como entendido." :
                "Vale, no la marco como tomada. Si quieres, toca AVÍSAME EN 15 MINUTOS.");

        TextView snoozeBtn = Ui.text(this, "⏰  AVÍSAME EN 15 MINUTOS", 21, R.color.ink, Ui.WEIGHT_HEAVY);
        snoozeBtn.setGravity(Gravity.CENTER);
        snoozeBtn.setMinHeight(Ui.dp(this, 72));
        Ui.styleCard(v -> {
            if (target != displayed || isFinishing()) return;
            closeVoice();
            stopAudio();
            if (LazarilloStore.stillPending(this, target, displayedOwner, displayedDay)) {
                ReminderScheduler.snoozeMinutes(this, target.id, 15);
            }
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
        closeVoice();
        stopAudio();
        super.onDestroy();
    }

    /** Botón y voz confirman solo el aviso mostrado, una vez, antes de cualquier efecto. */
    private void confirm(LazarilloStore.ReminderItem target) {
        if (target != displayed || isFinishing() || isDestroyed()) return;
        closeVoice();
        stopWakeUpAlarm();
        if (!"demo".equals(target.id)) {
            String owner = displayedOwner;
            if (!LazarilloStore.confirmIfCurrent(this, target, owner, displayedDay)) {
                android.widget.Toast.makeText(this, "El aviso ha cambiado. No he registrado nada.",
                        android.widget.Toast.LENGTH_LONG).show();
                finish();
                return;
            }
            LazarilloStore.ReminderItem confirmed = target.withConfirmedDate(displayedDay);
            ReminderScheduler.scheduleNext(this, confirmed, true);
            if (!target.isAlarm()) MedEscalationRunner.onConfirmed(getApplicationContext(), target);
            new Thread(() -> FamilySyncClient.reportReminderConfirmed(getApplicationContext(), confirmed, owner),
                    target.isAlarm() ? "alarm-stopped" : "confirm-med").start();
        }
        finish();
    }

    // Un turno por toque y solo con permiso. El mensaje debe pedir exactamente
    // lo que se acepta; un «sí» aislado no sirve para registrar una toma.
    private void addVoiceButton(LinearLayout root, LazarilloStore.ReminderItem target, String noMessage) {
        if (!VoiceConfirm.available(this)) return;
        VoiceConfirmCore.Prompt prompt = target.isAlarm() ? VoiceConfirmCore.Prompt.ALARM
                : target.fastingAlert ? VoiceConfirmCore.Prompt.FASTING : VoiceConfirmCore.Prompt.MEDICATION;
        boolean medicine = prompt == VoiceConfirmCore.Prompt.MEDICATION;
        voiceIdle = medicine ? "🎤  TOCA Y DI:\n«YA ME LA TOMÉ»" : "🎤  TOCA Y DI QUE SÍ";
        String instruction = medicine ? "di «ya me la tomé»" : "di que sí";
        voiceBtn = Ui.text(this, voiceIdle, 23, R.color.on_green, Ui.WEIGHT_HEAVY);
        voiceBtn.setGravity(Gravity.CENTER);
        voiceBtn.setMinHeight(Ui.dp(this, 76));
        voiceBtn.setContentDescription(
                "Toca y " + instruction + ". El micrófono solo escucha cuando tocas este botón.");
        voiceConfirm = new VoiceConfirm(this, prompt, new VoiceConfirm.Listener() {
            @Override public void onListening() {
                stopWakeUpAlarm();
                voiceBtn.setText(medicine ? "🎤  TE ESCUCHO…\n«YA ME LA TOMÉ»" : "🎤  TE ESCUCHO… DI QUE SÍ");
            }

            @Override public void onYes() {
                confirm(target);
            }

            @Override public void onNo() {
                voiceBtn.setText(voiceIdle);
                VoiceSpeaker.speak(ReminderActivity.this, noMessage);
            }

            @Override public void onUnclear() {
                voiceBtn.setText(voiceIdle);
                VoiceSpeaker.speak(ReminderActivity.this, medicine
                        ? "No he registrado nada. Puedes usar los botones o tocar otra vez el micrófono."
                        : "No te he oído bien. Toca el botón grande, o toca el micrófono y di que sí.");
            }

            @Override public void onDenied() {
                voiceBtn.setText(voiceIdle);
                VoiceSpeaker.speak(ReminderActivity.this,
                        "Sin permiso de micrófono no puedo escucharte. Toca el botón grande.");
            }

            @Override public void onUnavailable() {
                voiceBtn.setText(voiceIdle);
                VoiceSpeaker.speak(ReminderActivity.this,
                        "Este móvil no puede escuchar por voz. Toca el botón grande.");
            }
        });
        Ui.styleColoredCard(voiceBtn, R.color.accent, R.color.accent, 24f,
                () -> voiceConfirm.tap());
        LinearLayout.LayoutParams vlp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        vlp.topMargin = Ui.dp(this, 12);
        root.addView(voiceBtn, vlp);
    }

    private void closeVoice() {
        if (voiceConfirm != null) voiceConfirm.close();
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions,
                                           int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == VoiceConfirm.REQUEST_RECORD_AUDIO && voiceConfirm != null) {
            boolean granted = grantResults.length > 0
                    && grantResults[0] == android.content.pm.PackageManager.PERMISSION_GRANTED;
            voiceConfirm.onPermissionResult(granted);
        }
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
        Ui.styleColoredCard(upBtn, R.color.call_green, R.color.call_green_dark, 28f,
                () -> confirm(item));
        root.addView(upBtn, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        // Tocar el micrófono ya es estar despierta: el ciclo de sonido se
        // para al escuchar (onListening) y la pantalla se queda con su
        // botón gigante si no se oyó claro.
        addVoiceButton(root, item,
                "Vale, sigues en la cama. Cuando te levantes, toca el botón grande.");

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
