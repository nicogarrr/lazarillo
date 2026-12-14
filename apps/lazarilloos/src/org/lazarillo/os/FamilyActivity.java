package org.lazarillo.os;

import android.app.Activity;
import android.app.ActivityManager;
import android.app.KeyguardManager;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.graphics.Insets;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.util.Log;
import android.view.Gravity;
import android.view.WindowInsets;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.text.Collator;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Hidden technician panel ONLY for grandchildren/children (hold right side of Header for 4 seconds).
 * Lets the family see whose phone this is (identity arrives ONLY over USB
 * provisioning), claim Default Dialer role, test post-call reminders,
 * temporarily unlock app installs, set the panel PIN (A1) or release Device Owner.
 */
public class FamilyActivity extends Activity {
    private static final String TAG = "LazarilloFamilyAdmin";

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        render();
    }

    private void lockAndExitForElder() {
        LazarilloDeviceAdminReceiver.setFamilyMaintenanceMode(this, false);
        toast("🔒 Modo mayor activo para " + LazarilloStore.elderName(this));
        Intent home = new Intent(this, HomeActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        startActivity(home);
        finish();
    }

    private void render() {
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(getColor(R.color.page));
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        int pad = Ui.dp(this, 18);
        col.setPadding(pad, Ui.dp(this, 36), pad, Ui.dp(this, 28));
        scroll.addView(col);

        col.addView(Ui.text(this, "Panel técnico " + getString(R.string.brand_name), 26, R.color.ink, Ui.WEIGHT_HEAVY));
        boolean isOwner = LazarilloDeviceAdminReceiver.isDeviceOwner(this);
        boolean maint = LazarilloStore.isMaintenanceModeActive(this);
        String ownerBadge = isOwner
                ? ((maint ? "🔧 Modo Técnico abierto 15 min" : "🔒 Quiosco activo")
                    + " · Perfil: " + LazarilloStore.elderName(this))
                : "⚠️ Modo estándar (sin Device Owner) · Perfil: " + LazarilloStore.elderName(this);
        TextView badge = Ui.text(this, ownerBadge, 17, R.color.accent, Ui.WEIGHT_BOLD);
        badge.setPadding(0, Ui.dp(this, 6), 0, Ui.dp(this, 12));
        col.addView(badge);

        // Estado real de los canales (9 dic 2026): informativo y sin promesas.
        // El SMS depende del rol que Android tenga concedido; la pulsera, de
        // una MAC configurada y permisos BLE; los avisos, de webhook/ntfy.
        addNote(col, SmsRoleStatus.textoHonesto(this));
        addNote(col, "Pulsera: "
                + org.lazarillo.os.band.BandManager.estadoDetallado(this)
                + " (sin hardware real probado; no inventa datos)");
        addNote(col, org.lazarillo.os.alerts.AlertWebhook.estadoTexto(this)
                + " FCM/APNs queda pendiente de credenciales.");

        TextView lockNowBtn = Ui.text(this, "🔒  VOLVER AL INICIO",
                18, R.color.on_green, Ui.WEIGHT_HEAVY);
        int lpad = Ui.dp(this, 16);
        lockNowBtn.setPadding(lpad, lpad, lpad, lpad);
        lockNowBtn.setGravity(Gravity.CENTER);
        Ui.styleColoredCard(lockNowBtn, R.color.call_green, R.color.call_green_dark, 18f, this::lockAndExitForElder);
        LinearLayout.LayoutParams lockLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lockLp.bottomMargin = Ui.dp(this, 16);
        col.addView(lockNowBtn, lockLp);

        // A2 (9 dic): fuera los 4 perfiles de demo (Carmen/Paco/Manolo/Pilar):
        // machacaban el elder_id provisionado por USB y el móvil quedaba
        // sincronizando con la ficha de otra persona. La identidad llega SOLO
        // del provisionado (scripts/connect_cloud.sh); aquí se muestra, no se cambia.
        col.addView(Ui.text(this, "Móvil de: " + LazarilloStore.elderName(this)
                + (LazarilloStore.elderId(this).isEmpty()
                    ? " (sin provisionar: scripts/connect_cloud.sh le da su identidad por USB)"
                    : " · id «" + LazarilloStore.elderId(this) + "»"),
                17, R.color.ink, Ui.WEIGHT_SEMIBOLD));

        // Modular screen toggles & Default Dialer role
        col.addView(sectionHeader("1. Funciones y Permisos Clave:"));
        // Videollamadas familiares (AbueloOS 3.4): apagadas por defecto; aquí se
        // activan y se vincula a cada familiar con su clave personal.
        addBtn(col, "📹 Videollamadas familiares (apagadas por defecto)", () -> Lines.open(this));
        addBtn(col, "📞 Activar LazarilloOS como Teléfono Principal (Pantalla XXL)", () -> {
            Intent req = TelecomHelper.buildDefaultDialerRequestIntent(this);
            if (req != null) {
                startActivityForResult(req, 101);
            } else {
                toast("LazarilloOS ya es la aplicación de Teléfono predeterminada ✓");
            }
        });

        boolean bankOn = LazarilloStore.isTileEnabled(this, "bank", false);
        addBtn(col, (bankOn ? "✅ " : "⬜ ") + "Mostrar botón MI BANCO en inicio", () -> {
            LazarilloStore.setTileEnabled(this, "bank", !bankOn);
            render();
        });

        boolean radioOn = LazarilloStore.isTileEnabled(this, "radio", true);
        addBtn(col, (radioOn ? "✅ " : "⬜ ") + "Mostrar botón RADIO en inicio", () -> {
            LazarilloStore.setTileEnabled(this, "radio", !radioOn);
            render();
        });

        // Pictogramas y accesos opcionales (AbueloOS 3.4): apagados por
        // defecto, también en móviles ya desplegados; solo la familia los
        // enciende aquí, en el panel con PIN.
        boolean plainOn = LazarilloStore.plainLabelsEnabled(this);
        addBtn(col, (plainOn ? "✅ " : "⬜ ")
                + getString(R.string.family_plain_labels), () -> {
            LazarilloStore.setPlainLabelsEnabled(this, !plainOn);
            render();
        });

        boolean youtubeOn = LazarilloStore.youtubeEnabled(this);
        boolean youtubeInstalled = Tile.isInstalled(this, Tile.YOUTUBE);
        addBtn(col, (youtubeOn ? "✅ " : "⬜ ")
                + getString(R.string.family_toggle_youtube)
                + (youtubeInstalled ? "" : " (YouTube no está instalado)"), () -> {
            LazarilloStore.setYoutubeEnabled(this, !youtubeOn);
            render();
        });

        boolean mapsOn = LazarilloStore.isTileEnabled(this, "maps", false);
        addBtn(col, (mapsOn ? "✅ " : "⬜ ")
                + getString(R.string.family_toggle_maps), () -> {
            LazarilloStore.setTileEnabled(this, "maps", !mapsOn);
            render();
        });

        // INTERNET (AbueloOS v0.3.0): apagado por defecto; solo la familia lo
        // enciende aquí (panel con PIN), con explicación antes de confirmar.
        boolean internetOn = LazarilloStore.internetEnabled(this);
        addBtn(col, (internetOn ? "✅ " : "⬜ ") + "INTERNET en inicio (navegador protegido)", () -> {
            if (internetOn) {
                LazarilloStore.setInternetEnabled(this, false);
                InternetActivity.clearWebData();
                toast("INTERNET apagado y datos web borrados.");
                render();
                return;
            }
            new android.app.AlertDialog.Builder(this)
                    .setTitle("¿Encender INTERNET?")
                    .setMessage("Aparecerá el botón INTERNET en inicio: búsqueda por texto con "
                            + "bloqueo de anuncios/rastreo, antibanco falso y banco cerrado "
                            + "durante una llamada y 2 minutos después. Opcional: modo lista "
                            + "blanca para que solo se abran las páginas que apuntes aquí. "
                            + "No será el navegador por defecto del móvil.")
                    .setPositiveButton("Encender", (d, w) -> {
                        LazarilloStore.setInternetEnabled(this, true);
                        toast("INTERNET encendido.");
                        render();
                    })
                    .setNegativeButton("Cancelar", null)
                    .show();
        });
        if (internetOn) {
            boolean allowlistOn = LazarilloStore.webAllowlistMode(this);
            addBtn(col, (allowlistOn ? "✅ " : "⬜ ")
                    + "Modo lista blanca (solo páginas apuntadas)", () -> {
                LazarilloStore.setWebAllowlistMode(this, !allowlistOn);
                render();
            });
            addBtn(col, "📋 Páginas de la lista blanca ("
                    + LazarilloStore.webAllowlist(this).size() + ")", () -> {
                final android.widget.EditText campo = new android.widget.EditText(this);
                campo.setText(WebAllowlist.join(LazarilloStore.webAllowlist(this)));
                campo.setHint("una página por línea, p. ej. rtve.es");
                campo.setContentDescription("Páginas de la lista blanca, una por línea");
                new android.app.AlertDialog.Builder(this)
                        .setTitle("Lista blanca de INTERNET")
                        .setMessage("Un dominio por línea (máx. " + WebAllowlist.MAX_ENTRIES
                                + "). Un dominio que parezca un banco falso se rechaza. "
                                + "El banco oficial puede apuntarse, pero en llamada sigue cerrado.")
                        .setView(campo)
                        .setPositiveButton("Guardar", (d, w) -> {
                            java.util.Set<String> parsed =
                                    WebAllowlist.parse(campo.getText().toString());
                            if (parsed == null) {
                                toast("Alguna página no es válida o parece un banco falso: no se ha guardado nada.");
                                return;
                            }
                            LazarilloStore.setWebAllowlist(this, parsed);
                            toast("Lista blanca guardada (" + parsed.size() + ").");
                            render();
                        })
                        .setNegativeButton("Cancelar", null)
                        .show();
            });
            java.util.Map<WebBlockLog.Category, Integer> blocks = WebBlockLog.counts(
                    LazarilloStore.webBlockLog(this), System.currentTimeMillis(), 30);
            int totalBlocks = 0;
            for (int n : blocks.values()) totalBlocks += n;
            addNote(col, "Bloqueos de INTERNET (30 días, solo en este móvil, sin páginas ni "
                    + "búsquedas): " + totalBlocks
                    + (blocks.isEmpty() ? "" : " · " + blocks));
            if (totalBlocks > 0) {
                addBtn(col, "🧹 Borrar registro de bloqueos", () -> {
                    LazarilloStore.setWebBlockLog(this, "");
                    render();
                });
            }
        }

        // AGENDA (023, docs/AGENDA.md): apagada por defecto. Solo la
        // familia la enciende aquí (panel con PIN), con explicación antes
        // de confirmar. Apagarla borra las copias locales y cancela la
        // alarma: sin flag no hay descarga, tarjeta ni voz de agenda.
        boolean agendaOn = AgendaStore.enabled(this);
        addBtn(col, (agendaOn ? "\u2705 " : "\u2b1c ") + "AGENDA en su m\u00f3vil (citas de la familia)", () -> {
            if (agendaOn) {
                AgendaStore.disableAndClear(this);
                AgendaScheduler.cancel(this);
                toast("AGENDA apagada y copias locales borradas.");
                render();
                return;
            }
            new android.app.AlertDialog.Builder(this)
                    .setTitle("\u00bfEncender la AGENDA?")
                    .setMessage("Las citas que apunt\u00e9is en la app Familia (migraci\u00f3n 023 "
                            + "aplicada en la nube) saldr\u00e1n en una tarjeta bajo el reloj y "
                            + "se le dir\u00e1n en voz alta la v\u00edspera a las 20:00 y el mismo "
                            + "d\u00eda, pidi\u00e9ndole que toque ENTENDIDO. De noche no habla "
                            + "salvo cita nocturna. Sin enlaces ni tel\u00e9fonos en las citas. "
                            + "Pru\u00e9balo primero en un m\u00f3vil real antes de dej\u00e1rselo puesto.")
                    .setPositiveButton("Encender", (d, w) -> {
                        AgendaStore.setEnabled(this, true);
                        AgendaScheduler.reschedule(this);
                        new Thread(() -> FamilySyncClient.syncAll(
                                getApplicationContext(), null, null)).start();
                        toast("AGENDA encendida: bajando las citas de la familia.");
                        render();
                    })
                    .setNegativeButton("Cancelar", null)
                    .show();
        });

        boolean quietOn = LazarilloStore.isTemporaryQuietActive(this);
        addBtn(col, quietOn ? "🔊 Quitar Modo Misa/Médico (Volver sonido 100%)" : "🤫 Probar Silencio 1 hora (Misa / Médico)", () -> {
            LazarilloStore.setTemporaryQuietMinutes(this, quietOn ? 0 : 60);
            LazarilloCoreService.enforceSafeState(this, "family_toggle");
            render();
        });

        addBtn(col, "💊 Probar Recordatorio Contextual de Medicina", () -> {
            // Shows the screen with a sample medicine; it is not saved, armed or sent to the family.
            startActivity(new Intent(this, ReminderActivity.class)
                    .putExtra(MedicationAlarmReceiver.EXTRA_REMINDER_ID, "demo"));
        });

        addBtn(col, "📞 Probar Tarjeta de Llamada Perdida", () -> {
            List<LazarilloStore.ContactItem> contacts = LazarilloStore.contacts(this);
            String phone = (!contacts.isEmpty() && !contacts.get(0).phone.isEmpty())
                    ? contacts.get(0).phone : "600123456";
            NoticeCenter.recordMissedCall(this, phone, System.currentTimeMillis());
            lockAndExitForElder();
        });

        addBtn(col, "✉️ Probar Tarjeta de SMS (Cita Centro de Salud)", () -> {
            NoticeCenter.onIncomingSms(this, "Centro Salud",
                    "Recordatorio de cita médica mañana jueves a las 10:30 en consulta 4.",
                    System.currentTimeMillis());
            lockAndExitForElder();
        });

        addBtn(col, "⚙️ Abrir Ajustes de Android (Wi-Fi / Cuentas)", () -> open(new Intent(Settings.ACTION_SETTINGS)));
        addBtn(col, "🏠 Cambiar Launcher predeterminado", () -> open(new Intent(Settings.ACTION_HOME_SETTINGS)));

        if (isOwner) {
            addBtn(col, "🔓 Liberar Device Owner (Desbloqueo total familiar)", () ->
                    new android.app.AlertDialog.Builder(this)
                            .setTitle("¿Quitar el modo kiosco?")
                            .setMessage("El móvil dejará de estar blindado: se podrán abrir Ajustes, "
                                    + "la Play Store y desinstalar apps. Para recuperar el kiosco "
                                    + "habrá que volver a aprovisionarlo por USB.")
                            .setPositiveButton("Liberar", (d, w) -> {
                                if (LazarilloDeviceAdminReceiver.releaseDeviceOwner(this)) {
                                    toast("Device Owner liberado limpiamente.");
                                    render();
                                }
                            })
                            .setNegativeButton("Cancelar", null)
                            .show());
        }

        // A1: el PIN que pide la entrada al panel desde el inicio.
        String pinActual = LazarilloStore.familyPin(this);
        addBtn(col, pinActual.isEmpty()
                ? "🔑 Poner PIN al panel técnico (necesario para abrirlo)"
                : "🔑 Cambiar el PIN del panel técnico", () -> {
            final android.widget.EditText campo = new android.widget.EditText(this);
            campo.setInputType(android.text.InputType.TYPE_CLASS_NUMBER
                    | android.text.InputType.TYPE_NUMBER_VARIATION_PASSWORD);
            campo.setContentDescription("Nuevo PIN del panel técnico");
            new android.app.AlertDialog.Builder(this)
                    .setTitle("PIN del panel técnico")
                    .setMessage("4-8 dígitos. Sin PIN, el panel no se abre desde el inicio; el primero se pone en el aprovisionado por USB (LAZARILLO_FAMILY_PIN).")
                    .setView(campo)
                    .setPositiveButton("Guardar", (d, w) -> {
                        String nuevo = campo.getText().toString().trim();
                        if (!FamilyPinCore.validPin(nuevo)) {
                            toast("El PIN debe tener 4-8 dígitos.");
                            return;
                        }
                        LazarilloStore.setFamilyPin(this, nuevo);
                        toast("PIN guardado.");
                        render();
                    })
                    .setNegativeButton("Cancelar", null)
                    .show();
        });

        // E: el número de teleasistencia (acceso directo en el inicio y
        // último escalón del motor). Local a este móvil: sin nube.
        String teleActual = LazarilloStore.teleasistenciaNumero(this);
        addBtn(col, teleActual.isEmpty()
                ? "📞 Poner el teléfono de teleasistencia"
                : "📞 Teléfono de teleasistencia: " + teleActual, () -> {
            final android.widget.EditText campo = new android.widget.EditText(this);
            campo.setInputType(android.text.InputType.TYPE_CLASS_PHONE);
            campo.setText(LazarilloStore.teleasistenciaNumero(this));
            campo.setContentDescription("Teléfono de teleasistencia");
            new android.app.AlertDialog.Builder(this)
                    .setTitle("Teléfono de teleasistencia")
                    .setMessage("El botón TELEASISTENCIA del inicio llamará a este número y el motor de alertas lo avisará como último escalón. Vacío = sin teleasistencia.")
                    .setView(campo)
                    .setPositiveButton("Guardar", (d, w) -> {
                        try {
                            LazarilloStore.setTeleasistenciaNumero(this, campo.getText().toString());
                            org.lazarillo.os.alerts.AlertCenter.aplicarTeleasistencia(this);
                            toast("Teleasistencia guardada.");
                            render();
                        } catch (IllegalArgumentException e) {
                            toast("Número no válido: no se ha guardado.");
                        }
                    })
                    .setNegativeButton("Cancelar", null)
                    .show();
        });

        col.addView(sectionHeader("2. Todas las aplicaciones del sistema:"));
        for (ResolveInfo app : launchableApps()) {
            addAppRow(col, app);
        }

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            scroll.setOnApplyWindowInsetsListener((v, insets) -> {
                Insets b = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                col.setPadding(pad + b.left, pad + b.top, pad + b.right, pad + b.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        setContentView(scroll);
        Ui.darkSystemBarIcons(this);
    }

    private TextView sectionHeader(String title) {
        TextView t = Ui.text(this, title, 19, R.color.ink, Ui.WEIGHT_HEAVY);
        t.setPadding(0, Ui.dp(this, 18), 0, Ui.dp(this, 6));
        return t;
    }

    private void addNote(LinearLayout col, String text) {
        TextView t = Ui.text(this, text, 17, R.color.ink, Ui.WEIGHT_SEMIBOLD);
        int pad = Ui.dp(this, 12);
        t.setPadding(pad, pad, pad, pad);
        t.setBackground(Ui.rounded(this, R.color.card, 12f));
        t.setMinHeight(Ui.dp(this, 48));
        t.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.topMargin = Ui.dp(this, 8);
        col.addView(t, lp);
    }

    private void addBtn(LinearLayout col, String label, Runnable action) {
        TextView b = Ui.text(this, label, 18, R.color.ink, Ui.WEIGHT_BOLD);
        int pad = Ui.dp(this, 14);
        b.setPadding(pad, pad, pad, pad);
        b.setMinHeight(Ui.dp(this, 56));
        b.setGravity(Gravity.CENTER_VERTICAL);
        Ui.styleCard(v -> action.run(), b, 14f);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.topMargin = Ui.dp(this, 8);
        col.addView(b, lp);
    }

    private List<ResolveInfo> launchableApps() {
        PackageManager pm = getPackageManager();
        Intent main = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER);
        List<ResolveInfo> apps = new ArrayList<>(pm.queryIntentActivities(main, 0));
        Collator byName = Collator.getInstance(new Locale("es", "ES"));
        apps.sort((a, b) -> byName.compare(a.loadLabel(pm).toString(), b.loadLabel(pm).toString()));
        return apps;
    }

    private void addAppRow(LinearLayout col, ResolveInfo app) {
        PackageManager pm = getPackageManager();
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        int pad = Ui.dp(this, 10);
        row.setPadding(pad, pad, pad, pad);
        String label = app.loadLabel(pm).toString();

        ImageView icon = new ImageView(this);
        icon.setImageDrawable(app.loadIcon(pm));
        row.addView(icon, new LinearLayout.LayoutParams(Ui.dp(this, 40), Ui.dp(this, 40)));
        TextView name = Ui.text(this, label, 18, R.color.ink, Ui.WEIGHT_SEMIBOLD);
        name.setPadding(Ui.dp(this, 12), 0, 0, 0);
        row.addView(name);

        Intent launch = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
                .setClassName(app.activityInfo.packageName, app.activityInfo.name);
        Ui.styleCard(v -> open(launch), row, 12f);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.topMargin = Ui.dp(this, 6);
        col.addView(row, lp);
    }

    private void open(Intent i) {
        LazarilloDeviceAdminReceiver.setFamilyMaintenanceMode(this, true);
        try {
            ActivityManager am = getSystemService(ActivityManager.class);
            if (am != null && am.getLockTaskModeState() != ActivityManager.LOCK_TASK_MODE_NONE) {
                stopLockTask();
            }
        } catch (RuntimeException ignored) {}

        KeyguardManager km = getSystemService(KeyguardManager.class);
        if (km != null && km.isKeyguardLocked()) {
            km.requestDismissKeyguard(this, new KeyguardManager.KeyguardDismissCallback() {
                @Override
                public void onDismissSucceeded() {
                    launchExternalNow(i);
                }
                @Override
                public void onDismissCancelled() {
                    LazarilloDeviceAdminReceiver.setFamilyMaintenanceMode(FamilyActivity.this, false);
                    render();
                }
                @Override
                public void onDismissError() {
                    LazarilloDeviceAdminReceiver.setFamilyMaintenanceMode(FamilyActivity.this, false);
                    render();
                }
            });
            return;
        }
        launchExternalNow(i);
    }

    private void launchExternalNow(Intent i) {
        try {
            startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        } catch (ActivityNotFoundException | SecurityException e) {
            Log.w(TAG, "cannot open " + i, e);
        }
    }

    private void toast(String msg) {
        Toast.makeText(this, msg, Toast.LENGTH_SHORT).show();
    }
}
