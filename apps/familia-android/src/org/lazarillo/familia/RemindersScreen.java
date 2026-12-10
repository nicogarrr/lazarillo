package org.lazarillo.familia;

import android.app.TimePickerDialog;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Outline;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewOutlineProvider;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.Arrays;
import java.util.Collections;
import java.util.List;

/** Tab "Medicinas" (iPhone RemindersTab.swift): daily reminders of the selected grandparent. */
final class RemindersScreen {
    private RemindersScreen() {}

    /** Same quick suggestions as the iPhone editor. */
    private static final List<String> SUGGESTIONS = Arrays.asList(
            "Pastilla de la tensión", "Pastilla del azúcar", "Sintrom", "Gotas de los ojos", "Análisis de sangre");

    /** The editor sheet while it is open, so a double tap does not open two. UI state only. */
    private static Ui.Sheet openSheet;

    /** Called when the activity goes away: closes an open editor and frees its guard. */
    static void closeEditor() {
        Ui.Sheet sheet = openSheet;
        openSheet = null;
        if (sheet != null) {
            try {
                sheet.dialog.dismiss();
            } catch (RuntimeException ignored) {
                // the window is already gone
            }
        }
    }

    /** Builds the whole tab for the selected grandparent. Called again on every store change. */
    static View build(MainActivity a) {
        FamilyStore store = a.store();
        Models.Elder e = store.currentElder();
        if (store.elders().isEmpty()) {
            LinearLayout empty = Ui.page(a);
            LinearLayout card = Ui.card(a);
            card.addView(Ui.emptyState(a, R.drawable.ic_pill, "Sin mayores",
                    "Cuando la nube tenga a algún mayor, aquí podrás ponerle sus medicinas.", null, null));
            empty.addView(card);
            return Ui.scroll(a, empty);
        }
        boolean live = store.isLive(e);
        List<Models.Reminder> list = store.medicationsFor(e.id);
        int taken = 0;
        for (Models.Reminder r : list) if (r.status() == Models.STATUS_TAKEN) taken++;

        LinearLayout page = Ui.page(a);

        // 1. Summary
        if (!list.isEmpty()) {
            LinearLayout card = Ui.card(a);
            LinearLayout row = Ui.row(a);
            View lead;
            if (live) {
                lead = new ProgressRing(a, taken, list.size());
            } else {
                lead = pillBadge(a);
            }
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(Ui.dp(a, 52), Ui.dp(a, 52));
            lp.rightMargin = Ui.dp(a, 14);
            row.addView(lead, lp);
            LinearLayout col = Ui.vertical(a);
            col.addView(Ui.title(a, list.size() == 1 ? "1 aviso al día" : list.size() + " avisos al día"));
            TextView sub = Ui.caption(a, live
                    ? taken + " de " + list.size() + " tomas confirmadas en su móvil"
                    : "Cuando su móvil esté conectado verás aquí si las confirma");
            sub.setPadding(0, Ui.dp(a, 2), 0, 0);
            col.addView(sub);
            row.addView(col, Ui.weight1());
            card.addView(row, Ui.matchWrap());
            page.addView(card);
        }

        // 2. List
        if (list.isEmpty()) {
            LinearLayout card = Ui.card(a);
            card.addView(Ui.emptyState(a, R.drawable.ic_pill, "Sin avisos",
                    "Su móvil le avisará a pantalla completa y en voz alta a la hora de cada medicina.", null, null));
            page.addView(card);
        } else {
            page.addView(Ui.sectionHeader(a, "Avisos de " + e.name));
            LinearLayout card = Ui.card(a, 0);
            for (int i = 0; i < list.size(); i++) {
                if (i > 0) card.addView(Ui.divider(a, 90));
                card.addView(reminderRow(a, list.get(i), live && !list.get(i).isSample));
            }
            page.addView(card);
            TextView foot = Ui.footer(a, "Toca un aviso para cambiarlo. Mantén pulsado para quitarlo.");
            LinearLayout.LayoutParams flp = Ui.matchWrap();
            flp.bottomMargin = Ui.dp(a, 12);
            page.addView(foot, flp);
        }

        // 3. Wake-up alarms, apart from the medicines
        addAlarmsSection(a, page, e, live);

        ScrollView scroll = Ui.scroll(a, page);
        return Ui.withFloatingButton(a, scroll, "Añadir medicina", v -> {
            Models.Reminder r = new Models.Reminder();
            r.elderId = e.id;
            r.timeHm = "09:00";
            r.title = "";
            r.isFastingAlert = false;
            openEditor(a, r, true);
        });
    }

