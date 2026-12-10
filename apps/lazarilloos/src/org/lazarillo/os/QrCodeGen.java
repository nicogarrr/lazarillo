package org.lazarillo.os;

import java.nio.charset.StandardCharsets;

/**
 * Generador mínimo de QR (versión 3, 29x29, corrección de errores M, modo
 * byte, un solo bloque) para pintar en la propia pantalla SIN librerías
 * externas ni abrir otras apps: la familia lo escanea con SU móvil.
 * Capacidad: hasta 42 bytes UTF-8 (la URL oficial usa 30).
 * [medido 10 dic: decodificado con un lector QR en las pruebas]
 */
final class QrCodeGen {

    private static final int VERSION = 3;
    private static final int SIZE = 29;         // 17 + 4*VERSION
    private static final int DATA_CW = 44;      // v3-M
    private static final int EC_CW = 26;        // v3-M
    private static final int MAX_BYTES = 42;    // 44 - 2 (modo + cuenta)

    private QrCodeGen() {}

    /** Matriz de módulos (true = oscuro), sin zona de silencio. */
    static boolean[][] modulos(String texto) {
        byte[] datos = texto.getBytes(StandardCharsets.UTF_8);
        if (datos.length > MAX_BYTES) {
            throw new IllegalArgumentException("QR v3-M admite hasta " + MAX_BYTES + " bytes");
        }
        byte[] cw = new byte[DATA_CW];
        int bit = 0;
        bit = ponBits(cw, bit, 0b0100, 4);          // modo byte
        bit = ponBits(cw, bit, datos.length, 8);    // cuenta (v1-9: 8 bits)
        for (byte b : datos) bit = ponBits(cw, bit, b & 0xFF, 8);
        int capacidad = DATA_CW * 8;
        bit = ponBits(cw, bit, 0, Math.min(4, capacidad - bit)); // terminador
        while (bit % 8 != 0) bit = ponBits(cw, bit, 0, 1);
        boolean par = false;
        while (bit < capacidad) {                    // relleno EC/11
            bit = ponBits(cw, bit, par ? 0x11 : 0xEC, 8);
            par = !par;
        }
        byte[] ec = reedSolomon(cw, EC_CW);
        byte[] todo = new byte[DATA_CW + EC_CW];
        System.arraycopy(cw, 0, todo, 0, DATA_CW);
        System.arraycopy(ec, 0, todo, DATA_CW, EC_CW);

        boolean[][] fija = new boolean[SIZE][SIZE];   // patrones de función
        boolean[][] m = new boolean[SIZE][SIZE];
        finder(m, fija, 0, 0);
        finder(m, fija, SIZE - 7, 0);
        finder(m, fija, 0, SIZE - 7);
        for (int i = 8; i < SIZE - 8; i++) {          // timing
            m[6][i] = m[i][6] = (i % 2 == 0);
            fija[6][i] = fija[i][6] = true;
        }
        alineacion(m, fija, 22, 22);                  // v3: un patrón
        m[SIZE - 8][8] = true;                        // módulo oscuro fijo
        fija[SIZE - 8][8] = true;
        reservaFormato(fija);

        // Datos en zigzag desde la esquina inferior derecha.
        int bitPos = 0;
        int totalBits = todo.length * 8;
        for (int col = SIZE - 1; col > 0; col -= 2) {
            if (col == 6) col--;
            // La dirección alterna por PAREJA de columnas (la pareja de más a
            // la derecha sube); contarla así no se desajusta al saltar la 6.
            int pareja = (SIZE - 1 - col) / 2;
            for (int k = 0; k < SIZE; k++) {
                int fila = (pareja % 2 == 0) ? (SIZE - 1 - k) : k;
                for (int c = 0; c < 2; c++) {
                    int x = col - c;
                    if (fija[fila][x]) continue;
                    if (bitPos < totalBits) {
                        m[fila][x] = ((todo[bitPos / 8] >> (7 - bitPos % 8)) & 1) == 1;
                        bitPos++;
                    }
                }
            }
        }

        // Máscara: se evalúan las 8 y se queda la de menor penalización.
        int mejorMascara = 0;
        int mejorPena = Integer.MAX_VALUE;
        boolean[][] mejor = null;
        for (int mascara = 0; mascara < 8; mascara++) {
            boolean[][] cand = new boolean[SIZE][SIZE];
            for (int i = 0; i < SIZE; i++) {
                for (int j = 0; j < SIZE; j++) {
                    cand[i][j] = m[i][j] ^ (!fija[i][j] && aplicaMascara(mascara, i, j));
                }
            }
            int pena = penalizacion(cand);
            if (pena < mejorPena) { mejorPena = pena; mejorMascara = mascara; mejor = cand; }
        }
        escribeFormato(mejor, fija, mejorMascara);
        return mejor;
    }

