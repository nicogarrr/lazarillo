package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.HashSet;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Banco local de frases grabadas (AbueloOS 3.4, MIT): solo frases exactas,
 * rutas siempre dentro del banco, y el índice empaquetado íntegro — cada
 * frase apunta a un mp3 que existe, cada mp3 está referenciado y las
 * licencias viajan con las voces.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class VoiceBankTest {

    @Test
    public void soloCarpetasDeBanco() {
        assertTrue(VoiceBank.isBankFolder("voz"));
        assertTrue(VoiceBank.isBankFolder("voz_es"));
        assertFalse(VoiceBank.isBankFolder("voz2"));
        assertFalse(VoiceBank.isBankFolder("VOZ"));
        assertFalse(VoiceBank.isBankFolder("../voz"));
        assertFalse(VoiceBank.isBankFolder(null));
    }

    @Test
    public void rutasSegurasDentroDelBanco() {
        assertTrue(VoiceBank.isSafeAssetPath("voz", "voz/00cf8ed1456282af.mp3"));
        assertFalse(VoiceBank.isSafeAssetPath("voz", "voz/../secreto.mp3"));
        assertFalse(VoiceBank.isSafeAssetPath("voz", "voz/sub/uno.mp3"));
        assertFalse(VoiceBank.isSafeAssetPath("voz", "otra/uno.mp3"));
        assertFalse(VoiceBank.isSafeAssetPath("voz", "voz/uno.wav"));
        assertFalse(VoiceBank.isSafeAssetPath("voz", "/voz/uno.mp3"));
        assertFalse(VoiceBank.isSafeAssetPath("voz", null));
    }

    @Test
    public void normalizaSoloEspaciosDeLosBordes() {
        assertEquals("Hola.", VoiceBank.normalize("  Hola.  "));
        assertEquals("", VoiceBank.normalize(null));
        assertEquals("Hola.  ¿Qué tal?", VoiceBank.normalize("Hola.  ¿Qué tal?"));
    }

    @Test
    public void indiceEmpaquetadoIntegroYConLicencias() throws Exception {
        File voz = voiceDir();
        String index = new String(Files.readAllBytes(
                new File(voz, "index.json").toPath()), StandardCharsets.UTF_8);
        Matcher refs = Pattern.compile("\"(voz/[a-zA-Z0-9_-]+[.]mp3)\"").matcher(index);
        Set<String> referenced = new HashSet<>();
        while (refs.find()) referenced.add(refs.group(1));
        assertTrue("índice con frases grabadas", referenced.size() >= 150);
        for (String ref : referenced) {
            File mp3 = new File(voz.getParentFile(), ref);
            assertTrue("falta el mp3 referenciado " + ref, mp3.isFile() && mp3.length() > 0);
        }
        File[] files = voz.listFiles((dir, name) -> name.endsWith(".mp3"));
        assertTrue(files != null && files.length > 0);
        for (File mp3 : files) {
            assertTrue("mp3 sin frase en el índice: " + mp3.getName(),
                    referenced.contains("voz/" + mp3.getName()));
        }
        assertEquals(referenced.size(), files.length);
        // La licencia de las voces y su procedencia viajan con los mp3.
        for (String notice : new String[]{"LICENSE.txt", "AVISOS.txt", "Apache-2.0.txt"}) {
            File f = new File(voz, notice);
            assertTrue("falta " + notice, f.isFile() && f.length() > 0);
        }
        String license = new String(Files.readAllBytes(
                new File(voz, "LICENSE.txt").toPath()), StandardCharsets.UTF_8);
        assertTrue(license.contains("MIT License"));
        assertTrue(license.contains("AbueloOS contributors"));
    }

    /** Localiza tools/voice_assets/voz subiendo desde el directorio de trabajo. */
    private static File voiceDir() {
        File dir = new File(System.getProperty("user.dir")).getAbsoluteFile();
        for (int i = 0; i < 6 && dir != null; i++) {
            File candidate = new File(dir, "apps/lazarilloos/tools/voice_assets/voz");
            if (candidate.isDirectory()) return candidate;
            candidate = new File(dir, "tools/voice_assets/voz");
            if (candidate.isDirectory()) return candidate;
            candidate = new File(dir, "../tools/voice_assets/voz");
            if (candidate.isDirectory()) return candidate;
            dir = dir.getParentFile();
        }
        fail("no se encontró tools/voice_assets/voz desde " + System.getProperty("user.dir"));
        return null;
    }
}
