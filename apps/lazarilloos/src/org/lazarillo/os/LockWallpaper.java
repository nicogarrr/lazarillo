package org.lazarillo.os;

import android.app.WallpaperManager;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Shader;
import android.graphics.Typeface;

import java.io.IOException;

/** Puts the family photo, with the lock title/subtitle from strings.xml, on the lock screen (the first screen after power-on). */
final class LockWallpaper {
    private static final float SCRIM_FROM = 0.50f;
    /** The lock screen clock sits in the top third; darken it so the white digits read over a bright photo. */
    private static final float CLOCK_SCRIM_TO = 0.46f;
    private static final float CLOCK_SCRIM_SOLID = 0.60f;
    private static final float TITLE_Y = 0.70f;
    private static final float SUBTITLE_Y = 0.745f;
    private static final float TITLE_SIZE = 0.12f;
    private static final float SUBTITLE_SIZE = 0.055f;

    private LockWallpaper() {}

    static void apply(Context c) throws IOException {
        Bitmap src = BitmapFactory.decodeResource(c.getResources(), R.drawable.splash);
        Bitmap bmp = src.copy(Bitmap.Config.ARGB_8888, true);
        float w = bmp.getWidth();
        float h = bmp.getHeight();
        Canvas canvas = new Canvas(bmp);

        Paint scrim = new Paint();
        scrim.setShader(new LinearGradient(0, h * SCRIM_FROM, 0, h,
                c.getColor(R.color.scrim_mid), c.getColor(R.color.splash_scrim_bottom), Shader.TileMode.CLAMP));
        canvas.drawRect(0, h * SCRIM_FROM, w, h, scrim);

        Paint clockScrim = new Paint();
        clockScrim.setShader(new LinearGradient(0, 0, 0, h * CLOCK_SCRIM_TO,
                new int[] {c.getColor(R.color.lock_clock_scrim), c.getColor(R.color.lock_clock_scrim), 0},
                new float[] {0f, CLOCK_SCRIM_SOLID, 1f}, Shader.TileMode.CLAMP));
        canvas.drawRect(0, 0, w, h * CLOCK_SCRIM_TO, clockScrim);

        Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        p.setColor(c.getColor(R.color.on_photo));
        p.setTextAlign(Paint.Align.CENTER);
        p.setShadowLayer(w * 0.01f, 0, w * 0.002f, c.getColor(R.color.photo_text_shadow));
        p.setTypeface(Typeface.create(Typeface.DEFAULT, Ui.WEIGHT_HEAVY, false));
        p.setTextSize(w * TITLE_SIZE);
        canvas.drawText(c.getString(R.string.lock_title), w / 2f, h * TITLE_Y, p);
        p.setTypeface(Typeface.create(Typeface.DEFAULT, Ui.WEIGHT_SEMIBOLD, false));
        p.setTextSize(w * SUBTITLE_SIZE);
        canvas.drawText(c.getString(R.string.lock_subtitle), w / 2f, h * SUBTITLE_Y, p);

        WallpaperManager.getInstance(c).setBitmap(bmp, null, true, WallpaperManager.FLAG_LOCK);
        bmp.recycle();
        src.recycle();
    }
}
