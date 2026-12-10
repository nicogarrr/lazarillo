package org.lazarillo.familia;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Enlace familia ⇄ LazarilloOS («que las familias puedan estar enlazadas con LazarilloOS,
 * desde Android como desde iPhone»). Lógica pura detrás de FamilyLinkDialog: validaciones,
 * cuerpo de la Edge Function family-join (con rate limit) y parseo de las respuestas de las
 * RPC de la migración 008 (lazarillo_family_state / lazarillo_create_family / lazarillo_add_elder).
 * Sin Android ni red: los tests de host lo cubren entero. Espejo de FamilyLinkView.swift (iPhone).
 */
final class FamilyLinkCore {
    private FamilyLinkCore() {}

    /** Un mayor dentro del estado de enlace. */
    static final class ElderInfo {
        final String id;
        final String name;
        /** Edad en años; -1 cuando la ficha no la tiene. */
        final int age;
        /** true si ya tiene su LazarilloOS enlazado (migración 010). */
        final boolean deviceLinked;
        /** Código de vinculación pendiente; "" si no hay o si no llega (un viewer no lo ve). */
        final String deviceCode;

        ElderInfo(String id, String name, int age, boolean deviceLinked, String deviceCode) {
            this.id = id;
            this.name = name;
            this.age = age;
            this.deviceLinked = deviceLinked;
            this.deviceCode = deviceCode == null ? "" : deviceCode;
        }
    }

    /** Estado de enlace del usuario: su familia, su rol y los mayores enlazados. */
    static final class State {
        final String familyId;
        final String familyName;
        final String inviteCode;
        /** admin | viewer | device. */
        final String role;
        final int members;
        final List<ElderInfo> elders;

        State(String familyId, String familyName, String inviteCode, String role, int members,
              List<ElderInfo> elders) {
            this.familyId = familyId;
            this.familyName = familyName;
            this.inviteCode = inviteCode;
            this.role = role;
            this.members = members;
            this.elders = elders;
        }

        boolean isAdmin() {
            return "admin".equals(role);
        }
    }

    /**
     * Código de invitación aceptable: 4-32 letras o dígitos. La base genera 8 hex minúsculas y
     * la comparación en el servidor ignora las mayúsculas del código tecleado.
     */
    static boolean validInviteCode(String code) {
        if (code == null) return false;
        return code.trim().toLowerCase(Locale.ROOT).matches("[a-z0-9]{4,32}");
    }

    /** Nombre de elder aceptable para el alta (la RPC pide al menos 2 letras; el id lo genera el servidor). */
    static boolean validElderName(String name) {
        return name != null && name.trim().length() >= 2;
    }

    /** Edad opcional del alta: vacía o un entero entre 0 y 130. */
    static boolean validAge(String raw) {
        if (raw == null || raw.trim().isEmpty()) return true;
        try {
            int age = Integer.parseInt(raw.trim());
            return age >= 0 && age <= 130;
        } catch (NumberFormatException e) {
            return false;
        }
    }

    /**
     * El id devuelto por rpc/lazarillo_add_elder: PostgREST sirve el text como escalar JSON
     * ("carmen-a1b2c3"). "" si el cuerpo no es un id con esa forma (nombre-sufijo hex).
     */
    static String parseElderId(String body) {
        if (body == null) return "";
        String b = body.trim();
        try {
            if (b.startsWith("\"")) {
                b = new JSONObject("{\"v\":" + b + "}").optString("v", "");
            }
        } catch (Exception e) {
            return "";
        }
        return b.matches("[a-z0-9][a-z0-9-]{1,30}[0-9a-f]{6}") ? b : "";
    }

    /**
     * El código devuelto por rpc/lazarillo_device_invite: PostgREST sirve el text como escalar
     * JSON ("a1b2c3d4e5f6"). "" si el cuerpo no es un código con esa forma (12 hex).
     */
    static String parseDeviceCode(String body) {
        if (body == null) return "";
        String b = body.trim();
        try {
            if (b.startsWith("\"")) {
                b = new JSONObject("{\"v\":" + b + "}").optString("v", "");
            }
        } catch (Exception e) {
            return "";
        }
        return b.matches("[0-9a-fA-F]{12}") ? b.toLowerCase(Locale.ROOT) : "";
    }

