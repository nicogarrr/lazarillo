package org.lazarillo.familia;

import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.text.Editable;
import android.text.InputType;
import android.text.TextUtils;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Tab "Contactos" (iPhone ContactsTab.swift): the three speed-dial faces the grandparent sees at the
 * top of the phone, the whole list (order = what the phone shows), reorder with arrows, and the
 * add/edit sheet with an optional face photo kept on this device.
 */
final class ContactsScreen {
    private ContactsScreen() {}

    /** Grey used for avatars beyond the three speed-dial places (iOS .gray). */
    private static final int GREY = 0xFF8E8E93;

    private static final String[] RELATIONS = {
            "Hija", "Hijo", "Hijos", "Nieta", "Nieto", "Nietos", "Hermana", "Hermano", "Vecina", "Médico", "Casa"};

    /** Elder id whose list is in "Ordenar" mode; null = not ordering. Changing grandparent ends it. */
    private static String orderingFor;

    /** The editor currently shown, so a double tap does not open two. */
    private static Ui.Sheet openEditor;

    // ==========================================================================================
    // Tab

    /** Builds the whole tab for the selected grandparent. Called again on every store change. */
    static View build(MainActivity a) {
        FamilyStore store = a.store();
        Models.Elder e = store.currentElder();
        LinearLayout page = Ui.page(a);
        if (e == null || store.elders().isEmpty()) {
            LinearLayout card = Ui.card(a);
            card.addView(Ui.emptyState(a, R.drawable.ic_person, "Sin mayores",
                    "Cuando des de alta a un mayor, aquí podrás cambiar sus contactos.",
                    OnboardingCore.actionLabel(a.onboardingStep()),
                    v -> a.openOnboardingNext()));
            page.addView(card);
            return Ui.scroll(a, page);
        }

        List<Models.Contact> list = store.contactsFor(e.id);
        if (list.size() <= 1 && e.id.equals(orderingFor)) orderingFor = null;
        boolean ordering = e.id.equals(orderingFor);

        // 1. Speed-dial faces
        page.addView(Ui.sectionHeader(a, "Así salen arriba en su pantalla"));
        LinearLayout dialCard = Ui.card(a, 12);
        dialCard.addView(speedDialRow(a, store.speedDialFor(e.id)));
        LinearLayout.LayoutParams dialLp = Ui.matchWrap();
        dialLp.bottomMargin = 0;
        page.addView(dialCard, dialLp);
        TextView dialFooter = Ui.footer(a, "Su móvil enseña los 3 primeros de la lista. Para cambiar el orden pulsa «Ordenar» y usa las flechas.");
        page.addView(dialFooter);
        page.addView(Ui.vspace(a, 20));

        // 2. Whole list, with the Ordenar / Hecho toggle on the header
        LinearLayout headerRow = Ui.row(a);
        TextView header = Ui.sectionHeader(a, "Todos sus contactos (" + list.size() + ")");
        headerRow.addView(header, Ui.weight1());
        if (list.size() > 1 || ordering) {
            TextView toggle = Ui.text(a, ordering ? "Hecho" : "Ordenar", 15, Ui.ACCENT, true);
            toggle.setPadding(Ui.dp(a, 12), Ui.dp(a, 4), Ui.dp(a, 12), Ui.dp(a, 6));
            toggle.setBackground(Ui.pressable(Color.TRANSPARENT, Ui.dp(a, 8)));
            toggle.setClickable(true);
            toggle.setFocusable(true);
            toggle.setContentDescription(ordering ? "Hecho, terminar de ordenar" : "Ordenar los contactos");
            toggle.setOnClickListener(v -> {
                orderingFor = ordering ? null : e.id;
                a.rebuild();
            });
            headerRow.addView(toggle, Ui.wrap());
        }
        page.addView(headerRow, Ui.matchWrap());

        LinearLayout listCard = Ui.card(a, 0);
        if (list.isEmpty()) {
            listCard.addView(Ui.emptyState(a, R.drawable.ic_person, "Sin contactos",
                    "Añade a las personas a las que más llama.", "Añadir contacto",
                    v -> openEditor(a, newContact(e), true)));
        } else {
            for (int i = 0; i < list.size(); i++) {
                if (i > 0) listCard.addView(Ui.divider(a, 74));
                listCard.addView(contactRow(a, e, list, i, ordering));
            }
        }
        page.addView(listCard);
        if (!list.isEmpty()) {
            LinearLayout.LayoutParams lp = (LinearLayout.LayoutParams) listCard.getLayoutParams();
            lp.bottomMargin = 0;
            page.addView(Ui.footer(a, ordering
                    ? "Usa las flechas para subir o bajar a cada persona. Los 3 primeros salen arriba en su pantalla."
                    : "Toca un contacto para cambiarlo. Mantén pulsado para quitarlo."));
        }

        ScrollView scroll = Ui.scroll(a, page);
        return Ui.withFloatingButton(a, scroll, "Añadir contacto", v -> openEditor(a, newContact(e), true));
    }