    // ---- Rows --------------------------------------------------------------------------------

    private static View reminderRow(MainActivity a, Models.Reminder r, boolean showStatus) {
        LinearLayout row = Ui.row(a);
        row.setGravity(Gravity.TOP);
        row.setPadding(Ui.dp(a, 16), Ui.dp(a, 12), Ui.dp(a, 16), Ui.dp(a, 12));
        row.setMinimumHeight(Ui.dp(a, 56));

        TextView time = Ui.text(a, r.timeHm, 20, Ui.TEXT, true);
        time.setTypeface(Typeface.DEFAULT_BOLD);
        time.setFontFeatureSettings("tnum");
        row.addView(time, new LinearLayout.LayoutParams(Ui.dp(a, 74), LinearLayout.LayoutParams.WRAP_CONTENT));

        LinearLayout col = Ui.vertical(a);
        TextView title = Ui.text(a, r.title.isEmpty() ? "Sin nombre" : r.title, 16, Ui.TEXT, true);
        col.addView(title);
        LinearLayout pills = Ui.row(a);
        int count = 0;
        if (r.isFastingAlert) {
            addPill(a, pills, Ui.pill(a, 0, "En ayunas", Ui.ORANGE), count++);
        }
        if (showStatus) {
            switch (r.status()) {
                case Models.STATUS_TAKEN:
                    addPill(a, pills, Ui.pill(a, R.drawable.ic_check, "Tomada", Ui.CALL_GREEN), count++);
                    break;
                case Models.STATUS_LATE:
                    addPill(a, pills, Ui.pill(a, R.drawable.ic_warning, "Sin confirmar", Ui.DANGER), count++);
                    break;
                default:
                    addPill(a, pills, Ui.pill(a, R.drawable.ic_clock, "Pendiente", Ui.TEXT_SECONDARY), count++);
                    break;
            }
        }
        if (count > 0) {
            LinearLayout.LayoutParams plp = Ui.matchWrap();
            plp.topMargin = Ui.dp(a, 6);
            col.addView(pills, plp);
        }
        row.addView(col, Ui.weight1());

        Bitmap box = a.store().boxPhoto(r);
        if (box != null) {
            ImageView iv = new ImageView(a);
            iv.setImageBitmap(box);
            iv.setScaleType(ImageView.ScaleType.CENTER_CROP);
            iv.setContentDescription("Foto de la caja");
            final float radius = Ui.dp(a, 10);
            iv.setOutlineProvider(new ViewOutlineProvider() {
                @Override
                public void getOutline(View view, Outline outline) {
                    outline.setRoundRect(0, 0, view.getWidth(), view.getHeight(), radius);
                }
            });
            iv.setClipToOutline(true);
            LinearLayout.LayoutParams ilp = new LinearLayout.LayoutParams(Ui.dp(a, 48), Ui.dp(a, 48));
            ilp.leftMargin = Ui.dp(a, 10);
            row.addView(iv, ilp);
        }

        final String id = r.id;
        final String timeHm = r.timeHm;
        Ui.makePressable(row, v -> {
            Models.Reminder current = a.store().reminder(id);
            if (current != null) openEditor(a, current.copy(), false);
        });
        row.setOnLongClickListener(v -> {
            Ui.confirm(a, "¿Quitar el aviso de las " + timeHm + "?", null, "Quitar",
                    () -> a.store().deleteReminders(Collections.singletonList(id)));
            return true;
        });
        row.setContentDescription(r.timeHm + ", " + r.title + (r.isFastingAlert ? ", en ayunas" : ""));
        row.setLayoutParams(Ui.matchWrap());
        return row;
    }

