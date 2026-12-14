package org.lazarillo.os;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Insets;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Typeface;
import android.graphics.drawable.BitmapDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.LayerDrawable;
import android.media.AudioManager;
import android.media.ToneGenerator;
import android.os.Handler;
import android.os.Looper;
import android.os.Build;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.HapticFeedbackConstants;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.widget.TextView;

import java.io.File;

/**
 * Tactile 3D Senior UI System:
 * - Physical hardware-key 3D bevels (thick bottom lip + real elevation shadow that depresses on press)
 * - Fujitsu "Raku-Raku Touch" brush filter + crisp mechanical click
 * - Illustrated Nano Banana family portraits when no custom photo is set yet.
 */
public final class Ui {
    public static final int WEIGHT_SEMIBOLD = 600;
    public static final int WEIGHT_BOLD = 700;
    public static final int WEIGHT_HEAVY = 800;

    private static final long RAKU_MIN_PRESS_MS = 55L;

    private Ui() {}

    public static int dp(Context c, float dp) {
        return Math.round(TypedValue.applyDimension(
                TypedValue.COMPLEX_UNIT_DIP, dp, c.getResources().getDisplayMetrics()));
    }

    /**
     * Pantalla estrecha (AbueloOS 3.4: su TitleBar/Ui auto-ajustan el reloj
     * y ocultan lo accesorio en pantallas diminutas). LazarilloOs no tiene
     * TitleBar: el equivalente es Header, que usa esto para que el reloj
     * nunca empuje el día/batería fuera en un móvil estrecho.
     */
    public static boolean isTiny(Context c) {
        return c.getResources().getConfiguration().screenWidthDp < 360;
    }

    public static TextView text(Context c, CharSequence s, float sizeDp, int colorRes, int weight) {
        TextView t = new TextView(c);
        t.setText(s);
        // Accesibilidad: el ajuste «Tamaño de letra» del sistema escala el
        // texto (antes DIP lo ignoraba), acotado por FontScaleCore para que
        // las tarjetas fijas no recorten.
        t.setTextSize(TypedValue.COMPLEX_UNIT_PX, FontScaleCore.textPx(sizeDp,
                c.getResources().getDisplayMetrics().density,
                c.getResources().getConfiguration().fontScale));
        t.setTextColor(c.getColor(colorRes));
        t.setTypeface(Typeface.create(Typeface.DEFAULT, weight, false));
        t.setIncludeFontPadding(false);
        return t;
    }

    public static TextView onPhoto(TextView t) {
        Context c = t.getContext();
        t.setShadowLayer(dp(c, 6), 0, dp(c, 1), c.getColor(R.color.photo_text_shadow));
        return t;
    }