    private static Models.Contact newContact(Models.Elder e) {
        Models.Contact c = new Models.Contact();
        c.elderId = e.id;
        c.name = "";
        c.relation = "";
        c.phone = "";
        c.isSpeedDial = true;
        c.autoAnswer = false;
        return c;
    }

    // ==========================================================================================
    // Speed-dial preview (mirrors the three faces on the phone: "1 · Hijos", "2 · Nietos", "3 · Casa")

    private static View speedDialRow(MainActivity a, List<Models.Contact> dial) {
        LinearLayout row = Ui.row(a);
        row.setGravity(Gravity.TOP);
        for (int i = 0; i < 3; i++) {
            Models.Contact c = i < dial.size() ? dial.get(i) : null;
            LinearLayout.LayoutParams lp = Ui.weight1();
            if (i > 0) lp.leftMargin = Ui.dp(a, 8);
            row.addView(speedDialFace(a, c, i), lp);
        }
        row.setLayoutParams(Ui.matchWrap());
        return row;
    }

    private static View speedDialFace(MainActivity a, Models.Contact c, int i) {
        int color = Ui.SPEED_DIAL[i];
        LinearLayout face = Ui.vertical(a);
        face.setGravity(Gravity.CENTER_HORIZONTAL);
        face.setPadding(Ui.dp(a, 6), Ui.dp(a, 10), Ui.dp(a, 6), Ui.dp(a, 10));
        face.setBackground(Ui.roundedStroke(Ui.CARD_BG, c == null ? Ui.withAlpha(GREY, 0.3f) : color,
                Ui.dp(a, 2.5f), Ui.dp(a, 16)));

        int size = Ui.dp(a, 52);
        FrameLayout circle = new FrameLayout(a);
        if (c != null) {
            View avatar = Ui.avatar(a, c.name, color, ArtImages.contactImage(a, c), 52);
            circle.addView(avatar, new FrameLayout.LayoutParams(size, size));
            View ring = new View(a);
            GradientDrawable ringBg = new GradientDrawable();
            ringBg.setShape(GradientDrawable.OVAL);
            ringBg.setColor(Color.TRANSPARENT);
            ringBg.setStroke(Ui.dp(a, 3), color);
            ring.setBackground(ringBg);
            circle.addView(ring, new FrameLayout.LayoutParams(size, size));
        } else {
            GradientDrawable dashed = new GradientDrawable();
            dashed.setShape(GradientDrawable.OVAL);
            dashed.setColor(Color.TRANSPARENT);
            dashed.setStroke(Ui.dp(a, 2), Ui.TEXT_TERTIARY, Ui.dp(a, 5), Ui.dp(a, 4));
            circle.setBackground(dashed);
            ImageView plus = Ui.icon(a, R.drawable.ic_add, Ui.TEXT_SECONDARY, 22);
            circle.addView(plus, new FrameLayout.LayoutParams(Ui.dp(a, 22), Ui.dp(a, 22), Gravity.CENTER));
        }
        face.addView(circle, new LinearLayout.LayoutParams(size, size));

        String label = (i + 1) + " · " + (c != null ? c.name : "Libre");
        TextView t = Ui.text(a, label, 14, c == null ? Ui.TEXT_SECONDARY : Ui.TEXT, true);
        t.setTypeface(Typeface.DEFAULT_BOLD);
        t.setSingleLine(true);
        t.setEllipsize(TextUtils.TruncateAt.END);
        t.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams tlp = Ui.matchWrap();
        tlp.topMargin = Ui.dp(a, 6);
        face.addView(t, tlp);
        face.setContentDescription(c != null
                ? "Tecla rápida " + (i + 1) + ": " + c.name
                : "Tecla rápida " + (i + 1) + ": libre");
        return face;
    }

