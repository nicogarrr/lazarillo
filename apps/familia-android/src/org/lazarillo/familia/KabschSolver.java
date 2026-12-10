package org.lazarillo.familia;

/**
 * Alineación rígida ARCore <-> autocal (solver Kabsch/Horn, lógica pura).
 *
 * Para qué: la malla de anclas se autolocaliza en un marco propio con
 * orientación arbitraria (autocal A2A) y el registro del alta da las mismas
 * anclas en el marco ARCore del móvil. Este solver calcula la ROTACIÓN
 * PROPIA (det +1, nunca espejo) + traslación que lleva un marco al otro, y
 * el residual RMS que dice si las correspondencias son fiables.
 *
 * Fail-closed (auditoría): geometría degenerada (coplanar/coincidente),
 * correspondencias espejo y residual alto se RECHAZAN con motivo honesto;
 * nunca se devuelve una transformación que no se puede defender.
 *
 * NO es una medida de precisión física de la instalación: el residual RMS
 * solo dice cuánto se parecen los DOS juegos de correspondencias entre sí.
 */
final class KabschSolver {
    private KabschSolver() {}

    static final int MIN_PUNTOS = 4;
    /** Volumen mínimo del mejor tetraedro (m^3): coplanaridad numérica. */
    static final float MIN_VOL_M3 = 0.005f;
    /** Residual RMS máximo aceptable (m) entre correspondencias. */
    static final float MAX_RMS_M = 0.25f;

    /** Transformación rígida: R rotación propia 3x3 (det +1), t traslación. */
    static final class Transform {
        final float[][] r;
        final float[] t;
        final float rms;  // residual RMS (m) sobre las correspondencias
        final int n;

        Transform(float[][] r, float[] t, float rms, int n) {
            this.r = r;
            this.t = t;
            this.rms = rms;
            this.n = n;
        }
    }

    /**
     * Alinea 'desde' -> 'hasta' (correspondencias punto a punto, mismo orden).
     * @throws IllegalArgumentException si hay menos de MIN_PUNTOS, geometría
     *         degenerada, solución espejo o residual alto.
     */
    static Transform alinear(float[][] desde, float[][] hasta) {
        if (desde == null || hasta == null || desde.length != hasta.length)
            throw new IllegalArgumentException("correspondencias mal formadas");
        int n = desde.length;
        if (n < MIN_PUNTOS)
            throw new IllegalArgumentException(
                    "hacen falta al menos " + MIN_PUNTOS + " correspondencias");
        if (mejorVolumen(desde) < MIN_VOL_M3 || mejorVolumen(hasta) < MIN_VOL_M3)
            throw new IllegalArgumentException(
                    "geometría degenerada: los puntos casi forman un plano o coinciden");

        double[] cp = centroide(desde);
        double[] cq = centroide(hasta);

        // Covarianza H = sum (p - cp) (q - cq)^T
        double[][] h = new double[3][3];
        for (int i = 0; i < n; i++) {
            float[] p = desde[i], q = hasta[i];
            for (int r = 0; r < 3; r++)
                for (int c = 0; c < 3; c++)
                    h[r][c] += (p[r] - cp[r]) * (q[c] - cq[c]);
        }

        // Matriz simétrica 4x4 de Horn (1987); su autovector principal es el
        // cuaternión de la rotación óptima PROPIA (det +1 por construcción).
        double tr = h[0][0] + h[1][1] + h[2][2];
        double[][] nn = {
                {tr, h[1][2] - h[2][1], h[2][0] - h[0][2], h[0][1] - h[1][0]},
                {h[1][2] - h[2][1], h[0][0] - h[1][1] - h[2][2], h[0][1] + h[1][0], h[2][0] + h[0][2]},
                {h[2][0] - h[0][2], h[0][1] + h[1][0], -h[0][0] + h[1][1] - h[2][2], h[1][2] + h[2][1]},
                {h[0][1] - h[1][0], h[2][0] + h[0][2], h[1][2] + h[2][1], -h[0][0] - h[1][1] + h[2][2]}
        };
        double[] q = autovectorPrincipal(nn);  // (w, x, y, z)

        float[][] r = rotacionDeCuaternion(q);
        if (determinante(r) <= 0.0f)  // defensivo: el método de Horn nunca lo produce
            throw new IllegalArgumentException("solución espejo rechazada");

        float[] t = new float[3];
        for (int i = 0; i < 3; i++) {
            t[i] = (float) cq[i];
            for (int j = 0; j < 3; j++) t[i] -= r[i][j] * (float) cp[j];
        }
        Transform out = new Transform(r, t, 0.0f, n);

        double se = 0.0;
        for (int i = 0; i < n; i++) {
            float[] ap = aplicar(out, desde[i]);
            for (int k = 0; k < 3; k++) {
                double d = ap[k] - hasta[i][k];
                se += d * d;
            }
        }
        float rms = (float) Math.sqrt(se / (3.0 * n));
        if (rms > MAX_RMS_M)
            throw new IllegalArgumentException(String.format(
                    "correspondencias no fiables: residual RMS %.2f m (máx %.2f m); "
                    + "revisa que cada etiqueta se registró junto a SU ancla",
                    rms, MAX_RMS_M));
        return new Transform(r, t, rms, n);
    }

