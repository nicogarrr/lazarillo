package org.lazarillo.os;

import android.content.res.AssetManager;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.HashMap;
import java.util.Iterator;
import java.util.Map;
import java.util.regex.Pattern;

/**
 * Banco local de frases grabadas (sin conexión), importado de AbueloOS 3.4
 * ({@code htsecurity/movil-abuelos}, commit {@code ec3ff0d}, licencia MIT;
 * ver {@code tools/voice_assets/voz/LICENSE.txt} y {@code AVISOS.txt} y el
 * NOTICE de la raíz) y adaptado al paquete {@code org.lazarillo.os}.
 *
 * <p>Solo una frase completa y exacta puede elegir una grabación: nunca se
 * trocea ni se aproxima texto, así que una frase nueva o con datos variables
 * (nombres, horas, medicinas) sigue yendo al TTS de {@link VoiceSpeaker}.
 * Si el banco no está empaquetado o el índice está dañado, {@link #find}
 * devuelve {@code null} y se usa la síntesis local de siempre.
 */
final class VoiceBank {
    /** Tope del índice: un index.json corrupto o gigante no debe agotar memoria. */
    private static final int MAX_INDEX_BYTES = 1024 * 1024;
    private static final Pattern BANK_FOLDER = Pattern.compile("voz(?:_[a-z0-9]+)?");

    private static Map<String, String> index;

    private VoiceBank() {}

    /** Ruta de asset ({@code voz/<hash>.mp3}) para la frase exacta, o null. */
    static synchronized String find(AssetManager assets, String sentence) {
        if (assets == null || sentence == null) return null;
        ensureLoaded(assets);
        return index.get(normalize(sentence));
    }

    /** Número de frases grabadas disponibles (0 si el banco no está). */
    static synchronized int count(AssetManager assets) {
        if (assets == null) return 0;
        ensureLoaded(assets);
        return index.size();
    }

    private static void ensureLoaded(AssetManager assets) {
        if (index != null) return;
        index = new HashMap<>();
        try {
            String[] folders = assets.list("");
            if (folders != null) {
                for (String folder : folders) {
                    if (isBankFolder(folder)) load(assets, folder);
                }
            }
        } catch (IOException ignored) {
            // Sin banco: VoiceSpeaker sintetiza en local, como hasta ahora.
        }
    }

    private static void load(AssetManager assets, String folder) {
        try (InputStream in = assets.open(folder + "/index.json")) {
            ByteArrayOutputStream data = new ByteArrayOutputStream();
            byte[] buffer = new byte[8192];
            int count;
            while ((count = in.read(buffer)) != -1) {
                if (data.size() + count > MAX_INDEX_BYTES) return;
                data.write(buffer, 0, count);
            }
            JSONObject entries = new JSONObject(data.toString("UTF-8"));
            Iterator<String> keys = entries.keys();
            while (keys.hasNext()) {
                String text = keys.next();
                String file = entries.optString(text);
                if (isSafeAssetPath(folder, file)) index.put(normalize(text), file);
            }
        } catch (IOException | JSONException ignored) {
            // Un banco dañado no impide usar los demás ni el TTS.
        }
    }

    // ---- Reglas puras (probables sin Android) --------------------------------

    static String normalize(String sentence) {
        return sentence == null ? "" : sentence.trim();
    }

    static boolean isBankFolder(String folder) {
        return folder != null && BANK_FOLDER.matcher(folder).matches();
    }

    /**
     * Solo se aceptan rutas {@code <banco>/<nombre>.mp3} sin directorios ni
     * {@code ..}: el índice es datos, no debe poder apuntar fuera del banco.
     */
    static boolean isSafeAssetPath(String folder, String file) {
        if (!isBankFolder(folder) || file == null) return false;
        return Pattern.compile(Pattern.quote(folder) + "/[a-zA-Z0-9_-]+[.]mp3")
                .matcher(file).matches();
    }
}