    // ==========================================================================================
    // List rows

    private static View contactRow(MainActivity a, Models.Elder e, List<Models.Contact> list, int index,
                                   boolean ordering) {
        Models.Contact c = list.get(index);
        Integer position = index < 3 ? index + 1 : null;
        int tint = position != null ? Ui.SPEED_DIAL[index] : GREY;

        LinearLayout r = Ui.row(a);
        r.setPadding(Ui.dp(a, 16), Ui.dp(a, 12), Ui.dp(a, ordering ? 8 : 16), Ui.dp(a, 12));
        r.setMinimumHeight(Ui.dp(a, 64));

        View avatar = Ui.avatar(a, c.name, tint, ArtImages.contactImage(a, c), 46);
        LinearLayout.LayoutParams alp = new LinearLayout.LayoutParams(Ui.dp(a, 46), Ui.dp(a, 46));
        alp.rightMargin = Ui.dp(a, 12);
        r.addView(avatar, alp);

        LinearLayout col = Ui.vertical(a);
        TextView name = Ui.text(a, c.name.isEmpty() ? "Sin nombre" : c.name, 16, Ui.TEXT, true);
        col.addView(name);
        String sub = joinNonEmpty(c.relation, c.phone);
        if (!sub.isEmpty()) {
            TextView s = Ui.caption(a, sub);
            s.setPadding(0, Ui.dp(a, 2), 0, 0);
            col.addView(s);
        }
        if (c.autoAnswer) {
            LinearLayout pill = Ui.pill(a, R.drawable.ic_speaker, "Descuelga solo", Ui.CALL_GREEN);
            LinearLayout.LayoutParams plp = Ui.wrap();
            plp.topMargin = Ui.dp(a, 4);
            col.addView(pill, plp);
        }
        r.addView(col, Ui.weight1());

        if (position != null) {
            TextView badge = Ui.text(a, String.valueOf(position), 16, Color.WHITE, true);
            badge.setTypeface(Typeface.DEFAULT_BOLD);
            badge.setGravity(Gravity.CENTER);
            badge.setBackground(Ui.oval(Ui.SPEED_DIAL[position - 1]));
            badge.setContentDescription("Tecla rápida " + position);
            LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(Ui.dp(a, 30), Ui.dp(a, 30));
            blp.leftMargin = Ui.dp(a, 8);
            r.addView(badge, blp);
        }

        if (ordering) {
            r.addView(arrowButton(a, R.drawable.ic_expand_less, "Subir a " + c.name, index > 0,
                    () -> a.store().moveContact(e.id, index, index - 1)));
            r.addView(arrowButton(a, R.drawable.ic_expand_more, "Bajar a " + c.name, index < list.size() - 1,
                    () -> a.store().moveContact(e.id, index, index + 1)));
        } else {
            LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(Ui.dp(a, 20), Ui.dp(a, 20));
            clp.leftMargin = Ui.dp(a, 6);
            r.addView(Ui.chevron(a), clp);
        }

        String id = c.id;
        Ui.makePressable(r, v -> {
            Models.Contact live = a.store().contact(id);
            if (live != null) openEditor(a, live.copy(), false);
        });
        r.setOnLongClickListener(v -> {
            confirmDelete(a, id, c.name, null);
            return true;
        });
        StringBuilder desc = new StringBuilder(c.name);
        if (!sub.isEmpty()) desc.append(", ").append(sub);
        if (c.autoAnswer) desc.append(", descuelga solo");
        if (position != null) desc.append(", tecla rápida ").append(position);
        r.setContentDescription(desc.toString());
        r.setLayoutParams(Ui.matchWrap());
        return r;
    }