    /** Aplica la transformación: R p + t. */
    static float[] aplicar(Transform tr, float[] p) {
        float[] out = new float[3];
        for (int i = 0; i < 3; i++) {
            out[i] = tr.t[i];
            for (int j = 0; j < 3; j++) out[i] += tr.r[i][j] * p[j];
        }
        return out;
    }

    private static double[] centroide(float[][] pts) {
        double[] c = new double[3];
        for (float[] p : pts) for (int k = 0; k < 3; k++) c[k] += p[k];
        for (int k = 0; k < 3; k++) c[k] /= pts.length;
        return c;
    }

    /** Mejor volumen de tetraedro entre cuartetos (coplanaridad numérica). */
    static float mejorVolumen(float[][] pts) {
        float best = 0.0f;
        int n = pts.length;
        for (int i = 0; i < n; i++)
            for (int j = i + 1; j < n; j++)
                for (int k = j + 1; k < n; k++)
                    for (int l = k + 1; l < n; l++) {
                        float v = volumenTetra(pts[i], pts[j], pts[k], pts[l]);
                        if (v > best) best = v;
                    }
        return best;
    }

    private static float volumenTetra(float[] a, float[] b, float[] c, float[] d) {
        float ux = b[0] - a[0], uy = b[1] - a[1], uz = b[2] - a[2];
        float vx = c[0] - a[0], vy = c[1] - a[1], vz = c[2] - a[2];
        float wx = d[0] - a[0], wy = d[1] - a[1], wz = d[2] - a[2];
        float cx = uy * vz - uz * vy, cy = uz * vx - ux * vz, cz = ux * vy - uy * vx;
        return Math.abs(cx * wx + cy * wy + cz * wz) / 6.0f;
    }

    /** Autovector del mayor autovalor de una simétrica 4x4 (Jacobi cíclico). */
    private static double[] autovectorPrincipal(double[][] a) {
        int n = 4;
        double[][] m = new double[n][n];
        double[][] v = new double[n][n];
        for (int i = 0; i < n; i++) {
            System.arraycopy(a[i], 0, m[i], 0, n);
            v[i][i] = 1.0;
        }
        for (int sweep = 0; sweep < 64; sweep++) {
            int p = 0, q = 1;
            double mx = 0.0;
            for (int i = 0; i < n; i++)
                for (int j = i + 1; j < n; j++)
                    if (Math.abs(m[i][j]) > mx) { mx = Math.abs(m[i][j]); p = i; q = j; }
            if (mx < 1e-12) break;
            double theta = 0.5 * Math.atan2(2.0 * m[p][q], m[q][q] - m[p][p]);
            double c = Math.cos(theta), s = Math.sin(theta);
            for (int k = 0; k < n; k++) {
                double mkp = m[k][p], mkq = m[k][q];
                m[k][p] = c * mkp - s * mkq;
                m[k][q] = s * mkp + c * mkq;
            }
            for (int k = 0; k < n; k++) {
                double mpk = m[p][k], mqk = m[q][k];
                m[p][k] = c * mpk - s * mqk;
                m[q][k] = s * mpk + c * mqk;
            }
            for (int k = 0; k < n; k++) {
                double vkp = v[k][p], vkq = v[k][q];
                v[k][p] = c * vkp - s * vkq;
                v[k][q] = s * vkp + c * vkq;
            }
        }
        int best = 0;
        for (int i = 1; i < n; i++) if (m[i][i] > m[best][best]) best = i;
        double[] q = new double[n];
        double norm = 0.0;
        for (int i = 0; i < n; i++) { q[i] = v[i][best]; norm += q[i] * q[i]; }
        norm = Math.sqrt(norm);
        if (norm < 1e-12) throw new IllegalArgumentException("solver sin solución estable");
        for (int i = 0; i < n; i++) q[i] /= norm;
        if (q[0] < 0) for (int i = 0; i < n; i++) q[i] = -q[i];  // signo canónico
        return q;
    }

    private static float[][] rotacionDeCuaternion(double[] q) {
        double w = q[0], x = q[1], y = q[2], z = q[3];
        return new float[][]{
                {(float) (1 - 2 * (y * y + z * z)), (float) (2 * (x * y - w * z)), (float) (2 * (x * z + w * y))},
                {(float) (2 * (x * y + w * z)), (float) (1 - 2 * (x * x + z * z)), (float) (2 * (y * z - w * x))},
                {(float) (2 * (x * z - w * y)), (float) (2 * (y * z + w * x)), (float) (1 - 2 * (x * x + y * y))}
        };
    }

    private static float determinante(float[][] r) {
        return r[0][0] * (r[1][1] * r[2][2] - r[1][2] * r[2][1])
                - r[0][1] * (r[1][0] * r[2][2] - r[1][2] * r[2][0])
                + r[0][2] * (r[1][0] * r[2][1] - r[1][1] * r[2][0]);
    }
}
