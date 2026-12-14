package org.lazarillo.os;

import android.app.Activity;
import android.os.Bundle;
import android.view.Gravity;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.List;

/**
 * Zero-Scroll Phone App:
 * - Page mode: Shows AT MOST 4 giant favorite cards per fixed page, with a wide "VER MÁS" button if > 4.
 * - Keypad mode: Huge numbers that speak each digit aloud in Spanish when pressed.
 */
public final class DialerActivity extends Activity {
    private static final int PAGE_SIZE = 4;
    private static final String[] DIGIT_NAMES = {
            "cero", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve"
    };

    private LinearLayout root;
    private int page = 0;
    private boolean keypadMode = false;
    private final StringBuilder dialed = new StringBuilder();

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(getColor(R.color.page));
        Ui.applySafeInsets(root, 12, 10, 12);
        setContentView(root);
        Ui.darkSystemBarIcons(this);
        render();
    }

    private void render() {
        root.removeAllViews();
        if (keypadMode) {
            renderKeypad();
        } else {
            renderFavoritesPage();
        }
    }

    private void renderFavoritesPage() {
        List<LazarilloStore.ContactItem> all = LazarilloStore.contacts(this);
        int totalPages = Math.max(1, (all.size() + PAGE_SIZE - 1) / PAGE_SIZE);
        if (page >= totalPages) page = 0;

        TextView title = Ui.text(this, "📞 ¿A QUIÉN LLAMAMOS?", 26, R.color.on_band, Ui.WEIGHT_HEAVY);
        title.setBackground(Ui.rounded(this, R.color.band, 16));
        int tp = Ui.dp(this, 14);
        title.setPadding(tp, tp, tp, tp);
        title.setGravity(Gravity.CENTER);
        root.addView(title, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        LinearLayout listBox = new LinearLayout(this);
        listBox.setOrientation(LinearLayout.VERTICAL);
        int start = page * PAGE_SIZE;
        int end = Math.min(all.size(), start + PAGE_SIZE);

        for (int i = start; i < end; i++) {
            final LazarilloStore.ContactItem c = all.get(i);
            LinearLayout card = new LinearLayout(this);
            card.setOrientation(LinearLayout.HORIZONTAL);
            card.setGravity(Gravity.CENTER_VERTICAL);
            int cp = Ui.dp(this, 12);
            card.setPadding(cp, cp, cp, cp);

            ImageView avatar = new ImageView(this);
            avatar.setImageDrawable(Ui.avatarDrawableForName(this, c.name, c.photoPath, c.initials(), c.colorHex, 74));
            card.addView(avatar, new LinearLayout.LayoutParams(Ui.dp(this, 74), Ui.dp(this, 74)));

            LinearLayout info = new LinearLayout(this);
            info.setOrientation(LinearLayout.VERTICAL);
            info.setPadding(Ui.dp(this, 14), 0, 0, 0);
            info.addView(Ui.text(this, c.name.toUpperCase(), 24, R.color.ink, Ui.WEIGHT_HEAVY));
            String sub = c.phone.isEmpty() ? "Sin teléfono aún (añadir en App Familiar)" : ("Tocar para llamar · " + c.relation);
            info.addView(Ui.text(this, sub, 17, R.color.call_green, Ui.WEIGHT_BOLD));
            card.addView(info, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));

            Ui.styleCard(v -> {
                if (!c.phone.isEmpty()) {
                    TelecomHelper.placeDirectCall(this, c.phone);
                }
            }, card, 20f);

            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f);
            lp.topMargin = Ui.dp(this, 8);
            listBox.addView(card, lp);
        }

        root.addView(listBox, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        // Zero-scroll pagination + Keypad button + Home button
        LinearLayout actions = new LinearLayout(this);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        actions.setPadding(0, Ui.dp(this, 8), 0, Ui.dp(this, 8));

        if (totalPages > 1) {
            TextView nextBtn = Ui.text(this, "➡️ VER MÁS (" + (page + 1) + "/" + totalPages + ")",
                    20, R.color.ink, Ui.WEIGHT_HEAVY);
            nextBtn.setGravity(Gravity.CENTER);
            nextBtn.setMinHeight(Ui.dp(this, 64));
            Ui.styleCard(v -> {
                page = (page + 1) % totalPages;
                render();
            }, nextBtn, 18f);
            LinearLayout.LayoutParams nlp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
            nlp.setMarginEnd(Ui.dp(this, 6));
            actions.addView(nextBtn, nlp);
        }

        // Videollamadas familiares: solo aparecen si la familia las activó (flag apagado por defecto).
        if (Lines.enabled(this)) {
            TextView videoBtn = Ui.text(this, "📹 VIDEOLLAMAR", 20, R.color.ink, Ui.WEIGHT_HEAVY);
            videoBtn.setGravity(Gravity.CENTER);
            videoBtn.setMinHeight(Ui.dp(this, 64));
            Ui.styleCard(v -> Lines.open(this), videoBtn, 18f);
            LinearLayout.LayoutParams vlp = new LinearLayout.LayoutParams(
                    0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
            vlp.setMarginEnd(Ui.dp(this, 6));
            actions.addView(videoBtn, vlp);
        }

        TextView padBtn = Ui.text(this, "🔢 TECLADO", 20, R.color.ink, Ui.WEIGHT_HEAVY);
        padBtn.setGravity(Gravity.CENTER);
        padBtn.setMinHeight(Ui.dp(this, 64));
        Ui.styleCard(v -> {
            keypadMode = true;
            render();
        }, padBtn, 18f);
        actions.addView(padBtn, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));

        root.addView(actions, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        root.addView(Ui.buildHomeButton(this), new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
    }

    private void renderKeypad() {
        TextView display = Ui.text(this, dialed.length() == 0 ? "Marca el número" : dialed.toString(),
                32, R.color.ink, Ui.WEIGHT_HEAVY);
        display.setBackground(Ui.rounded(this, R.color.card, 16));
        int dp = Ui.dp(this, 14);
        display.setPadding(dp, dp, dp, dp);
        display.setGravity(Gravity.CENTER);
        root.addView(display, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        String[][] rows = {
                {"1", "2", "3"},
                {"4", "5", "6"},
                {"7", "8", "9"},
                {"BORRAR", "0", "FAVORITOS"}
        };

        LinearLayout grid = new LinearLayout(this);
        grid.setOrientation(LinearLayout.VERTICAL);
        int gap = Ui.dp(this, 5);
        for (String[] r : rows) {
            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            for (String key : r) {
                boolean special = key.length() > 1;
                TextView k = Ui.text(this, key, special ? 17 : 32, R.color.ink, Ui.WEIGHT_HEAVY);
                k.setGravity(Gravity.CENTER);
                Ui.styleCard(v -> onKeypadPress(key), k, 18f);
                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                        0, LinearLayout.LayoutParams.MATCH_PARENT, 1f);
                lp.setMargins(gap, gap, gap, gap);
                row.addView(k, lp);
            }
            grid.addView(row, new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));
        }
        root.addView(grid, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        TextView callBtn = Ui.text(this, "📞  LLAMAR AHORA", 26, R.color.on_green, Ui.WEIGHT_HEAVY);
        callBtn.setGravity(Gravity.CENTER);
        callBtn.setMinHeight(Ui.dp(this, 76));
        Ui.styleColoredCard(callBtn, R.color.call_green, R.color.call_green, 22f, () -> {
            if (dialed.length() >= 3) {
                TelecomHelper.placeDirectCall(this, dialed.toString());
            }
        });
        LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        clp.bottomMargin = Ui.dp(this, 8);
        root.addView(callBtn, clp);

        root.addView(Ui.buildHomeButton(this), new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
    }

    private void onKeypadPress(String key) {
        if ("BORRAR".equals(key)) {
            if (dialed.length() > 0) dialed.deleteCharAt(dialed.length() - 1);
            render();
        } else if ("FAVORITOS".equals(key)) {
            keypadMode = false;
            render();
        } else {
            dialed.append(key);
            int d = key.charAt(0) - '0';
            if (d >= 0 && d <= 9) {
                VoiceSpeaker.speak(this, DIGIT_NAMES[d]);
            }
            render();
        }
    }

    @Override
    public boolean dispatchKeyEvent(android.view.KeyEvent event) {
        return Ui.blockVolumeKeys(this, event) || super.dispatchKeyEvent(event);
    }
}
