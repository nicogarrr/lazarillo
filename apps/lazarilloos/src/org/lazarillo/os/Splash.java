package org.lazarillo.os;

import android.animation.ValueAnimator;
import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.text.SpannableString;
import android.text.Spanned;
import android.text.style.ForegroundColorSpan;
import android.view.Gravity;
import android.view.View;
import android.view.ViewTreeObserver;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

/** Full-screen family photo with the product brand (strings.xml: brand_name) and "Iniciando", shown once after each power-on. */
final class Splash {
    private static final String PREFS = "lazarillo";
    private static final String KEY_BOOT = "splash_boot_count";
    private static final long SHOW_MS = 3400;
    private static final long FADE_MS = 400;
    private static final long DOT_MS = 450;
    private static final int DOTS = 3;

    private Splash() {}

    /** True the first time the home screen opens after a power-on (uses the system boot counter). */
    static boolean firstTimeThisBoot(Context c) {
        int boot = Settings.Global.getInt(c.getContentResolver(), Settings.Global.BOOT_COUNT, -1);
        SharedPreferences p = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        return boot >= 0 && p.getInt(KEY_BOOT, -1) != boot;
    }

    static void markShown(Context c) {
        int boot = Settings.Global.getInt(c.getContentResolver(), Settings.Global.BOOT_COUNT, -1);
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putInt(KEY_BOOT, boot).apply();
    }

    /** Builds the overlay; it removes itself through onDone after SHOW_MS or on any tap. */
    static View build(Context c, Runnable onDone) {
        FrameLayout root = new FrameLayout(c);
        root.setClickable(true);

        ImageView photo = new ImageView(c);
        photo.setImageResource(R.drawable.splash);
        photo.setScaleType(ImageView.ScaleType.CENTER_CROP);
        root.addView(photo, match());

        View scrim = new View(c);
        scrim.setBackground(new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, new int[] {
                c.getColor(R.color.scrim_mid), c.getColor(R.color.scrim_mid), c.getColor(R.color.splash_scrim_bottom)}));
        root.addView(scrim, match());

        LinearLayout col = new LinearLayout(c);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setGravity(Gravity.CENTER_HORIZONTAL | Gravity.BOTTOM);
        col.setPadding(0, 0, 0, Ui.dp(c, 120));

        TextView company = Ui.onPhoto(Ui.text(c, c.getString(R.string.brand_name), 48, R.color.on_photo, Ui.WEIGHT_HEAVY));
        company.setLetterSpacing(0.02f);
        col.addView(company, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        String base = c.getString(R.string.splash_starting);
        TextView starting = Ui.onPhoto(Ui.text(c, base, 26, R.color.on_photo, Ui.WEIGHT_SEMIBOLD));
        LinearLayout.LayoutParams slp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        slp.topMargin = Ui.dp(c, 10);
        col.addView(starting, slp);

        FrameLayout track = new FrameLayout(c);
        track.setBackground(Ui.rounded(c, R.color.progress_track, 3));
        View bar = new View(c);
        bar.setBackground(Ui.rounded(c, R.color.on_photo, 3));
        bar.setPivotX(0);
        bar.setScaleX(0f);
        track.addView(bar, match());
        LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(Ui.dp(c, 220), Ui.dp(c, 6));
        tlp.topMargin = Ui.dp(c, 28);
        col.addView(track, tlp);
        root.addView(col, match());

        Handler h = new Handler(Looper.getMainLooper());
        boolean motion = ValueAnimator.areAnimatorsEnabled();
        final boolean[] done = {false};
        Runnable finish = () -> {
            if (done[0]) {
                return;
            }
            done[0] = true;
            h.removeCallbacksAndMessages(null);
            if (motion) {
                root.animate().alpha(0f).setDuration(FADE_MS).withEndAction(onDone).start();
            } else {
                onDone.run();
            }
        };
        root.setOnClickListener(v -> finish.run());

        final boolean[] started = {false};
        Runnable start = () -> {
            if (started[0] || done[0]) {
                return;
            }
            started[0] = true;
            if (motion) {
                bar.animate().scaleX(1f).setDuration(SHOW_MS - FADE_MS).start();
                animateDots(h, starting, base, 0);
            } else {
                bar.setScaleX(1f);
                starting.setText(base + "...");
            }
            h.postDelayed(finish, SHOW_MS);
        };
        // The countdown starts once the splash is really on screen: right after a power-on the
        // window can stay hidden behind the unlock animation for over a second.
        root.getViewTreeObserver().addOnWindowFocusChangeListener(new ViewTreeObserver.OnWindowFocusChangeListener() {
            @Override
            public void onWindowFocusChanged(boolean hasFocus) {
                if (hasFocus) {
                    root.getViewTreeObserver().removeOnWindowFocusChangeListener(this);
                    start.run();
                }
            }
        });
        root.post(() -> {
            if (root.hasWindowFocus()) {
                start.run();
            }
        });
        return root;
    }

    /** "Iniciando..." with the dots appearing one by one; hidden dots keep their width so nothing shifts. */
    private static void animateDots(Handler h, TextView t, String base, int shown) {
        SpannableString s = new SpannableString(base + "...");
        s.setSpan(new ForegroundColorSpan(Color.TRANSPARENT), base.length() + shown, s.length(),
                Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        t.setText(s);
        h.postDelayed(() -> animateDots(h, t, base, (shown + 1) % (DOTS + 1)), DOT_MS);
    }

    private static FrameLayout.LayoutParams match() {
        return new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT);
    }
}