    /** Cuerpo de functions/v1/family-join: {invite_code}. */
    static String joinBody(String inviteCode) {
        JSONObject o = new JSONObject();
        try {
            o.put("invite_code", inviteCode == null ? "" : inviteCode.trim());
        } catch (JSONException ignored) {
            // texto y booleanos nunca fallan
        }
        return o.toString();
    }

    /**
     * Parsea la respuesta de rpc/lazarillo_family_state: el jsonb del estado, o "null" (y cualquier
     * cuerpo no válido) cuando el usuario aún no está en ninguna familia.
     */
    static State parseState(String body) {
        if (body == null) return null;
        String b = body.trim();
        if (b.isEmpty() || "null".equals(b)) return null;
        try {
            JSONObject o = new JSONObject(b);
            List<ElderInfo> elders = new ArrayList<>();
            JSONArray arr = o.optJSONArray("elders");
            if (arr != null) {
                for (int i = 0; i < arr.length(); i++) {
                    JSONObject e = arr.optJSONObject(i);
                    if (e == null) continue;
                    // device_linked/device_code llegan con la migración 010; un servidor sin
                    // ella no los manda y optBoolean/optString dan los valores por defecto.
                    elders.add(new ElderInfo(e.optString("id", ""), e.optString("name", ""),
                            e.has("age") && !e.isNull("age") ? e.optInt("age", -1) : -1,
                            e.optBoolean("device_linked", false),
                            e.isNull("device_code") ? "" : e.optString("device_code", "")));
                }
            }
            return new State(o.optString("family_id", ""), o.optString("family_name", ""),
                    o.optString("invite_code", ""), o.optString("role", ""),
                    o.optInt("members", 0), elders);
        } catch (Exception e) {
            return null;
        }
    }

    /**
     * Motivo en español para un fallo de las RPC de enlace o del alta de cuenta. PostgREST
     * envuelve el raise de la función en {"message": "...", ...}; si no se puede leer, un
     * genérico por status.
     */
    static String describeError(int status, String body) {
        String msg = "";
        if (body != null) {
            try {
                JSONObject o = new JSONObject(body);
                msg = o.optString("message", o.optString("error", ""));
            } catch (Exception ignored) {
                // cuerpo no JSON
            }
        }
        if (status == 429 || msg.toLowerCase(Locale.ROOT).contains("rate limit")
                || msg.toLowerCase(Locale.ROOT).contains("too many")) {
            return "demasiados intentos seguidos: espera un minuto y vuelve a probar.";
        }
        if (msg.contains("duplicate key")) {
            return "ese id ya está en uso en otra ficha; prueba con otro (p. ej. con el apellido).";
        }
        if (!msg.isEmpty()) {
            // Los mensajes de las RPC ya vienen en español («código de invitación no válido», …).
            if (msg.contains("código de invitación") || msg.contains("solo un admin")
                    || msg.contains("id no válido") || msg.contains("nombre requerido")
                    || msg.contains("auth requerida") || msg.contains("no se pudo")
                    || msg.contains("demasiados") || msg.contains("borrar")
                    || msg.contains("familia") || msg.contains("datos")) {
                return msg.endsWith(".") ? msg : msg + ".";
            }
            if (msg.contains("User already registered")) {
                return "ya existe una cuenta con ese email: entra con tu contraseña.";
            }
            if (msg.contains("Password should be")) {
                return "la contraseña es demasiado corta (mínimo 6 caracteres).";
            }
        }
        if (status == 401 || status == 403) {
            return "sin permiso: entra con tu cuenta en «Conexión con los móviles».";
        }
        if (status > 0) {
            return "no se pudo completar (HTTP " + status + ").";
        }
        return "no se pudo completar.";
    }

    /** ¿La respuesta del alta de cuenta trae sesión? Solo si la confirmación por email está desactivada. */
    static boolean signupHasSession(String body) {
        if (body == null) return false;
        try {
            return !new JSONObject(body).optString("access_token", "").isEmpty();
        } catch (Exception e) {
            return false;
        }
    }
}
