package org.lazarillo.os;

import android.app.Activity;
import android.os.Bundle;
import android.text.format.DateFormat;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.List;
import java.util.Locale;

/**
 * DESPERTADOR: she sets her own wake-up alarms, with no wheels, keyboards or system dialogs.
 * - Her alarms (at most elders.max_elder_alarms) as big cards "⏰ 8:30" with QUITAR.
 * - While she can add more: the time in huge digits, giant + / − keys (hours one by one,
 *   minutes in steps of 15) and a single GUARDAR.
 * Every change is said aloud. A saved alarm is armed here at once (it rings without internet)
 * and uploaded on the next sync (kind = alarm, created_by = elder).
 */
public final class AlarmSetupActivity extends Activity {
    private static final int MINUTE_STEP = 15;

    private LinearLayout content;
    private TextView status;
    /** Time being edited, kept across redraws. */
    private int hour = 8;
    private int minute = 0;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        if (savedInstanceState != null) {
            hour = savedInstanceState.getInt("hour", hour);
            minute = savedInstanceState.getInt("minute", minute);
        }
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(getColor(R.color.page));
        Ui.applySafeInsets(root, 16, 12, 12);

        TextView title = Ui.text(this, getString(R.string.alarm_setup_title), 30, R.color.ink, Ui.WEIGHT_HEAVY);
        title.setGravity(Gravity.CENTER);
        root.addView(title, matchWrap(0));

        // Scrolls only as a safety net on very small screens; at the usual sizes everything fits.
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        scroll.addView(content);
        root.addView(scroll, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        status = Ui.text(this, "", 22, R.color.call_green_dark, Ui.WEIGHT_BOLD);
        status.setGravity(Gravity.CENTER);
        status.setVisibility(View.GONE);
        root.addView(status, matchWrap(8));

        root.addView(Ui.buildHomeButton(this), matchWrap(10));
        setContentView(root);
        Ui.darkSystemBarIcons(this);

        render();
        if (isAtLimit()) VoiceSpeaker.speak(this, limitText());
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        out.putInt("hour", hour);
        out.putInt("minute", minute);
    }

    private boolean isAtLimit() {
        return LazarilloStore.elderAlarms(this).size() >= LazarilloStore.maxElderAlarms(this);
    }

    private String limitText() {
        int count = LazarilloStore.elderAlarms(this).size();
        return count <= 1 ? getString(R.string.alarm_limit_one) : getString(R.string.alarm_limit_many, count);
    }

    /** Draws her alarms and, while she can add more, the editor; otherwise the limit phrase. */
    private void render() {
        content.removeAllViews();
        for (LazarilloStore.ReminderItem r : LazarilloStore.elderAlarms(this)) {
            content.addView(alarmCard(r), matchWrap(10));
        }
        if (isAtLimit()) {
            TextView limit = Ui.text(this, limitText(), 26, R.color.warn_ink, Ui.WEIGHT_HEAVY);
            limit.setGravity(Gravity.CENTER);
            limit.setBackground(Ui.rounded(this, R.color.warn_bg, 20));
            int p = Ui.dp(this, 18);
            limit.setPadding(p, p, p, p);
            content.addView(limit, matchWrap(16));
        } else {
            content.addView(editor(), matchWrap(12));
        }
    }

