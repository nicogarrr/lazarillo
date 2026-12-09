package org.lazarillo.os;

import android.app.Activity;
import android.graphics.Color;
import android.os.Bundle;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.lazarillo.os.alerts.AlertCenter;
import org.lazarillo.os.alerts.AlertEngine;
import org.lazarillo.os.alerts.AlertWebhook;

/**
 * Pantalla AYUDA (mejora 5, textos C1 9-dic-2026, UX M5): al pulsar la
 * ficha AYUDA el mayor tiene 30 s para decir "ESTOY BIEN" (no pasa nada, se
 * cierra) o "NECESITO AYUDA". M5: el botón GRANDE es NECESITO AYUDA (ESTOY
 * BIEN ya no es el verde grande: cancelar es secundario y neutro), tras
 * NECESITO AYUDA hay confirmación física (vibración) y estado en pantalla,
 * y como el mayor ya pulsó a propósito el motor se salta la confirmación
 * en pantalla de los 30 s (la familia llega en su tiempo normal). El
 * AlertEngine registra el evento y escala (familia
 * 1/2/3; 112 automático solo si alguien lo configura, nunca por defecto).
 * Sin canal real configurado NADIE RECIBE NADA; con webhook/ntfy el envío es
 * best-effort y tampoco se promete. La pantalla lo dice en letra grande y en
 * voz según LazarilloStore (C1: nunca una falsa sensación de seguridad).
 *
 * Por eso hay botones de LLAMADA REAL siempre visibles: "LLAMAR A MI
 * FAMILIA" (primer contacto de familia con teléfono) y "MARCAR EL 112".
 * El 112 abre el marcador para que el mayor confirme la llamada; una app
 * normal no puede iniciarla. No es el aviso automático al 112, que sigue
 * SIMULADO y APAGADO pendiente de verificación legal.
 *
 * Mientras la pantalla está abierta, un tick por segundo hace avanzar el
 * motor (confirmación y escalados). Los mensajes quedan en la cola local
 * simulada de AlertCenter y, con nube configurada, llegan al log
 * elder_alert_messages que la familia puede consultar en su app (pestaña
 * Avisos): consulta manual, NO aviso en tiempo real.
 */
public final class SosActivity extends Activity {

    public static final long CONFIRM_MS = 30_000;

    private final Handler handler = new Handler(Looper.getMainLooper());
    private long deadline;
    private TextView countdown;
    private TextView status;
    private Button fineButton;
    private Button helpButton;
    private Button callFamilyButton;
    private Button call112Button;
    private boolean decided;
    /** Botón de cancelar: solo aparece tras NECESITO AYUDA (ver SosCancelCore). */
    private Button cancelButton;
    private boolean helpSent;
    private boolean cancelled;
    private long lastCallMono = SosCancelCore.NONE;
    private long cancelFirstTapMono = SosCancelCore.NONE;
    /** Tras cancelar, la cuenta atrás no vuelve: pedir ayuda otra vez solo con el botón. */
    private boolean afterCancel;

    private final Runnable ticker = new Runnable() {
        @Override public void run() {
            if (decided || afterCancel) return;
            long left = deadline - SystemClock.elapsedRealtime();
            if (left <= 0) {
                needHelp(false);
                return;
            }
            countdown.setText(String.valueOf((left + 999) / 1000));
            // Un tick por segundo: el motor avisa/escala mientras tanto.
            AlertCenter.tick(SosActivity.this, nowS(), monoS());
            handler.postDelayed(this, 250);
        }
    };

    private long monoS() {
        return SystemClock.elapsedRealtime() / 1000L;
    }

    private long nowS() {
        // C3b (auditor): una sola base de tiempo en todo el móvil: reloj de
        // pared en segundos, la misma de LazarilloCoreService. Antes la pantalla
        // mezclaba currentTimeMillis con elapsedRealtime y, si las dos bases
        // se separaban, el motor lanzaba "reloj no monótono". El countdown
        // sigue con elapsedRealtime (lo suyo: medir una espera en pantalla).
        return System.currentTimeMillis() / 1000L;
    }

