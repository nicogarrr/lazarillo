package org.lazarillo.os;

import android.app.Activity;
import android.app.ActivityManager;
import android.app.KeyguardManager;
import android.content.ActivityNotFoundException;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Insets;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.telecom.TelecomManager;
import android.text.TextUtils;
import android.util.Log;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.HapticFeedbackConstants;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.window.OnBackInvokedDispatcher;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.List;
import java.util.Locale;

/**
 * Ultra-simple, 100% FIXED (ZERO SCROLL) Home Screen for grandparents born in the 1940s:
 * - Clean night band (Clock + Date + Battery)
 * - Fasting Lab Alert banner ONLY on days with a scheduled blood test (hidden otherwise)
 * - Direct 3-face row [1] [2] [3] for 1-tap calling to closest family
 * - huge fixed tiles (Teléfono, Fotos, Cámara y Lupa, Radio, WhatsApp / Banco)
 */
public class HomeActivity extends Activity {
    static final String EXTRA_SPLASH = "lazarillo_splash";
    private static final String TAG = "LazarilloOS";
    private static final long FAMILY_HOLD_MS = 4000L;
    private static final long MESSAGE_MS = 4500L;

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable openFamily = this::openFamily;
    private final Runnable hideMessage = () -> this.message.setVisibility(View.GONE);
    private final Runnable ensureLocked = this::syncKioskLockState;

    private FrameLayout root;
    private LinearLayout mainColumn;
    private LinearLayout dynamicArea;
    private Header header;
    private TextView maintenanceBanner;
    private TextView fastingBanner;
    private LinearLayout noticeBanner;
    private TextView noticeTitle;
    private TextView noticeAction;
    private LinearLayout agendaBanner;
    private TextView agendaTitle;
    private TextView agendaAction;
    private TextView message;
    private View splash;
    private long lastLaunchAt;
    /** Página de accesos visible (AbueloOS 3.4); 0 = la de siempre. */
    private int homePage = 0;
    private final Runnable backToFirstPage = () -> {
        if (homePage > 0) { homePage = 0; rebuildContent(); }
    };
    /** Ficha armada esperando el segundo toque (confirm_tap del perfil), null si ninguna. */
    private String pendingConfirmTileKey;
    private long pendingConfirmAt;
    /** Ventana del segundo toque de confirmación. */
    private static final long CONFIRM_TAP_WINDOW_MS = 5_000L;

