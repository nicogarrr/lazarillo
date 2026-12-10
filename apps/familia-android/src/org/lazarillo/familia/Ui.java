package org.lazarillo.familia;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.Dialog;
import android.content.Context;
import android.content.res.ColorStateList;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.Outline;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.os.Build;
import android.text.InputType;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.ViewOutlineProvider;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.widget.CompoundButton;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Switch;
import android.widget.TextView;

import java.util.List;
import java.util.function.Consumer;

/**
 * Small view toolkit (no XML layouts, no AndroidX). Clean, adult-oriented look that matches the
 * iPhone app: light grey page, white rounded cards, iOS-like colours. All methods: main thread.
 */
final class Ui {
    private Ui() {}

    // ---- Colours (ios/Sources/Theme.swift) -------------------------------------------------
    static final int NIGHT = 0xFF0F172A;
    /** App accent (navy). */
    static final int ACCENT = 0xFF0F172A;
    static final int ON_ACCENT = 0xFFFFFFFF;
    static final int CALL_GREEN = 0xFF15803D;
    static final int PHOTOS_BLUE = 0xFF0369A1;
    static final int CAMERA_SLATE = 0xFF1E293B;
    static final int RADIO_WARM = 0xFF9A3412;
    static final int BANK_NAVY = 0xFF1D4ED8;
    static final int WHATSAPP_GREEN = 0xFF128C7E;
    static final int MESSAGES_TEAL = 0xFF0F766E;
    static final int MAPS_LEAF = 0xFF4D7C0F;
    static final int MORE_APPS_GRAY = 0xFF64748B;
    static final int DANGER = 0xFFDC2626;
    static final int QUIET = 0xFF7C3AED;
    /** iOS system orange, slightly darker so white/coloured text stays readable. */
    static final int ORANGE = 0xFFEA7A00;
    static final int[] SPEED_DIAL = {0xFF1D4ED8, 0xFF047857, 0xFFB45309};

    static final int PAGE_BG = 0xFFF2F2F7;
    static final int CARD_BG = 0xFFFFFFFF;
    static final int TEXT = 0xFF111111;
    static final int TEXT_SECONDARY = 0xFF6B6B70;
    static final int TEXT_TERTIARY = 0xFF9A9AA0;
    static final int SEPARATOR = 0xFFE3E3E8;
    /** Neutral fill (iOS tertiarySystemFill), for unselected chips and placeholders. */
    static final int FILL = 0xFFEBEBF0;
    /** Tray colour of the phone's home screen (preview). */
    static final int PHONE_TRAY = 0xFFE2E8F0;

    /** One stable colour per grandparent (avatars, selected chip). */
    static int tintFor(String elderId) {
        switch (elderId == null ? "" : elderId) {
            case "carmen": return 0xFFBE185D;
            case "paco": return 0xFF047857;
            case "manolo": return 0xFF1D4ED8;
            case "pilar": return 0xFFC2410C;
            default:
                int[] palette = {0xFF6D28D9, 0xFF0E7490, 0xFFA16207, 0xFFBE185D, 0xFF047857, 0xFF1D4ED8, 0xFFC2410C};
                int sum = 0;
                for (int i = 0; i < elderId.length(); i++) sum += elderId.charAt(i);
                return palette[sum % palette.length];
        }
    }

    static int withAlpha(int color, float alpha) {
        return (color & 0x00FFFFFF) | (Math.round(alpha * 255) << 24);
    }

    static int batteryTint(int percent, boolean charging) {
        if (charging) return CALL_GREEN;
        if (percent < 20) return DANGER;
        if (percent < 40) return ORANGE;
        return CALL_GREEN;
    }