    private static int ponBits(byte[] cw, int bit, int valor, int n) {
        for (int i = n - 1; i >= 0; i--) {
            if (((valor >> i) & 1) == 1) cw[bit / 8] |= (byte) (1 << (7 - bit % 8));
            bit++;
        }
        return bit;
    }

    // --- GF(256) con polinomio primitivo 0x11D ---
    private static final int[] EXP = new int[512];
    private static final int[] LOG = new int[256];
    static {
        int x = 1;
        for (int i = 0; i < 255; i++) {
            EXP[i] = x;
            LOG[x] = i;
            x <<= 1;
            if ((x & 0x100) != 0) x ^= 0x11D;
        }
        for (int i = 255; i < 512; i++) EXP[i] = EXP[i - 255];
    }

    private static int mul(int a, int b) {
        return (a == 0 || b == 0) ? 0 : EXP[LOG[a] + LOG[b]];
    }

    /** Resto de dividir el polinomio de datos entre el generador de grado n. */
    private static byte[] reedSolomon(byte[] datos, int n) {
        int[] gen = new int[n + 1];
        gen[0] = 1;
        for (int i = 0; i < n; i++) { // multiplica por (x - alfa^i)
            for (int j = i + 1; j > 0; j--) {
                gen[j] = gen[j - 1] ^ (j == i + 1 ? 0 : mul(gen[j], EXP[i]));
            }
            gen[0] = mul(gen[0], EXP[i]);
        }
        int[] resto = new int[n];
        for (byte dato : datos) {
            int factor = (dato & 0xFF) ^ resto[0];
            System.arraycopy(resto, 1, resto, 0, n - 1);
            resto[n - 1] = 0;
            for (int j = 0; j < n; j++) {
                resto[j] ^= mul(gen[n - 1 - j], factor); // gen sin el término x^n
            }
        }
        byte[] out = new byte[n];
        for (int i = 0; i < n; i++) out[i] = (byte) resto[i];
        return out;
    }

    private static void finder(boolean[][] m, boolean[][] fija, int x0, int y0) {
        for (int dy = -1; dy <= 7; dy++) {
            for (int dx = -1; dx <= 7; dx++) {
                int x = x0 + dx, y = y0 + dy;
                if (x < 0 || y < 0 || x >= SIZE || y >= SIZE) continue;
                boolean borde = dx == -1 || dx == 7 || dy == -1 || dy == 7;
                boolean anillo = dx == 0 || dx == 6 || dy == 0 || dy == 6;
                boolean centro = dx >= 2 && dx <= 4 && dy >= 2 && dy <= 4;
                m[y][x] = !borde && (anillo || centro);
                fija[y][x] = true;
            }
        }
    }

    private static void alineacion(boolean[][] m, boolean[][] fija, int cx, int cy) {
        for (int dy = -2; dy <= 2; dy++) {
            for (int dx = -2; dx <= 2; dx++) {
                int r = Math.max(Math.abs(dx), Math.abs(dy));
                m[cy + dy][cx + dx] = (r != 1);
                fija[cy + dy][cx + dx] = true;
            }
        }
    }

    private static void reservaFormato(boolean[][] fija) {
        for (int i = 0; i <= 8; i++) {
            if (i != 6) { fija[8][i] = true; fija[i][8] = true; }
        }
        for (int i = 0; i < 8; i++) {
            fija[8][SIZE - 1 - i] = true;
            fija[SIZE - 1 - i][8] = true;
        }
    }

