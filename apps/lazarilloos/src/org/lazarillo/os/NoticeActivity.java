package org.lazarillo.os;

import android.app.Activity;
import android.os.Bundle;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.List;

/**
 * 100% Fixed Full-Screen XXL Notice Reader (ZERO SCROLL, ONE AT A TIME):
 * - Missed Call: Big family face, who called and at what time, plus 2 huge physical buttons:
 *   "DEVOLVER LLAMADA" and "YA LO SÉ · QUITAR AVISO".
 * - Legitimate SMS: Giant plain-text card (zero clickable links) read aloud automatically
 *   in Spanish over the speaker, with "ESCUCHAR OTRA VEZ" and "ENTENDIDO · QUITAR AVISO".
 */
public final class NoticeActivity extends Activity {
    private static volatile boolean showing;

    static boolean isShowing() { return showing; }

    private LinearLayout root;
    private String lastSpokenId = "";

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
        renderCurrentNotice();
    }

    @Override
    protected void onPause() {
        showing = false;
        super.onPause();
    }

    private void renderCurrentNotice() {
        List<NoticeCenter.NoticeItem> list = NoticeCenter.pendingNotices(this);
        if (list.isEmpty()) {
            finish();
            return;
        }
        NoticeCenter.NoticeItem item = list.get(0);
        int total = list.size();
        // Lo ha visto en esta pantalla: desde ahora caduca a las SEEN_LIFETIME_MS.
        NoticeCenter.markSeen(this, item.id);

        root.removeAllViews();

        // 1. Top dark status band
        String kindHeader = item.isMissedCall() ? "📞  LLAMADA PERDIDA" : "✉️  MENSAJE RECIBIDO";
        if (total > 1) {
            kindHeader += "  (1 DE " + total + ")";
        }
        TextView topBand = Ui.text(this, kindHeader, 24, R.color.on_band, Ui.WEIGHT_HEAVY);
        topBand.setBackground(Ui.rounded(this, R.color.band, 16));
        int tp = Ui.dp(this, 14);
        topBand.setPadding(tp, tp, tp, tp);
        topBand.setGravity(Gravity.CENTER);
        root.addView(topBand, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        if (item.isMissedCall()) {
            renderMissedCallBody(item);
        } else {
            renderSmsBody(item);
        }
    }

    private void renderMissedCallBody(NoticeCenter.NoticeItem item) {
        LazarilloStore.ContactItem contact = LazarilloStore.findContactByNumber(this, item.phone);
        String photoPath = contact != null ? contact.photoPath : "";
        String initials = contact != null ? contact.initials() : "?";
        int colorHex = contact != null ? contact.colorHex : getColor(R.color.photos_blue);

        // Center card (Zero Scroll, expands to fill middle area cleanly)
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setGravity(Gravity.CENTER);
        card.setBackground(Ui.rounded(this, R.color.card, 24));
        int pad = Ui.dp(this, 20);
        card.setPadding(pad, pad, pad, pad);

        ImageView avatar = new ImageView(this);
        avatar.setImageDrawable(Ui.avatarDrawableForName(this, item.senderName, photoPath, initials, colorHex, 118));
        card.addView(avatar, new LinearLayout.LayoutParams(Ui.dp(this, 118), Ui.dp(this, 118)));

        TextView who = Ui.text(this, NoticeCenter.senderLabel(this, item).toUpperCase(), 34, R.color.ink, Ui.WEIGHT_HEAVY);
        who.setGravity(Gravity.CENTER);
        who.setMaxLines(2);
        LinearLayout.LayoutParams wlp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        wlp.topMargin = Ui.dp(this, 16);
        card.addView(who, wlp);

        String subtitle = item.count > 1
                ? (item.count + " llamadas perdidas · última a las " + item.timeHm())
                : ("Te ha llamado a las " + item.timeHm());
        TextView when = Ui.text(this, subtitle, 23, R.color.danger, Ui.WEIGHT_BOLD);
        when.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        tlp.topMargin = Ui.dp(this, 10);
        card.addView(when, tlp);

        LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f);
        clp.topMargin = Ui.dp(this, 12);
        clp.bottomMargin = Ui.dp(this, 12);
        root.addView(card, clp);

        String spoken = "Tienes una llamada perdida de " + NoticeCenter.senderLabel(this, item) + ", a las " + item.timeHm() + ".";
        speakOncePerNotice(item.id, spoken);

        if (item.isCallable()) {
            TextView callBtn = Ui.text(this, "📞  DEVOLVER LLAMADA", 26, R.color.on_green, Ui.WEIGHT_HEAVY);
            callBtn.setGravity(Gravity.CENTER);
            callBtn.setMinHeight(Ui.dp(this, 88));
            Ui.styleColoredCard(callBtn, R.color.call_green, R.color.call_green_dark, 22f, () -> {
                NoticeCenter.dismissNotice(this, item.id);
                TelecomHelper.placeDirectCall(this, item.phone);
                finish();
            });
            LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
            blp.bottomMargin = Ui.dp(this, 10);
            root.addView(callBtn, blp);
        }

        addDismissButton(item.id, "✅  YA LO SÉ · QUITAR AVISO");
    }

    private void renderSmsBody(NoticeCenter.NoticeItem item) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(Ui.rounded(this, R.color.card, 24));
        int pad = Ui.dp(this, 20);
        card.setPadding(pad, pad, pad, pad);

        TextView from = Ui.text(this, "DE: " + NoticeCenter.senderLabel(this, item).toUpperCase() + "  ·  " + item.timeHm(),
                21, R.color.photos_blue, Ui.WEIGHT_HEAVY);
        from.setMaxLines(1);
        from.setEllipsize(TextUtils.TruncateAt.END);
        card.addView(from, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        // Plain-text auto-sizing box: ZERO ScrollView, ZERO clickable links
        TextView msg = Ui.text(this, item.body, 30, R.color.ink, Ui.WEIGHT_BOLD);
        msg.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        msg.setMaxLines(9);
        msg.setEllipsize(TextUtils.TruncateAt.END);
        msg.setAutoSizeTextTypeUniformWithConfiguration(18, 32, 2, TypedValue.COMPLEX_UNIT_DIP);
        LinearLayout.LayoutParams mlp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f);
        mlp.topMargin = Ui.dp(this, 12);
        card.addView(msg, mlp);

        LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f);
        clp.topMargin = Ui.dp(this, 12);
        clp.bottomMargin = Ui.dp(this, 12);
        root.addView(card, clp);

        String spoken = "Mensaje de " + NoticeCenter.senderLabel(this, item) + ": " + item.body;
        speakOncePerNotice(item.id, spoken);

        TextView listenBtn = Ui.text(this, "🔊  VOLVER A ESCUCHAR", 24, R.color.on_green, Ui.WEIGHT_HEAVY);
        listenBtn.setGravity(Gravity.CENTER);
        listenBtn.setMinHeight(Ui.dp(this, 78));
        Ui.styleColoredCard(listenBtn, R.color.photos_blue, R.color.photos_blue_dark, 20f,
                () -> VoiceSpeaker.speak(this, spoken));
        LinearLayout.LayoutParams llp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        llp.bottomMargin = Ui.dp(this, 10);
        root.addView(listenBtn, llp);

        if (item.isCallable()) {
            TextView callBtn = Ui.text(this, "📞  LLAMAR A " + NoticeCenter.senderLabel(this, item).toUpperCase(),
                    22, R.color.on_green, Ui.WEIGHT_HEAVY);
            callBtn.setGravity(Gravity.CENTER);
            callBtn.setMinHeight(Ui.dp(this, 74));
            callBtn.setMaxLines(1);
            callBtn.setEllipsize(TextUtils.TruncateAt.END);
            Ui.styleColoredCard(callBtn, R.color.call_green, R.color.call_green_dark, 20f, () -> {
                NoticeCenter.dismissNotice(this, item.id);
                TelecomHelper.placeDirectCall(this, item.phone);
                finish();
            });
            LinearLayout.LayoutParams cllp = new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
            cllp.bottomMargin = Ui.dp(this, 10);
            root.addView(callBtn, cllp);
        }

        addDismissButton(item.id, "✅  ENTENDIDO · QUITAR AVISO");
    }

    private void addDismissButton(String id, String label) {
        TextView okBtn = Ui.text(this, label, 22, R.color.ink, Ui.WEIGHT_HEAVY);
        okBtn.setGravity(Gravity.CENTER);
        okBtn.setMinHeight(Ui.dp(this, 74));
        Ui.styleCard(v -> {
            NoticeCenter.dismissNotice(this, id);
            renderCurrentNotice();
        }, okBtn, 20f);
        root.addView(okBtn, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
    }

    private void speakOncePerNotice(String id, String spoken) {
        if (!id.equals(lastSpokenId)) {
            lastSpokenId = id;
            VoiceSpeaker.speak(this, spoken);
        }
    }

    @Override
    public boolean dispatchKeyEvent(android.view.KeyEvent event) {
        return Ui.blockVolumeKeys(this, event) || super.dispatchKeyEvent(event);
    }
}
