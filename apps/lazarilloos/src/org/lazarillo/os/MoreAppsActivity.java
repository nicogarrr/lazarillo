package org.lazarillo.os;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.telecom.TelecomManager;
import android.widget.Toast;
import android.content.pm.PackageManager;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

/**
 * "Más apps" (perfil Avanzado, diseño v2.5): la lista blanca de apps que la
 * familia ha permitido para este mayor (profile_overrides.extra_apps; Facebook
 * viene permitida por la familia en Avanzado). NUNCA una tienda de apps: si no
 * está en la lista, no se abre desde aquí. Las apps no instaladas se ven en
 * gris y al tocarlas se explica que faltan, sin llevar a ninguna tienda.
 */
public final class MoreAppsActivity extends Activity {

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);

        ProfileDefaults.Config cfg = LazarilloStore.profileConfig(this);

        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setBackgroundColor(getColor(R.color.page));
        Ui.applySafeInsets(page, 12, 12, 12);

        TextView back = Ui.text(this, "◀ VOLVER", 22, R.color.on_band, Ui.WEIGHT_HEAVY);
        back.setGravity(Gravity.CENTER);
        back.setContentDescription("Volver");
        int bp = Ui.dp(this, 14);
        back.setPadding(bp, bp, bp, bp);
        Ui.styleColoredCard(back, R.color.band_soft, R.color.band, 18f, this::finish);
        LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        blp.bottomMargin = Ui.dp(this, 12);
        page.addView(back, blp);

        // Volver siempre queda a mano, aunque la última fila necesite desplazamiento.
        ScrollView scroll = new ScrollView(this);
        scroll.setAccessibilityPaneTitle(getString(R.string.tile_more_apps));
        scroll.setFillViewport(true);
        scroll.setScrollbarFadingEnabled(false);
        scroll.setScrollBarStyle(View.SCROLLBARS_INSIDE_INSET);
        LinearLayout apps = new LinearLayout(this);
        apps.setOrientation(LinearLayout.VERTICAL);
        scroll.addView(apps);
        page.addView(scroll, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        if (cfg.whitelist.isEmpty()) {
            TextView empty = Ui.text(this,
                    "Tu familia aún no ha añadido apps aquí.", 20, R.color.ink_muted, Ui.WEIGHT_HEAVY);
            empty.setGravity(Gravity.CENTER);
            empty.setPadding(bp, bp, bp, bp);
            apps.addView(empty, new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        }

        for (String pkg : cfg.whitelist) {
            apps.addView(appRow(pkg), rowParams());
        }

        setContentView(page);
        Ui.darkSystemBarIcons(this);
    }

    private LinearLayout.LayoutParams rowParams() {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = Ui.dp(this, 10);
        return lp;
    }

    private LinearLayout appRow(String pkg) {
        PackageManager pm = getPackageManager();
        Drawable icon = null;
        String name = ProfileDefaults.PKG_FACEBOOK.equals(pkg) ? "Facebook" : pkg;
        try {
            icon = pm.getApplicationIcon(pkg);
            CharSequence label = pm.getApplicationLabel(pm.getApplicationInfo(pkg, 0));
            if (label != null && label.length() > 0) name = label.toString();
        } catch (PackageManager.NameNotFoundException e) {
            // No instalada: se muestra en gris con el distintivo de letras.
        }
        final boolean installed = icon != null;
        final String appName = name;

        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        int p = Ui.dp(this, 12);
        row.setPadding(p, p, p, p);

        int iconSize = Ui.dp(this, 64);
        if (installed) {
            ImageView iv = new ImageView(this);
            iv.setImageDrawable(icon);
            iv.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            row.addView(iv, new LinearLayout.LayoutParams(iconSize, iconSize));
        } else {
            String initials = appName.length() >= 2 ? appName.substring(0, 2).toUpperCase() : "?";
            TextView badge = Ui.text(this, initials, 24, R.color.on_band, Ui.WEIGHT_HEAVY);
            badge.setGravity(Gravity.CENTER);
            badge.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            GradientDrawable circle = new GradientDrawable();
            circle.setShape(GradientDrawable.OVAL);
            circle.setColor(getColor(R.color.more_apps_gray));
            badge.setBackground(circle);
            row.addView(badge, new LinearLayout.LayoutParams(iconSize, iconSize));
        }

        TextView label = Ui.text(this, installed ? appName : appName + "\n(no instalada)",
                22, installed ? R.color.ink : R.color.ink_muted, Ui.WEIGHT_HEAVY);
        // Un solo foco por fila, con el mismo estado que se ve en pantalla.
        row.setContentDescription(label.getText());
        label.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        label.setPadding(Ui.dp(this, 14), 0, 0, 0);
        row.addView(label, new LinearLayout.LayoutParams(0,
                LinearLayout.LayoutParams.WRAP_CONTENT, 1f));

        Ui.styleColoredCard(row, R.color.card, R.color.card_border, 18f, () -> {
            // Anti-estafa en llamada: con una llamada activa no se abre ninguna
            // app externa (pauta típica de la estafa guiada por teléfono). El
            // intento queda registrado para la familia (escudo anti-estafa).
            if (isPhoneInCall()) {
                String msg = getString(R.string.vishing_block);
                Toast.makeText(this, msg, Toast.LENGTH_LONG).show();
                VoiceSpeaker.speak(this, msg);
                ScamShieldCore.reportar(this, ScamShieldCore.T_APP);
                return;
            }
            Intent i = pm.getLaunchIntentForPackage(pkg);
            if (i == null) {
                // Fila en gris: se explica que falta y que no lleva a ninguna
                // tienda, en vez de que el toque no haga nada (error silencioso).
                String msg = "Esta app no está instalada. Pide a tu familia que la instale.";
                Toast.makeText(this, msg, Toast.LENGTH_LONG).show();
                VoiceSpeaker.speak(this, msg);
                return;
            }
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED);
            try {
                startActivity(i);
            } catch (RuntimeException ignored) {
                // La app se desinstaló justo ahora: no pasa nada, la fila sigue aquí.
            }
        });
        return row;
    }

    @SuppressWarnings("MissingPermission")
    private boolean isPhoneInCall() {
        try {
            TelecomManager tm = (TelecomManager) getSystemService(Context.TELECOM_SERVICE);
            return tm != null && tm.isInCall();
        } catch (RuntimeException e) {
            return false; // sin telecom: no bloqueamos (fail-open como el screening)
        }
    }
}