    private static boolean aplicaMascara(int mascara, int i, int j) {
        switch (mascara) {
            case 0: return (i + j) % 2 == 0;
            case 1: return i % 2 == 0;
            case 2: return j % 3 == 0;
            case 3: return (i + j) % 3 == 0;
            case 4: return (i / 2 + j / 3) % 2 == 0;
            case 5: return (i * j) % 2 + (i * j) % 3 == 0;
            case 6: return ((i * j) % 2 + (i * j) % 3) % 2 == 0;
            default: return ((i * j) % 3 + (i + j) % 2) % 2 == 0;
        }
    }

    /** Información de formato: nivel M (00) + máscara, BCH(15,5) y máscara fija. */
    private static int formatoBits(int mascara) {
        int datos = mascara; // EC nivel M = 00 en los dos bits altos
        int v = datos << 10;
        int g = 0b10100110111;
        for (int i = 14; i >= 10; i--) {
            if (((v >> i) & 1) == 1) v ^= g << (i - 10);
        }
        return ((datos << 10) | v) ^ 0b101010000010010;
    }

    private static void escribeFormato(boolean[][] m, boolean[][] fija, int mascara) {
        int f = formatoBits(mascara);
        for (int i = 0; i <= 5; i++) m[8][i] = bit(f, i);
        m[8][7] = bit(f, 6);
        m[8][8] = bit(f, 7);
        m[7][8] = bit(f, 8);
        for (int i = 9; i <= 14; i++) m[14 - i][8] = bit(f, i);
        // Copia inferior izquierda: bits 0-6 en la columna 8 (filas 28..22);
        // la fila 21 de esa columna es el módulo oscuro fijo, no un bit.
        for (int i = 0; i <= 6; i++) m[SIZE - 1 - i][8] = bit(f, i);
        m[SIZE - 8][8] = true;
        // Copia superior derecha: bits 7-14 en la fila 8 (columnas 21..28).
        for (int i = 7; i <= 14; i++) m[8][SIZE - 15 + i] = bit(f, i);
    }

    private static boolean bit(int v, int i) {
        return ((v >> (14 - i)) & 1) == 1;
    }

    // Penalización ISO/IEC 18004 (reglas 1-4) para elegir la máscara.
    private static int penalizacion(boolean[][] m) {
        int pena = 0;
        for (int i = 0; i < SIZE; i++) {
            pena += penaRacha(m[i]);
            boolean[] col = new boolean[SIZE];
            for (int j = 0; j < SIZE; j++) col[j] = m[j][i];
            pena += penaRacha(col);
        }
        for (int i = 0; i < SIZE - 1; i++) {
            for (int j = 0; j < SIZE - 1; j++) {
                if (m[i][j] == m[i][j + 1] && m[i][j] == m[i + 1][j]
                        && m[i][j] == m[i + 1][j + 1]) pena += 3;
            }
        }
        for (int i = 0; i < SIZE; i++) {
            pena += penaPatron(m[i]);
            boolean[] col = new boolean[SIZE];
            for (int j = 0; j < SIZE; j++) col[j] = m[j][i];
            pena += penaPatron(col);
        }
        int oscuros = 0;
        for (boolean[] fila : m) for (boolean b : fila) if (b) oscuros++;
        int pct = oscuros * 100 / (SIZE * SIZE);
        pena += Math.abs(pct - 50) / 5 * 10;
        return pena;
    }

    private static int penaRacha(boolean[] linea) {
        int pena = 0, racha = 1;
        for (int i = 1; i <= linea.length; i++) {
            if (i < linea.length && linea[i] == linea[i - 1]) {
                racha++;
            } else {
                if (racha >= 5) pena += 3 + (racha - 5);
                racha = 1;
            }
        }
        return pena;
    }

    private static int penaPatron(boolean[] linea) {
        int pena = 0;
        boolean[] patron = {true, false, true, true, true, false, true};
        for (int i = 0; i + 7 <= linea.length; i++) {
            boolean igual = true;
            for (int k = 0; k < 7; k++) if (linea[i + k] != patron[k]) { igual = false; break; }
            if (!igual) continue;
            boolean claroAntes = i >= 4 && !linea[i - 1] && !linea[i - 2] && !linea[i - 3] && !linea[i - 4];
            boolean claroDespues = i + 11 <= linea.length && !linea[i + 7] && !linea[i + 8]
                    && !linea[i + 9] && !linea[i + 10];
            if (claroAntes || claroDespues) pena += 40;
        }
        return pena;
    }
}
