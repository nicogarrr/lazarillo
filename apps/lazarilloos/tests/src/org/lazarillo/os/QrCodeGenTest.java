package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

import com.google.zxing.BinaryBitmap;
import com.google.zxing.LuminanceSource;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;

/**
 * El QR que pinta la app lo tiene que poder leer un móvil de verdad: se
 * decodifica con un lector QR real (ZXing, solo en pruebas) y se exige que el
 * contenido sea EXACTAMENTE la URL oficial.
 */
public class QrCodeGenTest {

    @Test
    public void elQrDeLaFuenteSeDecodificaALaUrlOficial() throws Exception {
        String url = "https://www.transportes.gob.es/";
        boolean[][] m = QrCodeGen.modulos(url);
        assertEquals(29, m.length); // versión 3
        assertEquals(29, m[0].length);
        String decodificado = decodifica(m);
        assertEquals(url, decodificado);
    }

    @Test
    public void rechazaTextosQueNoCaben() {
        StringBuilder largo = new StringBuilder();
        for (int i = 0; i < 43; i++) largo.append('a');
        try {
            QrCodeGen.modulos(largo.toString());
            org.junit.Assert.fail("debía rechazar > 42 bytes");
        } catch (IllegalArgumentException esperada) {
            assertTrue(true);
        }
    }

    private static String decodifica(boolean[][] m) throws Exception {
        int q = 4; // zona de silencio
        int esc = 10; // px por módulo: el detector no lee imágenes minúsculas
        int n = (m.length + 2 * q) * esc;
        final byte[] pix = new byte[n * n];
        java.util.Arrays.fill(pix, (byte) 0xFF);
        for (int i = 0; i < m.length; i++) {
            for (int j = 0; j < m.length; j++) {
                if (!m[i][j]) continue;
                for (int dy = 0; dy < esc; dy++) {
                    for (int dx = 0; dx < esc; dx++) {
                        pix[((i + q) * esc + dy) * n + (j + q) * esc + dx] = 0;
                    }
                }
            }
        }
        LuminanceSource src = new LuminanceSource(n, n) {
            @Override public byte[] getRow(int y, byte[] row) {
                if (row == null || row.length < n) row = new byte[n];
                System.arraycopy(pix, y * n, row, 0, n);
                return row;
            }
            @Override public byte[] getMatrix() {
                return pix;
            }
        };
        return new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(src))).getText();
    }
}