    @Override protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        deadline = SystemClock.elapsedRealtime() + CONFIRM_MS;
        // Si ya había un SOS armado (recreación, proceso reabierto o vuelta
        // desde la notificación), se respeta su deadline y NO se regalan
        // otros 30 s al mayor.
        long persistedDeadline = SosScheduler.deadlineWallMs(this);
        if (persistedDeadline > 0) {
            long remaining = persistedDeadline - System.currentTimeMillis();
            deadline = SystemClock.elapsedRealtime() + Math.max(0L, remaining);
        }

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setGravity(Gravity.CENTER);
        root.setPadding(dp(24), dp(32), dp(24), dp(32));
        root.setBackgroundColor(Color.WHITE);

        TextView title = new TextView(this);
        title.setText("¿Necesitas ayuda?");
        title.setTextSize(34);
        title.setTextColor(Color.BLACK);
        title.setGravity(Gravity.CENTER);
        root.addView(title, new LinearLayout.LayoutParams(-1, -2));

        countdown = new TextView(this);
        countdown.setText("30");
        countdown.setTextSize(72);
        countdown.setTextColor(Color.rgb(0xC6, 0x28, 0x28));
        countdown.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams cdLp = new LinearLayout.LayoutParams(-1, -2);
        cdLp.setMargins(0, dp(16), 0, dp(8));
        root.addView(countdown, cdLp);

        status = new TextView(this);
        status.setText(textoAntesDeDecidir());
        status.setTextSize(20);
        status.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams stLp = new LinearLayout.LayoutParams(-1, -2);
        stLp.setMargins(0, 0, 0, dp(32));
        root.addView(status, stLp);

        // M5: lo prominente es PEDIR AYUDA (grande, primero). "ESTOY BIEN"
        // ya no es el verde grande: cancelar es una acción secundaria y
        // neutra (antes un toque despistado sobre el botón más llamativo
        // cerraba la pantalla de ayuda).
        Button help = new Button(this);
        help.setText("NECESITO AYUDA");
        help.setTextSize(30);
        help.setBackgroundColor(Color.rgb(0xC6, 0x28, 0x28));
        help.setTextColor(Color.WHITE);
        help.setContentDescription("Necesito ayuda, queda anotado y luego puedes llamar");
        helpButton = help;
        LinearLayout.LayoutParams helpLp = new LinearLayout.LayoutParams(-1, dp(112));
        helpLp.setMargins(0, 0, 0, dp(16));
        root.addView(help, helpLp);
        help.setOnClickListener(v -> needHelp(true));

        Button fine = new Button(this);
        fine.setText("ESTOY BIEN");
        fine.setTextSize(22);
        fine.setBackgroundColor(Color.rgb(0x61, 0x61, 0x61));
        fine.setTextColor(Color.WHITE);
        fine.setContentDescription("Estoy bien, no necesito ayuda");
        fineButton = fine;
        LinearLayout.LayoutParams fineLp = new LinearLayout.LayoutParams(-1, dp(64));
        fineLp.setMargins(0, 0, 0, dp(20));
        root.addView(fine, fineLp);
        fine.setOnClickListener(v -> imFine());

        // Cancelar el aviso tras pedir ayuda ("me equivoqué"): oculto hasta que
        // se pulsa NECESITO AYUDA; doble toque y bloqueado tras una llamada real
        // reciente (SosCancelCore). Neutro y pequeño: nunca el botón llamativo.
        Button cancel = new Button(this);
        cancel.setText("ME EQUIVOQUÉ: CANCELAR EL AVISO");
        cancel.setTextSize(18);
        cancel.setBackgroundColor(Color.rgb(0x61, 0x61, 0x61));
        cancel.setTextColor(Color.WHITE);
        cancel.setContentDescription("Me equivoqué, cancelar el aviso de ayuda");
        cancel.setVisibility(View.GONE);
        cancelButton = cancel;
        LinearLayout.LayoutParams cancelLp = new LinearLayout.LayoutParams(-1, dp(56));
        cancelLp.setMargins(0, 0, 0, dp(8));
        root.addView(cancel, cancelLp);
        cancel.setOnClickListener(v -> onCancelTap());