    private final BroadcastReceiver systemEvents = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            if (Intent.ACTION_BATTERY_CHANGED.equals(intent.getAction())) {
                header.refreshBattery(intent);
            } else if (FamilySyncClient.ACTION_SYNCED.equals(intent.getAction())
                    || NoticeCenter.ACTION_NOTICES_CHANGED.equals(intent.getAction())) {
                // Redraw only when the family changed something she sees, so the buttons
                // never jump under her finger on an ordinary 3-minute sync.
                if (!contentKey().equals(shownContentKey)) rebuildContent();
            } else {
                header.refreshClock();
            }
        }
    };

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        LazarilloCoreService.start(this);

        root = new FrameLayout(this);
        root.setBackgroundColor(getColor(R.color.page));

        mainColumn = new LinearLayout(this);
        mainColumn.setOrientation(LinearLayout.VERTICAL);

        header = new Header(this,
                () -> handler.postDelayed(openFamily, FAMILY_HOLD_MS),
                () -> handler.removeCallbacks(openFamily));
        mainColumn.addView(header.view, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        maintenanceBanner = buildMaintenanceBanner();
        mainColumn.addView(maintenanceBanner, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        fastingBanner = buildFastingBanner();
        mainColumn.addView(fastingBanner, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        noticeBanner = buildNoticeBanner();
        mainColumn.addView(noticeBanner, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        agendaBanner = buildAgendaBanner();
        mainColumn.addView(agendaBanner, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        dynamicArea = new LinearLayout(this);
        dynamicArea.setOrientation(LinearLayout.VERTICAL);
        mainColumn.addView(dynamicArea, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        root.addView(mainColumn, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));

        message = buildMessage();
        root.addView(message);
        setContentView(root);

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            root.setOnApplyWindowInsetsListener(this::applyInsets);
            WindowInsetsController bars = getWindow().getInsetsController();
            if (bars != null) {
                bars.setSystemBarsAppearance(WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS,
                        WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                                | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS);
            }
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    OnBackInvokedDispatcher.PRIORITY_DEFAULT, () -> { });
        }

        if (getIntent() != null && getIntent().getBooleanExtra(EXTRA_SPLASH, false)) {
            maybeShowSplash();
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        syncKioskLockState();
        handler.postDelayed(ensureLocked, 450L);
        rebuildContent();
        IntentFilter f = new IntentFilter();
        f.addAction(Intent.ACTION_TIME_TICK);
        f.addAction(Intent.ACTION_TIME_CHANGED);
        f.addAction(Intent.ACTION_TIMEZONE_CHANGED);
        f.addAction(Intent.ACTION_BATTERY_CHANGED);
        f.addAction(FamilySyncClient.ACTION_SYNCED);
        f.addAction(NoticeCenter.ACTION_NOTICES_CHANGED);
        Intent batt = (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU)
                ? registerReceiver(systemEvents, f, Context.RECEIVER_NOT_EXPORTED)
                : registerReceiver(systemEvents, f);
        header.refreshBattery(batt);
        header.refreshClock();
        // Videollamadas (flag apagado por defecto): ensure() no hace nada si están apagadas.
        CallBell.front = new java.lang.ref.WeakReference<>(this);
        CallBell.ensure(this);
        // Sin temporizador propio: el sync de 3 min de LazarilloCoreService ya
        // trae los cambios y ACTION_SYNCED redibuja solo si cambió el contenido.
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) {
            syncKioskLockState();
        }
    }

    @Override
    protected void onPause() {
        super.onPause();
        try {
            unregisterReceiver(systemEvents);
        } catch (RuntimeException ignored) {}
        handler.removeCallbacks(openFamily);
        handler.removeCallbacks(ensureLocked);
        if (CallBell.front.get() == this) CallBell.front.clear();
        handler.removeCallbacks(backToFirstPage);
    }

    private TextView buildMaintenanceBanner() {
        TextView b = Ui.text(this, "🔧 MODO FAMILIAR ABIERTO · TOCAR AQUÍ PARA BLINDAR",
                17, R.color.on_green, Ui.WEIGHT_HEAVY);
        int p = Ui.dp(this, 10);
        b.setPadding(p, p, p, p);
        b.setGravity(Gravity.CENTER);
        b.setVisibility(View.GONE);
        Ui.styleColoredCard(b, R.color.call_green, R.color.call_green_dark, 0f, () -> {
            LazarilloDeviceAdminReceiver.setFamilyMaintenanceMode(this, false);
            syncKioskLockState();
            showMessage("🔒 Modo mayor activo para " + LazarilloStore.elderName(this));
        });
        return b;
    }

    private void syncKioskLockState() {
        KeyguardManager km = getSystemService(KeyguardManager.class);
        if (LazarilloStore.isMaintenanceModeActive(this) && km != null && km.isKeyguardLocked()) {
            // If screen locked while maintenance was open, auto-relock so elder never hits PIN screen.
            LazarilloStore.setMaintenanceMinutes(this, 0);
        }
        LazarilloDeviceAdminReceiver.enforceKioskShield(this);
        boolean maintenance = LazarilloStore.isMaintenanceModeActive(this);
        boolean isOwner = LazarilloDeviceAdminReceiver.isDeviceOwner(this);
        if (maintenanceBanner != null) {
            maintenanceBanner.setVisibility(isOwner && maintenance ? View.VISIBLE : View.GONE);
        }
        if (!isOwner) return;
        ActivityManager am = (ActivityManager) getSystemService(Context.ACTIVITY_SERVICE);
        int state = am == null ? ActivityManager.LOCK_TASK_MODE_NONE : am.getLockTaskModeState();
        if (maintenance) {
            if (state != ActivityManager.LOCK_TASK_MODE_NONE) {
                try {
                    stopLockTask();
                } catch (RuntimeException ignored) {}
            }
        } else {
            if (state == ActivityManager.LOCK_TASK_MODE_NONE) {
                try {
                    startLockTask();
                } catch (RuntimeException e) {
                    Log.w(TAG, "startLockTask deferred", e);
                }
            }
        }
    }

    private TextView buildFastingBanner() {
        TextView b = Ui.text(this, "", 20, R.color.warn_ink, Ui.WEIGHT_HEAVY);
        b.setBackgroundColor(getColor(R.color.warn_bg));
        int p = Ui.dp(this, 12);
        b.setPadding(p, p, p, p);
        b.setGravity(Gravity.CENTER);
        b.setVisibility(View.GONE);
        return b;
    }

    private String shownContentKey = "";

    /** Everything the home screen draws from settings: contacts, buttons and reminders. */
    private String contentKey() {
        StringBuilder k = new StringBuilder();
        for (LazarilloStore.ContactItem it : LazarilloStore.contacts(this)) {
            k.append(it.id).append('|').append(it.name).append('|').append(it.phone)
                    .append('|').append(it.photoPath).append('|').append(it.speedDial).append(';');
        }
        for (Tile t : Tile.homeTiles(this)) k.append(t.key).append(',');
        // Pictogramas/minúsculas (AbueloOS 3.4): encenderlo la familia redibuja Inicio.
        k.append(LazarilloStore.plainLabelsEnabled(this));
        for (LazarilloStore.ReminderItem r : LazarilloStore.reminders(this)) {
            k.append(r.id).append(r.timeHm).append(r.fastingAlert).append(r.confirmedDate).append(';');
        }
        // Perfil de simplificación + overrides: un cambio de la familia redibuja la pantalla.
        k.append(LazarilloStore.profile(this)).append('|')
                .append(LazarilloStore.profileOverrides(this).toString());
        k.append(NoticeCenter.summaryKey(this));
        k.append(AgendaStore.contentKey(this));
        return k.toString();
    }

    private void rebuildContent() {
        shownContentKey = contentKey();
        dynamicArea.removeAllViews();
        header.refreshClock(); // the next wake-up alarm may have changed
        refreshFastingBanner();
        refreshNoticeBanner();
        refreshAgendaBanner();

        // 1. Top 3 Speed-Dial Family Faces Row ([1] [2] [3] Raku-Raku direct keys)
        List<LazarilloStore.ContactItem> contacts = LazarilloStore.contacts(this);
        LinearLayout facesRow = new LinearLayout(this);
        facesRow.setOrientation(LinearLayout.HORIZONTAL);
        int gap = Ui.dp(this, 6);
        int count = Math.min(3, contacts.size());
        for (int i = 0; i < count; i++) {
            final LazarilloStore.ContactItem contact = contacts.get(i);
            final int slotNumber = i + 1;
            LinearLayout card = buildSpeedDialCard(contact, slotNumber);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                    0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
            lp.setMargins(gap, gap, gap, gap);
            facesRow.addView(card, lp);
        }
        dynamicArea.addView(facesRow, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        // 2. Fixed Main Tiles Grid (Zero Scroll, fills screen evenly). Las columnas y el
        // tamaño de letra dependen del perfil de simplificación (diseño v2.5): Esencial 1,
        // Medio 2, Avanzado 3.
        int columns = LazarilloStore.profileConfig(this).columns;
        LinearLayout grid = new LinearLayout(this);
        grid.setOrientation(LinearLayout.VERTICAL);
        // Más páginas de accesos (AbueloOS 3.4) solo si no caben en una:
        // MÁS COSAS avanza, VOLVER regresa y AYUDA va en cada página.
        List<List<Tile>> pages = Tile.pages(Tile.homeTiles(this), columns);
        if (homePage >= pages.size()) homePage = 0;
        List<Tile> tiles = pages.get(homePage);
        handler.removeCallbacks(backToFirstPage);
        if (homePage > 0) handler.postDelayed(backToFirstPage, 60_000L);
        LinearLayout row = null;
        for (int i = 0; i < tiles.size(); i++) {
            if (i % columns == 0) {
                row = new LinearLayout(this);
                row.setOrientation(LinearLayout.HORIZONTAL);
                grid.addView(row, new LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));
            }
            Tile tile = tiles.get(i);
            TileView tv = new TileView(this, tile, () -> launchTile(tile));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                    0, LinearLayout.LayoutParams.MATCH_PARENT, 1f);
            lp.setMargins(gap, gap, gap, gap);
            row.addView(tv, lp);
        }
        if (row != null && tiles.size() % columns != 0) {
            // Fila incompleta: medios huecos a los lados centran la ficha (AYUDA) sin
            // cambiar su tamaño (mejora 1b: siempre visible, no dominante). Un hueco
            // solo a la derecha dejaba un rincón vacío feo en la rejilla.
            int missing = columns - (tiles.size() % columns);
            float half = missing / 2f;
            View lead = new View(this);
            LinearLayout.LayoutParams llp = new LinearLayout.LayoutParams(
                    0, LinearLayout.LayoutParams.MATCH_PARENT, half);
            llp.setMargins(gap, gap, gap, gap);
            row.addView(lead, 0, llp);
            View trail = new View(this);
            LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(
                    0, LinearLayout.LayoutParams.MATCH_PARENT, missing - half);
            tlp.setMargins(gap, gap, gap, gap);
            row.addView(trail, tlp);
        }
        dynamicArea.addView(grid, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));
    }

    private LinearLayout buildSpeedDialCard(LazarilloStore.ContactItem c, int num) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER);
        int pad = Ui.dp(this, 8);
        box.setPadding(pad, pad, pad, pad);

        ImageView avatar = new ImageView(this);
        avatar.setImageDrawable(Ui.avatarDrawableForName(this, c.name, c.photoPath, c.initials(), c.colorHex, 66));
        box.addView(avatar, new LinearLayout.LayoutParams(Ui.dp(this, 66), Ui.dp(this, 66)));

        String shortName = c.name == null ? "" : c.name.trim();
        shortName = shortName.replaceFirst("(?i)^(hija|hijo|nieto|nieta|mayor|mayora|tío|tía)\\s+", "");
        TextView label = Ui.text(this, num + " · " + shortName, 20, R.color.ink, Ui.WEIGHT_HEAVY);
        label.setMaxLines(1);
        label.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        tlp.topMargin = Ui.dp(this, 4);
        box.addView(label, tlp);

        Ui.stylePhysicalKey(box, getColor(R.color.card), c.colorHex, 22f, () -> {
            if (c.phone == null || c.phone.trim().isEmpty()) {
                startActivity(new Intent(this, DialerActivity.class));
            } else {
                TelecomHelper.placeDirectCall(this, c.phone);
            }
        });
        return box;
    }

    private void refreshFastingBanner() {
        String today = new SimpleDateFormat("yyyy-MM-dd", Locale.US).format(new Date());
        for (LazarilloStore.ReminderItem r : LazarilloStore.reminders(this)) {
            if (r.fastingAlert && !today.equals(r.confirmedDate)) {
                fastingBanner.setText("⚠️ HOY NO DESAYUNES · ANALÍTICA (" + r.timeHm + ")");
                fastingBanner.setVisibility(View.VISIBLE);
                Ui.styleColoredCard(fastingBanner, R.color.warn_bg, R.color.warn_border, 0f, () -> {
                    Intent i = new Intent(this, ReminderActivity.class)
                            .putExtra(MedicationAlarmReceiver.EXTRA_REMINDER_ID, r.id);
                    startActivity(i);
                });
                return;
            }
        }
        fastingBanner.setVisibility(View.GONE);
    }

    private LinearLayout buildNoticeBanner() {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setGravity(Gravity.CENTER);
        int hp = Ui.dp(this, 14);
        int vp = Ui.dp(this, 10);
        card.setPadding(hp, vp, hp, Ui.dp(this, 13));
        noticeTitle = Ui.text(this, "", 20, R.color.ink, Ui.WEIGHT_HEAVY);
        noticeTitle.setGravity(Gravity.CENTER);
        noticeTitle.setMaxLines(1);
        noticeTitle.setEllipsize(TextUtils.TruncateAt.END);
        noticeTitle.setAutoSizeTextTypeUniformWithConfiguration(14, 20, 1, TypedValue.COMPLEX_UNIT_SP);
        noticeAction = Ui.text(this, "", 17, R.color.danger_dark, Ui.WEIGHT_HEAVY);
        noticeAction.setGravity(Gravity.CENTER);
        noticeAction.setMaxLines(1);
        noticeAction.setEllipsize(TextUtils.TruncateAt.END);
        card.addView(noticeTitle);
        card.addView(noticeAction);
        card.setVisibility(View.GONE);
        return card;
    }

    private void refreshNoticeBanner() {
        if (noticeBanner == null) return;
        List<NoticeCenter.NoticeItem> pending = NoticeCenter.pendingNotices(this);
        if (pending.isEmpty()) {
            noticeBanner.setVisibility(View.GONE);
            return;
        }
        NoticeCenter.NoticeItem top = pending.get(0);
        String more = pending.size() > 1 ? (" · +" + (pending.size() - 1) + " MÁS") : "";
        LinearLayout.LayoutParams lp = (LinearLayout.LayoutParams) noticeBanner.getLayoutParams();
        int m = Ui.dp(this, 10);
        lp.setMargins(m, Ui.dp(this, 8), m, Ui.dp(this, 2));
        noticeBanner.setLayoutParams(lp);

        if (top.isMissedCall()) {
            String countTag = top.count > 1 ? (" (" + top.count + ")") : (" (" + top.timeHm() + ")");
            noticeTitle.setText("📞 LLAMADA PERDIDA: " + NoticeCenter.senderLabel(this, top).toUpperCase() + countTag);
            noticeAction.setText("TOCA AQUÍ PARA LLAMAR O QUITAR" + more);
            noticeAction.setTextColor(getColor(R.color.danger_dark));
            Ui.styleColoredCard(noticeBanner, R.color.danger_bg, R.color.danger, 18f,
                    () -> startActivity(new Intent(this, NoticeActivity.class)));
        } else {
            noticeTitle.setText("✉️ MENSAJE DE: " + NoticeCenter.senderLabel(this, top).toUpperCase() + " (" + top.timeHm() + ")");
            noticeAction.setText("TOCA AQUÍ PARA ESCUCHARLO" + more);
            noticeAction.setTextColor(getColor(R.color.photos_blue_dark));
            Ui.styleColoredCard(noticeBanner, R.color.warn_bg, R.color.photos_blue, 18f,
                    () -> startActivity(new Intent(this, NoticeActivity.class)));
        }
        noticeBanner.setVisibility(View.VISIBLE);
    }


    /** Tarjeta de agenda bajo el reloj (docs/AGENDA.md §8); sin flag, no existe. */
    private LinearLayout buildAgendaBanner() {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setGravity(Gravity.CENTER);
        int hp = Ui.dp(this, 14);
        int vp = Ui.dp(this, 10);
        card.setPadding(hp, vp, hp, Ui.dp(this, 13));
        agendaTitle = Ui.text(this, "", 20, R.color.ink, Ui.WEIGHT_HEAVY);
        agendaTitle.setGravity(Gravity.CENTER);
        agendaTitle.setMaxLines(1);
        agendaTitle.setEllipsize(TextUtils.TruncateAt.END);
        agendaTitle.setAutoSizeTextTypeUniformWithConfiguration(14, 20, 1, TypedValue.COMPLEX_UNIT_SP);
        agendaAction = Ui.text(this, "", 17, R.color.photos_blue_dark, Ui.WEIGHT_HEAVY);
        agendaAction.setGravity(Gravity.CENTER);
        agendaAction.setMaxLines(1);
        agendaAction.setEllipsize(TextUtils.TruncateAt.END);
        card.addView(agendaTitle);
        card.addView(agendaAction);
        card.setVisibility(View.GONE);
        return card;
    }

    private void refreshAgendaBanner() {
        if (agendaBanner == null) return;
        if (!AgendaStore.enabled(this)) {
            agendaBanner.setVisibility(View.GONE);
            return;
        }
        java.time.LocalDateTime now = java.time.LocalDateTime.now();
        java.util.List<AgendaRules.NoticeWindow> upcoming =
                AgendaRules.upcomingTodayTomorrow(AgendaStore.events(this), now);
        // Confirmada ya: su tarjeta deja de pedir atención.
        upcoming.removeIf(w -> w.isDue(now)
                && AgendaStore.ackState(this, w.ackKey()).confirmed());
        if (upcoming.isEmpty()) {
            agendaBanner.setVisibility(View.GONE);
            return;
        }
        AgendaRules.NoticeWindow top = upcoming.get(0);
        String more = upcoming.size() > 1 ? (" \u00b7 +" + (upcoming.size() - 1) + " M\u00c1S") : "";
        LinearLayout.LayoutParams lp = (LinearLayout.LayoutParams) agendaBanner.getLayoutParams();
        int m = Ui.dp(this, 10);
        lp.setMargins(m, Ui.dp(this, 8), m, Ui.dp(this, 2));
        agendaBanner.setLayoutParams(lp);
        agendaTitle.setText("\uD83D\uDCC5 " + AgendaRules.cardWhenLabel(top, now.toLocalDate())
                + ": " + top.event.title.toUpperCase());
        agendaAction.setText("TOCA AQU\u00cd PARA VER TU AGENDA" + more);
        Ui.styleColoredCard(agendaBanner, R.color.call_green_bg, R.color.call_green, 18f,
                () -> startActivity(new Intent(this, AgendaActivity.class)));
        agendaBanner.setVisibility(View.VISIBLE);
    }

    private void launchTile(Tile tile) {
        long now = SystemClock.elapsedRealtime();
        if (now - lastLaunchAt < LazarilloStore.profileConfig(this).launchDebounceMs) return;

        // Navegación entre páginas de accesos: no abre ninguna app.
        if ("more_page".equals(tile.key)) {
            lastLaunchAt = now;
            homePage++;
            rebuildContent();
            return;
        }
        if ("back_page".equals(tile.key)) {
            lastLaunchAt = now;
            homePage = 0;
            rebuildContent();
            return;
        }

        // AYUDA tile (mejora 5): 30 s de confirmación en pantalla y, si el
        // mayor no cancela, el AlertEngine escala por niveles (familia 1/2/3;
        // 112 solo si se configura, nunca por defecto).
        if ("sos".equals(tile.key)) {
            startActivity(new Intent(this, SosActivity.class));
            return;
        }

        // Teleasistencia (E): la ficha llama al número que la familia guardó.
        if ("teleasistencia".equals(tile.key)) {
            String numero = LazarilloStore.teleasistenciaNumero(this);
            if (!numero.isEmpty()) TelecomHelper.placeDirectCall(this, numero);
            return;
        }

        // Anti-estafa en llamada (antes Anti-Vishing solo para el banco, 9-dic-2026):
        // con una llamada activa NO se abre ninguna app externa. La pauta típica de
        // la estafa guiada es "abra su banco / su app mientras hablamos". Las
        // pantallas internas del kiosk (Llamar, Avisos, Recordatorios, Familia)
        // siguen disponibles; AYUDA ya salió arriba y NUNCA se bloquea.
        // El intento queda registrado para la familia (escudo anti-estafa).
        if (tile.internalActivity == null && isPhoneInCall()) {
            showMessage(getString(R.string.vishing_block));
            VoiceSpeaker.speak(this, getString(R.string.vishing_block));
            ScamShieldCore.reportar(this, ScamShieldCore.T_APP);
            return;
        }

        String label = getString(tile.labelRes);

        // Segundo toque de confirmación (perfil/overrides confirm_tap; apagado por defecto,
        // 9 dic 2026): va ENCIMA del antirrebote. El primer toque arma la ficha y lo dice en
        // voz alta; solo el segundo toque dentro de la ventana abre la app. AYUDA/SOS nunca
        // pasa por aquí: tiene su propia confirmación de 30 s (mejora 5).
        if (LazarilloStore.profileConfig(this).confirmTap
                && !(tile.key.equals(pendingConfirmTileKey)
                        && now - pendingConfirmAt < CONFIRM_TAP_WINDOW_MS)) {
            pendingConfirmTileKey = tile.key;
            pendingConfirmAt = now;
            String msg = getString(R.string.confirm_open, label);
            showMessage(msg);
            VoiceSpeaker.speak(this, msg);
            return;
        }
        pendingConfirmTileKey = null;
        Intent i = tile.launchIntent(this);
        if (i == null) {
            showMessage(getString(R.string.app_missing, label));
            return;
        }
        lastLaunchAt = now;
        if (tile.internalActivity == null) {
            if ("whatsapp".equals(tile.key) && "home".equals(LazarilloStore.whatsappOpenMode(this))
                    && !ReturnHome.isCallAudioOn(this)) {
                // Always start on the chat list, never inside the chat or settings left open.
                // Not during a WhatsApp call: clearing the task would end it, so it just resumes.
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
            } else {
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED);
            }
        }
        try {
            startActivity(i);
        } catch (ActivityNotFoundException | SecurityException e) {
            Log.w(TAG, "cannot open " + label, e);
            showMessage(getString(R.string.app_missing, label));
        }
    }

    @SuppressWarnings("MissingPermission")
    private boolean isPhoneInCall() {
        try {
            TelecomManager tm = (TelecomManager) getSystemService(Context.TELECOM_SERVICE);
            return tm != null && tm.isInCall();
        } catch (RuntimeException e) {
            return false;
        }
    }

    private WindowInsets applyInsets(View v, WindowInsets insets) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            Insets bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
            header.setTopInset(bars.top);
            int pad = Ui.dp(this, 8);
            dynamicArea.setPadding(pad + bars.left, pad, pad + bars.right, pad + bars.bottom);
            ((FrameLayout.LayoutParams) message.getLayoutParams()).bottomMargin = bars.bottom + Ui.dp(this, 16);
            message.requestLayout();
        }
        return WindowInsets.CONSUMED;
    }

    private TextView buildMessage() {
        TextView m = Ui.text(this, "", 22, R.color.on_message, Ui.WEIGHT_BOLD);
        m.setBackground(Ui.rounded(this, R.color.message_bg, 18));
        int pad = Ui.dp(this, 18);
        m.setPadding(pad, pad, pad, pad);
        m.setGravity(Gravity.CENTER);
        m.setVisibility(View.GONE);
        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM);
        int side = Ui.dp(this, 16);
        lp.setMargins(side, 0, side, side);
        m.setLayoutParams(lp);
        return m;
    }

    private void openFamily() {
        root.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS);
        String pin = LazarilloStore.familyPin(this);
        if (pin.isEmpty()) {
            // A1 (9 dic): sin PIN el panel NO abre. Antes entraba cualquiera
            // que cogiera el móvil (liberar kiosk, tocar configuración). La app
            // Familia todavía no puede escribir este PIN: el primero se pone en
            // el aprovisionado USB (LAZARILLO_FAMILY_PIN), no desde el móvil.
            showMessage("Sin PIN el panel no se abre. Se configura en el aprovisionado por USB (LAZARILLO_FAMILY_PIN).");
            return;
        }
        // A1 (9 dic): el panel técnico pide el PIN de la familia. Antes
        // bastaba una pulsación larga: cualquiera que cogiera el móvil podía
        // liberar el kiosk o tocar la configuración.
        final android.widget.EditText campo = new android.widget.EditText(this);
        campo.setInputType(android.text.InputType.TYPE_CLASS_NUMBER
                | android.text.InputType.TYPE_NUMBER_VARIATION_PASSWORD);
        campo.setContentDescription("PIN del panel técnico");
        int pad = Ui.dp(this, 20);
        campo.setPadding(pad, pad, pad, pad);
        new android.app.AlertDialog.Builder(this)
                .setTitle("Panel técnico")
                .setMessage("Escribe el PIN de la familia.")
                .setView(campo)
                .setPositiveButton("Entrar", (d, w) -> {
                    if (FamilyPinCore.matches(pin, campo.getText().toString())) {
                        startActivity(new Intent(this, FamilyActivity.class));
                    } else {
                        showMessage("PIN incorrecto.");
                    }
                })
                .setNegativeButton("Cancelar", null)
                .show();
    }

    private void showMessage(String text) {
        message.setText(text);
        message.setVisibility(View.VISIBLE);
        handler.removeCallbacks(hideMessage);
        handler.postDelayed(hideMessage, MESSAGE_MS);
    }

    private void maybeShowSplash() {
        if (splash != null) return;
        splash = Splash.build(this, () -> {
            if (splash != null) {
                root.removeView(splash);
                splash = null;
            }
        });
        root.addView(splash, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
    }

    @Override
    public boolean dispatchKeyEvent(android.view.KeyEvent event) {
        return Ui.blockVolumeKeys(this, event) || super.dispatchKeyEvent(event);
    }
}
