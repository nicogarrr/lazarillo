package org.lazarillo.os;

import static org.junit.Assert.assertEquals;

import org.lazarillo.os.FallDetectorCore.Resultado;
import org.junit.Test;

/**
 * Detector de caídas por acelerómetro (D, 9 dic 2026): DECLARA candidatos
 * (caída libre + impacto + inmovilidad) y reanudaciones; nunca confirma.
 * La secuencia y los umbrales quedan fijados por estos tests.
 */
public class FallDetectorCoreTest {

    private static final float G = FallDetectorCore.G;

    private static void reposo(FallDetectorCore d, long desdeMs, long hastaMs, long pasoMs) {
        for (long t = desdeMs; t <= hastaMs; t += pasoMs) {
            d.muestra(t, 0f, 0f, G);
        }
    }

    /** Reserva de auditoría 9 dic: NADA en TODAS las muestras del tramo. */
    private static void assertTodoNada(FallDetectorCore d, long desdeMs, long hastaMs, long pasoMs) {
        for (long t = desdeMs; t <= hastaMs; t += pasoMs) {
            assertEquals("muestra en t=" + t, Resultado.NADA, d.muestra(t, 0f, 0f, G));
        }
    }

    @Test
    public void vidaNormalNoDeclaraNada() {
        FallDetectorCore d = new FallDetectorCore();
        // Caminar: oscilación alrededor de 1 g.
        for (long t = 0; t < 30_000; t += 50) {
            float g = G * (1f + 0.5f * (t % 200 < 100 ? 1 : -1));
            assertEquals(Resultado.NADA, d.muestra(t, 0f, 0f, g));
        }
    }

    @Test
    public void caidaLibreImpactoEInmovilidadDeclaraCandidatoYLuegoReanudado() {
        FallDetectorCore d = new FallDetectorCore();
        long t = 0;
        // Caída libre de 300 ms.
        for (int i = 0; i < 6; i++) {
            assertEquals(Resultado.NADA, d.muestra(t, 0f, 0f, 0f));
            t += 50;
        }
        // Impacto de 3,5 g.
        assertEquals(Resultado.NADA, d.muestra(t, 0f, 0f, 3.5f * G));
        t += 50;
        // Inmovilidad: 8 s en la banda de reposo → CANDIDATO.
        for (int i = 0; i < 159; i++) {
            assertEquals(Resultado.NADA, d.muestra(t, 0f, 0f, G));
            t += 50;
        }
        assertEquals(Resultado.CANDIDATO, d.muestra(t, 0f, 0f, G));
        t += 50;
        // Se reanuda el movimiento durante 1 s → REANUDADO.
        for (int i = 0; i < 20; i++) {
            d.muestra(t, 0f, 0f, 2f * G);
            t += 50;
        }
        assertEquals(Resultado.REANUDADO, d.muestra(t, 0f, 0f, 2f * G));
    }

    @Test
    public void golpeSinCaidaLibreNoDeclara() {
        // El móvil se deja sobre la mesa de golpe: impacto sin caída libre.
        FallDetectorCore d = new FallDetectorCore();
        // Auditoría 9 dic: NADA en TODAS las muestras, no solo en la última.
        assertTodoNada(d, 0, 1000, 50);
        assertEquals(Resultado.NADA, d.muestra(1050, 0f, 0f, 4f * G));
        assertTodoNada(d, 1100, 10_050, 50);
    }

    @Test
    public void caidaConLevantarseEnseguidaNoDeclara() {
        FallDetectorCore d = new FallDetectorCore();
        long t = 0;
        // Auditoría 9 dic: NADA en cada muestra, fijando los umbrales.
        for (int i = 0; i < 6; i++) { assertEquals(Resultado.NADA, d.muestra(t, 0f, 0f, 0f)); t += 50; }
        assertEquals(Resultado.NADA, d.muestra(t, 0f, 0f, 3.5f * G)); t += 50;
        // 2 s quieto y luego se levanta: no hay inmovilidad sostenida.
        assertTodoNada(d, t, t + 2000, 50); t += 2050;
        for (int i = 0; i < 30; i++) {
            assertEquals(Resultado.NADA, d.muestra(t, 0f, 0f, 1.8f * G));
            t += 50;
        }
        // Y tras eso no hay candidato pendiente ni reanudado fantasma.
        assertTodoNada(d, t, t + 10_050, 50);
    }