    // ---- Wake-up alarms ----------------------------------------------------------------------

    private static void addAlarmsSection(MainActivity a, LinearLayout page, Models.Elder e, boolean live) {
        FamilyStore store = a.store();
        boolean ready = store.cloudHasElderColumn("allow_elder_alarms");
        List<Models.Reminder> alarms = store.alarmsFor(e.id);
        page.addView(Ui.sectionHeader(a, a.getString(R.string.alarms_section, e.name)));
        LinearLayout card = Ui.card(a, 0);
        if (alarms.isEmpty()) {
            TextView empty = Ui.caption(a, a.getString(R.string.alarms_empty));
            empty.setPadding(Ui.dp(a, 16), Ui.dp(a, 12), Ui.dp(a, 16), Ui.dp(a, 4));
            card.addView(empty, Ui.matchWrap());
        }
        for (int i = 0; i < alarms.size(); i++) {
            if (i > 0) card.addView(Ui.divider(a, 90));
            card.addView(alarmRow(a, alarms.get(i), live && !alarms.get(i).isSample));
        }
        if (!alarms.isEmpty()) card.addView(Ui.divider(a, 16));
        LinearLayout add = Ui.linkButton(a, R.drawable.ic_add, a.getString(R.string.alarm_add), Ui.ACCENT, v -> {
            Models.Reminder r = new Models.Reminder();
            r.elderId = e.id;
            r.timeHm = "08:00";
            r.title = a.getString(R.string.alarm_title_default);
            r.kind = Models.KIND_ALARM;
            r.createdBy = "family";
            openAlarmEditor(a, r, true);
        });
        add.setPadding(Ui.dp(a, 16), Ui.dp(a, 12), Ui.dp(a, 16), Ui.dp(a, 12));
        Ui.setEnabled(add, ready);
        card.addView(add, Ui.matchWrap());
        LinearLayout.LayoutParams clp = (LinearLayout.LayoutParams) card.getLayoutParams();
        clp.bottomMargin = 0;
        page.addView(card, clp);
        TextView foot = Ui.footer(a, a.getString(!ready ? R.string.alarms_needs_migration : R.string.alarms_footer));
        LinearLayout.LayoutParams flp = Ui.matchWrap();
        flp.bottomMargin = Ui.dp(a, 80); // room above the floating "Añadir medicina" button
        page.addView(foot, flp);
    }

    private static View alarmRow(MainActivity a, Models.Reminder r, boolean showStatus) {
        LinearLayout row = Ui.row(a);
        row.setGravity(Gravity.TOP);
        row.setPadding(Ui.dp(a, 16), Ui.dp(a, 12), Ui.dp(a, 16), Ui.dp(a, 12));
        row.setMinimumHeight(Ui.dp(a, 56));

        TextView time = Ui.text(a, r.timeHm, 20, Ui.TEXT, true);
        time.setTypeface(Typeface.DEFAULT_BOLD);
        time.setFontFeatureSettings("tnum");
        row.addView(time, new LinearLayout.LayoutParams(Ui.dp(a, 74), LinearLayout.LayoutParams.WRAP_CONTENT));

        LinearLayout col = Ui.vertical(a);
        col.addView(Ui.text(a, r.title.isEmpty() ? a.getString(R.string.alarm_title_default) : r.title, 16, Ui.TEXT, true));
        LinearLayout pills = Ui.row(a);
        int count = 0;
        if (r.isSetByElder()) {
            addPill(a, pills, Ui.pill(a, R.drawable.ic_person, a.getString(R.string.alarm_by_elder), Ui.ORANGE), count++);
        }
        if (showStatus) {
            String at = r.stoppedTodayAt();
            if (at != null) {
                String label = at.isEmpty() ? a.getString(R.string.alarm_stopped) : a.getString(R.string.alarm_stopped_at, at);
                addPill(a, pills, Ui.pill(a, R.drawable.ic_check, label, Ui.CALL_GREEN), count++);
            } else if (r.status() == Models.STATUS_LATE) {
                addPill(a, pills, Ui.pill(a, R.drawable.ic_bell, a.getString(R.string.alarm_not_stopped), Ui.TEXT_SECONDARY), count++);
            }
        }
        if (count > 0) {
            LinearLayout.LayoutParams plp = Ui.matchWrap();
            plp.topMargin = Ui.dp(a, 6);
            col.addView(pills, plp);
        }
        row.addView(col, Ui.weight1());

        final String id = r.id;
        final String timeHm = r.timeHm;
        Ui.makePressable(row, v -> {
            Models.Reminder current = a.store().reminder(id);
            if (current != null) openAlarmEditor(a, current.copy(), false);
        });
        row.setOnLongClickListener(v -> {
            Ui.confirm(a, a.getString(R.string.alarm_remove_confirm, timeHm), null, "Quitar",
                    () -> a.store().deleteReminders(Collections.singletonList(id)));
            return true;
        });
        row.setContentDescription(r.timeHm + ", " + r.title
                + (r.isSetByElder() ? ", " + a.getString(R.string.alarm_by_elder) : ""));
        row.setLayoutParams(Ui.matchWrap());
        return row;
    }