    private View alarmCard(LazarilloStore.ReminderItem r) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.HORIZONTAL);
        card.setGravity(Gravity.CENTER_VERTICAL);
        card.setBackground(Ui.rounded(this, R.color.card, 22));
        int p = Ui.dp(this, 12);
        card.setPadding(Ui.dp(this, 18), p, p, p);
        card.setElevation(Ui.dp(this, 3));

        TextView time = Ui.text(this, getString(R.string.alarm_card, displayTime(r.timeHm)), 40,
                R.color.ink, Ui.WEIGHT_HEAVY);
        time.setMaxLines(1);
        card.addView(time, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));

        TextView remove = Ui.text(this, getString(R.string.alarm_remove), 22, R.color.on_danger, Ui.WEIGHT_HEAVY);
        remove.setGravity(Gravity.CENTER);
        int bp = Ui.dp(this, 16);
        remove.setPadding(bp, Ui.dp(this, 14), bp, Ui.dp(this, 18));
        remove.setMinHeight(Ui.dp(this, 68));
        Ui.styleColoredCard(remove, R.color.danger, R.color.danger_dark, 18f, () -> removeAlarm(r));
        card.addView(remove, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        return card;
    }

    private View editor() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER_HORIZONTAL);
        box.setBackground(Ui.rounded(this, R.color.card, 24));
        int p = Ui.dp(this, 12);
        box.setPadding(p, p, p, p);

        TextView time = Ui.text(this, "", 88, R.color.ink, Ui.WEIGHT_HEAVY);
        time.setGravity(Gravity.CENTER);
        time.setMaxLines(1);
        time.setAutoSizeTextTypeUniformWithConfiguration(48, 88, 2, TypedValue.COMPLEX_UNIT_DIP);
        box.addView(time, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, Ui.dp(this, 104)));
        TextView period = Ui.text(this, "", 24, R.color.ink_muted, Ui.WEIGHT_BOLD);
        period.setGravity(Gravity.CENTER);
        box.addView(period, matchWrap(0));
        Runnable show = () -> {
            time.setText(displayTime(hour, minute));
            period.setText(SpokenTime.dayPeriod(hour));
        };
        show.run();

        LinearLayout steppers = new LinearLayout(this);
        steppers.setOrientation(LinearLayout.HORIZONTAL);
        steppers.addView(stepper(R.string.alarm_hours, () -> {
            hour = (hour + 1) % 24;
            show.run();
        }, () -> {
            hour = (hour + 23) % 24;
            show.run();
        }), new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        View gap = new View(this);
        steppers.addView(gap, new LinearLayout.LayoutParams(Ui.dp(this, 12), 1));
        steppers.addView(stepper(R.string.alarm_minutes, () -> {
            minute = (minute / MINUTE_STEP * MINUTE_STEP + MINUTE_STEP) % 60;
            show.run();
        }, () -> {
            minute = (minute / MINUTE_STEP * MINUTE_STEP + 60 - MINUTE_STEP) % 60;
            show.run();
        }), new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        box.addView(steppers, matchWrap(10));

        TextView save = Ui.text(this, "✅  " + getString(R.string.alarm_save), 30, R.color.on_green, Ui.WEIGHT_HEAVY);
        save.setGravity(Gravity.CENTER);
        save.setMinHeight(Ui.dp(this, 88));
        Ui.styleColoredCard(save, R.color.call_green, R.color.call_green_dark, 24f, this::saveAlarm);
        box.addView(save, matchWrap(14));
        return box;
    }

    /** "+" above the label, "−" below: one column per unit. */
    private View stepper(int labelRes, Runnable plus, Runnable minus) {
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.addView(stepKey("+", plus), matchWrap(0));
        TextView label = Ui.text(this, getString(labelRes), 20, R.color.ink_muted, Ui.WEIGHT_HEAVY);
        label.setGravity(Gravity.CENTER);
        col.addView(label, matchWrap(6));
        col.addView(stepKey("−", minus), matchWrap(6));
        return col;
    }

    private View stepKey(String sign, Runnable onPress) {
        TextView key = Ui.text(this, sign, 48, R.color.on_band, Ui.WEIGHT_HEAVY);
        key.setGravity(Gravity.CENTER);
        key.setMinHeight(Ui.dp(this, 80));
        key.setPadding(0, 0, 0, Ui.dp(this, 6));
        key.setContentDescription(sign.equals("+") ? "más" : "menos");
        Ui.styleColoredCard(key, R.color.photos_blue, R.color.photos_blue_dark, 20f, onPress);
        return key;
    }

    private void saveAlarm() {
        String hm = String.format(Locale.ROOT, "%02d:%02d", hour, minute);
        if (isAtLimit()) { // e.g. the family lowered the limit while this screen was open
            render();
            say(limitText());
            return;
        }
        for (LazarilloStore.ReminderItem r : LazarilloStore.elderAlarms(this)) {
            if (hm.equals(r.timeHm)) {
                say(getString(R.string.alarm_duplicate, SpokenTime.of(hour, minute)));
                return;
            }
        }
        LazarilloStore.ReminderItem item = LazarilloStore.addElderAlarm(this, hm, getString(R.string.alarm_title));
        ReminderScheduler.scheduleNext(this, item, false);
        LazarilloCoreService.requestSyncNow(this); // uploads it now if there is internet, later if not
        render();
        say(getString(R.string.alarm_saved, SpokenTime.of(hour, minute)));
    }

    private void removeAlarm(LazarilloStore.ReminderItem r) {
        LazarilloStore.removeReminder(this, r.id);
        ReminderScheduler.cancel(this, r.id);
        LazarilloCoreService.requestSyncNow(this);
        render();
        int mins = ReminderScheduler.parseHmToMinutes(r.timeHm);
        String when = mins < 0 ? r.timeHm : SpokenTime.of(mins / 60, mins % 60);
        say(getString(R.string.alarm_removed, when));
    }

    /** Shows the sentence on screen and says it aloud. */
    private void say(String text) {
        status.setText(text);
        status.setVisibility(View.VISIBLE);
        VoiceSpeaker.speak(this, text);
    }

    private String displayTime(String hm) {
        int mins = ReminderScheduler.parseHmToMinutes(hm);
        return mins < 0 ? hm : displayTime(mins / 60, mins % 60);
    }

    /** Same style as her home screen clock ("8:30", or "20:30" with the 24-hour setting). */
    private String displayTime(int h, int m) {
        int shown = DateFormat.is24HourFormat(this) ? h : (h % 12 == 0 ? 12 : h % 12);
        return String.format(Locale.ROOT, "%d:%02d", shown, m);
    }

    private LinearLayout.LayoutParams matchWrap(int topDp) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.topMargin = Ui.dp(this, topDp);
        return lp;
    }

    @Override
    public boolean dispatchKeyEvent(android.view.KeyEvent event) {
        return Ui.blockVolumeKeys(this, event) || super.dispatchKeyEvent(event);
    }
}
