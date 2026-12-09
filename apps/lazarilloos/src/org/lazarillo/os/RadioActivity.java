package org.lazarillo.os;

import android.app.Activity;
import android.media.AudioAttributes;
import android.media.MediaPlayer;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.io.IOException;

/**
 * 4-Button Classic Spanish Transistor Radio (Zero Scroll, Zero Ads/Cookies):
 * Plays official Spanish streams directly over Dolby Atmos speakers, with automatic 60-minute
 * sleep shutoff in case the grandparent falls asleep listening.
 */
public final class RadioActivity extends Activity {
    private static final String TAG = "LazarilloRadio";
    private static final long AUTO_OFF_MS = 60 * 60_000L; // 60 min sleep timer

    /** One button per station: the name shown and spoken, its live stream and its logo. */
    private static final class Station {
        final String title;
        final String url;
        final int logo;

        Station(String title, String url, int logo) {
            this.title = title;
            this.url = url;
            this.logo = logo;
        }
    }

    private static final Station[] STATIONS = {
            new Station("RADIO NACIONAL", "https://rtvelivestream.rtve.es/rtvesec/rne/rne_r1_main.m3u8",
                    R.drawable.logo_radio_rne),
            new Station("CADENA COPE", "https://net1-cope-rrcast.flumotion.com/cope/net1-low.mp3",
                    R.drawable.logo_radio_cope),
            new Station("CADENA SER", "https://playerservices.streamtheworld.com/api/livestream-redirect/CADENASER.mp3",
                    R.drawable.logo_radio_ser),
            new Station("RADIO CLÁSICA", "https://rtvelivestream.rtve.es/rtvesec/rne/rne_r2_main.m3u8",
                    R.drawable.logo_radio_clasica)
    };

    private static MediaPlayer player;
    /** Player still preparing its stream; null when nothing is tuning. */
    private static MediaPlayer pending;
    private static String currentStation = "";
    private static final Handler sleepHandler = new Handler(Looper.getMainLooper());
    private static final Runnable autoStop = RadioActivity::stopRadioStatic;

    private TextView statusBanner;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(getColor(R.color.page));
        Ui.applySafeInsets(root, 14, 10, 12);

        LinearLayout topCard = new LinearLayout(this);
        topCard.setOrientation(LinearLayout.HORIZONTAL);
        topCard.setGravity(Gravity.CENTER_VERTICAL);
        topCard.setBackground(Ui.rounded(this, R.color.band, 18));
        int bp = Ui.dp(this, 12);
        topCard.setPadding(bp, bp, bp, bp);

        ImageView radioImg = new ImageView(this);
        radioImg.setImageResource(R.drawable.nb_tile_radio);
        radioImg.setBackground(Ui.rounded(this, R.color.card, 12));
        int rp = Ui.dp(this, 4);
        radioImg.setPadding(rp, rp, rp, rp);
        topCard.addView(radioImg, new LinearLayout.LayoutParams(Ui.dp(this, 58), Ui.dp(this, 58)));

