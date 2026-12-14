package org.lazarillo.os;

import android.annotation.SuppressLint;
import android.content.Context;
import android.content.Intent;
import android.os.BatteryManager;
import android.text.format.DateFormat;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/**
 * Ultra-clean high-contrast top band: ONLY big Clock, Day/Date, and explicit Battery.
 * Zero visual clutter. Holding the right side for 4 seconds opens the hidden family admin panel.
 */
final class Header {
    private static final int LOW_BATTERY_PERCENT = 20;
    private static final Locale SPANISH = new Locale("es", "ES");

    final LinearLayout view;
    private final TextView clock;
    private final TextView dayAndDate;
    private final TextView battery;
    private final TextView nextAlarm;
    private final Context c;
    private int baseVertPad;

    @SuppressLint("ClickableViewAccessibility")
    Header(Context c, Runnable onHiddenFamilyHoldStart, Runnable onHiddenFamilyHoldCancel) {
        this.c = c;
        view = new LinearLayout(c);
        view.setOrientation(LinearLayout.HORIZONTAL);
        view.setGravity(Gravity.CENTER_VERTICAL);
        view.setBackgroundColor(c.getColor(R.color.band));
        int side = Ui.dp(c, 18);
        baseVertPad = Ui.dp(c, 12);
        view.setPadding(side, baseVertPad, side, baseVertPad);

        clock = Ui.text(c, "", 56, R.color.on_band, Ui.WEIGHT_HEAVY);
        clock.setMaxLines(1);
        // AbueloOS 3.4 (TitleBar): en pantalla estrecha el reloj se
        // auto-ajusta en vez de recortar el día y la batería.
        if (Ui.isTiny(c)) {
            clock.setAutoSizeTextTypeUniformWithConfiguration(28, 56, 1,
                    TypedValue.COMPLEX_UNIT_SP);
        }
        clock.setContentDescription(c.getString(R.string.clock_description));
        view.addView(clock);

        LinearLayout right = new LinearLayout(c);
        right.setOrientation(LinearLayout.VERTICAL);
        dayAndDate = oneLine(Ui.text(c, "", 22, R.color.band_accent, Ui.WEIGHT_BOLD), 22);
        battery = oneLine(Ui.text(c, "", 20, R.color.band_ok, Ui.WEIGHT_BOLD), 20);
        right.addView(dayAndDate, line(c, 28, 0));
        right.addView(battery, line(c, 30, 4));
        nextAlarm = oneLine(Ui.text(c, "", 19, R.color.band_accent, Ui.WEIGHT_BOLD), 19);
        nextAlarm.setVisibility(View.GONE);
        right.addView(nextAlarm, line(c, 26, 2));

        // Hidden 4-second hold on right side of header for family technicians only
        right.setOnTouchListener((v, e) -> {
            int action = e.getActionMasked();
            if (action == MotionEvent.ACTION_DOWN) {
                onHiddenFamilyHoldStart.run();
            } else if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                onHiddenFamilyHoldCancel.run();
            }
            return true;
        });

        LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(
                0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        rlp.setMarginStart(Ui.dp(c, 16));
        view.addView(right, rlp);
    }

    void setTopInset(int top) {
        int side = Ui.dp(c, 18);
        view.setPadding(side, top + baseVertPad, side, baseVertPad);
    }

    void refreshClock() {
        String pattern = DateFormat.is24HourFormat(c) ? "HH:mm" : "h:mm";
        Date now = new Date();
        clock.setText(new SimpleDateFormat(pattern, SPANISH).format(now));
        String day = new SimpleDateFormat("EEEE, d MMM", SPANISH).format(now);
        dayAndDate.setText(day.substring(0, 1).toUpperCase(SPANISH) + day.substring(1));
        refreshNextAlarm(pattern, now);
    }

    /** "⏰ Mañana 8:30" under the battery while she has a wake-up alarm; hidden otherwise. */
    private void refreshNextAlarm(String pattern, Date now) {
        long at = ReminderScheduler.nextAlarmAtMillis(c);
        if (at <= 0L) {
            nextAlarm.setVisibility(View.GONE);
            return;
        }
        SimpleDateFormat dayKey = new SimpleDateFormat("yyyyMMdd", Locale.US);
        boolean today = dayKey.format(now).equals(dayKey.format(new Date(at)));
        String hm = new SimpleDateFormat(pattern, SPANISH).format(new Date(at));
        nextAlarm.setText(c.getString(today ? R.string.next_alarm_today : R.string.next_alarm_tomorrow, hm));
        nextAlarm.setVisibility(View.VISIBLE);
    }

    void refreshBattery(Intent status) {
        if (status == null) return;
        int level = status.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
        int scale = status.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
        if (level < 0 || scale <= 0) return;
        int pct = Math.round(level * 100f / scale);
        boolean plugged = status.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0;
        String quietTag = LazarilloStore.isTemporaryQuietActive(c) ? " · Vibración" : "";

        if (plugged) {
            showBattery(c.getString(R.string.battery_charging, pct) + quietTag, false);
        } else if (pct <= LOW_BATTERY_PERCENT) {
            showBattery(c.getString(R.string.battery_low, pct), true);
        } else {
            showBattery(c.getString(R.string.battery_normal, pct) + quietTag, false);
        }
    }

    private void showBattery(String text, boolean alarm) {
        battery.setText(text);
        if (alarm) {
            battery.setBackground(Ui.rounded(c, R.color.danger, 10));
            battery.setTextColor(c.getColor(R.color.on_danger));
            int h = Ui.dp(c, 8);
            battery.setPadding(h, 0, h, 0);
        } else {
            battery.setBackground(null);
            battery.setTextColor(c.getColor(R.color.band_ok));
            battery.setPadding(0, 0, 0, 0);
        }
    }

    private static TextView oneLine(TextView t, int maxDp) {
        t.setMaxLines(1);
        t.setGravity(Gravity.CENTER_VERTICAL);
        t.setAutoSizeTextTypeUniformWithConfiguration(14, maxDp, 1, TypedValue.COMPLEX_UNIT_SP);
        return t;
    }

    private static LinearLayout.LayoutParams line(Context c, float heightDp, float topDp) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, Ui.dp(c, heightDp));
        lp.topMargin = Ui.dp(c, topDp);
        return lp;
    }
}
