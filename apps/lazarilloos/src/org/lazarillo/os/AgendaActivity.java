package org.lazarillo.os;

import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.media.AudioManager;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Objects;
import java.util.Set;

import static android.view.ViewGroup.LayoutParams.MATCH_PARENT;
import static android.view.ViewGroup.LayoutParams.WRAP_CONTENT;

/**
 * Avisos y consulta de agenda (§7–8). Una tarjeta por cita, sin enlaces ni
 * micrófono. Solo ENTENDIDO confirma, y solo la tarjeta que se está leyendo.
 */
public final class AgendaActivity extends Activity {
    private static volatile boolean showing;

    static boolean isShowing() { return showing; }

    private LinearLayout root;
    private String owner;
    private Card current;
    private int index;
    private String selected;
    private List<Card> displayed = Collections.emptyList();

    private enum Change { OPEN, PAGE, CONFIRM, SYNC }

    private final BroadcastReceiver changes = new BroadcastReceiver() {
        @Override public void onReceive(Context c, Intent intent) {
            if (current != null && !isFinishing()) render(Change.SYNC);
        }
    };

    // Dos registros con exactamente la misma cita comparten tarjeta (§7).
    // No basta con que coincidan el título, la fecha o la hora por separado.
    private static final class Card {
        final AgendaRules.NoticeWindow first;
        final List<AgendaRules.NoticeWindow> copies = new ArrayList<>();
        final boolean notice;

        Card(AgendaRules.NoticeWindow w, boolean notice) {
            first = w;
            copies.add(w);
            this.notice = notice;
        }

        boolean identical(AgendaRules.NoticeWindow w) {
            return first.occurrence.equals(w.occurrence)
                    && Objects.equals(first.event.timeHm, w.event.timeHm)
                    && first.event.title.equals(w.event.title)
                    && first.event.place.equals(w.event.place);
        }

