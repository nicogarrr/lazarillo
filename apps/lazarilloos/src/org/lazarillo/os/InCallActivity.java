package org.lazarillo.os;

import android.app.Activity;
import android.app.KeyguardManager;
import android.os.Build;
import android.os.Bundle;
import android.telecom.Call;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

/**
 * Giant Full-Screen Incoming & Active Call Screen (Zero Scroll, Zero Swipe).
 * - Half screen: Photo + Huge Name
 * - Yellow Anti-Scam Secret Word banner if caller is NOT in family favorites
 * - Bottom: Massive full-width green button "TOCAR PARA CONTESTAR" (when ringing)
 *           or "ALTAVOZ" + "COLGAR" (when talking).
 */
public final class InCallActivity extends Activity {
    private LinearLayout root;
    private final Runnable refreshListener = () -> runOnUiThread(this::render);

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O_MR1) {
            setShowWhenLocked(true);
            setTurnScreenOn(true);
            KeyguardManager km = getSystemService(KeyguardManager.class);
            if (km != null) km.requestDismissKeyguard(this, null);
        }
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);

        root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(getColor(R.color.band));
        Ui.applySafeInsets(root, 20, 14, 16);
        setContentView(root);
    }

    @Override
    protected void onResume() {
        super.onResume();
        LazarilloInCallService.addListener(refreshListener);
        render();
    }

    @Override
    protected void onPause() {
        LazarilloInCallService.removeListener(refreshListener);
        super.onPause();
    }

    private void render() {
        root.removeAllViews();
        Call call = LazarilloInCallService.currentCall();
        if (call == null || call.getState() == Call.STATE_DISCONNECTED) {
            finish();
            return;
        }

        int state = call.getState();
        String number = LazarilloInCallService.callerNumber(call);
        LazarilloStore.ContactItem contact = LazarilloStore.findContactByNumber(this, number);
        String displayName = contact != null ? contact.name.toUpperCase() : (number.isEmpty() ? "DESCONOCIDO" : number);
        String initials = contact != null ? contact.initials() : "📞";
        int color = contact != null ? contact.colorHex : 0xFF475569;
        String photoPath = contact != null ? contact.photoPath : "";

        // 1. Yellow Anti-Scam Secret Family Word strip when caller is outside favorites
        if (contact == null) {
            String secret = LazarilloStore.secretFamilyWord(this);
            String warnText = secret.isEmpty()
                    ? "⚠️ NÚMERO EXTERNO · NUNCA DES DATOS BANCARIOS"
                    : "⚠️ NÚMERO EXTERNO · PALABRA SECRETA: «" + secret.toUpperCase() + "»";
            TextView warn = Ui.text(this, warnText, 19, R.color.warn_ink, Ui.WEIGHT_HEAVY);
            warn.setBackground(Ui.rounded(this, R.color.warn_bg, 14));
            int wp = Ui.dp(this, 12);
            warn.setPadding(wp, wp, wp, wp);
            warn.setGravity(Gravity.CENTER);
            root.addView(warn, new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        } else {
            TextView status = Ui.text(this,
                    state == Call.STATE_RINGING ? "TE ESTÁN LLAMANDO" : "EN LLAMADA",
                    22, R.color.band_accent, Ui.WEIGHT_HEAVY);
            status.setGravity(Gravity.CENTER);
            root.addView(status, new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        }

        // 2. Center Giant Avatar + Name
        LinearLayout center = new LinearLayout(this);
        center.setOrientation(LinearLayout.VERTICAL);
        center.setGravity(Gravity.CENTER);

        ImageView avatar = new ImageView(this);
        avatar.setImageDrawable(Ui.avatarDrawable(this, photoPath, initials, color, 140));
        center.addView(avatar, new LinearLayout.LayoutParams(Ui.dp(this, 140), Ui.dp(this, 140)));

        TextView nameView = Ui.text(this, displayName, 34, R.color.on_band, Ui.WEIGHT_HEAVY);
        nameView.setGravity(Gravity.CENTER);
        nameView.setPadding(0, Ui.dp(this, 16), 0, Ui.dp(this, 6));
        center.addView(nameView);

        if (contact != null && !contact.relation.isEmpty()) {
            TextView rel = Ui.text(this, contact.relation, 22, R.color.band_ok, Ui.WEIGHT_BOLD);
            rel.setGravity(Gravity.CENTER);
            center.addView(rel);
        }

        root.addView(center, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        // 3. Bottom Giant Single-Tap Action Buttons (Zero Swipe!)
        LazarilloInCallService svc = LazarilloInCallService.currentService();
        if (state == Call.STATE_RINGING) {
            TextView answer = Ui.text(this, "📞  TOCAR PARA CONTESTAR", 26, R.color.on_green, Ui.WEIGHT_HEAVY);
            answer.setGravity(Gravity.CENTER);
            answer.setMinHeight(Ui.dp(this, 112));
            Ui.styleColoredCard(answer, R.color.call_green, R.color.band_ok, 28f, () -> {
                if (svc != null) svc.answerCurrentCall();
            });
            root.addView(answer, new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

            TextView reject = Ui.text(this, "Colgar", 20, R.color.on_band, Ui.WEIGHT_BOLD);
            reject.setGravity(Gravity.CENTER);
            reject.setMinHeight(Ui.dp(this, 60));
            Ui.styleColoredCard(reject, R.color.band_soft, R.color.card_border, 18f, () -> {
                if (svc != null) svc.hangupCurrentCall();
            });
            LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
            rlp.topMargin = Ui.dp(this, 12);
            root.addView(reject, rlp);
        } else {
            boolean speaker = svc != null && svc.isSpeakerOn();
            TextView spkBtn = Ui.text(this,
                    speaker ? "🔊  ALTAVOZ PUESTO" : "🔈  PONER ALTAVOZ",
                    24, speaker ? R.color.ink : R.color.on_band, Ui.WEIGHT_HEAVY);
            spkBtn.setGravity(Gravity.CENTER);
            spkBtn.setMinHeight(Ui.dp(this, 82));
            Ui.styleColoredCard(spkBtn,
                    speaker ? R.color.band_ok : R.color.band_soft,
                    R.color.card_border, 22f, () -> {
                        if (svc != null) svc.setSpeakerphone(!speaker);
                    });
            root.addView(spkBtn, new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

            TextView hangup = Ui.text(this, "📕  COLGAR LLAMADA", 26, R.color.on_danger, Ui.WEIGHT_HEAVY);
            hangup.setGravity(Gravity.CENTER);
            hangup.setMinHeight(Ui.dp(this, 96));
            Ui.styleColoredCard(hangup, R.color.danger, R.color.on_danger, 26f, () -> {
                if (svc != null) svc.hangupCurrentCall();
            });
            LinearLayout.LayoutParams hlp = new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
            hlp.topMargin = Ui.dp(this, 14);
            root.addView(hangup, hlp);
        }
    }

    @Override
    public boolean dispatchKeyEvent(android.view.KeyEvent event) {
        return Ui.blockVolumeKeys(this, event) || super.dispatchKeyEvent(event);
    }
}
