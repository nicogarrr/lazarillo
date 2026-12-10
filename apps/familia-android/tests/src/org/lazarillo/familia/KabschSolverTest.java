package org.lazarillo.familia;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import java.util.Random;

/**
 * KabschSolver: alineación rígida ARCore<->autocal. Casos felices con
 * rotación+traslación conocidas y ruido; rechazo honesto de geometría
 * degenerada, correspondencias espejo y residual alto.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class KabschSolverTest {

    /** Seis puntos no coplanares (volumen cómodo). */
    private static float[][] base() {
        return new float[][]{
                {0, 0, 1.8f}, {4, 0, 1.8f}, {4, 3, 1.8f}, {0, 3, 0.4f},
                {2, 1.5f, 1.2f}, {1, 2.5f, 2.4f}};
    }

    /** Rota 90° alrededor de z y traslada (1, -2, 0.5): marco "autocal". */
    private static float[][] girada(float[][] pts) {
        float[][] out = new float[pts.length][3];
        for (int i = 0; i < pts.length; i++) {
            out[i][0] = -pts[i][1] + 1.0f;   // x' = -y + 1
            out[i][1] = pts[i][0] - 2.0f;    // y' = x - 2
            out[i][2] = pts[i][2] + 0.5f;    // z' = z + 0.5
        }
        return out;
    }

    @Test
    public void identidadConLosMismosPuntos() {
        KabschSolver.Transform tr = KabschSolver.alinear(base(), base());
        assertEquals(0.0f, tr.rms, 1e-4f);
        float[] p = {1, 2, 3};
        float[] q = KabschSolver.aplicar(tr, p);
        for (int k = 0; k < 3; k++) assertEquals(p[k], q[k], 1e-4f);
    }

    @Test
    public void recuperaRotacionYTraslacionConocidas() {
        // autocal -> ARCore: la transformación debe deshacer el giro de 90°.
        KabschSolver.Transform tr = KabschSolver.alinear(girada(base()), base());
        assertTrue("rms " + tr.rms, tr.rms < 1e-3f);
        float[][] g = girada(base());
        for (int i = 0; i < g.length; i++) {
            float[] q = KabschSolver.aplicar(tr, g[i]);
            for (int k = 0; k < 3; k++) assertEquals(base()[i][k], q[k], 1e-3f);
        }
        // rotación propia: det(R) = +1, nunca espejo
        float[][] r = tr.r;
        float det = r[0][0] * (r[1][1] * r[2][2] - r[1][2] * r[2][1])
                - r[0][1] * (r[1][0] * r[2][2] - r[1][2] * r[2][0])
                + r[0][2] * (r[1][0] * r[2][1] - r[1][1] * r[2][0]);
        assertEquals(1.0f, det, 1e-3f);
    }

    @Test
    public void toleraRuidoPequeno() {
        Random rnd = new Random(42);
        float[][] ruidosa = new float[base().length][3];
        for (int i = 0; i < ruidosa.length; i++)
            for (int k = 0; k < 3; k++)
                ruidosa[i][k] = base()[i][k] + (rnd.nextFloat() - 0.5f) * 0.1f;  // ±5 cm
        KabschSolver.Transform tr = KabschSolver.alinear(base(), ruidosa);
        assertTrue("rms " + tr.rms, tr.rms < KabschSolver.MAX_RMS_M);
        assertTrue(tr.rms > 0.0f);  // el ruido se ve en el residual
    }

    @Test
    public void rechazaMenosDeCuatro() {
        try {
            KabschSolver.alinear(new float[][]{{0, 0, 1}, {1, 0, 1}, {0, 1, 1}},
                    new float[][]{{0, 0, 1}, {1, 0, 1}, {0, 1, 1}});
            fail("3 correspondencias no deben bastar");
        } catch (IllegalArgumentException e) {
            assertTrue(e.getMessage().contains("4"));
        }
    }

    @Test
    public void rechazaGeometriaDegenerada() {
        // Coplanares: 4+ puntos en el mismo plano horizontal. Con grosor 0
        // la quiralidad es indistinguible: se rechaza por nube plana.
        float[][] plana = {
                {0, 0, 1.8f}, {4, 0, 1.8f}, {4, 3, 1.8f}, {0, 3, 1.8f}, {2, 1.5f, 1.8f}};
        try {
            KabschSolver.alinear(plana, girada(plana));
            fail("geometría coplanar debe rechazarse");
        } catch (IllegalArgumentException e) {
            assertTrue(e.getMessage(), e.getMessage().contains("plana"));
        }
    }

    @Test
    public void rechazaUnNaNEintreValidas() {
        // Una sola correspondencia NaN entre válidas: ninguna tolerancia.
        float[][] conNaN = base();
        conNaN[2] = new float[]{Float.NaN, 1.0f, 1.8f};
        try {
            KabschSolver.alinear(base(), conNaN);
            fail("una correspondencia NaN debe rechazarse");
        } catch (IllegalArgumentException e) {
            assertTrue(e.getMessage(), e.getMessage().contains("no finita"));
        }
    }

    @Test
    public void rechazaNubeCasiPlanaYSuReflejo() {
        // 5 m de huella con solo 5 cm de altura: con la incertidumbre del
        // registro la alineación y su REFLEJO encajan igual, así que ambos
        // casos se rechazan (auditoría v4); afirmar sería inventar quiralidad.
        float[][] plana = {
                {0, 0, 0.00f}, {5, 0, 0.05f}, {5, 5, 0.02f},
                {0, 5, 0.04f}, {2.5f, 2.5f, 0.01f}, {1, 3, 0.03f}};
        try {
            KabschSolver.alinear(plana, plana);
            fail("nube casi plana debe rechazarse aunque el ajuste sea perfecto");
        } catch (IllegalArgumentException e) {
            assertTrue(e.getMessage(), e.getMessage().contains("reflejo"));
        }
        float[][] reflejo = new float[plana.length][3];
        for (int i = 0; i < plana.length; i++) {
            reflejo[i][0] = plana[i][0];
            reflejo[i][1] = plana[i][1];
            reflejo[i][2] = -plana[i][2];
        }
        try {
            KabschSolver.alinear(plana, reflejo);
            fail("el reflejo de una nube casi plana debe rechazarse");
        } catch (IllegalArgumentException e) {
            assertTrue(e.getMessage(), e.getMessage().contains("reflejo"));
        }
    }

    @Test
    public void rechazaPlanaParaSuTamano() {
        // 100 m de huella con 1 m de altura: quiralidad distinguible, pero
        // plana para su tamaño (condición RELATIVA, auditoría v4).
        float[][] plana = {
                {0, 0, 0.0f}, {100, 0, 1.0f}, {100, 100, 0.4f},
                {0, 100, 0.8f}, {50, 50, 0.2f}, {20, 60, 0.6f}};
        try {
            KabschSolver.alinear(plana, girada(plana));
            fail("nube plana para su tamaño debe rechazarse");
        } catch (IllegalArgumentException e) {
            assertTrue(e.getMessage(), e.getMessage().contains("plana para su tamaño"));
        }
    }

    @Test
    public void rechazaCorrespondenciasEspejo() {
        // 'hasta' es la reflexión x->-x de 'desde': ninguna rotación propia
        // la ajusta, el residual supera el máximo y se rechaza (nunca se
        // devuelve una transformación espejo).
        float[][] espejo = new float[base().length][3];
        for (int i = 0; i < espejo.length; i++) {
            espejo[i][0] = -base()[i][0];
            espejo[i][1] = base()[i][1];
            espejo[i][2] = base()[i][2];
        }
        try {
            KabschSolver.alinear(base(), espejo);
            fail("correspondencias espejo deben rechazarse");
        } catch (IllegalArgumentException e) {
            assertTrue(e.getMessage(), e.getMessage().contains("residual")
                    || e.getMessage().contains("espejo"));
        }
    }

    @Test
    public void rechazaResidualAlto() {
        // Correspondencias permutadas (etiquetas cruzadas entre anclas):
        // residual enorme -> no fiables.
        float[][] perm = base();
        float[] tmp = perm[0];
        perm[0] = perm[1];
        perm[1] = tmp;
        try {
            KabschSolver.alinear(base(), perm);
            fail("correspondencias cruzadas deben rechazarse");
        } catch (IllegalArgumentException e) {
            assertTrue(e.getMessage(), e.getMessage().contains("residual RMS"));
        }
    }
}
