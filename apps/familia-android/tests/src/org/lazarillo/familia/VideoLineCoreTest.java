package org.lazarillo.familia;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotEquals;
import static org.junit.Assert.assertTrue;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

/**
 * Videollamadas familiares (AbueloOS 3.4, MIT): claves personales y ámbito del
 * vínculo. Lógica pura: sin nube o sin mayor el ámbito es vacío (fail-closed).
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class VideoLineCoreTest {

    @Test
    public void token_generadoEsValidoYDistintoCadaVez() {
        String a = VideoLineCore.token();
        String b = VideoLineCore.token();
        assertTrue(VideoLineCore.validToken(a));
        assertTrue(VideoLineCore.validToken(b));
        assertNotEquals(a, b);
    }

    @Test
    public void token_rechazaAmbiguosYLongitudes() {
        assertFalse(VideoLineCore.validToken(null));
        assertFalse(VideoLineCore.validToken(""));
        assertFalse(VideoLineCore.validToken("ABCDEFGHJKLMNPQRSTUVWXYZ2")); // 25
        assertFalse(VideoLineCore.validToken("ABCDEFGHJKLMNPQRSTUVW")); // 23
        assertFalse(VideoLineCore.validToken("IBCDEFGHJKLMNPQRSTUVWXYZ")); // I ambigua
        assertFalse(VideoLineCore.validToken("OBCDEFGHJKLMNPQRSTUVWXYZ")); // O ambigua
        assertFalse(VideoLineCore.validToken("0BCDEFGHJKLMNPQRSTUVWXYZ")); // 0 ambiguo
        assertFalse(VideoLineCore.validToken("1BCDEFGHJKLMNPQRSTUVWXYZ")); // 1 ambiguo
        assertFalse(VideoLineCore.validToken("abcdefghjklmnpqrstuvwxyz")); // minúsculas
    }

    @Test
    public void scope_sinNubeOSinMayorEsVacio() {
        assertEquals("", VideoLineCore.scope("", "anon", "elder1"));
        assertEquals("", VideoLineCore.scope("http://x.supabase.co", "anon", "elder1"));
        assertEquals("", VideoLineCore.scope("https://x.supabase.co", "", "elder1"));
        assertEquals("", VideoLineCore.scope("https://x.supabase.co", "anon", ""));
        assertEquals("", VideoLineCore.scope(null, null, null));
    }

    @Test
    public void scope_estableYAtadoANubeYMayor() {
        String s = VideoLineCore.scope("https://x.supabase.co/", "anon", "elder1");
        assertFalse(s.isEmpty());
        assertEquals(s, VideoLineCore.scope("https://x.supabase.co", "anon", "elder1"));
        assertNotEquals(s, VideoLineCore.scope("https://y.supabase.co", "anon", "elder1"));
        assertNotEquals(s, VideoLineCore.scope("https://x.supabase.co", "anon", "elder2"));
    }

    @Test
    public void hashYDerive_deterministasYSeparadosPorProposito() throws Exception {
        assertEquals(VideoLineCore.hash("clave", "id"), VideoLineCore.hash("clave", "id"));
        assertNotEquals(VideoLineCore.hash("clave", "id"), VideoLineCore.hash("clave", "otro"));
        assertNotEquals(VideoLineCore.derive("clave", "key"), VideoLineCore.derive("clave", "channel"));
        // La clave derivada es base64 estándar de 32 bytes: la lee atob() en el WebView.
        assertEquals(32, java.util.Base64.getDecoder().decode(VideoLineCore.derive("clave", "key")).length);
    }
}