    private static View arrowButton(MainActivity a, int iconRes, String description, boolean enabled, Runnable action) {
        FrameLayout f = new FrameLayout(a);
        ImageView iv = Ui.icon(a, iconRes, Ui.ACCENT, 26);
        f.addView(iv, new FrameLayout.LayoutParams(Ui.dp(a, 26), Ui.dp(a, 26), Gravity.CENTER));
        f.setBackground(Ui.pressable(Ui.withAlpha(Ui.ACCENT, 0.08f), Ui.dp(a, 20)));
        f.setContentDescription(description);
        f.setOnClickListener(v -> action.run());
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(Ui.dp(a, 40), Ui.dp(a, 40));
        lp.leftMargin = Ui.dp(a, 6);
        f.setLayoutParams(lp);
        Ui.setEnabled(f, enabled);
        if (!enabled) f.setAlpha(0.25f);
        return f;
    }

    private static String joinNonEmpty(String a, String b) {
        List<String> parts = new ArrayList<>();
        if (a != null && !a.trim().isEmpty()) parts.add(a.trim());
        if (b != null && !b.trim().isEmpty()) parts.add(b.trim());
        return TextUtils.join(" · ", parts);
    }

    /** "¿Quitar a X?" then deleteContacts; then runs afterOrNull (e.g. closes the editor). */
    private static void confirmDelete(MainActivity a, String id, String name, Runnable afterOrNull) {
        String who = name == null || name.trim().isEmpty() ? "este contacto" : name.trim();
        Ui.confirm(a, "¿Quitar a " + who + "?", "Dejará de salir en su móvil.", "Quitar", () -> {
            a.store().deleteContacts(Collections.singletonList(id));
            if (afterOrNull != null) afterOrNull.run();
        });
    }

    // ==========================================================================================
    // Editor sheet

    /** Called when the activity goes away: closes an open editor and frees its guard. */
    static void closeEditor() {
        Ui.Sheet sheet = openEditor;
        openEditor = null;
        if (sheet != null) {
            try {
                sheet.dialog.dismiss();
            } catch (RuntimeException ignored) {
                // the window is already gone
            }
        }
    }

