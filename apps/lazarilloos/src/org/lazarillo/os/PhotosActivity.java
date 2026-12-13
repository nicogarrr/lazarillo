package org.lazarillo.os;

import android.app.Activity;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.WindowManager;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.io.File;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/**
 * TV-Style Zero-Scroll Family & "WhatsApp-Ghost" Photo Viewer:
 * Automatically collects photos sent from LazarilloOS Familia AND auto-downloaded WhatsApp Images
 * + Camera photos, so the grandparent views every family photo WITHOUT ever opening WhatsApp!
 * Only 2 buttons: ANTERIOR | SIGUIENTE + VOLVER AL INICIO.
 * Doubles as automatic Bedside Digital Photo Frame while charging.
 */
public final class PhotosActivity extends Activity {
    public static final String EXTRA_SLIDESHOW = "slideshow";
    private static final long SLIDE_MS = 12_000L;
    private static final String STATE_INDEX = "photo_index";

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final List<File> photos = new ArrayList<>();
    private ImageView imageView;
    private TextView counterView;
    private int index = 0;
    private boolean slideshow = false;

    private final Runnable nextSlide = new Runnable() {
        @Override
        public void run() {
            if (!slideshow || photos.size() < 2) return;
            index = (index + 1) % photos.size();
            showCurrent();
            handler.postDelayed(this, SLIDE_MS);
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        collectPhotos();
        if (savedInstanceState == null) {
            slideshow = getIntent() != null && getIntent().getBooleanExtra(EXTRA_SLIDESHOW, false);
        } else {
            // Una recreación no vuelve a activar el marco después de pulsar Anterior/Siguiente.
            slideshow = savedInstanceState.getBoolean(EXTRA_SLIDESHOW);
            int savedIndex = savedInstanceState.getInt(STATE_INDEX);
            if (savedIndex >= 0 && savedIndex < photos.size()) index = savedIndex;
        }

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(getColor(R.color.band));
        Ui.applySafeInsets(root, 12, 10, 12);

        counterView = Ui.text(this, "", 22, R.color.band_accent, Ui.WEIGHT_HEAVY);
        counterView.setGravity(Gravity.CENTER);
        root.addView(counterView);

        imageView = new ImageView(this);
        imageView.setScaleType(ImageView.ScaleType.FIT_CENTER);
        LinearLayout.LayoutParams ilp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f);
        ilp.topMargin = Ui.dp(this, 8);
        ilp.bottomMargin = Ui.dp(this, 8);
        root.addView(imageView, ilp);

        LinearLayout nav = new LinearLayout(this);
        nav.setOrientation(LinearLayout.HORIZONTAL);

        TextView prevBtn = Ui.text(this, "⬅️  ANTERIOR", 22, R.color.ink, Ui.WEIGHT_HEAVY);
        prevBtn.setGravity(Gravity.CENTER);
        prevBtn.setMinHeight(Ui.dp(this, 76));
        Ui.styleCard(v -> browse(-1), prevBtn, 20f);
        LinearLayout.LayoutParams plp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        plp.setMarginEnd(Ui.dp(this, 6));
        nav.addView(prevBtn, plp);

        TextView nextBtn = Ui.text(this, "SIGUIENTE  ➡️", 22, R.color.ink, Ui.WEIGHT_HEAVY);
        nextBtn.setGravity(Gravity.CENTER);
        nextBtn.setMinHeight(Ui.dp(this, 76));
        Ui.styleCard(v -> browse(1), nextBtn, 20f);
        LinearLayout.LayoutParams nlp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        nlp.setMarginStart(Ui.dp(this, 6));
        nav.addView(nextBtn, nlp);

        root.addView(nav, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        LinearLayout.LayoutParams hlp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        hlp.topMargin = Ui.dp(this, 10);
        root.addView(Ui.buildHomeButton(this), hlp);

        setContentView(root);
        showCurrent();
    }

    private void browse(int step) {
        slideshow = false;
        pauseFrame();
        if (photos.isEmpty()) return;
        index = (index + step + photos.size()) % photos.size();
        showCurrent();
    }

    private void pauseFrame() {
        handler.removeCallbacks(nextSlide);
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (slideshow && !photos.isEmpty()) {
            getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            if (photos.size() > 1) handler.postDelayed(nextSlide, SLIDE_MS);
        }
    }

    @Override
    protected void onPause() {
        pauseFrame();
        super.onPause();
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        super.onSaveInstanceState(outState);
        outState.putBoolean(EXTRA_SLIDESHOW, slideshow);
        outState.putInt(STATE_INDEX, index);
    }

    private void collectPhotos() {
        photos.clear();
        File ext = Environment.getExternalStorageDirectory();
        List<File> dirs = Arrays.asList(
                getExternalFilesDir("family_photos"),
                new File(ext, "Android/media/com.whatsapp/WhatsApp/Media/WhatsApp Images"),
                new File(ext, "WhatsApp/Media/WhatsApp Images"),
                new File(ext, "DCIM/Camera"),
                new File(ext, "Pictures")
        );
        for (File dir : dirs) {
            if (dir != null && dir.isDirectory()) {
                File[] files = dir.listFiles(f -> {
                    String n = f.getName().toLowerCase();
                    return f.isFile() && (n.endsWith(".jpg") || n.endsWith(".jpeg") || n.endsWith(".png"));
                });
                if (files != null) {
                    Arrays.sort(files, (a, b) -> Long.compare(b.lastModified(), a.lastModified()));
                    for (int i = 0; i < Math.min(files.length, 60); i++) {
                        photos.add(files[i]);
                    }
                }
            }
        }
    }

    private void showCurrent() {
        if (photos.isEmpty()) {
            counterView.setText("Álbum familiar (las fotos nuevas aparecerán aquí)");
            imageView.setImageResource(R.drawable.header);
            return;
        }
        File f = photos.get(index);
        counterView.setText("Foto " + (index + 1) + " de " + photos.size());
        BitmapFactory.Options opts = new BitmapFactory.Options();
        opts.inSampleSize = 2;
        Bitmap bmp = BitmapFactory.decodeFile(f.getAbsolutePath(), opts);
        if (bmp != null) {
            imageView.setImageBitmap(bmp);
        }
    }

    @Override
    public boolean dispatchKeyEvent(android.view.KeyEvent event) {
        return Ui.blockVolumeKeys(this, event) || super.dispatchKeyEvent(event);
    }
}