    /** Time and delete only: an alarm has no box photo, fasting or text to say. */
    private static void openAlarmEditor(MainActivity a, Models.Reminder r, boolean isNew) {
        if (openSheet != null && openSheet.dialog.isShowing()) return;
        FamilyStore store = a.store();
        final String originalTime = r.timeHm;
        r.timeHm = normalizedTime(r.timeHm);

        Ui.Sheet sheet = new Ui.Sheet(a, a.getString(isNew ? R.string.alarm_new : R.string.alarm_edit), "Guardar");
        openSheet = sheet;
        sheet.dialog.setOnDismissListener(d -> { if (openSheet == sheet) openSheet = null; });
        LinearLayout body = sheet.body();

        LinearLayout timeCard = Ui.card(a);
        timeCard.setGravity(Gravity.CENTER_HORIZONTAL);
        TextView timeLabel = Ui.caption(a, a.getString(R.string.alarm_time));
        timeLabel.setGravity(Gravity.CENTER);
        timeCard.addView(timeLabel, Ui.matchWrap());
        TextView timeView = Ui.text(a, r.timeHm, 44, Ui.TEXT, true);
        timeView.setTypeface(Typeface.DEFAULT_BOLD);
        timeView.setFontFeatureSettings("tnum");
        timeView.setGravity(Gravity.CENTER);
        timeView.setPadding(Ui.dp(a, 16), Ui.dp(a, 4), Ui.dp(a, 16), Ui.dp(a, 4));
        View.OnClickListener pickTime = v -> {
            int[] hm = parseTime(r.timeHm);
            new TimePickerDialog(a, (picker, h, m) -> {
                r.timeHm = String.format(java.util.Locale.ROOT, "%02d:%02d", h, m);
                timeView.setText(r.timeHm);
            }, hm[0], hm[1], true).show();
        };
        Ui.makePressable(timeView, pickTime);
        timeCard.addView(timeView, Ui.wrap());
        LinearLayout.LayoutParams blp = Ui.wrap();
        blp.topMargin = Ui.dp(a, 6);
        timeCard.addView(Ui.secondaryButton(a, a.getString(R.string.alarm_change_time), Ui.ACCENT, pickTime), blp);
        LinearLayout.LayoutParams tclp = Ui.matchWrap();
        tclp.bottomMargin = 0;
        body.addView(timeCard, tclp);
        body.addView(footerWithGap(a, a.getString(R.string.alarm_editor_footer)));

        if (!isNew) {
            body.addView(Ui.destructiveRow(a, a.getString(R.string.alarm_remove), v ->
                    Ui.confirm(a, a.getString(R.string.alarm_remove_confirm, originalTime), null, "Quitar", () -> {
                        store.deleteReminders(Collections.singletonList(r.id));
                        sheet.dismiss();
                    })));
        }

        sheet.setOnConfirm(() -> {
            r.timeHm = normalizedTime(r.timeHm);
            if (r.title.trim().isEmpty()) r.title = a.getString(R.string.alarm_title_default);
            store.saveReminder(r, null);
            sheet.dismiss();
        });
        sheet.show();
    }