    private static void openEditor(MainActivity a, Models.Contact contact, boolean isNew) {
        if (openEditor != null && openEditor.dialog.isShowing()) return;
        FamilyStore store = a.store();
        Ui.Sheet sheet = new Ui.Sheet(a, isNew ? "Nuevo contacto" : "Editar contacto", "Guardar");
        openEditor = sheet;
        sheet.dialog.setOnDismissListener(d -> { if (openEditor == sheet) openEditor = null; });
        LinearLayout body = sheet.body();
        final Bitmap[] picked = {null};

        // Face photo
        FrameLayout avatarHolder = new FrameLayout(a);
        avatarHolder.setContentDescription("Elegir foto de la cara");
        avatarHolder.setClickable(true);
        avatarHolder.setFocusable(true);
        LinearLayout avatarRow = Ui.vertical(a);
        avatarRow.setGravity(Gravity.CENTER_HORIZONTAL);
        avatarRow.addView(avatarHolder, new LinearLayout.LayoutParams(Ui.dp(a, 112), Ui.dp(a, 112)));
        TextView pickLabel = Ui.text(a, "Elegir foto de la cara", 15, Ui.ACCENT, true);
        pickLabel.setPadding(Ui.dp(a, 12), Ui.dp(a, 6), Ui.dp(a, 12), Ui.dp(a, 6));
        pickLabel.setBackground(Ui.pressable(Color.TRANSPARENT, Ui.dp(a, 8)));
        pickLabel.setClickable(true);
        pickLabel.setFocusable(true);
        LinearLayout.LayoutParams plp = Ui.wrap();
        plp.topMargin = Ui.dp(a, 4);
        avatarRow.addView(pickLabel, plp);
        LinearLayout.LayoutParams arlp = Ui.matchWrap();
        arlp.bottomMargin = Ui.dp(a, 16);
        body.addView(avatarRow, arlp);

        // Name, phone, relation
        LinearLayout fields = Ui.card(a, 0);
        EditText nameField = Ui.textField(a, "Nombre que verá (p. ej. Carmen)", contact.name,
                InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PERSON_NAME | InputType.TYPE_TEXT_FLAG_CAP_WORDS);
        fields.addView(nameField);
        fields.addView(Ui.divider(a, 16));
        EditText phoneField = Ui.textField(a, "Teléfono", contact.phone, InputType.TYPE_CLASS_PHONE);
        fields.addView(phoneField);
        fields.addView(Ui.divider(a, 16));
        EditText relationField = Ui.textField(a, "Parentesco", contact.relation, 0);
        fields.addView(relationField);
        HorizontalScrollView chipScroll = new HorizontalScrollView(a);
        chipScroll.setHorizontalScrollBarEnabled(false);
        chipScroll.setClipToPadding(false);
        chipScroll.setPadding(Ui.dp(a, 16), 0, Ui.dp(a, 8), Ui.dp(a, 14));
        LinearLayout chips = Ui.row(a);
        List<TextView> chipViews = new ArrayList<>();
        for (String rel : RELATIONS) {
            TextView chip = Ui.chip(a, rel, rel.equals(contact.relation.trim()), v -> {
                relationField.setText(rel);
                relationField.setSelection(relationField.getText().length());
            });
            chip.setTextSize(android.util.TypedValue.COMPLEX_UNIT_SP, 13);
            LinearLayout.LayoutParams clp = Ui.wrap();
            clp.rightMargin = Ui.dp(a, 8);
            chips.addView(chip, clp);
            chipViews.add(chip);
        }
        chipScroll.addView(chips);
        fields.addView(chipScroll, Ui.matchWrap());
        body.addView(fields);

        // Auto-answer
        LinearLayout answerCard = Ui.card(a, 0);
        answerCard.addView(Ui.switchRow(a, R.drawable.ic_speaker, Ui.CALL_GREEN, "Descolgar solo", null,
                contact.autoAnswer, (b, on) -> contact.autoAnswer = on));
        LinearLayout.LayoutParams aclp = Ui.matchWrap();
        aclp.bottomMargin = 0;
        body.addView(answerCard, aclp);
        body.addView(Ui.footer(a, "Cuando llame esta persona, su móvil lo anuncia en voz alta y descuelga a los 4 segundos en manos libres. Ideal para hijos y nietos."));
        body.addView(Ui.vspace(a, 20));

        // Photo note (only when there is a photo)
        LinearLayout photoCard = Ui.card(a);
        LinearLayout photoRow = Ui.row(a);
        photoRow.setGravity(Gravity.TOP);
        ImageView info = Ui.icon(a, R.drawable.ic_info, Ui.TEXT_SECONDARY, 18);
        LinearLayout.LayoutParams ilp = new LinearLayout.LayoutParams(Ui.dp(a, 18), Ui.dp(a, 18));
        ilp.rightMargin = Ui.dp(a, 10);
        ilp.topMargin = Ui.dp(a, 1);
        photoRow.addView(info, ilp);
        TextView photoNote = Ui.caption(a, "");
        photoRow.addView(photoNote, Ui.weight1());
        photoCard.addView(photoRow, Ui.matchWrap());
        body.addView(photoCard);

        // Delete (existing contacts)
        if (!isNew) {
            body.addView(Ui.vspace(a, 8));
            body.addView(Ui.destructiveRow(a, "Quitar contacto",
                    v -> confirmDelete(a, contact.id, contact.name, sheet::dismiss)));
        }

        Runnable refresh = () -> {
            // Avatar: picked photo, else saved photo, else the phone's art, else initials.
            avatarHolder.removeAllViews();
            Bitmap img = picked[0] != null ? picked[0] : store.contactPhoto(contact);
            if (img == null) img = ArtImages.get(a, ArtImages.avatarResFor(contact.name));
            String shownName = contact.name.trim().isEmpty() ? "?" : contact.name;
            View av = Ui.avatar(a, shownName, Ui.NIGHT, img, 104);
            avatarHolder.addView(av, new FrameLayout.LayoutParams(Ui.dp(a, 104), Ui.dp(a, 104), Gravity.CENTER));
            FrameLayout cam = new FrameLayout(a);
            GradientDrawable camBg = new GradientDrawable();
            camBg.setShape(GradientDrawable.OVAL);
            camBg.setColor(Ui.ACCENT);
            camBg.setStroke(Ui.dp(a, 2.5f), Color.WHITE);
            cam.setBackground(camBg);
            cam.addView(Ui.icon(a, R.drawable.ic_add, Ui.ON_ACCENT, 18),
                    new FrameLayout.LayoutParams(Ui.dp(a, 18), Ui.dp(a, 18), Gravity.CENTER));
            avatarHolder.addView(cam, new FrameLayout.LayoutParams(Ui.dp(a, 34), Ui.dp(a, 34), Gravity.BOTTOM | Gravity.END));

            // Relation chips follow the field.
            String rel = contact.relation.trim();
            for (TextView chip : chipViews) {
                boolean sel = chip.getText().toString().equals(rel);
                chip.setTextColor(sel ? Color.WHITE : Ui.TEXT);
                chip.setBackground(Ui.pressable(sel ? Ui.ACCENT : Ui.FILL, Ui.dp(a, 16)));
            }

            // Photo note
            boolean hasPhoto = picked[0] != null || contact.hasPhoto;
            photoCard.setVisibility(hasPhoto ? View.VISIBLE : View.GONE);
            // La foto sí se sube al bucket privado y su móvil la descarga (mejora G);
            // el texto anterior decía lo contrario y confundía a la familia.
            photoNote.setText(ArtImages.avatarResFor(contact.name) != 0
                    ? "La foto se guarda en este móvil y se envía a su móvil por la nube. Si la nube falla, verá su dibujo."
                    : "La foto se guarda en este móvil y se envía a su móvil por la nube. Si la nube falla, verá las iniciales.");

            sheet.setConfirmEnabled(!contact.name.trim().isEmpty() && !contact.phone.trim().isEmpty());
        };

        nameField.addTextChangedListener(watcher(s -> { contact.name = s; refresh.run(); }));
        phoneField.addTextChangedListener(watcher(s -> { contact.phone = s; refresh.run(); }));
        relationField.addTextChangedListener(watcher(s -> { contact.relation = s; refresh.run(); }));

        View.OnClickListener pick = v -> a.pickImage(img -> {
            if (!sheet.dialog.isShowing() || img == null) return;
            picked[0] = img;
            refresh.run();
        });
        avatarHolder.setOnClickListener(pick);
        pickLabel.setOnClickListener(pick);

        sheet.setOnConfirm(() -> {
            String name = contact.name.trim();
            String phone = contact.phone.trim();
            if (name.isEmpty() || phone.isEmpty()) return;
            contact.name = name;
            contact.phone = phone;
            contact.relation = contact.relation.trim();
            store.saveContact(contact, picked[0]);
            sheet.dismiss();
        });

        refresh.run();
        if (isNew && sheet.dialog.getWindow() != null) {
            sheet.dialog.getWindow().setSoftInputMode(android.view.WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE
                    | android.view.WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
            nameField.requestFocus();
        }
        sheet.show();
    }

    private interface TextSink {
        void accept(String s);
    }

    private static TextWatcher watcher(TextSink sink) {
        return new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {}
            @Override public void afterTextChanged(Editable s) { sink.accept(s.toString()); }
        };
    }
}
