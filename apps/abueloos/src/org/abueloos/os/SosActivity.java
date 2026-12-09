package org.abueloos.os;

import android.app.Activity;
import android.graphics.Color;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.abueloos.os.alerts.AlertCenter;
import org.abueloos.os.alerts.AlertEngine;

/**
 * Pantalla AYUDA (mejora 5): al pulsar la ficha AYUDA el mayor tiene 30 s
 * para decir "ESTOY BIEN" (no pasa nada, se cierra) o "NECESITO AYUDA".
 * Si no toca nada, al acabarse la cuenta atrás se entiende que necesita
 * ayuda: el AlertEngine abre un AVISO y escala (familia 1/2/3; 112 solo si
 * alguien lo configura, nunca por defecto).
 *
 * Mientras la pantalla está abierta, un tick por segundo hace avanzar el
 * motor (confirmación y escalados). Los mensajes quedan en la cola local
 * simulada de AlertCenter (sin envío real: SIMULADO).
 */
public final class SosActivity extends Activity {

    public static final long CONFIRM_MS = 30_000;

    private final Handler handler = new Handler(Looper.getMainLooper());
    private long deadline;
    private TextView countdown;
    private TextView status;
    private Button fineButton;
    private Button helpButton;
    private boolean decided;
    private long openedAtS;

    private final Runnable ticker = new Runnable() {
        @Override public void run() {
            if (decided) return;
            long left = deadline - SystemClock.elapsedRealtime();
            if (left <= 0) {
                needHelp();
                return;
            }
            countdown.setText(String.valueOf((left + 999) / 1000));
            // Un tick por segundo: el motor avisa/escala mientras tanto.
            AlertCenter.engine(SosActivity.this).tick(nowS());
            handler.postDelayed(this, 250);
        }
    };

    private long nowS() {
        return openedAtS + (SystemClock.elapsedRealtime() - (deadline - CONFIRM_MS)) / 1000;
    }

    @Override protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        openedAtS = System.currentTimeMillis() / 1000L;
        deadline = SystemClock.elapsedRealtime() + CONFIRM_MS;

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
        status.setText("Si no tocas nada, avisamos a tu familia.");
        status.setTextSize(20);
        status.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams stLp = new LinearLayout.LayoutParams(-1, -2);
        stLp.setMargins(0, 0, 0, dp(32));
        root.addView(status, stLp);

        Button fine = new Button(this);
        fine.setText("ESTOY BIEN");
        fine.setTextSize(28);
        fine.setBackgroundColor(Color.rgb(0x2E, 0x7D, 0x32));
        fine.setTextColor(Color.WHITE);
        fine.setContentDescription("Estoy bien, cancelar el aviso");
        fineButton = fine;
        LinearLayout.LayoutParams fineLp = new LinearLayout.LayoutParams(-1, dp(96));
        fineLp.setMargins(0, 0, 0, dp(20));
        root.addView(fine, fineLp);
        fine.setOnClickListener(v -> imFine());

        Button help = new Button(this);
        help.setText("NECESITO AYUDA");
        help.setTextSize(28);
        help.setBackgroundColor(Color.rgb(0xC6, 0x28, 0x28));
        help.setTextColor(Color.WHITE);
        help.setContentDescription("Necesito ayuda, avisar a mi familia");
        helpButton = help;
        root.addView(help, new LinearLayout.LayoutParams(-1, dp(96)));
        help.setOnClickListener(v -> needHelp());

        setContentView(root);
    }

    @Override protected void onResume() {
        super.onResume();
        handler.post(ticker);
    }

    @Override protected void onPause() {
        super.onPause();
        handler.removeCallbacks(ticker);
    }

    private void hideButtons() {
        if (fineButton != null) fineButton.setVisibility(View.GONE);
        if (helpButton != null) helpButton.setVisibility(View.GONE);
    }

    private void imFine() {
        if (decided) return;
        decided = true;
        handler.removeCallbacks(ticker);
        hideButtons();
        status.setText("Perfecto. No avisamos a nadie.");
        countdown.setText("✓");
        countdown.setTextColor(Color.rgb(0x2E, 0x7D, 0x32));
        VoiceSpeaker.speak(this, "Perfecto. No avisamos a nadie.");
        handler.postDelayed(this::finish, 1500);
    }

    private void needHelp() {
        if (decided) return;
        decided = true;
        handler.removeCallbacks(ticker);
        hideButtons();
        long t = nowS();
        AlertEngine.Event e = new AlertEngine.Event();
        e.source = "sos";
        e.type = "pulsado";
        e.tag = AlertCenter.sosTag(this);
        e.evidenceT = t;
        AlertCenter.engine(this).procesar(e, t);
        AlertCenter.engine(this).tick(t);
        status.setText("Avisando a tu familia. Quédate en esta pantalla.");
        countdown.setText("!");
        VoiceSpeaker.speak(this, "Avisando a tu familia.");
    }

    private int dp(int v) {
        return (int) (v * getResources().getDisplayMetrics().density + 0.5f);
    }

    /** Solo tests: el estado visible tras decidir. */
    String statusTextForTests() {
        return status == null ? "" : status.getText().toString();
    }
}