    private static void addPill(Context c, LinearLayout pills, View pill, int index) {
        LinearLayout.LayoutParams lp = Ui.wrap();
        if (index > 0) lp.leftMargin = Ui.dp(c, 6);
        pills.addView(pill, lp);
    }

    /** Round green badge with the pill icon (summary when the phone is not connected). */
    private static View pillBadge(Context c) {
        android.widget.FrameLayout f = new android.widget.FrameLayout(c);
        f.setBackground(Ui.oval(Ui.CALL_GREEN));
        ImageView iv = Ui.icon(c, R.drawable.ic_pill, Color.WHITE, 26);
        f.addView(iv, new android.widget.FrameLayout.LayoutParams(Ui.dp(c, 26), Ui.dp(c, 26), Gravity.CENTER));
        return f;
    }

    /** Circular gauge "taken/total" in green (iOS Gauge accessoryCircularCapacity). */
    private static final class ProgressRing extends View {
        private final int done;
        private final int total;
        private final Paint track = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint arc = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint label = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF box = new RectF();

        ProgressRing(Context c, int done, int total) {
            super(c);
            this.done = done;
            this.total = Math.max(total, 1);
            float stroke = Ui.dp(c, 5);
            track.setStyle(Paint.Style.STROKE);
            track.setStrokeWidth(stroke);
            track.setColor(Ui.withAlpha(Ui.CALL_GREEN, 0.18f));
            arc.setStyle(Paint.Style.STROKE);
            arc.setStrokeWidth(stroke);
            arc.setStrokeCap(Paint.Cap.ROUND);
            arc.setColor(Ui.CALL_GREEN);
            label.setColor(Ui.TEXT);
            label.setTypeface(Typeface.DEFAULT_BOLD);
            label.setTextAlign(Paint.Align.CENTER);
            label.setTextSize(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, 12,
                    c.getResources().getDisplayMetrics()));
            setContentDescription(done + " de " + total + " tomas confirmadas");
        }