    public static GradientDrawable rounded(Context c, int fillRes, float radiusDp) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(c.getColor(fillRes));
        d.setCornerRadius(dp(c, radiusDp));
        return d;
    }

    /** Creates a physical 3D key drawable with a solid bottom 3D lip that feels like a real switch. */
    public static Drawable physicalKeyDrawable(Context c, int surfaceColor, int lipColor, float radiusDp, boolean depressed) {
        GradientDrawable lip = new GradientDrawable();
        lip.setColor(lipColor);
        lip.setCornerRadius(dp(c, radiusDp));

        GradientDrawable face = new GradientDrawable();
        face.setColor(surfaceColor);
        face.setCornerRadius(dp(c, radiusDp - 1.5f));
        face.setStroke(dp(c, 2.5f), lipColor);

        LayerDrawable layers = new LayerDrawable(new Drawable[]{lip, face});
        int bottomLip = depressed ? dp(c, 1.5f) : dp(c, 5.5f);
        layers.setLayerInset(1, 0, 0, 0, bottomLip);
        return layers;
    }

    /** Standard white 3D tactile card. */
    /** Un aviso corto y suave para la llegada de avisos. */
    public static void softChime(Context c) {
        try {
            ToneGenerator tone = new ToneGenerator(AudioManager.STREAM_NOTIFICATION, 35);
            tone.startTone(ToneGenerator.TONE_PROP_ACK, 120);
            new Handler(Looper.getMainLooper()).postDelayed(tone::release, 400L);
        } catch (RuntimeException ignored) {
            // Sin sonido disponible: el aviso sigue llegando en pantalla.
        }
    }

    public static void styleCard(View.OnClickListener l, View v, float radiusDp) {
        stylePhysicalKey(v, v.getContext().getColor(R.color.card),
                v.getContext().getColor(R.color.card_border), radiusDp, () -> {
                    if (l != null) l.onClick(v);
                });
    }

    public static void styleColoredCard(View v, int bgColorRes, int borderColorRes, float radiusDp, Runnable onPress) {
        Context c = v.getContext();
        stylePhysicalKey(v, c.getColor(bgColorRes), c.getColor(borderColorRes), radiusDp, onPress);
    }

    @SuppressLint("ClickableViewAccessibility")
    public static void stylePhysicalKey(View v, int surfaceColorHex, int lipColorHex, float radiusDp, Runnable onPress) {
        Context c = v.getContext();
        Drawable upBg = physicalKeyDrawable(c, surfaceColorHex, lipColorHex, radiusDp, false);
        Drawable downBg = physicalKeyDrawable(c, surfaceColorHex, lipColorHex, radiusDp, true);

        v.setBackground(upBg);
        v.setElevation(dp(c, 5f));
        v.setClickable(true);
        v.setFocusable(true);

        final long[] downAt = {0L};
        v.setOnTouchListener((view, event) -> {
            int action = event.getActionMasked();
            if (action == MotionEvent.ACTION_DOWN) {
                downAt[0] = System.currentTimeMillis();
                view.setBackground(downBg);
                view.setTranslationY(dp(c, 3f));
                view.setElevation(dp(c, 1.5f));
                return true;
            } else if (action == MotionEvent.ACTION_UP) {
                view.setBackground(upBg);
                view.setTranslationY(0f);
                view.setElevation(dp(c, 5f));
                long held = System.currentTimeMillis() - downAt[0];
                boolean inside = event.getX() >= -dp(c, 16) && event.getX() <= view.getWidth() + dp(c, 16)
                        && event.getY() >= -dp(c, 16) && event.getY() <= view.getHeight() + dp(c, 16);
                if (inside && held >= RAKU_MIN_PRESS_MS) {
                    playRakuFeedback(view);
                    if (onPress != null) onPress.run();
                }
                return true;
            } else if (action == MotionEvent.ACTION_CANCEL) {
                view.setBackground(upBg);
                view.setTranslationY(0f);
                view.setElevation(dp(c, 5f));
                return true;
            }
            return true; // the whole gesture is ours, so a finger tap never also reaches onClick
        });
        // TalkBack, Switch Access and the keyboard "click" through performClick(), not touches,
        // and their synthetic tap is shorter than the 95 ms anti-brush gate: answer them here.
        v.setOnClickListener(view -> {
            playRakuFeedback(view);
            if (onPress != null) onPress.run();
        });
    }

    public static void playRakuFeedback(View v) {
        v.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY);
        AudioManager am = (AudioManager) v.getContext().getSystemService(Context.AUDIO_SERVICE);
        if (am != null) {
            try {
                am.playSoundEffect(AudioManager.FX_KEY_CLICK, 1.0f);
            } catch (RuntimeException ignored) {}
        }
    }

    /** Dark status/navigation icons, for screens with a light background (white icons vanish there). */
    public static void darkSystemBarIcons(Activity activity) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            WindowInsetsController bars = activity.getWindow().getInsetsController();
            if (bars != null) {
                int light = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                        | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
                bars.setSystemBarsAppearance(light, light);
            }
        }
    }

    public static void applySafeInsets(View root, int sideDp, int topExtraDp, int bottomExtraDp) {
        Context c = root.getContext();
        int s = dp(c, sideDp);
        int t = dp(c, topExtraDp);
        int b = dp(c, bottomExtraDp);
        root.setPadding(s, t, s, b);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            root.setOnApplyWindowInsetsListener((v, insets) -> {
                Insets bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                v.setPadding(s + bars.left, t + bars.top, s + bars.right, b + bars.bottom);
                return WindowInsets.CONSUMED;
            });
        }
    }

    public static TextView buildHomeButton(Activity activity) {
        TextView btn = text(activity, "🏠  " + activity.getString(R.string.btn_home),
                22, R.color.on_band, WEIGHT_HEAVY);
        btn.setContentDescription(activity.getString(R.string.btn_home));
        btn.setGravity(Gravity.CENTER);
        int pad = dp(activity, 14);
        btn.setPadding(pad, pad, pad, pad + dp(activity, 4));
        btn.setMinHeight(dp(activity, 70));
        styleColoredCard(btn, R.color.band, R.color.ink, 22f, () -> {
            Intent home = new Intent(activity, HomeActivity.class)
                    .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
            activity.startActivity(home);
            activity.finish();
        });
        return btn;
    }

    /**
     * Renders circular contact portrait:
     * 1) Real family photo if synced,
     * 2) Warm Nano Banana illustrated portrait (Hijos / Nietos / Casa),
     * 3) High-contrast colored initials badge.
     */
    public static Drawable avatarDrawable(Context c, String photoPath, String initials, int colorHex, int sizeDp) {
        return avatarDrawableForName(c, "", photoPath, initials, colorHex, sizeDp);
    }

    public static Drawable avatarDrawableForName(Context c, String name, String photoPath,
                                                 String initials, int colorHex, int sizeDp) {
        int px = dp(c, sizeDp);
        Bitmap src = null;

        if (photoPath != null && !photoPath.isEmpty()) {
            File f = new File(photoPath);
            if (f.exists()) {
                // Mejora G: decodificación acotada (inSampleSize). El archivo llega
                // del bucket con tope de 512 KB, pero los PÍXELES no están acotados:
                // a tamaño completo podrían ser decenas de MB y tumbar el móvil.
                src = PhotoScaleCore.decodeBoundedCached(f.getAbsolutePath(), px);
                // Recorte centrado cuadrado antes de escalar: sin él una foto 4:3
                // o vertical salía deformada al estirarla a px*px. Si el recorte
                // falla, null y cae en iniciales como cualquier foto rota.
                src = PhotoScaleCore.recortarCentradoCuadrado(src);
            }
        }

        // Fall back to our warm Nano Banana illustrated family portraits
        if (src == null && name != null) {
            String lower = name.toLowerCase();
            int resId = 0;
            if (lower.contains("hij")) {
                resId = R.drawable.nb_avatar_hijos;
            } else if (lower.contains("niet")) {
                resId = R.drawable.nb_avatar_nietos;
            } else if (lower.contains("casa") || lower.contains("hogar")) {
                resId = R.drawable.nb_avatar_casa;
            }
            if (resId != 0) {
                src = BitmapFactory.decodeResource(c.getResources(), resId);
            }
        }

        Bitmap out = Bitmap.createBitmap(px, px, Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(out);
        Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);

        if (src != null) {
            Path clip = new Path();
            clip.addCircle(px / 2f, px / 2f, px / 2f, Path.Direction.CW);
            canvas.save();
            canvas.clipPath(clip);
            Bitmap scaled = Bitmap.createScaledBitmap(src, px, px, true);
            canvas.drawBitmap(scaled, 0, 0, paint);
            canvas.restore();

            // Crisp colored ring around the portrait
            Paint ring = new Paint(Paint.ANTI_ALIAS_FLAG);
            ring.setStyle(Paint.Style.STROKE);
            ring.setStrokeWidth(dp(c, 2.5f));
            ring.setColor(colorHex);
            canvas.drawCircle(px / 2f, px / 2f, px / 2f - dp(c, 1.5f), ring);
        } else {
            paint.setColor(colorHex);
            canvas.drawCircle(px / 2f, px / 2f, px / 2f, paint);
            paint.setColor(0xFFFFFFFF);
            paint.setTypeface(Typeface.create(Typeface.DEFAULT, WEIGHT_HEAVY, false));
            paint.setTextSize(px * 0.40f);
            paint.setTextAlign(Paint.Align.CENTER);
            Paint.FontMetrics fm = paint.getFontMetrics();
            float y = px / 2f - (fm.ascent + fm.descent) / 2f;
            canvas.drawText(initials == null ? "?" : initials, px / 2f, y, paint);
        }

        return new BitmapDrawable(c.getResources(), out);
    }

    /**
     * Swallows accidental physical side volume-button presses so the elder can never lower volume
     * or trigger Android's floating volume slider / mute-bell popup.
     */
    public static boolean blockVolumeKeys(Context c, android.view.KeyEvent event) {
        if (event == null) return false;
        int code = event.getKeyCode();
        if (code == android.view.KeyEvent.KEYCODE_VOLUME_DOWN
                || code == android.view.KeyEvent.KEYCODE_VOLUME_MUTE
                || code == android.view.KeyEvent.KEYCODE_VOLUME_UP) {
            if (event.getAction() == android.view.KeyEvent.ACTION_DOWN) {
                LazarilloCoreService.enforceSafeState(c, "hardware_vol_key");
            }
            return true;
        }
        return false;
    }
}