        // C1: salida REAL siempre visible. Son llamadas que hace el mayor
        // (no el aviso automático): la salida honesta mientras el canal de
        // avisos no existe. Nunca se ocultan tras decidir.
        Button callFamily = new Button(this);
        callFamily.setText("LLAMAR A MI FAMILIA");
        callFamily.setTextSize(24);
        callFamily.setBackgroundColor(Color.rgb(0x03, 0x69, 0xA1));
        callFamily.setTextColor(Color.WHITE);
        callFamily.setContentDescription("Llamar a mi familia ahora");
        callFamilyButton = callFamily;
        LinearLayout.LayoutParams cfLp = new LinearLayout.LayoutParams(-1, dp(80));
        cfLp.setMargins(0, dp(20), 0, 0);
        root.addView(callFamily, cfLp);
        callFamily.setOnClickListener(v -> { lastCallMono = SystemClock.elapsedRealtime(); callFamily(); });

        Button call112 = new Button(this);
        // No es una llamada automática: ACTION_DIAL abre el marcador y el
        // mayor confirma. El texto visible lo dice para no prometer de más.
        call112.setText("MARCAR EL 112");
        call112.setTextSize(24);
        call112.setBackgroundColor(Color.rgb(0x1E, 0x29, 0x3B));
        call112.setTextColor(Color.WHITE);
        call112.setContentDescription("Abrir el marcador con el 112; pulsa llamar");
        call112Button = call112;
        LinearLayout.LayoutParams c112Lp = new LinearLayout.LayoutParams(-1, dp(80));
        c112Lp.setMargins(0, dp(16), 0, 0);
        root.addView(call112, c112Lp);
        call112.setOnClickListener(v -> {
            lastCallMono = SystemClock.elapsedRealtime();
            // 112: solo ACTION_DIAL; una app normal no puede iniciar la llamada.
            TelecomHelper.dialOnly(SosActivity.this, "112");
        });

