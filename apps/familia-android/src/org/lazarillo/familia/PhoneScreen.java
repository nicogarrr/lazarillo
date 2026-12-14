package org.lazarillo.familia;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Outline;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.text.Editable;
import android.text.InputType;
import android.text.TextUtils;
import android.text.TextWatcher;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.ViewOutlineProvider;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.function.Consumer;

/**
 * Tab "Su móvil" (iPhone PhoneTab.swift): live preview of the grandparent's home screen, the
 * buttons it shows, call settings, the secret family word and the sync status of these settings.
 * Built from the store on every call; keeps no data between rebuilds.
 */
final class PhoneScreen {
    private PhoneScreen() {}

    private static final Locale ES = Locale.forLanguageTag("es-ES");

    // Preview geometry (dp), iPhone PhonePreview: 236 wide, 1.9 aspect, 6 dp black bezel.
    private static final int PHONE_W = 236;
    private static final int PHONE_H = 448;
    private static final int BEZEL = 6;
    private static final int CLOCK_H = 64;
    private static final int TRAY_PAD = 8;
    private static final int GAP = 6;
    private static final int DIAL_H = 50;
    private static final int MAX_ROW_H = 132;

    /** Builds the whole tab for the selected grandparent. Called again on every store change. */
    static View build(MainActivity a) {
        FamilyStore store = a.store();
        Models.Elder e = store.currentElder();
        // Every control below writes to this grandparent, even if the selection changes while the
        // page is still on screen.
        final String elderId = e.id;
        LinearLayout page = Ui.page(a);

        if (store.elders().isEmpty()) {
            LinearLayout card = Ui.card(a);
            card.addView(Ui.emptyState(a, R.drawable.ic_smartphone, "Sin mayores",
                    "Cuando la nube tenga a algún mayor, aquí verás su pantalla y sus ajustes.", null, null));
            page.addView(card);
            return Ui.scroll(a, page);
        }

        // 0. Videollamadas familiares (AbueloOS 3.4): apagadas por defecto; el botón
        // abre la configuración y, con vínculos creados, cada cara llama directamente.
        LinearLayout video = Ui.card(a);
        video.addView(Ui.primaryButton(a, "Videollamadas", Ui.CALL_GREEN, v -> Lines.open(a)));
        for (Lines.Line line : Lines.all(a)) {
            if (line.owner.equals(elderId)) video.addView(Lines.face(a, line));
        }
        section(a, page, "Videollamadas", video,
                "Apagadas por defecto. Al activarlas hacen falta los dos móviles vinculados "
                        + "a la misma nube y una clave distinta para cada persona.");

        // 1. Home preview ------------------------------------------------------------------
        FrameLayout previewHolder = new FrameLayout(a);
        LinearLayout.LayoutParams plp = Ui.matchWrap();
        plp.topMargin = Ui.dp(a, 4);
        page.addView(previewHolder, plp);
        renderPreview(a, elderId, previewHolder);
        TextView previewFooter = Ui.footer(a, "Vista previa de su pantalla de inicio. Cambia los botones de abajo y mira cómo queda.");
        previewFooter.setGravity(Gravity.CENTER_HORIZONTAL);
        LinearLayout.LayoutParams pflp = Ui.matchWrap();
        pflp.bottomMargin = Ui.dp(a, 20);
        page.addView(previewFooter, pflp);

        // 2. Perfil de simplificación (diseño v2.5): se elige una vez en el alta;
        // después solo la familia lo cambia desde aquí.
        ProfileSection.addTo(a, page, e, elderId);

        // 3. Buttons on the home screen ------------------------------------------------------
        LinearLayout tiles = Ui.card(a, 0);
        tiles.addView(Ui.switchRow(a, 0, 0, "Radio", null, Models.tileVisible(e, "radio"),
                (b, on) -> toggle(a, elderId, "radio", on, previewHolder)));
        setLeading(tiles, artThumb(a, R.drawable.art_tile_radio, Ui.RADIO_WARM));
        tiles.addView(Ui.divider(a, 58));
        tiles.addView(Ui.switchRow(a, 0, 0, "Mi banco", null, Models.tileVisible(e, "bank"),
                (b, on) -> toggle(a, elderId, "bank", on, previewHolder)));
        setLeading(tiles, artThumb(a, R.drawable.art_tile_bank, Ui.BANK_NAVY));
        tiles.addView(Ui.divider(a, 58));
        tiles.addView(Ui.switchRow(a, 0, 0, "WhatsApp", null, Models.tileVisible(e, "whatsapp"),
                (b, on) -> toggle(a, elderId, "whatsapp", on, previewHolder)));
        setLeading(tiles, whatsappThumb(a));
        String fixed = "Llamar y Fotos";
        section(a, page, "Botones de su pantalla", tiles, fixed + " están siempre, y AYUDA sale"
                + " siempre la última. El perfil decide el resto; estos interruptores lo personalizan"
                + " sin cambiar de perfil.");

        // 2b. Alarm clock she sets herself -------------------------------------------------------
        boolean alarmsReady = store.cloudHasElderColumn("allow_elder_alarms");
        LinearLayout alarms = Ui.card(a, 0);
        alarms.addView(Ui.switchRow(a, R.drawable.ic_clock, Ui.ORANGE, a.getString(R.string.alarms_allow), null,
                e.allowElderAlarms, (b, on) -> toggle(a, elderId, "allow_elder_alarms", on, previewHolder)));
        alarms.addView(Ui.divider(a, 16));
        LinearLayout maxBox = Ui.vertical(a);
        maxBox.setPadding(Ui.dp(a, 16), Ui.dp(a, 12), Ui.dp(a, 8), Ui.dp(a, 12));
        fillMaxAlarms(a, elderId, maxBox, alarmsReady);
        alarms.addView(maxBox, Ui.matchWrap());
        if (!alarmsReady) {
            alarms.setAlpha(0.4f);
            setEnabledDeep(alarms, false);
        }
        section(a, page, a.getString(R.string.alarms_settings_section), alarms,
                a.getString(alarmsReady ? R.string.alarms_settings_footer : R.string.alarms_needs_migration));

        // 3. Calls ---------------------------------------------------------------------------
        LinearLayout calls = Ui.card(a, 0);
        EditText phone = Ui.textField(a, "+34 600 000 000", e.phone, InputType.TYPE_CLASS_PHONE);
        phone.addTextChangedListener(watcher(text -> {
            Models.Elder now = a.store().elder(elderId);
            if (now != null && !text.equals(now.phone)) a.store().setElderField(elderId, "phone", text);
        }));
        calls.addView(Ui.labeledField(a, "Su número", phone));
        calls.addView(Ui.divider(a, 16));
        calls.addView(Ui.switchRow(a, R.drawable.ic_speaker, Ui.CALL_GREEN, "Manos libres al contestar", null,
                e.autoSpeakerphone, (b, on) -> a.store().setElderField(elderId, "auto_speakerphone", on)));
        calls.addView(Ui.divider(a, 50));
        LinearLayout doctorBox = Ui.vertical(a);
        calls.addView(Ui.switchRow(a, R.drawable.ic_call, Ui.DANGER, "Bloquear números desconocidos", null,
                e.blockUnknownCallers, (b, on) -> {
                    a.store().setElderField(elderId, "block_unknown_callers", on);
                    doctorBox.setVisibility(on ? View.VISIBLE : View.GONE);
                    fillDoctorRow(a, elderId, doctorBox);
                }));
        calls.addView(doctorBox, Ui.matchWrap());
        doctorBox.setVisibility(e.blockUnknownCallers ? View.VISIBLE : View.GONE);
        fillDoctorRow(a, elderId, doctorBox);
        // The window closes by itself: refresh the row when its time runs out.
        everyMinute(doctorBox, () -> {
            Object shown = doctorBox.getTag();
            Models.Elder now = a.store().elder(elderId);
            if (now != null && (!(shown instanceof Boolean) || (Boolean) shown != now.doctorWindowOpen())) {
                fillDoctorRow(a, elderId, doctorBox);
            }
        });
        section(a, page, "Llamadas", calls, "Con el bloqueo puesto, su móvil rechaza sin sonar las llamadas de números"
                + " que no tiene en sus contactos (ni en los suyos ni en los de esta app) y las de número oculto."
                + " «Espera al médico» las deja pasar 3 horas.");

        // 4. When the screen locks ------------------------------------------------------------
        LinearLayout lock = Ui.card(a, 0);
        fillLockSettings(a, elderId, lock);
        section(a, page, a.getString(R.string.lock_section), lock,
                a.getString(store.cloudHasElderColumn("return_home_mode") ? R.string.lock_footer : R.string.lock_needs_migration));

        // 5. Against scams -------------------------------------------------------------------
        LinearLayout scam = Ui.card(a, 0);
        EditText word = Ui.textField(a, "Palabra secreta", e.secretFamilyWord, InputType.TYPE_CLASS_TEXT
                | InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        word.addTextChangedListener(watcher(text -> {
            Models.Elder now = a.store().elder(elderId);
            if (now != null && !text.equals(now.secretFamilyWord)) a.store().setElderField(elderId, "secret_family_word", text);
        }));
        scam.addView(word);
        section(a, page, "Contra estafas", scam, "Si le llama un número que no está en sus contactos, su móvil le"
                + " recuerda que pida esta palabra. Quien no la sepa, no es de la familia.");


        // 6. Sync status ---------------------------------------------------------------------
        page.addView(syncStatus(a));

        return Ui.scroll(a, page);
    }

    // ------------------------------------------------------------------------------------------
    // Settings helpers

    private static final String[] RETURN_HOME_MODES = {"off", "immediate", "delayed"};
    private static final int[] RETURN_HOME_MINUTES = {1, 2, 5, 10, 15, 30, 60};
    private static final String[] WHATSAPP_MODES = {"resume", "home"};

    /** "Volver al inicio al bloquear" (+ minutes when delayed) and "Al abrir WhatsApp". */
    private static void fillLockSettings(MainActivity a, String elderId, LinearLayout card) {
        card.removeAllViews();
        Models.Elder e = a.store().elder(elderId);
        if (e == null) return;
        boolean enabled = a.store().cloudHasElderColumn("return_home_mode");
        String[] modeLabels = {a.getString(R.string.return_home_off), a.getString(R.string.return_home_immediate),
                a.getString(R.string.return_home_delayed)};
        card.addView(choice(a, a.getString(R.string.return_home_title), modeLabels,
                java.util.Arrays.asList(RETURN_HOME_MODES).indexOf(e.returnHomeMode), enabled, i -> {
                    a.store().setElderField(elderId, "return_home_mode", RETURN_HOME_MODES[i]);
                    fillLockSettings(a, elderId, card);
                }));
        if ("delayed".equals(e.returnHomeMode)) {
            String[] minuteLabels = new String[RETURN_HOME_MINUTES.length];
            int selected = -1;
            for (int i = 0; i < RETURN_HOME_MINUTES.length; i++) {
                minuteLabels[i] = a.getString(R.string.return_home_minutes_value, RETURN_HOME_MINUTES[i]);
                if (RETURN_HOME_MINUTES[i] == e.returnHomeDelayMin) selected = i;
            }
            card.addView(Ui.divider(a, 16));
            card.addView(choice(a, a.getString(R.string.return_home_minutes), minuteLabels, selected, enabled, i -> {
                a.store().setElderField(elderId, "return_home_delay_min", RETURN_HOME_MINUTES[i]);
                fillLockSettings(a, elderId, card);
            }));
        }
        card.addView(Ui.divider(a, 16));
        String[] waLabels = {a.getString(R.string.whatsapp_open_resume), a.getString(R.string.whatsapp_open_home)};
        card.addView(choice(a, a.getString(R.string.whatsapp_open_title), waLabels,
                "home".equals(e.whatsappOpenMode) ? 1 : 0, enabled, i -> {
                    a.store().setElderField(elderId, "whatsapp_open_mode", WHATSAPP_MODES[i]);
                    fillLockSettings(a, elderId, card);
                }));
    }

    /** A title over a row of chips with one selected (selected -1 = none), like an iOS picker. */
    private static LinearLayout choice(Context c, String title, String[] labels, int selected, boolean enabled,
                                       java.util.function.IntConsumer onPick) {
        LinearLayout box = Ui.vertical(c);
        box.setPadding(Ui.dp(c, 16), Ui.dp(c, 12), Ui.dp(c, 8), Ui.dp(c, 12));
        box.addView(Ui.text(c, title, 16, Ui.TEXT, false));
        List<String> items = java.util.Arrays.asList(labels);
        View chips = Ui.chipRow(c, items, selected >= 0 ? labels[selected] : null, s -> {
            if (enabled) onPick.accept(items.indexOf(s));
        });
        LinearLayout.LayoutParams lp = Ui.matchWrap();
        lp.topMargin = Ui.dp(c, 8);
        box.addView(chips, lp);
        if (!enabled) box.setAlpha(0.4f);
        box.setLayoutParams(Ui.matchWrap());
        return box;
    }

    /** A tile switch: saves the profile override (mirrored to the legacy column) and redraws. */
    private static void toggle(MainActivity a, String elderId, String tileKey, boolean on, FrameLayout previewHolder) {
        a.store().setProfileTileOverride(elderId, tileKey, on);
        renderPreview(a, elderId, previewHolder);
    }

    /** Header, card (no gap below) and grey footer, like an iOS Form section. */
    private static void section(Context c, LinearLayout page, String header, LinearLayout card, String footer) {
        page.addView(Ui.sectionHeader(c, header));
        LinearLayout.LayoutParams lp = (LinearLayout.LayoutParams) card.getLayoutParams();
        lp.bottomMargin = 0;
        page.addView(card, lp);
        TextView f = Ui.footer(c, footer);
        LinearLayout.LayoutParams flp = Ui.matchWrap();
        flp.bottomMargin = Ui.dp(c, 20);
        page.addView(f, flp);
    }

    /** "Máximo de alarmas": chips 1 to 5, redrawn in place when one is picked. */
    private static void fillMaxAlarms(MainActivity a, String elderId, LinearLayout box, boolean enabled) {
        box.removeAllViews();
        Models.Elder e = a.store().elder(elderId);
        if (e == null) return;
        box.addView(Ui.text(a, a.getString(R.string.alarms_max), 16, Ui.TEXT, false));
        View chips = Ui.chipRow(a, java.util.Arrays.asList("1", "2", "3", "4", "5"),
                String.valueOf(e.maxElderAlarms), s -> {
                    if (!enabled) return;
                    a.store().setElderField(elderId, "max_elder_alarms", Integer.parseInt(s));
                    fillMaxAlarms(a, elderId, box, true);
                });
        LinearLayout.LayoutParams lp = Ui.matchWrap();
        lp.topMargin = Ui.dp(a, 8);
        box.addView(chips, lp);
    }

    /** Greys out a settings card the cloud cannot store yet (switches included). */
    private static void setEnabledDeep(View v, boolean enabled) {
        v.setEnabled(enabled);
        if (v instanceof ViewGroup) {
            ViewGroup g = (ViewGroup) v;
            for (int i = 0; i < g.getChildCount(); i++) setEnabledDeep(g.getChildAt(i), enabled);
        }
    }

    /** Puts a leading view into the switch row just added to the card (switchRow only takes icons). */
    private static void setLeading(LinearLayout card, View leading) {
        View last = card.getChildAt(card.getChildCount() - 1);
        if (!(last instanceof LinearLayout)) return;
        LinearLayout.LayoutParams lp = (LinearLayout.LayoutParams) leading.getLayoutParams();
        lp.rightMargin = Ui.dp(card.getContext(), 12);
        ((LinearLayout) last).addView(leading, 0, lp);
    }

    /** Small copy of a home tile (art on white, border in the tile colour) for the switch rows. */
    private static View artThumb(Context c, int artRes, int color) {
        FrameLayout f = new FrameLayout(c);
        f.setBackground(Ui.roundedStroke(Color.WHITE, color, Math.max(1, Ui.dp(c, 1.5f)), Ui.dp(c, 8)));
        int pad = Ui.dp(c, 3);
        f.setPadding(pad, pad, pad, pad);
        Bitmap art = ArtImages.get(c, artRes);
        if (art != null) {
            ImageView iv = new ImageView(c);
            iv.setImageBitmap(art);
            iv.setScaleType(ImageView.ScaleType.FIT_CENTER);
            f.addView(iv, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        }
        f.setLayoutParams(new LinearLayout.LayoutParams(Ui.dp(c, 32), Ui.dp(c, 32)));
        return f;
    }

    private static View whatsappThumb(Context c) {
        FrameLayout f = new FrameLayout(c);
        f.setBackground(Ui.roundedStroke(Color.WHITE, Ui.WHATSAPP_GREEN, Math.max(1, Ui.dp(c, 1.5f)), Ui.dp(c, 8)));
        int pad = Ui.dp(c, 3);
        f.setPadding(pad, pad, pad, pad);
        f.addView(new BubbleView(c), new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        f.setLayoutParams(new LinearLayout.LayoutParams(Ui.dp(c, 32), Ui.dp(c, 32)));
        return f;
    }

    /** "Espera al médico" row: what the window does now and the button to open / close it. */
    private static void fillDoctorRow(MainActivity a, String elderId, LinearLayout box) {
        Models.Elder e = a.store().elder(elderId);
        if (e == null) return;
        box.removeAllViews();
        boolean open = e.doctorWindowOpen();
        box.setTag(open);
        box.addView(Ui.divider(a, 50));
        TextView button;
        if (open) {
            button = Ui.secondaryButton(a, "Cerrar", Ui.PHOTOS_BLUE, v -> {
                a.store().closeDoctorWindow(elderId);
                fillDoctorRow(a, elderId, box);
            });
        } else {
            button = Ui.primaryButton(a, "Abrir", Ui.PHOTOS_BLUE, v -> {
                a.store().openDoctorWindow(elderId, 3);
                fillDoctorRow(a, elderId, box);
            });
            button.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
            button.setPadding(Ui.dp(a, 16), Ui.dp(a, 8), Ui.dp(a, 16), Ui.dp(a, 8));
            button.setMinHeight(Ui.dp(a, 40));
            button.setMinimumHeight(Ui.dp(a, 40));
        }
        button.setLayoutParams(Ui.wrap());
        String caption = open
                ? "Entran desconocidos hasta las " + Models.hourMinute(e.doctorWindowUntil)
                : "Deja pasar desconocidos 3 horas";
        box.addView(Ui.listRow(a, Ui.icon(a, R.drawable.ic_clinic, Ui.PHOTOS_BLUE, 22), "Espera al médico",
                caption, button, null));
    }

    /** The line that says whether the last change reached the cloud (iPhone SyncStatusLine). */
    private static View syncStatus(MainActivity a) {
        FamilyStore store = a.store();
        Models.Outcome last = store.lastElderSync();
        int icon;
        int color;
        String text;
        if (!store.isCloudConfigured()) {
            icon = R.drawable.ic_cloud_off;
            color = Ui.ORANGE;
            text = "Guardado en esta app. Llegará a su móvil cuando conectes la nube.";
        } else if (last != null && last.kind == Models.Outcome.SENT) {
            icon = R.drawable.ic_check;
            color = Ui.CALL_GREEN;
            text = "Enviado. Su móvil lo aplica en unos " + FamilyStore.PHONE_SYNC_MINUTES + " minutos.";
        } else if (last != null && last.isFailed()) {
            icon = R.drawable.ic_warning;
            color = Ui.DANGER;
            text = "No se pudo enviar: " + (last.why == null ? "" : last.why);
        } else {
            icon = R.drawable.ic_cloud;
            color = Ui.TEXT_SECONDARY;
            text = "Los cambios se envían solos al dejar de escribir.";
        }
        LinearLayout card = Ui.card(a, 14);
        LinearLayout r = Ui.row(a);
        r.setGravity(Gravity.TOP);
        LinearLayout.LayoutParams ilp = new LinearLayout.LayoutParams(Ui.dp(a, 18), Ui.dp(a, 18));
        ilp.rightMargin = Ui.dp(a, 10);
        ilp.topMargin = Ui.dp(a, 1);
        r.addView(Ui.icon(a, icon, color, 18), ilp);
        r.addView(Ui.text(a, text, 13, color, false), Ui.weight1());
        card.addView(r, Ui.matchWrap());
        return card;
    }

    static android.text.TextWatcher watcher(Consumer<String> onText) {
        return new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {}
            @Override public void afterTextChanged(Editable s) {
                onText.accept(s.toString());
            }
        };
    }

    /** Runs tick now and at every new minute while the anchor is on screen. */
    private static void everyMinute(View anchor, Runnable tick) {
        Runnable[] loop = new Runnable[1];
        loop[0] = () -> {
            if (!anchor.isAttachedToWindow()) return;
            tick.run();
            anchor.postDelayed(loop[0], msToNextMinute());
        };
        anchor.addOnAttachStateChangeListener(new View.OnAttachStateChangeListener() {
            @Override public void onViewAttachedToWindow(View v) {
                v.removeCallbacks(loop[0]);
                tick.run();
                v.postDelayed(loop[0], msToNextMinute());
            }

            @Override public void onViewDetachedFromWindow(View v) {
                v.removeCallbacks(loop[0]);
            }
        });
    }

    private static long msToNextMinute() {
        long now = System.currentTimeMillis();
        return 60_000L - (now % 60_000L) + 200L;
    }

    // ------------------------------------------------------------------------------------------
    // Home preview (iPhone PhonePreview, phone Tile.homeTiles)

    private static void renderPreview(MainActivity a, String elderId, FrameLayout holder) {
        Models.Elder e = a.store().elder(elderId);
        if (e == null) return;
        holder.removeAllViews();
        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(Ui.dp(a, PHONE_W), Ui.dp(a, PHONE_H),
                Gravity.CENTER_HORIZONTAL);
        lp.topMargin = Ui.dp(a, 6);
        lp.bottomMargin = Ui.dp(a, 16);
        holder.addView(phonePreview(a, e), lp);
    }

    private static View phonePreview(MainActivity a, Models.Elder e) {
        FamilyStore store = a.store();
        List<Models.HomeTile> tiles = Models.homeTiles(e);

        // Black phone body with the shadow.
        FrameLayout body = new FrameLayout(a);
        float outerR = Ui.dp(a, 26);
        body.setBackground(Ui.rounded(Color.BLACK, outerR));
        int bezel = Ui.dp(a, BEZEL);
        body.setPadding(bezel, bezel, bezel, bezel);
        body.setElevation(Ui.dp(a, 10));
        body.setOutlineProvider(new ViewOutlineProvider() {
            @Override public void getOutline(View view, Outline outline) {
                outline.setRoundRect(0, 0, view.getWidth(), view.getHeight(), outerR);
            }
        });
        List<String> labels = new ArrayList<>();
        for (Models.HomeTile t : tiles) labels.add(t.label);
        body.setContentDescription("Vista previa: " + TextUtils.join(", ", labels));
        body.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);

        // Screen, clipped to the inner rounded corners.
        LinearLayout screen = Ui.vertical(a);
        float innerR = Ui.dp(a, 26 - BEZEL);
        screen.setBackgroundColor(Ui.PHONE_TRAY);
        screen.setOutlineProvider(new ViewOutlineProvider() {
            @Override public void getOutline(View view, Outline outline) {
                outline.setRoundRect(0, 0, view.getWidth(), view.getHeight(), innerR);
            }
        });
        screen.setClipToOutline(true);
        screen.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
        body.addView(screen, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        screen.addView(clockBand(a, e), new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, Ui.dp(a, CLOCK_H)));

        LinearLayout tray = Ui.vertical(a);
        int pad = Ui.dp(a, TRAY_PAD);
        tray.setPadding(pad, pad, pad, pad);
        screen.addView(tray, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        // Speed dial: the first 3 contacts, like the top of the phone's home screen.
        LinearLayout dial = Ui.row(a);
        List<Models.Contact> speed = store.speedDialFor(e.id);
        for (int i = 0; i < 3; i++) {
            Models.Contact c = i < speed.size() ? speed.get(i) : null;
            LinearLayout.LayoutParams flp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1f);
            if (i > 0) flp.leftMargin = Ui.dp(a, GAP);
            dial.addView(speedDialFace(a, c, i), flp);
        }
        tray.addView(dial, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, Ui.dp(a, DIAL_H)));

        // Tiles, 2 per row, rows as tall as they fit (at most 132), top aligned.
        int rows = (tiles.size() + 1) / 2;
        int avail = PHONE_H - 2 * BEZEL - CLOCK_H - 2 * TRAY_PAD - DIAL_H - GAP;
        int rowH = rows == 0 ? 0 : Math.min(MAX_ROW_H, (avail - GAP * (rows - 1)) / rows);
        for (int r = 0; r < rows; r++) {
            LinearLayout row = Ui.row(a);
            for (int k = r * 2; k < Math.min(r * 2 + 2, tiles.size()); k++) {
                LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1f);
                if (k % 2 == 1) tlp.leftMargin = Ui.dp(a, GAP);
                row.addView(tileView(a, tiles.get(k)), tlp);
            }
            LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, Ui.dp(a, rowH));
            rlp.topMargin = Ui.dp(a, GAP);
            tray.addView(row, rlp);
        }
        return body;
    }

    /** Night band with the big clock, the date and the battery, updated every minute. */
    private static View clockBand(MainActivity c, Models.Elder e) {
        LinearLayout band = Ui.row(c);
        band.setBackgroundColor(Ui.NIGHT);
        band.setPadding(Ui.dp(c, 12), Ui.dp(c, 14), Ui.dp(c, 12), Ui.dp(c, 6));

        TextView clock = dpText(c, Models.hourMinute(System.currentTimeMillis()), 30, Color.WHITE);
        clock.setTypeface(Typeface.create("sans-serif-black", Typeface.NORMAL));
        clock.setIncludeFontPadding(false);
        band.addView(clock, Ui.wrap());

        LinearLayout col = Ui.vertical(c);
        TextView date = dpText(c, phoneDate(System.currentTimeMillis()), 10, 0xFFFDE68A);
        date.setTypeface(Typeface.DEFAULT_BOLD);
        date.setMaxLines(1);
        date.setEllipsize(TextUtils.TruncateAt.END);
        col.addView(date);
        Models.PhoneData data = e.phoneData(c.store().hasLiveData(), System.currentTimeMillis());
        boolean known = data == Models.PhoneData.RECENT && e.batteryPercent != null;
        String label = known ? (e.isCharging ? "Cargando " : "Batería ") + e.batteryPercent + " %"
                : data.batteryPlaceholder();
        TextView battery = dpText(c, label, 10, known ? 0xFF86EFAC : Color.WHITE);
        battery.setTypeface(Typeface.DEFAULT_BOLD);
        battery.setMaxLines(1);
        col.addView(battery);
        LinearLayout.LayoutParams clp = Ui.weight1();
        clp.leftMargin = Ui.dp(c, 8);
        band.addView(col, clp);

        everyMinute(clock, () -> {
            long now = System.currentTimeMillis();
            clock.setText(Models.hourMinute(now));
            date.setText(phoneDate(now));
        });
        return band;
    }

    /** "Lunes, 7 dic" (iPhone Fmt.phoneDate). */
    private static String phoneDate(long ms) {
        String s = new SimpleDateFormat("EEEE, d MMM", ES).format(new Date(ms)).replace(".", "");
        if (s.isEmpty()) return s;
        return s.substring(0, 1).toUpperCase(ES) + s.substring(1);
    }

    private static View speedDialFace(Context c, Models.Contact contact, int i) {
        int tint = Ui.SPEED_DIAL[i];
        LinearLayout face = Ui.vertical(c);
        face.setGravity(Gravity.CENTER);
        face.setPadding(Ui.dp(c, 3), Ui.dp(c, 4), Ui.dp(c, 3), Ui.dp(c, 4));
        face.setBackground(Ui.roundedStroke(Color.WHITE, tint, Math.max(1, Ui.dp(c, 1.5f)), Ui.dp(c, 8)));
        View avatar;
        if (contact != null) {
            avatar = Ui.avatar(c, contact.name, tint, ArtImages.contactImage(c, contact), 26);
        } else {
            avatar = new View(c);
            avatar.setBackground(Ui.oval(Ui.withAlpha(Ui.TEXT_SECONDARY, 0.2f)));
            avatar.setLayoutParams(new LinearLayout.LayoutParams(Ui.dp(c, 26), Ui.dp(c, 26)));
        }
        face.addView(avatar);
        TextView label = dpText(c, (i + 1) + " · " + (contact != null ? contact.name : "—"), 9, Color.BLACK);
        label.setTypeface(Typeface.DEFAULT_BOLD);
        label.setGravity(Gravity.CENTER);
        label.setMaxLines(1);
        label.setEllipsize(TextUtils.TruncateAt.END);
        label.setAutoSizeTextTypeUniformWithConfiguration(6, 9, 1, TypedValue.COMPLEX_UNIT_DIP);
        LinearLayout.LayoutParams llp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, Ui.dp(c, 12));
        llp.topMargin = Ui.dp(c, 3);
        face.addView(label, llp);
        return face;
    }

    private static View tileView(Context c, Models.HomeTile t) {
        LinearLayout tile = Ui.vertical(c);
        int pad = Ui.dp(c, 5);
        tile.setPadding(pad, pad, pad, pad);
        tile.setBackground(Ui.roundedStroke(Color.WHITE, t.color, Math.max(1, Ui.dp(c, 1.5f)), Ui.dp(c, 10)));

        View pic;
        Bitmap art = ArtImages.get(c, t.artRes);
        if (art != null) {
            ImageView iv = new ImageView(c);
            iv.setImageBitmap(art);
            iv.setScaleType(ImageView.ScaleType.FIT_CENTER);
            pic = iv;
        } else if ("whatsapp".equals(t.key)) {
            // The phone shows WhatsApp's own installed icon; here a chat bubble in WhatsApp green.
            pic = new BubbleView(c);
        } else {
            FrameLayout f = new FrameLayout(c);
            ImageView iv = Ui.icon(c, t.iconRes, t.color, 28);
            f.addView(iv, new FrameLayout.LayoutParams(Ui.dp(c, 28), Ui.dp(c, 28), Gravity.CENTER));
            pic = f;
        }
        tile.addView(pic, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        TextView label = dpText(c, t.label, 9, Color.WHITE);
        label.setTypeface(Typeface.create("sans-serif-black", Typeface.NORMAL));
        label.setGravity(Gravity.CENTER);
        label.setMaxLines(1);
        label.setEllipsize(TextUtils.TruncateAt.END);
        label.setIncludeFontPadding(false);
        label.setPadding(Ui.dp(c, 4), Ui.dp(c, 4), Ui.dp(c, 4), Ui.dp(c, 4));
        label.setBackground(Ui.rounded(t.color, Ui.dp(c, 10)));
        LinearLayout.LayoutParams llp = Ui.matchWrap();
        llp.topMargin = Ui.dp(c, 4);
        tile.addView(label, llp);
        return tile;
    }

    /** Text sized in dp: the preview is a miniature of the phone and keeps its proportions. */
    private static TextView dpText(Context c, String s, float sizeDp, int color) {
        TextView t = new TextView(c);
        t.setText(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_DIP, sizeDp);
        t.setTextColor(color);
        return t;
    }

    /** WhatsApp-like mark drawn in code: green circle with a white chat bubble and three dots. */
    private static final class BubbleView extends View {
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path tail = new Path();
        private final RectF oval = new RectF();

        BubbleView(Context c) {
            super(c);
        }

        @Override
        protected void onDraw(Canvas canvas) {
            super.onDraw(canvas);
            float w = getWidth() - getPaddingLeft() - getPaddingRight();
            float h = getHeight() - getPaddingTop() - getPaddingBottom();
            float size = Math.min(w, h) * 0.86f;
            if (size <= 0) return;
            float cx = getPaddingLeft() + w / 2f;
            float cy = getPaddingTop() + h / 2f;
            float r = size / 2f;

            paint.setStyle(Paint.Style.FILL);
            paint.setColor(Ui.WHATSAPP_GREEN);
            canvas.drawCircle(cx, cy, r, paint);

            // White bubble: an ellipse with a tail towards the bottom left.
            float bw = r * 0.62f;
            float bh = r * 0.52f;
            float by = cy - r * 0.04f;
            paint.setColor(Color.WHITE);
            oval.set(cx - bw, by - bh, cx + bw, by + bh);
            canvas.drawOval(oval, paint);
            tail.reset();
            tail.moveTo(cx - bw * 0.55f, by + bh * 0.55f);
            tail.lineTo(cx - bw * 0.85f, by + bh * 1.35f);
            tail.lineTo(cx - bw * 0.05f, by + bh * 0.85f);
            tail.close();
            canvas.drawPath(tail, paint);

            // Three green dots: a chat.
            paint.setColor(Ui.WHATSAPP_GREEN);
            float dot = r * 0.085f;
            float step = bw * 0.48f;
            for (int k = -1; k <= 1; k++) canvas.drawCircle(cx + k * step, by, dot, paint);
        }
    }
}