    // ---- Units ---------------------------------------------------------------------------
    static int dp(Context c, float v) {
        return Math.round(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, c.getResources().getDisplayMetrics()));
    }

    // ---- Drawables -----------------------------------------------------------------------
    static GradientDrawable rounded(int fill, float radiusPx) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(fill);
        d.setCornerRadius(radiusPx);
        return d;
    }

    static GradientDrawable roundedStroke(int fill, int stroke, int strokePx, float radiusPx) {
        GradientDrawable d = rounded(fill, radiusPx);
        d.setStroke(strokePx, stroke);
        return d;
    }

    static GradientDrawable oval(int fill) {
        GradientDrawable d = new GradientDrawable();
        d.setShape(GradientDrawable.OVAL);
        d.setColor(fill);
        return d;
    }

    /** Background with a press ripple; mask follows the given radius. */
    static Drawable pressable(int fill, float radiusPx) {
        GradientDrawable content = rounded(fill, radiusPx);
        GradientDrawable mask = rounded(Color.WHITE, radiusPx);
        return new RippleDrawable(ColorStateList.valueOf(0x22000000), content, mask);
    }

    /** Applies a press ripple on top of whatever the view draws (for rows inside cards). */
    static void makePressable(View v, View.OnClickListener l) {
        v.setForeground(new RippleDrawable(ColorStateList.valueOf(0x1A000000), null, new ColorDrawable(Color.WHITE)));
        v.setClickable(true);
        v.setFocusable(true);
        v.setOnClickListener(l);
    }

    // ---- Text ----------------------------------------------------------------------------
    static TextView text(Context c, String s, float sp, int color, boolean bold) {
        TextView t = new TextView(c);
        t.setText(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        t.setTextColor(color);
        t.setTypeface(bold ? Typeface.create("sans-serif-medium", Typeface.NORMAL) : Typeface.DEFAULT);
        t.setIncludeFontPadding(true);
        return t;
    }

    /** Big screen title (22 sp, bold). */
    static TextView largeTitle(Context c, String s) {
        TextView t = text(c, s, 22, TEXT, true);
        t.setTypeface(Typeface.DEFAULT_BOLD);
        return t;
    }

    /** Card title (17 sp, medium). */
    static TextView title(Context c, String s) {
        return text(c, s, 17, TEXT, true);
    }

    /** Normal text (15 sp). */
    static TextView body(Context c, String s) {
        TextView t = text(c, s, 15, TEXT, false);
        t.setLineSpacing(0, 1.1f);
        return t;
    }

    /** Small grey text (13 sp). */
    static TextView caption(Context c, String s) {
        TextView t = text(c, s, 13, TEXT_SECONDARY, false);
        t.setLineSpacing(0, 1.1f);
        return t;
    }

    /** Grey help text under a card, like an iOS section footer. */
    static TextView footer(Context c, String s) {
        TextView t = caption(c, s);
        t.setPadding(dp(c, 16), dp(c, 6), dp(c, 16), 0);
        return t;
    }

    /** Small uppercase grey header above a card, like an iOS section header. */
    static TextView sectionHeader(Context c, String s) {
        TextView t = text(c, s.toUpperCase(java.util.Locale.forLanguageTag("es-ES")), 13, TEXT_SECONDARY, false);
        t.setLetterSpacing(0.03f);
        t.setPadding(dp(c, 16), dp(c, 4), dp(c, 16), dp(c, 6));
        return t;
    }

    // ---- Icons ---------------------------------------------------------------------------
    /** A vector icon (R.drawable.ic_*) tinted with color, sizeDp square. */
    static ImageView icon(Context c, int resId, int color, int sizeDp) {
        ImageView iv = new ImageView(c);
        iv.setImageResource(resId);
        iv.setImageTintList(ColorStateList.valueOf(color));
        iv.setScaleType(ImageView.ScaleType.FIT_CENTER);
        iv.setLayoutParams(new LinearLayout.LayoutParams(dp(c, sizeDp), dp(c, sizeDp)));
        return iv;
    }

    /** White icon on a coloured rounded square (like the iOS list badges). */
    static View iconBadge(Context c, int resId, int tint, int sizeDp) {
        FrameLayout f = new FrameLayout(c);
        f.setBackground(rounded(tint, dp(c, sizeDp * 0.3f)));
        ImageView iv = icon(c, resId, Color.WHITE, Math.round(sizeDp * 0.58f));
        f.addView(iv, new FrameLayout.LayoutParams(dp(c, sizeDp * 0.58f), dp(c, sizeDp * 0.58f), Gravity.CENTER));
        f.setLayoutParams(new LinearLayout.LayoutParams(dp(c, sizeDp), dp(c, sizeDp)));
        return f;
    }

    // ---- Layout --------------------------------------------------------------------------
    static LinearLayout vertical(Context c) {
        LinearLayout l = new LinearLayout(c);
        l.setOrientation(LinearLayout.VERTICAL);
        return l;
    }

    /** Horizontal row, children centred vertically. */
    static LinearLayout row(Context c) {
        LinearLayout l = new LinearLayout(c);
        l.setOrientation(LinearLayout.HORIZONTAL);
        l.setGravity(Gravity.CENTER_VERTICAL);
        return l;
    }

    static LinearLayout.LayoutParams matchWrap() {
        return new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
    }

    static LinearLayout.LayoutParams wrap() {
        return new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
    }

    /** Takes the remaining width in a horizontal row. */
    static LinearLayout.LayoutParams weight1() {
        return new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
    }

    static View hspace(Context c, int dp) {
        View v = new View(c);
        v.setLayoutParams(new LinearLayout.LayoutParams(dp(c, dp), 1));
        return v;
    }

    static View vspace(Context c, int dp) {
        View v = new View(c);
        v.setLayoutParams(new LinearLayout.LayoutParams(1, dp(c, dp)));
        return v;
    }

    /** Hairline separator for rows inside a card (inset from the left by insetDp). */
    static View divider(Context c, int insetDp) {
        View v = new View(c);
        v.setBackgroundColor(SEPARATOR);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, Math.max(1, dp(c, 0.7f)));
        lp.leftMargin = dp(c, insetDp);
        v.setLayoutParams(lp);
        return v;
    }

    /** The vertical column screens put their cards in (16 dp padding). Wrap it with scroll(). */
    static LinearLayout page(Context c) {
        LinearLayout l = vertical(c);
        l.setPadding(dp(c, 16), dp(c, 16), dp(c, 16), dp(c, 32));
        return l;
    }

    /** Vertical scroll container on the grey page background holding content. */
    static ScrollView scroll(Context c, View content) {
        ScrollView s = new ScrollView(c);
        s.setFillViewport(true);
        s.setBackgroundColor(PAGE_BG);
        s.setClipToPadding(false);
        s.addView(content, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        return s;
    }

    /** White rounded card (radius 18 dp, padding 16 dp, 12 dp below it). Add children to it. */
    static LinearLayout card(Context c) {
        return card(c, 16);
    }

    static LinearLayout card(Context c, int paddingDp) {
        LinearLayout l = vertical(c);
        l.setBackground(rounded(CARD_BG, dp(c, 18)));
        l.setPadding(dp(c, paddingDp), dp(c, paddingDp), dp(c, paddingDp), dp(c, paddingDp));
        l.setClipToOutline(true);
        LinearLayout.LayoutParams lp = matchWrap();
        lp.bottomMargin = dp(c, 12);
        l.setLayoutParams(lp);
        return l;
    }

    /** Card with a light tinted background (e.g. the orange "Modo prueba" notice). */
    static LinearLayout tintedCard(Context c, int tint) {
        LinearLayout l = card(c);
        l.setBackground(rounded(withAlpha(tint, 0.10f), dp(c, 18)));
        return l;
    }

    /** Icon + title + optional subtitle, the top of most cards. iconRes 0 = no icon. */
    static View cardHeader(Context c, String title, String subtitle, int iconRes, int tint) {
        LinearLayout r = row(c);
        r.setGravity(Gravity.TOP);
        if (iconRes != 0) {
            ImageView iv = icon(c, iconRes, tint, 22);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(dp(c, 22), dp(c, 22));
            lp.rightMargin = dp(c, 10);
            lp.topMargin = dp(c, 1);
            r.addView(iv, lp);
        }
        LinearLayout col = vertical(c);
        col.addView(title(c, title));
        if (subtitle != null && !subtitle.isEmpty()) {
            TextView s = caption(c, subtitle);
            s.setPadding(0, dp(c, 2), 0, 0);
            col.addView(s);
        }
        r.addView(col, weight1());
        LinearLayout.LayoutParams lp = matchWrap();
        r.setLayoutParams(lp);
        return r;
    }

    /**
     * A tappable list row: optional leading view, title, optional subtitle, optional trailing view.
     * onClick null = not tappable. Padding 12 dp vertical; put it straight into a card with padding 0
     * horizontal or use card(c, 0) and add divider(c, 16) between rows.
     */
    static LinearLayout listRow(Context c, View leading, String title, String subtitle, View trailing,
                                View.OnClickListener onClick) {
        LinearLayout r = row(c);
        r.setPadding(dp(c, 16), dp(c, 12), dp(c, 16), dp(c, 12));
        r.setMinimumHeight(dp(c, 52));
        if (leading != null) {
            LinearLayout.LayoutParams lp = leading.getLayoutParams() instanceof LinearLayout.LayoutParams
                    ? (LinearLayout.LayoutParams) leading.getLayoutParams() : wrap();
            lp.rightMargin = dp(c, 12);
            r.addView(leading, lp);
        }
        LinearLayout col = vertical(c);
        TextView t = text(c, title, 16, TEXT, true);
        col.addView(t);
        if (subtitle != null && !subtitle.isEmpty()) {
            TextView s = caption(c, subtitle);
            s.setPadding(0, dp(c, 2), 0, 0);
            col.addView(s);
        }
        r.addView(col, weight1());
        if (trailing != null) {
            LinearLayout.LayoutParams lp = trailing.getLayoutParams() instanceof LinearLayout.LayoutParams
                    ? (LinearLayout.LayoutParams) trailing.getLayoutParams() : wrap();
            lp.leftMargin = dp(c, 8);
            r.addView(trailing, lp);
        }
        if (onClick != null) makePressable(r, onClick);
        r.setLayoutParams(matchWrap());
        return r;
    }

    /** Grey chevron for tappable rows. */
    static View chevron(Context c) {
        return icon(c, R.drawable.ic_chevron_right, TEXT_TERTIARY, 20);
    }

    // ---- Buttons -------------------------------------------------------------------------
    /** Filled pill button, white text. Full width when placed with matchWrap(). */
    static TextView primaryButton(Context c, String label, int color, View.OnClickListener l) {
        TextView b = text(c, label, 16, Color.WHITE, true);
        b.setGravity(Gravity.CENTER);
        b.setPadding(dp(c, 18), dp(c, 12), dp(c, 18), dp(c, 12));
        b.setMinHeight(dp(c, 48));
        b.setBackground(pressable(color, dp(c, 24)));
        b.setClickable(true);
        b.setFocusable(true);
        b.setOnClickListener(l);
        return b;
    }

    /** Light tinted pill button with coloured text (iOS "bordered"). */
    static TextView secondaryButton(Context c, String label, int color, View.OnClickListener l) {
        TextView b = text(c, label, 15, color, true);
        b.setGravity(Gravity.CENTER);
        b.setPadding(dp(c, 14), dp(c, 8), dp(c, 14), dp(c, 8));
        b.setMinHeight(dp(c, 40));
        b.setBackground(pressable(withAlpha(color, 0.12f), dp(c, 20)));
        b.setClickable(true);
        b.setFocusable(true);
        b.setOnClickListener(l);
        return b;
    }

    /** Text-only button (links, "Añadir un lugar"). iconRes 0 = no icon. */
    static LinearLayout linkButton(Context c, int iconRes, String label, int color, View.OnClickListener l) {
        LinearLayout r = row(c);
        r.setPadding(0, dp(c, 8), dp(c, 8), dp(c, 8));
        if (iconRes != 0) {
            ImageView iv = icon(c, iconRes, color, 20);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(dp(c, 20), dp(c, 20));
            lp.rightMargin = dp(c, 8);
            r.addView(iv, lp);
        }
        r.addView(text(c, label, 15, color, true));
        r.setBackground(pressable(Color.TRANSPARENT, dp(c, 8)));
        r.setClickable(true);
        r.setFocusable(true);
        r.setOnClickListener(l);
        return r;
    }

    /** Destructive full-width row button for the bottom of editors ("Quitar contacto"). */
    static View destructiveRow(Context c, String label, View.OnClickListener l) {
        LinearLayout card = card(c, 0);
        TextView t = text(c, label, 16, DANGER, false);
        t.setGravity(Gravity.CENTER);
        t.setPadding(dp(c, 16), dp(c, 14), dp(c, 16), dp(c, 14));
        makePressable(t, l);
        card.addView(t, matchWrap());
        return card;
    }

    /** Disables/enables a button visually (alpha) and functionally. */
    static void setEnabled(View v, boolean enabled) {
        v.setEnabled(enabled);
        v.setClickable(enabled);
        v.setAlpha(enabled ? 1f : 0.4f);
    }

    // ---- Small pieces --------------------------------------------------------------------
    /** Small capsule label with tinted background (e.g. "En ayunas", "Tomada"). iconRes 0 = none. */
    static LinearLayout pill(Context c, int iconRes, String label, int tint) {
        LinearLayout r = row(c);
        r.setPadding(dp(c, 8), dp(c, 3), dp(c, 9), dp(c, 3));
        r.setBackground(rounded(withAlpha(tint, 0.14f), dp(c, 12)));
        if (iconRes != 0) {
            ImageView iv = icon(c, iconRes, tint, 13);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(dp(c, 13), dp(c, 13));
            lp.rightMargin = dp(c, 4);
            r.addView(iv, lp);
        }
        TextView t = text(c, label, 12, tint, true);
        t.setSingleLine(true);
        r.addView(t);
        r.setLayoutParams(wrap());
        return r;
    }

    /** Selectable chip (relations, suggestions). */
    static TextView chip(Context c, String label, boolean selected, View.OnClickListener l) {
        TextView t = text(c, label, 14, selected ? Color.WHITE : TEXT, true);
        t.setPadding(dp(c, 12), dp(c, 7), dp(c, 12), dp(c, 7));
        t.setBackground(pressable(selected ? ACCENT : FILL, dp(c, 16)));
        t.setClickable(true);
        t.setFocusable(true);
        t.setOnClickListener(l);
        return t;
    }

    /** Fila de chips con scroll horizontal; selected puede ser null. onPick recibe la etiqueta. */
    static HorizontalScrollView chipRow(Context c, List<String> items, String selected, Consumer<String> onPick) {
        HorizontalScrollView hs = new HorizontalScrollView(c);
        hs.setHorizontalScrollBarEnabled(false);
        LinearLayout r = row(c);
        for (String s : items) {
            TextView chip = chip(c, s, s.equals(selected), v -> onPick.accept(s));
            LinearLayout.LayoutParams lp = wrap();
            lp.rightMargin = dp(c, 8);
            r.addView(chip, lp);
        }
        hs.addView(r);
        hs.setLayoutParams(matchWrap());
        return hs;
    }

    /** Horizontally scrolling row of chips; selected may be null. onPick gets the label. */
    static HorizontalScrollView chipRow(Context c, List<String> items, String selected, Consumer<String> onPick) {
        HorizontalScrollView hs = new HorizontalScrollView(c);
        hs.setHorizontalScrollBarEnabled(false);
        LinearLayout r = row(c);
        for (String s : items) {
            TextView chip = chip(c, s, s.equals(selected), v -> onPick.accept(s));
            LinearLayout.LayoutParams lp = wrap();
            lp.rightMargin = dp(c, 8);
            r.addView(chip, lp);
        }
        hs.addView(r);
        hs.setLayoutParams(matchWrap());
        return hs;
    }

    /** Circle with initials on the tint, or the image cropped to a circle when not null. */
    static View avatar(Context c, String name, int tint, Bitmap image, int sizeDp) {
        int px = dp(c, sizeDp);
        View v;
        if (image != null) {
            ImageView iv = new ImageView(c);
            iv.setImageBitmap(image);
            iv.setScaleType(ImageView.ScaleType.CENTER_CROP);
            iv.setBackground(oval(tint));
            v = iv;
        } else {
            TextView t = text(c, initials(name), sizeDp * 0.38f * 0.9f, Color.WHITE, true);
            t.setTypeface(Typeface.DEFAULT_BOLD);
            t.setGravity(Gravity.CENTER);
            t.setTextSize(TypedValue.COMPLEX_UNIT_PX, px * 0.38f);
            t.setBackground(oval(tint));
            v = t;
        }
        v.setOutlineProvider(new ViewOutlineProvider() {
            @Override
            public void getOutline(View view, Outline outline) {
                outline.setOval(0, 0, view.getWidth(), view.getHeight());
            }
        });
        v.setClipToOutline(true);
        v.setLayoutParams(new LinearLayout.LayoutParams(px, px));
        return v;
    }

    static String initials(String name) {
        if (name == null) return "?";
        StringBuilder sb = new StringBuilder();
        for (String part : name.trim().split("\\s+")) {
            if (part.isEmpty()) continue;
            sb.appendCodePoint(part.codePointAt(0));
            if (sb.length() >= 2) break;
        }
        return sb.length() == 0 ? "?" : sb.toString().toUpperCase(java.util.Locale.forLanguageTag("es-ES"));
    }

    /** Small stat tile: icon, value, caption on a light tint (status hero). Use weight1() in a row. */
    static LinearLayout statTile(Context c, int iconRes, String value, String caption, int tint) {
        LinearLayout l = vertical(c);
        l.setPadding(dp(c, 12), dp(c, 12), dp(c, 12), dp(c, 12));
        l.setBackground(rounded(withAlpha(tint, 0.10f), dp(c, 14)));
        l.addView(icon(c, iconRes, tint, 22));
        TextView v = text(c, value, 16, TEXT, true);
        v.setSingleLine(true);
        v.setEllipsize(TextUtils.TruncateAt.END);
        v.setPadding(0, dp(c, 6), 0, 0);
        l.addView(v);
        TextView cap = caption(c, caption);
        cap.setSingleLine(true);
        l.addView(cap);
        return l;
    }

    /** Switch tinted green (iOS-like), with an explicit, current checked state. */
    static Switch makeSwitch(Context c, boolean checked) {
        Switch s = new Switch(c);
        s.setChecked(checked);
        int[][] states = {{android.R.attr.state_checked}, {}};
        s.setThumbTintList(new ColorStateList(states, new int[]{Color.WHITE, 0xFFFAFAFA}));
        s.setTrackTintList(new ColorStateList(states, new int[]{CALL_GREEN, 0xFFB8B8BE}));
        s.setShowText(false);
        return s;
    }

    /**
     * Row with icon (0 = none), title, optional subtitle and a switch on the right. The whole row
     * toggles. The listener is attached after the initial state is set, so it only fires on user taps.
     */
    static LinearLayout switchRow(Context c, int iconRes, int iconTint, String title, String subtitle,
                                  boolean checked, CompoundButton.OnCheckedChangeListener l) {
        Switch sw = makeSwitch(c, checked);
        View leading = iconRes != 0 ? icon(c, iconRes, iconTint, 22) : null;
        LinearLayout r = listRow(c, leading, title, subtitle, sw, v -> sw.toggle());
        // Title in the row is bold by default; settings rows read better in regular weight.
        sw.setOnCheckedChangeListener(l);
        return r;
    }

    /** Single-line text field with the iOS-like look (no underline). */
    static EditText textField(Context c, String hint, String value, int inputType) {
        EditText e = new EditText(c);
        e.setHint(hint);
        e.setText(value == null ? "" : value);
        e.setInputType(inputType == 0 ? InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES : inputType);
        e.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        e.setTextColor(TEXT);
        e.setHintTextColor(TEXT_TERTIARY);
        e.setBackground(null);
        e.setPadding(dp(c, 16), dp(c, 13), dp(c, 16), dp(c, 13));
        e.setLayoutParams(matchWrap());
        return e;
    }

    /** "Label ....... [field]" row: label on the left, right-aligned field filling the rest. */
    static LinearLayout labeledField(Context c, String label, EditText field) {
        LinearLayout r = row(c);
        r.setPadding(dp(c, 16), 0, 0, 0);
        r.addView(text(c, label, 16, TEXT, false), wrap());
        field.setGravity(Gravity.END | Gravity.CENTER_VERTICAL);
        r.addView(field, weight1());
        r.setLayoutParams(matchWrap());
        return r;
    }

    /** Empty state: icon, title, message and an optional action button (label null = none). */
    static LinearLayout emptyState(Context c, int iconRes, String title, String message, String actionLabel,
                                   View.OnClickListener action) {
        LinearLayout l = vertical(c);
        l.setGravity(Gravity.CENTER_HORIZONTAL);
        l.setPadding(dp(c, 16), dp(c, 20), dp(c, 16), dp(c, 20));
        l.addView(icon(c, iconRes, TEXT_TERTIARY, 40));
        TextView t = title(c, title);
        t.setGravity(Gravity.CENTER);
        t.setPadding(0, dp(c, 10), 0, dp(c, 4));
        l.addView(t, matchWrap());
        TextView m = caption(c, message);
        m.setGravity(Gravity.CENTER);
        l.addView(m, matchWrap());
        if (actionLabel != null) {
            LinearLayout.LayoutParams lp = wrap();
            lp.topMargin = dp(c, 14);
            l.addView(primaryButton(c, actionLabel, ACCENT, action), lp);
        }
        l.setLayoutParams(matchWrap());
        return l;
    }

    /**
     * Wraps a scrolling screen with a floating "+ label" button at the bottom right (iOS AddButton).
     * The scroll view gets extra bottom padding so the last card is not hidden.
     */
    static FrameLayout withFloatingButton(Context c, ScrollView scroll, String label, View.OnClickListener l) {
        FrameLayout f = new FrameLayout(c);
        f.addView(scroll, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        View content = scroll.getChildCount() > 0 ? scroll.getChildAt(0) : null;
        if (content != null) {
            content.setPadding(content.getPaddingLeft(), content.getPaddingTop(), content.getPaddingRight(),
                    content.getPaddingBottom() + dp(c, 64));
        }
        LinearLayout b = row(c);
        b.setPadding(dp(c, 16), dp(c, 12), dp(c, 20), dp(c, 12));
        b.setBackground(pressable(ACCENT, dp(c, 26)));
        b.addView(icon(c, R.drawable.ic_add, ON_ACCENT, 20));
        TextView t = text(c, label, 16, ON_ACCENT, true);
        t.setPadding(dp(c, 6), 0, 0, 0);
        b.addView(t);
        b.setElevation(dp(c, 6));
        b.setClickable(true);
        b.setFocusable(true);
        b.setOnClickListener(l);
        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM | Gravity.END);
        lp.setMargins(dp(c, 16), dp(c, 16), dp(c, 16), dp(c, 16));
        f.addView(b, lp);
        return f;
    }

    // ---- Dialogs -------------------------------------------------------------------------
    /** Confirmation with a red action ("Quitar") and "Cancelar". message may be null. */
    static void confirm(Context c, String title, String message, String destructiveLabel, Runnable onConfirm) {
        AlertDialog.Builder b = new AlertDialog.Builder(c).setTitle(title)
                .setPositiveButton(destructiveLabel, (d, w) -> onConfirm.run())
                .setNegativeButton("Cancelar", null);
        if (message != null) b.setMessage(message);
        AlertDialog d = b.create();
        d.setOnShowListener(x -> d.getButton(AlertDialog.BUTTON_POSITIVE).setTextColor(DANGER));
        d.show();
    }

    /** Simple message with "Vale". */
    static void alert(Context c, String title, String message) {
        new AlertDialog.Builder(c).setTitle(title).setMessage(message).setPositiveButton("Vale", null).show();
    }

    /**
     * Draws the window behind the status and navigation bars on Android 11+ (Android 15+ forces it
     * anyway for targetSdk 35+), so every version behaves the same. Pair with applySystemBarInsets.
     */
    static void edgeToEdge(Window w) {
        if (w == null || Build.VERSION.SDK_INT < 30) return;
        w.setDecorFitsSystemWindows(false);
        w.setStatusBarColor(Color.TRANSPARENT);
        w.setNavigationBarColor(Color.TRANSPARENT);
    }

    /**
     * Pads a view with the system bars and keyboard insets (Android 11+, after edgeToEdge). On
     * Android 8-10 the window itself stays clear of the bars and resizes for the keyboard.
     */
    static void applySystemBarInsets(View root, boolean top, boolean bottom) {
        if (Build.VERSION.SDK_INT < 30) return;
        final int l0 = root.getPaddingLeft(), t0 = root.getPaddingTop(), r0 = root.getPaddingRight(), b0 = root.getPaddingBottom();
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            android.graphics.Insets bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
            android.graphics.Insets ime = insets.getInsets(WindowInsets.Type.ime());
            v.setPadding(l0 + bars.left, t0 + (top ? bars.top : 0), r0 + bars.right,
                    b0 + (bottom ? Math.max(bars.bottom, ime.bottom) : 0));
            return insets;
        });
        root.requestApplyInsets();
    }

    /**
     * Full-screen editor (the iOS "sheet"): top bar with "Cancelar", title and a confirm action,
     * then a scrolling grey page. Put cards into body(). Example:
     *
     *   Ui.Sheet s = new Ui.Sheet(activity, "Nuevo contacto", "Guardar");
     *   s.body().addView(Ui.card(activity));
     *   s.setOnConfirm(() -> { store.saveContact(c, null); s.dismiss(); });
     *   s.setConfirmEnabled(false);
     *   s.show();
     *
     * The confirm action does not dismiss by itself; call dismiss() when done.
     */
    static final class Sheet {
        final Dialog dialog;
        private final LinearLayout body;
        private final TextView confirm;
        private final TextView titleView;
        private Runnable onConfirm;
        private final TextView cancelView;

        /** confirmLabel null = no confirm action (only "Cancelar", e.g. read-only sheets). */
        Sheet(Activity a, String title, String confirmLabel) {
            dialog = new Dialog(a, R.style.SheetTheme);
            dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
            LinearLayout root = vertical(a);
            root.setBackgroundColor(PAGE_BG);

            LinearLayout bar = row(a);
            bar.setBackgroundColor(CARD_BG);
            bar.setPadding(dp(a, 4), 0, dp(a, 4), 0);
            bar.setMinimumHeight(dp(a, 56));
            TextView cancel = text(a, "Cancelar", 16, ACCENT, false);
            cancelView = cancel;
            cancel.setPadding(dp(a, 12), dp(a, 14), dp(a, 12), dp(a, 14));
            cancel.setBackground(pressable(Color.TRANSPARENT, dp(a, 8)));
            cancel.setOnClickListener(v -> dismiss());
            bar.addView(cancel, wrap());
            titleView = text(a, title, 17, TEXT, true);
            titleView.setGravity(Gravity.CENTER);
            titleView.setSingleLine(true);
            titleView.setEllipsize(TextUtils.TruncateAt.END);
            bar.addView(titleView, weight1());
            confirm = text(a, confirmLabel == null ? "" : confirmLabel, 16, ACCENT, true);
            confirm.setPadding(dp(a, 12), dp(a, 14), dp(a, 12), dp(a, 14));
            confirm.setBackground(pressable(Color.TRANSPARENT, dp(a, 8)));
            confirm.setOnClickListener(v -> { if (onConfirm != null) onConfirm.run(); });
            if (confirmLabel == null) confirm.setVisibility(View.INVISIBLE);
            bar.addView(confirm, wrap());
            root.addView(bar, matchWrap());
            View line = new View(a);
            line.setBackgroundColor(SEPARATOR);
            root.addView(line, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, Math.max(1, dp(a, 0.7f))));

            body = page(a);
            ScrollView sv = scroll(a, body);
            root.addView(sv, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

            dialog.setContentView(root);
            Window w = dialog.getWindow();
            if (w != null) {
                w.setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
                w.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
                w.setBackgroundDrawable(new ColorDrawable(CARD_BG));
                edgeToEdge(w);
            }
            applySystemBarInsets(root, true, true);
        }

        void setOnConfirm(Runnable r) {
            onConfirm = r;
        }

        /** Renames the left action (default "Cancelar"), e.g. "Hecho" for settings sheets. */
        void setCancelLabel(String label) {
            cancelView.setText(label);
        }

        /** The scrolling column; add cards, headers and footers here. */
        LinearLayout body() {
            return body;
        }

        void setTitle(String title) {
            titleView.setText(title);
        }

        void setConfirmEnabled(boolean enabled) {
            confirm.setEnabled(enabled);
            confirm.setAlpha(enabled ? 1f : 0.35f);
        }

        void show() {
            dialog.show();
        }

        void dismiss() {
            View f = dialog.getCurrentFocus();
            if (f != null) {
                android.view.inputmethod.InputMethodManager imm = (android.view.inputmethod.InputMethodManager)
                        f.getContext().getSystemService(Context.INPUT_METHOD_SERVICE);
                if (imm != null) imm.hideSoftInputFromWindow(f.getWindowToken(), 0);
            }
            dialog.dismiss();
        }
    }
}
