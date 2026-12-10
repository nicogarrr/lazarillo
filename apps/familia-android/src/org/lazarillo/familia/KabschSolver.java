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
    /** Residual RMS máximo aceptable (m) entre correspondencias. */
    static final float MAX_RMS_M = 0.25f;
    /**
     * Condición RELATIVA de degeneración: autovalor mínimo / máximo de la
     * covarianza de la nube, exigido en AMBOS marcos. Una nube de 5 m con
     * 5 cm de altura da (0,05/5)^2 ~ 1e-4 y se rechaza igual que una
     * coplanar: el umbral absoluto de volumen solo no bastaba (auditoría v4).
     */
    static final double MIN_REL_SPREAD = 1e-3;
    /**
     * Separación mínima de quiralidad (auditoría v5): se acepta solo si el
     * ajuste REFLEJADO queda claramente peor que el propio — al menos el
     * doble de RMS y 0,10 m por encima. Si el reflejo gana o empata, los
     * datos no distinguen la alineación de su espejo y se rechaza.
     */
    static final float SEPARACION_QUIRALIDAD_M = 0.10f;
    static final float SEPARACION_QUIRALIDAD_FACTOR = 2.0f;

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
        validarFinitud(desde);
        validarFinitud(hasta);
        // Condición relativa de degeneración en ambos marcos: una nube muy
        // grande puede ser "plana para su tamaño" aunque supere umbrales
        // absolutos de volumen.
        if (condicionRelativa(desde) < MIN_REL_SPREAD || condicionRelativa(hasta) < MIN_REL_SPREAD)
            throw new IllegalArgumentException(
                    "geometría degenerada: la nube es casi plana para su tamaño");

        // Quiralidad por COMPARACIÓN (auditoría v5): se ajusta la rotación
        // propia y, aparte, el mejor ajuste REFLEJADO (rotación propia contra
        // el destino reflejado: cualquier transformación impropia se escribe
        // así). Se rechaza si el reflejo gana o si no hay separación fiable.
        Transform propia = ajustePropio(desde, hasta);
        Transform reflejada = ajustePropio(desde, reflejar(hasta));
        if (reflejada.rms < propia.rms * 0.8f)
            throw new IllegalArgumentException(String.format(
                    "las correspondencias encajan mejor con un REFLEJO (RMS %.2f m) que "
                    + "con una rotación (RMS %.2f m): solución espejo rechazada; revisa "
                    + "que las etiquetas no estén intercambiadas",
                    reflejada.rms, propia.rms));
        if (reflejada.rms < Math.max(SEPARACION_QUIRALIDAD_FACTOR * propia.rms,
                propia.rms + SEPARACION_QUIRALIDAD_M))
            throw new IllegalArgumentException(String.format(
                    "quiralidad no distinguible: la rotación (RMS %.2f m) y su reflejo "
                    + "(RMS %.2f m) encajan igual de bien; con la incertidumbre del "
                    + "registro no se puede saber cuál es la buena. Registra las anclas "
                    + "a alturas más separadas",
                    propia.rms, reflejada.rms));

        if (propia.rms > MAX_RMS_M)
            throw new IllegalArgumentException(String.format(
                    "correspondencias no fiables: residual RMS %.2f m (máx %.2f m); "
                    + "revisa que cada etiqueta se registró junto a SU ancla",
                    propia.rms, MAX_RMS_M));
        return propia;
    }

    /** Copia reflejada en z: cualquier impropia = propia ∘ este reflejo. */
    private static float[][] reflejar(float[][] pts) {
        float[][] out = new float[pts.length][3];
        for (int i = 0; i < pts.length; i++) {
            out[i][0] = pts[i][0];
            out[i][1] = pts[i][1];
            out[i][2] = -pts[i][2];
        }
        return out;
    }

    /** Ajuste de rotación PROPIA (Horn) + traslación, con su residual RMS. */
    private static Transform ajustePropio(float[][] desde, float[][] hasta) {
        int n = desde.length;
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

    /** Forma y finitud de TODAS las coordenadas (auditoría v4). */
    private static void validarFinitud(float[][] pts) {
        for (float[] p : pts) {
            if (p == null || p.length != 3)
                throw new IllegalArgumentException("correspondencia mal formada");
            for (int k = 0; k < 3; k++)
                if (Float.isNaN(p[k]) || Float.isInfinite(p[k]))
                    throw new IllegalArgumentException(
                            "coordenada no finita: correspondencia inservible, repite ese registro");
        }
    }

    /** Autovalores de la covarianza de la nube (dispersión por dirección). */
    private static double[] autovaloresCovarianza(float[][] pts) {
        double[] c = centroide(pts);
        double[][] cov = new double[3][3];
        for (float[] p : pts)
            for (int r = 0; r < 3; r++)
                for (int q = 0; q < 3; q++)
                    cov[r][q] += (p[r] - c[r]) * (p[q] - c[q]);
        for (int r = 0; r < 3; r++)
            for (int q = 0; q < 3; q++) cov[r][q] /= pts.length;
        return jacobiAutovalores(cov);
    }

    /** Condición relativa: autovalor mínimo / máximo de la covarianza. */
    private static double condicionRelativa(float[][] pts) {
        double[] ev = autovaloresCovarianza(pts);
        double mn = ev[0], mx = ev[0];
        for (double e : ev) { if (e < mn) mn = e; if (e > mx) mx = e; }
        if (mx <= 0.0) return 0.0;  // todos los puntos coinciden
        return mn / mx;
    }

    /** Autovalores de una simétrica 3x3 (Jacobi cíclico). */
    private static double[] jacobiAutovalores(double[][] a) {
        double[][] m = new double[3][3];
        for (int i = 0; i < 3; i++) System.arraycopy(a[i], 0, m[i], 0, 3);
        for (int sweep = 0; sweep < 64; sweep++) {
            int p = 0, q = 1;
            double mx = Math.abs(m[0][1]);
            if (Math.abs(m[0][2]) > mx) { mx = Math.abs(m[0][2]); p = 0; q = 2; }
            if (Math.abs(m[1][2]) > mx) { mx = Math.abs(m[1][2]); p = 1; q = 2; }
            if (mx < 1e-14) break;
            double theta = 0.5 * Math.atan2(2.0 * m[p][q], m[q][q] - m[p][p]);
            double c = Math.cos(theta), s = Math.sin(theta);
            for (int k = 0; k < 3; k++) {
                double mkp = m[k][p], mkq = m[k][q];
                m[k][p] = c * mkp - s * mkq;
                m[k][q] = s * mkp + c * mkq;
            }
            for (int k = 0; k < 3; k++) {
                double mpk = m[p][k], mqk = m[q][k];
                m[p][k] = c * mpk - s * mqk;
                m[q][k] = s * mpk + c * mqk;
            }
        }
        return new double[]{m[0][0], m[1][1], m[2][2]};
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
