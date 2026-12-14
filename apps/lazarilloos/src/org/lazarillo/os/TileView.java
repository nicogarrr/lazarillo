package org.lazarillo.os;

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
 * - Solid color-coded high-contrast bottom action pill with crisp white uppercase word.
 *
 * El tamaño de la palabra sigue al perfil de simplificación (Esencial ~28sp,
 * Medio ~22sp, Avanzado ~18sp; diseño v2.5), con auto-ajuste si no cabe.
 *
 * Modo pictogramas opcional (AbueloOS 3.4, MIT, © 2026 AbueloOS
 * contributors; adaptado): si la familia lo encendió en el panel, la foto
 * se cambia por el pictograma simple de Pictograms y la palabra va en
 * minúsculas con inicial mayúscula. Apagado por defecto; AYUDA conserva
 * sus mayúsculas y su pictograma va en rojo de peligro.
 */
final class TileView extends LinearLayout {
    private static final float RADIUS_DP = 24f;

    /** Icono de la app instalada, o null si ninguna de las packages existe en este móvil. */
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
        return null;
    }

    TileView(Context c, Tile tile, Runnable onTap) {
        super(c);
        setOrientation(VERTICAL);
        setGravity(Gravity.CENTER);
        int side = Ui.dp(c, 8);
        setPadding(side, Ui.dp(c, 8), side, Ui.dp(c, 12));
        String label = c.getString(tile.labelRes);
        boolean plain = LazarilloStore.plainLabelsEnabled(c);
        // La descripción accesible conserva siempre la palabra original.
        setContentDescription(label);
        if (plain) label = Pictograms.plainLabel(tile.key, label);

        float textSp = LazarilloStore.profileConfig(c).tileTextSp;

        android.graphics.drawable.Drawable icon = null;
        int symbol = plain ? Pictograms.symbolRes(tile.key) : 0;
        if (symbol != 0) {
            icon = c.getDrawable(symbol).mutate();
            icon.setTint(c.getColor("sos".equals(tile.key) ? R.color.danger : R.color.ink));
        } else if (tile.iconRes != 0) {
            icon = c.getDrawable(tile.iconRes);
        } else {
            // Optional apps (WhatsApp, Mensajes, Mapas) show their own installed icon:
            // the shape they already know.
            icon = appIcon(c, tile);
            if (icon == null && tile.fallbackRes != 0) {
                // App not installed: friendly branded fallback, never the phone icon.
                icon = c.getDrawable(tile.fallbackRes);
            }
        }

        if (icon != null) {
            ImageView illustration = new ImageView(c);
            illustration.setImageDrawable(icon);
            illustration.setScaleType(ImageView.ScaleType.FIT_CENTER);
            illustration.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            int imgPad = Ui.dp(c, symbol != 0 ? 12 : tile.iconRes == 0 ? 14 : 4);
            illustration.setPadding(imgPad, imgPad, imgPad, imgPad);
            addView(illustration, new LayoutParams(LayoutParams.MATCH_PARENT, 0, 1f));
        } else {
            // Sin icono posible: distintivo de letras grandes sobre círculo del color de la ficha.
            TextView badge = Ui.text(c, tile.fallbackText == null ? "?" : tile.fallbackText,
                    textSp * 2f, R.color.on_band, Ui.WEIGHT_HEAVY);
            badge.setGravity(Gravity.CENTER);
            badge.setMaxLines(1);
            badge.setAutoSizeTextTypeUniformWithConfiguration(10, (int) Math.ceil(textSp * 2f), 1,
                    TypedValue.COMPLEX_UNIT_SP);
            badge.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            GradientDrawable circle = new GradientDrawable();
            circle.setShape(GradientDrawable.OVAL);
            circle.setColor(c.getColor(tile.pillColorRes));
            badge.setBackground(circle);
            int badgeSize = Ui.dp(c, 96);
            LayoutParams blp = new LayoutParams(badgeSize, badgeSize);
            addView(badge, blp);
            View stretch = new View(c);
            addView(stretch, new LayoutParams(LayoutParams.MATCH_PARENT, 0, 1f));
        }

        TextView pill = Ui.text(c, label, textSp, R.color.on_band, Ui.WEIGHT_HEAVY);
        pill.setGravity(Gravity.CENTER);
        pill.setMaxLines(1);
        pill.setAutoSizeTextTypeUniformWithConfiguration(12, (int) Math.ceil(textSp), 1,
                TypedValue.COMPLEX_UNIT_SP);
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
                plain ? 20f : RADIUS_DP,
                onTap);
    }
}