        setContentView(root);
        restoreState(savedInstanceState);
        if (LazarilloStore.sosTriggered(this)) {
            showTriggeredState(false);
        } else if (savedInstanceState == null) {
            // Primera apertura: arma la alarma exacta. Si el mayor sale antes
            // de los 30 s, SosAlarmReceiver procesa el SOS sin esta pantalla.
            // Con un deadline ya persistido (reapertura tras reinicio) se
            // rearma el mismo instante, nunca se regalan otros 30 s.
            long wall = persistedDeadline > 0L
                    ? persistedDeadline : System.currentTimeMillis() + CONFIRM_MS;
            if (persistedDeadline <= 0L) deadline = SystemClock.elapsedRealtime() + CONFIRM_MS;
            SosScheduler.schedule(this, wall);
        }
    }

    private static final String ST_HELP_SENT = "sos_help_sent";
    private static final String ST_LAST_CALL = "sos_last_call_mono";
    private static final String ST_AFTER_CANCEL = "sos_after_cancel";
    private static final String ST_FINE = "sos_fine";
    private static final String ST_DEADLINE_MONO = "sos_deadline_mono";

    /** Si la pantalla se recrea (giro, memoria) no se pierde que ya se pidió ayuda ni la llamada. */
    @Override protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        out.putBoolean(ST_HELP_SENT, helpSent && !cancelled);
        // F3c (auditor): afterCancel y ESTOY BIEN también sobreviven a una
        // recreación. Sin esto, la nueva instancia armaba el ticker con 30 s
        // nuevos y al cumplirse llamaba a needHelp(false): el aviso se
        // REABRÍA solo, justo lo contrario de lo que el mayor acababa de decidir.
        out.putBoolean(ST_AFTER_CANCEL, afterCancel);
        out.putBoolean(ST_FINE, decided && !helpSent && !afterCancel);
        out.putLong(ST_DEADLINE_MONO, deadline);
        out.putLong(ST_LAST_CALL, lastCallMono);
    }

    /** Restaura el estado "ayuda pedida" (misma sesión de arranque: elapsedRealtime sigue valiendo). */
    private void restoreState(Bundle saved) {
        if (saved == null) return;
        long lc = saved.getLong(ST_LAST_CALL, SosCancelCore.NONE);
        // Un instante de llamada del futuro (otro arranque) no vale: sin bloqueo falso.
        if (lc != SosCancelCore.NONE && lc <= SystemClock.elapsedRealtime()) lastCallMono = lc;
        if (saved.getBoolean(ST_HELP_SENT, false)) {
            decided = true;
            helpSent = true;
            hideButtons();
            cancelButton.setVisibility(View.VISIBLE);
            status.setText(textoAnotado());
            countdown.setText("✓");
            countdown.setTextColor(Color.rgb(0x61, 0x61, 0x61));
            return;
        }
        if (saved.getBoolean(ST_AFTER_CANCEL, false)) {
            // El aviso quedó cancelado: la cuenta atrás NO vuelve a armarse
            // (el ticker sale al ver afterCancel) y pedir ayuda otra vez es
            // solo con el botón, a propósito.
            afterCancel = true;
            cancelFirstTapMono = SosCancelCore.NONE;
            cancelButton.setVisibility(View.GONE);
            hideButtons();
            helpButton.setVisibility(View.VISIBLE);
            fineButton.setVisibility(View.VISIBLE);
            status.setText(textoCancelado());
            countdown.setText("✓");
            countdown.setTextColor(Color.rgb(0x61, 0x61, 0x61));
            return;
        }
        if (saved.getBoolean(ST_FINE, false)) {
            decided = true;
            hideButtons();
            status.setText(textoPerfecto());
            countdown.setText("✓");
            countdown.setTextColor(Color.rgb(0x2E, 0x7D, 0x32));
            handler.postDelayed(this::finish, 1500);
            return;
        }
        // (c): la cuenta atrás no se reinicia en una recreación. Solo se
        // acepta un plazo de ESTA sesión: como mucho CONFIRM_MS en el futuro
        // (uno de otro arranque quedaría más lejos y se descarta). Un plazo ya
        // cumplido también se acepta: el ticker actúa en el primer tick (lado
        // seguro: actúa, nunca regala otros 30 s).
        long dl = saved.getLong(ST_DEADLINE_MONO, Long.MIN_VALUE);
        long nowMono = SystemClock.elapsedRealtime();
        if (dl != Long.MIN_VALUE && dl <= nowMono + CONFIRM_MS) {
            deadline = dl;
            long left = deadline - nowMono;
            if (left > 0) countdown.setText(String.valueOf((left + 999) / 1000));
        }
    }

    @Override protected void onResume() {
        super.onResume();
        if (decided) return;
        if (LazarilloStore.sosTriggered(this)) {
            showTriggeredState(true);
            return;
        }
        // Respaldo: si la alarma no llegó (permiso exacto denegado, reloj
        // cambiado), al volver a la pantalla se comprueba el deadline
        // persistido en vez de regalar otros 30 s.
        long wall = SosScheduler.deadlineWallMs(this);
        if (wall > 0 && System.currentTimeMillis() >= wall && !afterCancel) {
            needHelp(false);
            return;
        }
        handler.post(ticker);
    }

    @Override protected void onPause() {
        super.onPause();
        // El ticker se para, pero la alarma exacta SIGUE armada: el SOS debe
        // dispararse aunque el mayor salga de la pantalla.
        handler.removeCallbacks(ticker);
    }

    /** Estado tras el disparo del receptor: el aviso ya está abierto. */
    private void showTriggeredState(boolean fromResume) {
        if (!haySosAbierto()) {
            // La familia ya lo resolvió (o el aviso no llegó a abrirse): el
            // flag persistido es viejo. Se vuelve al flujo normal, armando un
            // deadline nuevo para no dejar el SOS sin alarma.
            LazarilloStore.setSosTriggered(this, false);
            decided = false;
            helpSent = false;
            cancelled = false;
            afterCancel = false;
            deadline = SystemClock.elapsedRealtime() + CONFIRM_MS;
            SosScheduler.schedule(this, System.currentTimeMillis() + CONFIRM_MS);
            if (fineButton != null) fineButton.setVisibility(View.VISIBLE);
            if (helpButton != null) helpButton.setVisibility(View.VISIBLE);
            if (cancelButton != null) cancelButton.setVisibility(View.GONE);
            status.setText(textoAntesDeDecidir());
            countdown.setText(String.valueOf(CONFIRM_MS / 1000));
            countdown.setTextColor(Color.rgb(0xC6, 0x28, 0x28));
            if (fromResume) handler.post(ticker);
            return;
        }
        decided = true;
        helpSent = true;
        handler.removeCallbacks(ticker);
        hideButtons();
        if (cancelButton != null) cancelButton.setVisibility(View.VISIBLE);
        status.setText(canalRealConfigurado()
                ? "El aviso de ayuda quedó abierto al salir de esta pantalla. "
                    + "Aviso de PRUEBA: si el canal configurado responde, la familia puede verlo. "
                    + "Llama tú ahora con los botones."
                : "El aviso de ayuda quedó abierto al salir de esta pantalla. "
                    + "Esto es una PRUEBA: NO se ha avisado a nadie. "
                    + "Llama tú ahora con los botones.");
        countdown.setText("✓");
        countdown.setTextColor(Color.rgb(0x61, 0x61, 0x61));
    }

    private boolean haySosAbierto() {
        try {
            for (AlertEngine.Alert a : AlertCenter.engine(this).abiertas()) {
                if ("sos".equals(a.regla)) return true;
            }
        } catch (RuntimeException ignored) {
            // Sin motor legible se muestra el estado disparado (lado seguro:
            // el aviso queda a la vista y se puede cancelar).
            return true;
        }
        return false;
    }

    private boolean canalRealConfigurado() {
        return AlertWebhook.configured(this);
    }

    private String textoAntesDeDecidir() {
        return canalRealConfigurado()
                ? "Aviso de PRUEBA con canal configurado: puede enviarse sin garantía. "
                    + "Si necesitas ayuda de verdad, llama tú con los botones de abajo."
                : "Esto es una PRUEBA: todavía NO avisa a nadie. "
                    + "Si necesitas ayuda de verdad, llama tú con los botones de abajo.";
    }

    private String textoAnotado() {
        return canalRealConfigurado()
                ? "Anotado. Aviso de PRUEBA: si el canal configurado responde, la familia puede verlo. "
                    + "Llama tú ahora con los botones."
                : "Anotado. Esto es una PRUEBA: NO hemos avisado a nadie. "
                    + "Llama tú ahora con los botones.";
    }

    private String textoCancelado() {
        return canalRealConfigurado()
                ? "Aviso cancelado. El registro lo deja como resuelto. "
                    + "Si el canal estaba configurado, puede que ya se hubiera enviado; no lo garantizamos. "
                    + "Si ahora sí necesitas ayuda, pulsa NECESITO AYUDA."
                : "Aviso cancelado. El registro lo deja como resuelto. "
                    + "Esto sigue siendo una PRUEBA: no se había avisado a nadie. "
                    + "Si ahora sí necesitas ayuda, pulsa NECESITO AYUDA.";
    }

    private String textoPerfecto() {
        return canalRealConfigurado()
                ? "Perfecto. No se envía ningún aviso nuevo."
                : "Perfecto. No hemos avisado a nadie.";
    }

    private void hideButtons() {
        if (fineButton != null) fineButton.setVisibility(View.GONE);
        if (helpButton != null) helpButton.setVisibility(View.GONE);
    }

    private void imFine() {
        if (decided) return;
        decided = true;
        SosScheduler.cancel(this);
        LazarilloStore.setSosTriggered(this, false);
        handler.removeCallbacks(ticker);
        hideButtons();
        status.setText(textoPerfecto());
        countdown.setText("✓");
        countdown.setTextColor(Color.rgb(0x2E, 0x7D, 0x32));
        VoiceSpeaker.speak(this, textoPerfecto());
        handler.postDelayed(this::finish, 1500);
    }

    private void needHelp(boolean deliberada) {
        if (decided) return;
        decided = true;
        SosScheduler.cancel(this);
        LazarilloStore.setSosTriggered(this, false);
        handler.removeCallbacks(ticker);
        hideButtons();
        long t = nowS();
        AlertEngine.Event e = new AlertEngine.Event();
        e.source = "sos";
        e.type = "pulsado";
        e.tag = AlertCenter.sosTag(this);
        e.evidenceT = t;
        // M5: si lo pulsó él a propósito, el motor se salta la confirmación
        // en pantalla de los 30 s (la familia llega en su tiempo normal).
        e.confirmadoPorMayor = deliberada;
        AlertCenter.procesar(this, e, t, monoS(), AlertCenter.bootCount(this));
        AlertCenter.tick(this, t, monoS());
        helpSent = true;
        if (cancelButton != null) cancelButton.setVisibility(View.VISIBLE);
        // M5: confirmación física de que el toque ha registrado.
        vibrar(400);
        // C1: NUNCA prometer un aviso que no llega. El evento queda en el
        // log de la nube (la familia puede verlo en su pestaña Avisos), pero
        // nadie recibe nada en tiempo real: la salida real es llamar.
        status.setText(textoAnotado());
        countdown.setText("✓");
        countdown.setTextColor(Color.rgb(0x61, 0x61, 0x61));
        VoiceSpeaker.speak(this, canalRealConfigurado()
                ? "Aviso de prueba anotado; si el canal configurado responde, la familia puede verlo. "
                    + "Llama a tu familia o al 112."
                : "Esto es una prueba y no se ha avisado a nadie. Llama a tu familia o al 112.");
    }

    /** Cancelar tras NECESITO AYUDA: doble toque + bloqueo tras llamada real (SosCancelCore). */
    private void onCancelTap() {
        if (!helpSent || cancelled) return;
        long now = SystemClock.elapsedRealtime();
        SosCancelCore.Decision d = SosCancelCore.onCancelTap(now, lastCallMono, cancelFirstTapMono);
        if (d == SosCancelCore.Decision.BLOQUEADA_POR_LLAMADA) {
            cancelFirstTapMono = SosCancelCore.NONE;
            status.setText("Acabas de llamar, así que el aviso sigue. "
                    + "Si fue un error, espera un momento y vuelve a intentarlo.");
            VoiceSpeaker.speak(this, "Acabas de llamar, así que el aviso sigue.");
            return;
        }
        if (d == SosCancelCore.Decision.IGNORAR_REBOTE) return; // temblor: ni cancela ni reinicia
        if (d == SosCancelCore.Decision.PEDIR_CONFIRMACION) {
            cancelFirstTapMono = now;
            cancelButton.setText("TOCA OTRA VEZ PARA CANCELAR");
            status.setText("¿Seguro que fue un error? Toca otra vez para cancelar el aviso.");
            return;
        }
        cancelled = true;
        SosScheduler.cancel(this);
        LazarilloStore.setSosTriggered(this, false);
        long t = nowS();
        AlertEngine.Event e = new AlertEngine.Event();
        e.source = "sos";
        e.type = "cancelado";
        e.tag = AlertCenter.sosTag(this);
        e.evidenceT = t;
        AlertCenter.procesar(this, e, t, monoS(), AlertCenter.bootCount(this));
        AlertCenter.tick(this, t, monoS());
        cancelButton.setVisibility(View.GONE);
        // Se puede volver a pedir ayuda en esta pantalla: el botón vuelve y el estado se rearma.
        cancelFirstTapMono = SosCancelCore.NONE;
        cancelButton.setText("ME EQUIVOQUÉ: CANCELAR EL AVISO");
        helpSent = false;
        cancelled = false;
        afterCancel = true; // el ticker no pide ayuda solo al volver a la pantalla
        decided = false;
        if (helpButton != null) helpButton.setVisibility(View.VISIBLE);
        // (b): la pantalla no se queda en un callejón: ESTOY BIEN vuelve y
        // cierra ("Perfecto. No hemos avisado a nadie.", cierto tras cancelar).
        if (fineButton != null) fineButton.setVisibility(View.VISIBLE);
        status.setText(textoCancelado());
        countdown.setText("✓");
        VoiceSpeaker.speak(this, "Aviso cancelado.");
    }

    /** Vibración corta de confirmación (M5). Nunca lanza. */
    private void vibrar(long ms) {
        try {
            Vibrator vib = (Vibrator) getSystemService(VIBRATOR_SERVICE);
            if (vib == null) return;
            if (Build.VERSION.SDK_INT >= 26) {
                vib.vibrate(VibrationEffect.createOneShot(ms, VibrationEffect.DEFAULT_AMPLITUDE));
            } else {
                vib.vibrate(ms);
            }
        } catch (RuntimeException e) {
            // Sin vibración la pantalla sigue cumpliendo, pero queda rastro.
            android.util.Log.w("SosActivity", "sin vibración de confirmación", e);
        }
    }

    /** LLAMAR A MI FAMILIA: primer contacto de familia con teléfono. */
    private void callFamily() {
        java.util.List<LazarilloStore.ContactItem> contacts = LazarilloStore.contacts(this);
        for (LazarilloStore.ContactItem ci : contacts) {
            if (ci.phone != null && !ci.phone.trim().isEmpty()) {
                TelecomHelper.placeDirectCall(this, ci.phone);
                return;
            }
        }
        status.setText("No hay ningún contacto de familia con teléfono guardado. "
                + "Pide a tu familia que lo añada desde su app.");
        VoiceSpeaker.speak(this, "No hay ningún contacto de familia guardado.");
    }

    private int dp(int v) {
        return (int) (v * getResources().getDisplayMetrics().density + 0.5f);
    }

    /** Solo tests: el estado visible tras decidir. */
    String statusTextForTests() {
        return status == null ? "" : status.getText().toString();
    }

    /** Solo tests (M5): NECESITO AYUDA es el botón grande; ESTOY BIEN, secundario. */
    boolean helpButtonIsProminentForTests() {
        return helpButton != null && fineButton != null
                && helpButton.getLayoutParams().height > fineButton.getLayoutParams().height;
    }

    /** Solo tests: el botón de cancelar y su texto. */
    boolean helpButtonVisibleForTests() {
        return helpButton != null && helpButton.getVisibility() == View.VISIBLE;
    }

    boolean fineButtonVisibleForTests() {
        return fineButton != null && fineButton.getVisibility() == View.VISIBLE;
    }

    boolean cancelVisibleForTests() {
        return cancelButton != null && cancelButton.getVisibility() == View.VISIBLE;
    }

        /** Solo tests: los botones de llamada real (C1) nunca se ocultan. */
    boolean callButtonsVisibleForTests() {
        return callFamilyButton != null && callFamilyButton.getVisibility() == View.VISIBLE
                && call112Button != null && call112Button.getVisibility() == View.VISIBLE;
    }
}