        boolean sameRevision(Card other) {
            if (notice != other.notice || !identical(other.first)
                    || copies.size() != other.copies.size()) return false;
            for (int i = 0; i < copies.size(); i++) {
                AgendaRules.NoticeWindow a = copies.get(i);
                AgendaRules.NoticeWindow b = other.copies.get(i);
                if (!a.ackKey().equals(b.ackKey()) || a.kind != b.kind
                        || a.event.versionAt != b.event.versionAt
                        || !Objects.equals(a.event.scheduleChangedAt, b.event.scheduleChangedAt)
                        || !a.fireAt.equals(b.fireAt) || !a.expiresAt.equals(b.expiresAt)) return false;
            }
            return true;
        }
    }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        owner = LazarilloStore.elderId(this);
        if (state != null) selected = state.getString("selected");
        root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(getColor(R.color.page));
        Ui.applySafeInsets(root, 14, 12, 12);
        setContentView(root);
        Ui.darkSystemBarIcons(this);
    }

    @Override
    protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        state.putString("selected", selected);
    }

    @Override
    protected void onResume() {
        super.onResume();
        showing = true;
        IntentFilter filter = new IntentFilter(FamilySyncClient.ACTION_SYNCED);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            registerReceiver(changes, filter, Context.RECEIVER_NOT_EXPORTED);
        } else {
            registerReceiver(changes, filter);
        }
        render(Change.OPEN);
    }

    @Override
    protected void onPause() {
        showing = false;
        current = null;
        unregisterReceiver(changes);
        super.onPause();
    }

    private static List<Card> cards(Context c, String owner, LocalDateTime now) {
        List<Card> cards = new ArrayList<>();
        if (owner.isEmpty() || !AgendaStore.enabled(c) || !owner.equals(LazarilloStore.elderId(c))) {
            return cards;
        }
        List<AgendaRules.Event> events = AgendaStore.events(c);
        events.removeIf(e -> !AgendaRules.idBoundTo(owner, e.id));
        // Los avisos van primero. Que haya uno pendiente no debe esconder
        // las demás citas de consulta de hoy o mañana que anuncia Inicio.
        Set<String> due = new HashSet<>();
        for (AgendaRules.NoticeWindow w : AgendaRules.dueWindows(events, now)) {
            due.add(w.ackKey());
            if (!AgendaStore.ackState(c, w.ackKey()).confirmed()) addCard(cards, w, true);
        }
        for (AgendaRules.NoticeWindow w : AgendaRules.upcomingTodayTomorrow(events, now)) {
            if (!due.contains(w.ackKey())) addCard(cards, w, false);
        }
        return cards;
    }

    private static void addCard(List<Card> cards, AgendaRules.NoticeWindow w, boolean notice) {
        for (Card card : cards) {
            if (card.identical(w)) {
                if (card.notice == notice) card.copies.add(w);
                return; // Una copia sin aviso no recibe el acuse de otra que sí lo tiene.
            }
        }
        cards.add(new Card(w, notice));
    }

    private boolean unchanged(List<Card> cards) {
        if (cards.size() != displayed.size()) return false;
        for (int i = 0; i < cards.size(); i++) {
            if (!cards.get(i).sameRevision(displayed.get(i))) return false;
        }
        return true;
    }

    private void render(Change change) {
        LocalDateTime now = LocalDateTime.now();
        List<Card> cards = cards(this, owner, now);
        if (cards.isEmpty() || (change == Change.CONFIRM && !cards.get(0).notice)) {
            finish();
            return;
        }
        // Con una sincronización sin cambios, conserva el foco y el desplazamiento.
        if (change == Change.SYNC && unchanged(cards)) return;
        displayed = cards;
        index = Math.min(index, cards.size() - 1);
        for (int i = 0; i < cards.size(); i++) {
            if (cards.get(i).first.ackKey().equals(selected)) index = i;
        }
        if (change == Change.CONFIRM && !cards.get(index).notice) index = 0;
        Card card = cards.get(index);
        current = card;
        selected = card.first.ackKey();
        root.removeAllViews();

        String progress = cards.size() == 1 ? "TU AGENDA"
                : "AGENDA · " + (index + 1) + " DE " + cards.size();
        TextView band = label(progress, 21, R.color.on_band);
        band.setAccessibilityHeading(true);
        band.setBackground(Ui.rounded(this, R.color.band, 16));
        int pad = Ui.dp(this, 10);
        band.setPadding(0, pad, 0, pad);
        root.addView(band);

        String when = AgendaRules.cardWhenLabel(card.first, now.toLocalDate());
        ScrollView reader = new ScrollView(this);
        reader.setFillViewport(true);
        reader.setScrollbarFadingEnabled(false);
        reader.setScrollBarStyle(View.SCROLLBARS_INSIDE_INSET);
        reader.setBackground(Ui.rounded(this, R.color.card, 20));
        reader.setAccessibilityPaneTitle(progress + ". " + when + ". " + card.first.event.title);
        LinearLayout details = new LinearLayout(this);
        details.setOrientation(LinearLayout.VERTICAL);
        details.setGravity(Gravity.CENTER);
        details.setPadding(pad, pad, pad, pad);
        details.addView(label(when, 22, R.color.photos_blue_dark));
        TextView title = label(card.first.event.title, Ui.isTiny(this) ? 27 : 32, R.color.ink);
        title.setPadding(0, pad, 0, pad);
        details.addView(title);
        if (!card.first.event.place.trim().isEmpty()) {
            details.addView(label(card.first.event.place, 22, R.color.ink_muted));
        }
        reader.addView(details, new ScrollView.LayoutParams(MATCH_PARENT, WRAP_CONTENT));
        root.addView(reader, row(0));

        if (card.notice) {
            TextView understood = button("ENTENDIDO", 23, R.color.call_green,
                    R.color.call_green_dark, () -> confirm(card));
            understood.setContentDescription("Entendido: " + when + ". " + card.first.event.title
                    + ". " + card.first.event.place);
            root.addView(understood, row(WRAP_CONTENT));
        }

        if (cards.size() > 1) {
            LinearLayout nav = new LinearLayout(this);
            nav.addView(step("ANTERIOR", card, index - 1), half(false));
            nav.addView(step("SIGUIENTE", card, index + 1), half(true));
            root.addView(nav, row(WRAP_CONTENT));
        }
        boolean compact = getResources().getConfiguration().screenHeightDp < 680;
        TextView repeat = button("REPÍTELO", compact ? 17 : 22,
                R.color.photos_blue, R.color.photos_blue_dark,
                () -> { if (valid(card)) speak(card, LocalDateTime.now()); });
        TextView back = button("VOLVER", compact ? 17 : 22,
                R.color.more_apps_gray, R.color.more_apps_gray_dark, this::finish);
        if (compact) {
            LinearLayout actions = new LinearLayout(this);
            actions.addView(repeat, half(false));
            actions.addView(back, half(true));
            root.addView(actions, row(WRAP_CONTENT));
        } else {
            root.addView(repeat, row(WRAP_CONTENT));
            root.addView(back, row(WRAP_CONTENT));
        }

        if (card.notice) {
            boolean unspoken = false;
            for (AgendaRules.NoticeWindow w : card.copies) {
                AgendaStore.recordNoticeGiven(this, w);
                AgendaStore.recordSeen(this, w);
                unspoken |= AgendaStore.ackState(this, w.ackKey()).spokenAt.isEmpty();
            }
            if (change != Change.SYNC && unspoken) speak(card, now);
        }
    }

    private LinearLayout.LayoutParams row(int height) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                MATCH_PARENT, height, height == 0 ? 1f : 0f);
        lp.topMargin = Ui.dp(this, 8);
        return lp;
    }

    private LinearLayout.LayoutParams half(boolean second) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f);
        if (second) lp.leftMargin = Ui.dp(this, 8);
        return lp;
    }

    private TextView label(String text, int size, int color) {
        TextView t = Ui.text(this, text, size, color, Ui.WEIGHT_HEAVY);
        t.setGravity(Gravity.CENTER);
        return t;
    }

    private TextView button(String text, int size, int bg, int border, Runnable press) {
        TextView b = label(text, size, R.color.on_green);
        b.setMinHeight(Ui.dp(this, size < 20 ? 52 : 60));
        b.setPadding(0, Ui.dp(this, 8), 0, Ui.dp(this, 12));
        Ui.styleColoredCard(b, bg, border, 16f, press);
        b.setAccessibilityDelegate(new View.AccessibilityDelegate() {
            @Override
            public void onInitializeAccessibilityNodeInfo(View host, AccessibilityNodeInfo info) {
                super.onInitializeAccessibilityNodeInfo(host, info);
                info.setClassName(android.widget.Button.class.getName());
            }
        });
        return b;
    }

    private TextView step(String text, Card card, int target) {
        TextView b = button(text, Ui.isTiny(this) ? 16 : 18, R.color.band_soft, R.color.ink, () -> {
            if (current != card || target < 0 || target >= displayed.size() || isFinishing()) {
                return;
            }
            selected = displayed.get(target).first.ackKey();
            render(Change.PAGE);
        });
        if (target < 0 || target >= displayed.size()) {
            b.setEnabled(false);
            b.setFocusable(false);
            b.setClickable(false);
            b.setElevation(0f);
            b.setTextColor(getColor(R.color.ink_muted));
            b.setBackground(Ui.rounded(this, R.color.page, 16));
        }
        return b;
    }

    // El índice puede apuntar ya a otra cita si se sincronizó mientras se leía.
    private boolean valid(Card card) {
        if (current != card || isFinishing()) return false;
        for (Card fresh : cards(this, owner, LocalDateTime.now())) {
            if (card.sameRevision(fresh)) return true;
        }
        render(Change.SYNC);
        return false;
    }

    private void confirm(Card card) {
        if (!card.notice || !valid(card)) return;
        for (AgendaRules.NoticeWindow w : card.copies) AgendaStore.recordConfirmed(this, w, "tap");
        AgendaScheduler.reschedule(this);
        render(Change.CONFIRM);
    }

    private void speak(Card card, LocalDateTime now) {
        AudioManager am = getSystemService(AudioManager.class);
        boolean normal = am == null || am.getRingerMode() == AudioManager.RINGER_MODE_NORMAL;
        boolean quiet = LazarilloStore.isTemporaryQuietActive(this);
        if (card.notice && !AgendaRules.voiceAllowed(card.first, now, false, quiet, normal)) return;
        String phrase = AgendaRules.speechPhrase(Collections.singletonList(card.first), now.toLocalDate());
        if (!card.notice) {
            VoiceSpeaker.speak(this, phrase.replace(" ¿Lo has entendido?", ""));
            return;
        }
        Context app = getApplicationContext();
        String profile = owner;
        VoiceSpeaker.speakWithCallback(app, phrase, () -> {
            for (Card fresh : cards(app, profile, LocalDateTime.now())) {
                if (!card.sameRevision(fresh)) continue;
                // REPÍTELO no gasta reintentos de una cita que ya sonó.
                fresh.copies.removeIf(w -> !AgendaStore.ackState(app, w.ackKey()).spokenAt.isEmpty());
                AgendaStore.recordSpoken(app, fresh.copies);
                AgendaScheduler.reschedule(app);
                break;
            }
        });
    }
}