        @Override
        protected void onDraw(Canvas canvas) {
            float half = arc.getStrokeWidth() / 2f;
            box.set(half, half, getWidth() - half, getHeight() - half);
            canvas.drawArc(box, 0, 360, false, track);
            float sweep = 360f * Math.min(done, total) / total;
            if (sweep > 0) canvas.drawArc(box, -90, sweep, false, arc);
            Paint.FontMetrics fm = label.getFontMetrics();
            float y = getHeight() / 2f - (fm.ascent + fm.descent) / 2f;
            canvas.drawText(done + "/" + total, getWidth() / 2f, y, label);
        }
    }

    // ---- Editor ------------------------------------------------------------------------------

    /** Opens the editor on r (already a copy, or a new reminder). Saves through the store. */
    private static void openEditor(MainActivity a, Models.Reminder r, boolean isNew) {
        if (openSheet != null && openSheet.dialog.isShowing()) return;
        FamilyStore store = a.store();
        final String originalTime = r.timeHm;
        // Same as the iPhone, which always saves the picker's "HH:mm": a cloud "--:--" or "9:00"
        // becomes a valid, sortable time.
        r.timeHm = normalizedTime(r.timeHm);

        Ui.Sheet sheet = new Ui.Sheet(a, isNew ? "Nueva medicina" : "Cambiar medicina", "Guardar");
        openSheet = sheet;
        sheet.dialog.setOnDismissListener(d -> { if (openSheet == sheet) openSheet = null; });
        LinearLayout body = sheet.body();
        final Bitmap[] picked = {null};

        // Time
        LinearLayout timeCard = Ui.card(a);
        timeCard.setGravity(Gravity.CENTER_HORIZONTAL);
        TextView timeLabel = Ui.caption(a, "Hora del aviso");
        timeLabel.setGravity(Gravity.CENTER);
        timeCard.addView(timeLabel, Ui.matchWrap());
        TextView timeView = Ui.text(a, r.timeHm, 44, Ui.TEXT, true);
        timeView.setTypeface(Typeface.DEFAULT_BOLD);
        timeView.setFontFeatureSettings("tnum");
        timeView.setGravity(Gravity.CENTER);
        timeView.setPadding(Ui.dp(a, 16), Ui.dp(a, 4), Ui.dp(a, 16), Ui.dp(a, 4));
        View.OnClickListener pickTime = v -> {
            int[] hm = parseTime(r.timeHm);
            TimePickerDialog tp = new TimePickerDialog(a, (picker, h, m) -> {
                r.timeHm = String.format(java.util.Locale.ROOT, "%02d:%02d", h, m);
                timeView.setText(r.timeHm);
            }, hm[0], hm[1], true);
            tp.show();
        };
        Ui.makePressable(timeView, pickTime);
        timeView.setContentDescription("Hora del aviso, toca para cambiarla");
        timeCard.addView(timeView, Ui.wrap());
        LinearLayout.LayoutParams blp = Ui.wrap();
        blp.topMargin = Ui.dp(a, 6);
        timeCard.addView(Ui.secondaryButton(a, "Cambiar la hora", Ui.ACCENT, pickTime), blp);
        body.addView(timeCard);

        // What to take
        LinearLayout titleCard = Ui.card(a, 0);
        EditText field = Ui.textField(a, "¿Qué tiene que tomar?", r.title,
                InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        field.setSingleLine(false);
        field.setMinLines(1);
        field.setMaxLines(4);
        field.setGravity(Gravity.TOP | Gravity.START);
        titleCard.addView(field);
        titleCard.addView(Ui.divider(a, 16));
        android.widget.HorizontalScrollView chips = Ui.chipRow(a, SUGGESTIONS, null, s -> {
            field.setText(s);
            field.setSelection(field.getText().length());
        });
        chips.setPadding(Ui.dp(a, 16), Ui.dp(a, 10), Ui.dp(a, 8), Ui.dp(a, 10));
        chips.setClipToPadding(false);
        titleCard.addView(chips);
        LinearLayout.LayoutParams tlp = Ui.matchWrap();
        tlp.bottomMargin = 0;
        body.addView(titleCard, tlp);
        body.addView(footerWithGap(a, "Escríbelo como se lo dirías tú: «la pastilla de la caja azul». Su móvil se lo leerá en voz alta."));

        // Fasting
        LinearLayout fastCard = Ui.card(a, 0);
        TextView fastFooter = Ui.footer(a, fastingFooter(r.isFastingAlert));
        fastCard.addView(Ui.switchRow(a, 0, Ui.ORANGE, "Es en ayunas", null, r.isFastingAlert, (btn, on) -> {
            r.isFastingAlert = on;
            fastFooter.setText(fastingFooter(on));
        }));
        LinearLayout.LayoutParams flp = Ui.matchWrap();
        flp.bottomMargin = 0;
        body.addView(fastCard, flp);
        LinearLayout.LayoutParams fflp = Ui.matchWrap();
        fflp.bottomMargin = Ui.dp(a, 18);
        body.addView(fastFooter, fflp);

        // Aids (optional): photo of the box. No voice note on Android (no microphone permission).
        body.addView(Ui.sectionHeader(a, "Ayudas (opcional)"));
        LinearLayout aidsCard = Ui.card(a, 0);
        LinearLayout photoRow = Ui.row(a);
        photoRow.setPadding(Ui.dp(a, 16), Ui.dp(a, 10), Ui.dp(a, 16), Ui.dp(a, 10));
        photoRow.setMinimumHeight(Ui.dp(a, 52));
        LinearLayout.LayoutParams pilp = new LinearLayout.LayoutParams(Ui.dp(a, 22), Ui.dp(a, 22));
        pilp.rightMargin = Ui.dp(a, 12);
        photoRow.addView(Ui.icon(a, R.drawable.ic_pill, Ui.ACCENT, 22), pilp);
        TextView photoLabel = Ui.text(a, "", 16, Ui.ACCENT, false);
        photoRow.addView(photoLabel, Ui.weight1());
        ImageView thumb = new ImageView(a);
        thumb.setScaleType(ImageView.ScaleType.CENTER_CROP);
        final float thumbRadius = Ui.dp(a, 8);
        thumb.setOutlineProvider(new ViewOutlineProvider() {
            @Override
            public void getOutline(View view, Outline outline) {
                outline.setRoundRect(0, 0, view.getWidth(), view.getHeight(), thumbRadius);
            }
        });
        thumb.setClipToOutline(true);
        LinearLayout.LayoutParams thlp = new LinearLayout.LayoutParams(Ui.dp(a, 40), Ui.dp(a, 40));
        thlp.leftMargin = Ui.dp(a, 10);
        photoRow.addView(thumb, thlp);
        Runnable refreshPhoto = () -> {
            Bitmap img = picked[0] != null ? picked[0] : store.boxPhoto(r);
            boolean has = img != null || r.hasBoxPhoto;
            photoLabel.setText(has ? "Cambiar foto de la caja" : "Foto de la caja");
            photoRow.setContentDescription(has ? "Cambiar foto de la caja" : "Elegir foto de la caja");
            thumb.setImageBitmap(img);
            thumb.setVisibility(img != null ? View.VISIBLE : View.GONE);
        };
        Ui.makePressable(photoRow, v -> a.pickImage(img -> {
            if (!sheet.dialog.isShowing() || img == null) return;
            picked[0] = img;
            refreshPhoto.run();
        }));
        refreshPhoto.run();
        aidsCard.addView(photoRow, Ui.matchWrap());
        LinearLayout.LayoutParams alp = Ui.matchWrap();
        alp.bottomMargin = 0;
        body.addView(aidsCard, alp);
        body.addView(footerWithGap(a, "La foto se guarda en este móvil. Todavía no se envía a su móvil."));

        // Delete
        if (!isNew) {
            body.addView(Ui.destructiveRow(a, "Quitar este aviso", v ->
                    Ui.confirm(a, "¿Quitar el aviso de las " + originalTime + "?", null, "Quitar", () -> {
                        store.deleteReminders(Collections.singletonList(r.id));
                        sheet.dismiss();
                    })));
        }

        Runnable validate = () -> sheet.setConfirmEnabled(!field.getText().toString().trim().isEmpty());
        field.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int st, int c, int af) {}
            @Override public void onTextChanged(CharSequence s, int st, int b, int c) {}
            @Override public void afterTextChanged(Editable s) { validate.run(); }
        });
        validate.run();

        sheet.setOnConfirm(() -> {
            String title = field.getText().toString().trim();
            if (title.isEmpty()) return;
            r.title = title;
            r.timeHm = normalizedTime(r.timeHm);
            store.saveReminder(r, picked[0]);
            sheet.dismiss();
        });
        sheet.show();
    }

    private static String fastingFooter(boolean on) {
        return on
                ? "Su móvil le dirá «HOY NO DESAYUNES» todas las mañanas mientras este aviso exista. Quítalo después del análisis."
                : "Para análisis: su móvil le dirá «No desayunes».";
    }

    private static TextView footerWithGap(Context c, String s) {
        TextView t = Ui.footer(c, s);
        LinearLayout.LayoutParams lp = Ui.matchWrap();
        lp.bottomMargin = Ui.dp(c, 18);
        t.setLayoutParams(lp);
        return t;
    }

    /** Always "HH:mm" (zero-padded, 24 h); 09:00 when the text is not a time. */
    private static String normalizedTime(String hm) {
        int[] t = parseTime(hm);
        return String.format(java.util.Locale.ROOT, "%02d:%02d", t[0], t[1]);
    }

    /** "HH:mm" → {h, m}; 09:00 when odd. */
    private static int[] parseTime(String hm) {
        int h = 9, m = 0;
        if (hm != null) {
            String[] p = hm.trim().split(":");
            try {
                if (p.length > 0) h = Integer.parseInt(p[0].trim());
                if (p.length > 1) m = Integer.parseInt(p[1].trim());
            } catch (NumberFormatException ignored) {
                h = 9;
                m = 0;
            }
        }
        if (h < 0 || h > 23) h = 9;
        if (m < 0 || m > 59) m = 0;
        return new int[]{h, m};
    }
}
