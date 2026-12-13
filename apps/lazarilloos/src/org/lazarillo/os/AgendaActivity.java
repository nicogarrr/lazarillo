package org.lazarillo.os;

import android.app.Activity;
import android.media.AudioManager;
import android.os.Bundle;
import android.view.Gravity;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.List;

/**
 * Pantalla AVISO de la agenda (docs/AGENDA.md §8): cuándo, qué y dónde
 * en grande, sin botón de llamar y sin enlaces. ENTENDIDO confirma
 * tocando; REPÍTELO vuelve a decirlo sin gastar reintentos. La
 * confirmación por voz («TOCA Y DI QUE SÍ», §7) necesita permiso de
 * micrófono y prueba en móvil real: la regla de conjunto cerrado ya
 * vive en AgendaRules.confirmationFromSpeech y se prueba en JVM, pero
 * aquí no se abre el micrófono todavía. Nunca se confirma por descarte.
 *
 * Con el flag apagado se cierra sin enseñar nada.
 */
public final class AgendaActivity extends Activity {

    private static volatile boolean showing;

    static boolean isShowing() { return showing; }

    private LinearLayout root;
    private List<AgendaRules.NoticeWindow> shown = new ArrayList<>();
    private boolean dueNow;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(getColor(R.color.page));
        Ui.applySafeInsets(root, 14, 12, 12);
        setContentView(root);
        Ui.darkSystemBarIcons(this);
    }

    @Override
    protected void onResume() {
        super.onResume();
        showing = true;
        render();
    }

    @Override
    protected void onPause() {
        showing = false;
        super.onPause();
    }

    private void render() {
        if (!AgendaStore.enabled(this)) {
            finish();
            return;
        }
        LocalDateTime now = LocalDateTime.now();
        List<AgendaRules.NoticeWindow> due = new ArrayList<>();
        for (AgendaRules.NoticeWindow w
                : AgendaRules.dueWindows(AgendaStore.events(this), now)) {
            if (!AgendaStore.ackState(this, w.ackKey()).confirmed()) due.add(w);
        }
        dueNow = !due.isEmpty();
        shown = dueNow ? due
                : AgendaRules.upcomingTodayTomorrow(AgendaStore.events(this), now);
        if (shown.isEmpty()) {
            finish();
            return;
        }
        if (dueNow) {
            for (AgendaRules.NoticeWindow w : shown) {
                AgendaStore.recordNoticeGiven(this, w);
                AgendaStore.recordSeen(this, w);
            }
        }
        root.removeAllViews();

        TextView band = Ui.text(this, "📅  TU AGENDA", 24, R.color.on_band, Ui.WEIGHT_HEAVY);
        band.setBackground(Ui.rounded(this, R.color.band, 16));
        int tp = Ui.dp(this, 14);
        band.setPadding(tp, tp, tp, tp);
        band.setGravity(Gravity.CENTER);
        root.addView(band, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT));

        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setGravity(Gravity.CENTER);
        card.setBackground(Ui.rounded(this, R.color.card, 24));
        int pad = Ui.dp(this, 20);
        card.setPadding(pad, pad, pad, pad);

        int n = Math.min(3, shown.size());
        for (int i = 0; i < n; i++) {
            AgendaRules.NoticeWindow w = shown.get(i);
            TextView when = Ui.text(this,
                    AgendaRules.cardWhenLabel(w, now.toLocalDate()),
                    26, R.color.photos_blue_dark, Ui.WEIGHT_HEAVY);
            when.setGravity(Gravity.CENTER);
            card.addView(when);
            TextView title = Ui.text(this, w.event.title, 34, R.color.ink, Ui.WEIGHT_HEAVY);
            title.setGravity(Gravity.CENTER);
            title.setMaxLines(2);
            card.addView(title);
            if (!w.event.place.trim().isEmpty()) {
                TextView place = Ui.text(this, w.event.place, 24,
                        R.color.ink_muted, Ui.WEIGHT_BOLD);
                place.setGravity(Gravity.CENTER);
                place.setMaxLines(2);
                card.addView(place);
            }
        }
        if (shown.size() > n) {
            TextView more = Ui.text(this, "Y " + (shown.size() - n) + " cosas más",
                    20, R.color.ink_muted, Ui.WEIGHT_BOLD);
            more.setGravity(Gravity.CENTER);
            card.addView(more);
        }
        LinearLayout.LayoutParams cardLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f);
        cardLp.topMargin = Ui.dp(this, 14);
        root.addView(card, cardLp);

        if (dueNow) {
            root.addView(bigButton("✅  ENTENDIDO", R.color.call_green,
                    R.color.call_green_dark, () -> {
                        for (AgendaRules.NoticeWindow w : shown) {
                            AgendaStore.recordConfirmed(this, w, "tap");
                        }
                        AgendaScheduler.reschedule(this);
                        finish();
                    }));
        }
        root.addView(bigButton("🔊  REPÍTELO", R.color.photos_blue,
                R.color.photos_blue_dark, this::speakShown));
        root.addView(bigButton("🏠  VOLVER", R.color.more_apps_gray,
                R.color.more_apps_gray_dark, this::finish));

        // Al abrirla la lee en voz alta (§8) si aún no se dijo en esta
        // ventana y la voz está permitida ahora.
        if (dueNow) {
            boolean anyUnspoken = false;
            for (AgendaRules.NoticeWindow w : shown) {
                if (AgendaStore.ackState(this, w.ackKey()).spokenAt.isEmpty()) {
                    anyUnspoken = true;
                }
            }
            if (anyUnspoken) speakShown();
        }
    }

    private TextView bigButton(String label, int bg, int border, Runnable onPress) {
        TextView b = Ui.text(this, label, 26, R.color.on_green, Ui.WEIGHT_HEAVY);
        int p = Ui.dp(this, 18);
        b.setPadding(p, p, p, p);
        b.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.topMargin = Ui.dp(this, 12);
        b.setLayoutParams(lp);
        Ui.styleColoredCard(b, bg, border, 18f, onPress);
        return b;
    }

    private void speakShown() {
        if (shown.isEmpty()) return;
        LocalDateTime now = LocalDateTime.now();
        AudioManager am = getSystemService(AudioManager.class);
        boolean ringerNormal = am == null
                || am.getRingerMode() == AudioManager.RINGER_MODE_NORMAL;
        boolean quiet = LazarilloStore.isTemporaryQuietActive(this);
        List<AgendaRules.NoticeWindow> toSpeak = new ArrayList<>();
        for (AgendaRules.NoticeWindow w : shown) {
            if (!dueNow || AgendaRules.voiceAllowed(w, now, false, quiet, ringerNormal)) {
                toSpeak.add(w);
            }
        }
        if (toSpeak.isEmpty()) return;
        String phrase = AgendaRules.speechPhrase(toSpeak, now.toLocalDate());
        if (!dueNow) {
            // Mirar la agenda no es un aviso: se dice sin «¿Lo has entendido?»
            phrase = phrase.replace(" ¿Lo has entendido?", "");
            VoiceSpeaker.speak(this, phrase);
            return;
        }
        List<AgendaRules.NoticeWindow> spoken = new ArrayList<>(toSpeak);
        VoiceSpeaker.speakWithCallback(getApplicationContext(), phrase, () -> {
            AgendaStore.recordSpoken(getApplicationContext(), spoken);
            AgendaScheduler.reschedule(getApplicationContext());
        });
    }
}