        statusBanner = Ui.text(this,
                currentStation.isEmpty() ? "TOCA UNA EMISORA" : ("SONANDO: " + currentStation),
                22, R.color.on_band, Ui.WEIGHT_HEAVY);
        statusBanner.setPadding(Ui.dp(this, 12), 0, 0, 0);
        topCard.addView(statusBanner, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        root.addView(topCard, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        LinearLayout stationsBox = new LinearLayout(this);
        stationsBox.setOrientation(LinearLayout.VERTICAL);
        int logoW = Ui.dp(this, 112);
        int logoH = Ui.dp(this, 64);
        int rowPad = Ui.dp(this, 14);
        for (Station st : STATIONS) {
            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setContentDescription(st.title);

            // The logo is what they recognise; the name next to it is read aloud by TalkBack.
            ImageView logo = new ImageView(this);
            logo.setImageResource(st.logo);
            logo.setScaleType(ImageView.ScaleType.FIT_CENTER);
            logo.setAdjustViewBounds(false);
            logo.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            row.addView(logo, new LinearLayout.LayoutParams(logoW, logoH));

            TextView name = Ui.text(this, st.title, 22, R.color.ink, Ui.WEIGHT_HEAVY);
            name.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
            name.setMaxLines(2);
            name.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            LinearLayout.LayoutParams nlp = new LinearLayout.LayoutParams(
                    0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
            nlp.leftMargin = Ui.dp(this, 16);
            row.addView(name, nlp);

            final String title = st.title;
            final String url = st.url;
            Ui.styleCard(v -> tuneStation(title, url), row, 20f);
            // The card's 3D lip takes the bottom 5.5 dp; pad for it so the logo sits centred.
            row.setPadding(rowPad, 0, rowPad, Ui.dp(this, 5.5f));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f);
            lp.topMargin = Ui.dp(this, 8);
            stationsBox.addView(row, lp);
        }
        root.addView(stationsBox, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        TextView stopBtn = Ui.text(this, "⏹️  APAGAR RADIO", 24, R.color.on_danger, Ui.WEIGHT_HEAVY);
        stopBtn.setGravity(Gravity.CENTER);
        stopBtn.setMinHeight(Ui.dp(this, 72));
        Ui.styleColoredCard(stopBtn, R.color.danger, R.color.danger, 20f, () -> {
            stopRadioStatic();
            statusBanner.setText("📻 RADIO APAGADA");
        });
        LinearLayout.LayoutParams slp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        slp.topMargin = Ui.dp(this, 10);
        slp.bottomMargin = Ui.dp(this, 10);
        root.addView(stopBtn, slp);

        root.addView(Ui.buildHomeButton(this), new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        setContentView(root);

        Ui.darkSystemBarIcons(this);
    }

    /**
     * Everything runs on the main thread with prepareAsync, and the player still tuning is kept
     * in {@code pending}: tapping another station (or APAGAR) while one is tuning cancels it, so
     * two stations can never end up playing at once or one keep playing after APAGAR.
     */
    private void tuneStation(String title, String url) {
        stopRadioStatic();
        statusBanner.setText("⏳ SINTONIZANDO " + title + "...");
        MediaPlayer mp = new MediaPlayer();
        pending = mp;
        try {
            mp.setAudioAttributes(new AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC)
                    .build());
            mp.setOnPreparedListener(p -> {
                if (pending != p) { // cancelled while tuning
                    p.release();
                    return;
                }
                pending = null;
                player = p;
                currentStation = title;
                p.start();
                sleepHandler.removeCallbacks(autoStop);
                sleepHandler.postDelayed(autoStop, AUTO_OFF_MS);
                if (!isDestroyed()) statusBanner.setText("🔊 SONANDO: " + title);
            });
            mp.setOnErrorListener((p, what, extra) -> {
                Log.w(TAG, "Stream error " + what + "/" + extra + " for " + title);
                boolean ours = pending == p || player == p;
                if (pending == p) pending = null;
                if (player == p) {
                    player = null;
                    currentStation = "";
                }
                p.release();
                if (ours && !isDestroyed()) {
                    statusBanner.setText("No hay conexión con la emisora ahora mismo");
                }
                return true;
            });
            mp.setDataSource(url);
            mp.prepareAsync();
        } catch (IOException | RuntimeException e) {
            Log.w(TAG, "Stream error", e);
            if (pending == mp) pending = null;
            mp.release();
            statusBanner.setText("No hay conexión con la emisora ahora mismo");
        }
    }

    /** Stops what is playing and cancels a station still tuning. Main thread only. */
    public static void stopRadioStatic() {
        sleepHandler.removeCallbacks(autoStop);
        currentStation = "";
        MediaPlayer tuning = pending;
        pending = null;
        if (tuning != null) {
            try {
                tuning.reset(); // aborts the async prepare; its listeners will not fire
                tuning.release();
            } catch (RuntimeException ignored) {}
        }
        try {
            if (player != null) {
                player.stop();
                player.release();
            }
        } catch (RuntimeException ignored) {}
        player = null;
    }

    @Override
    public boolean dispatchKeyEvent(android.view.KeyEvent event) {
        return Ui.blockVolumeKeys(this, event) || super.dispatchKeyEvent(event);
    }
}
