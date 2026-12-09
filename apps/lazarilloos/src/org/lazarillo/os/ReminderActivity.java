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
 */
public final class ReminderActivity extends Activity {
    public static final String EXTRA_POST_CALL = "post_call";
    public static final String EXTRA_LOUD_ALARM = "loud_alarm";

    private MediaPlayer voicePlayer;
    private Ringtone chime;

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
        stopAudio();
        super.onDestroy();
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
