package org.abueloos.os;

import android.content.Context;
import android.graphics.drawable.GradientDrawable;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

/**
 * Tactile 3D Illustrated Physical Key:
 * - Pure white studio surface with realistic 3D colored lip & elevation shadow
 * - Large Nano Banana photorealistic 3D illustration in the upper 72%
 * - Solid color-coded high-contrast bottom action pill with crisp 24dp white uppercase word.
 */
final class TileView extends LinearLayout {
    private static final float RADIUS_DP = 24f;

    static android.graphics.drawable.Drawable appIcon(Context c, Tile tile) {
        for (String pkg : tile.externalPackages) {
            try {
                android.graphics.drawable.Drawable d = c.getPackageManager().getApplicationIcon(pkg);
                if (d != null) return d;
                // null icon: fall through to the next package / the fallback
            } catch (android.content.pm.PackageManager.NameNotFoundException ignored) {
                // try the next package
            }
        }
        // App not installed (e.g. WhatsApp missing): friendly fallback, never the phone icon.
        return c.getDrawable(R.drawable.nb_tile_whatsapp_fallback);
    }

    TileView(Context c, Tile tile, Runnable onTap) {
        super(c);
        setOrientation(VERTICAL);
        setGravity(Gravity.CENTER);
        int side = Ui.dp(c, 8);
        setPadding(side, Ui.dp(c, 8), side, Ui.dp(c, 12));
        String label = c.getString(tile.labelRes);
        setContentDescription(label);

        ImageView illustration = new ImageView(c);
        boolean appIcon = tile.iconRes == 0;
        if (appIcon) {
            // Optional apps (WhatsApp) show their own installed icon: the shape they already know.
            illustration.setImageDrawable(appIcon(c, tile));
        } else {
            illustration.setImageResource(tile.iconRes);
        }
        illustration.setScaleType(ImageView.ScaleType.FIT_CENTER);
        illustration.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        int imgPad = Ui.dp(c, appIcon ? 14 : 4);
        illustration.setPadding(imgPad, imgPad, imgPad, imgPad);
        addView(illustration, new LayoutParams(LayoutParams.MATCH_PARENT, 0, 1f));

        TextView pill = Ui.text(c, label, 24, R.color.on_band, Ui.WEIGHT_HEAVY);
        pill.setGravity(Gravity.CENTER);
        pill.setMaxLines(1);
        pill.setAutoSizeTextTypeUniformWithConfiguration(16, 24, 1, TypedValue.COMPLEX_UNIT_DIP);
        pill.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);

        GradientDrawable pillBg = new GradientDrawable();
        pillBg.setColor(c.getColor(tile.pillColorRes));
        pillBg.setCornerRadius(Ui.dp(c, 14f));
        pill.setBackground(pillBg);

        LayoutParams plp = new LayoutParams(LayoutParams.MATCH_PARENT, Ui.dp(c, 44));
        plp.topMargin = Ui.dp(c, 4);
        addView(pill, plp);

        Ui.stylePhysicalKey(this,
                c.getColor(R.color.card),
                c.getColor(tile.lipColorRes),
                RADIUS_DP,
                onTap);
    }
}