    @Test
    public void caidaLibreDemasiadoCortaNoDeclara() {
        // Caída libre de 50 ms (< 120 ms mínimo) seguida de impacto: no vale.
        FallDetectorCore d = new FallDetectorCore();
        assertEquals(Resultado.NADA, d.muestra(0, 0f, 0f, 0f));
        assertEquals(Resultado.NADA, d.muestra(50, 0f, 0f, 3.5f * G));
        // Auditoría 9 dic: NADA en TODAS las muestras de reposo posteriores.
        assertTodoNada(d, 100, 10_050, 50);
    }

    @Test
    public void caidaLibrePorEncimaDelUmbralNoDeclara() {
        // Borde (reserva de auditoría 9 dic): 0,7 g no es caída libre
        // (umbral 0,6 g): el impacto posterior no vale y nada declara.
        FallDetectorCore d = new FallDetectorCore();
        long t = 0;
        for (int i = 0; i < 6; i++) {
            assertEquals(Resultado.NADA, d.muestra(t, 0f, 0f, 0.7f * G));
            t += 50;
        }
        assertEquals(Resultado.NADA, d.muestra(t, 0f, 0f, 3.5f * G));
        assertTodoNada(d, t + 50, t + 10_000, 50);
    }

    @Test
    public void impactoPorDebajoDelUmbralNoDeclara() {
        // Borde (reserva de auditoría 9 dic): un impacto de 2,5 g tras caída
        // libre válida NO llega al umbral de 3,0 g: nada declara.
        FallDetectorCore d = new FallDetectorCore();
        long t = 0;
        for (int i = 0; i < 6; i++) {
            assertEquals(Resultado.NADA, d.muestra(t, 0f, 0f, 0f));
            t += 50;
        }
        assertEquals(Resultado.NADA, d.muestra(t, 0f, 0f, 2.5f * G));
        assertTodoNada(d, t + 50, t + 10_000, 50);
    }

    @Test
    public void impactoFueraDeLaVentanaNoDeclara() {
        // Borde (reserva de auditoría 9 dic): caída libre sostenida más allá
        // de la ventana de impacto (1,5 s) y luego impacto: no era caída.
        FallDetectorCore d = new FallDetectorCore();
        long t = 0;
        for (int i = 0; i < 32; i++) {           // 1,6 s de caída libre
            assertEquals(Resultado.NADA, d.muestra(t, 0f, 0f, 0f));
            t += 50;
        }
        assertEquals(Resultado.NADA, d.muestra(t, 0f, 0f, 3.5f * G));
        assertTodoNada(d, t + 50, t + 10_000, 50);
    }

    @Test
    public void trasReanudarElDetectorVuelveAVigilar() {
        FallDetectorCore d = new FallDetectorCore();
        long t = 0;
        for (int i = 0; i < 6; i++) { d.muestra(t, 0f, 0f, 0f); t += 50; }
        d.muestra(t, 0f, 0f, 3.5f * G); t += 50;
        reposo(d, t, t + 8000, 50); t += 8050;
        for (int i = 0; i < 21; i++) { d.muestra(t, 0f, 0f, 2f * G); t += 50; }
        // Tras REANUDADO, una nueva secuencia completa vuelve a declarar.
        for (int i = 0; i < 6; i++) { d.muestra(t, 0f, 0f, 0f); t += 50; }
        d.muestra(t, 0f, 0f, 3.5f * G); t += 50;
        for (int i = 0; i < 159; i++) { d.muestra(t, 0f, 0f, G); t += 50; }
        assertEquals(Resultado.CANDIDATO, d.muestra(t, 0f, 0f, G));
    }
}
