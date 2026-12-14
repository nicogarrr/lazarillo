package org.lazarillo.os;

import java.text.Normalizer;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

// Adaptado de AbueloOS 3.4.1 (htsecurity/movil-abuelos, MIT;
// ver LICENSES/AbueloOS-MIT.txt).

/**
 * Interpretación local de preguntas en italiano («che ore sono»,
 * «chiama Maria», «mi sento male»...). En AbueloOS cuelga de su
 * pantalla Ask (AskIntents); LazarilloOS no tiene esa pantalla —su voz
 * es confirmación sí/no (VoiceConfirm)— así que aquí va autónomo, con
 * sus propios tipos, portado y probado pero sin cablear a ninguna UI.
 * Solo clasifica: no llama, no abre nada y no confirma nada.
 */
final class ItalianIntents {
    private ItalianIntents() {}

    enum Kind {
        WHERE, HELP, CALL, CALL_WHO, TORCH_ON, TORCH_OFF, REPEAT, MEDS,
        MESSAGES, WEATHER, NEWS, BATTERY, AGENDA, SUMMARY, TIME, DATE,
        TIME_AND_DATE, RADIO, CAPABILITIES, THANKS, GREETING, UNKNOWN
    }

    static final int PART_NONE = 0;
    static final int PART_MORNING = 1;
    static final int PART_AFTERNOON = 2;
    static final int PART_NIGHT = 3;

    /** Persona llamable: índice estable, nombre y parentesco («figlia»). */
    static final class Person {
        final int index;
        final String name;
        final String relation;

        Person(int index, String name, String relation) {
            this.index = index;
            this.name = name == null ? "" : name;
            this.relation = relation == null ? "" : relation;
        }
    }

    static final class Match {
        final Kind kind;
        final int contactIndex;
        final boolean tomorrow;
        final int dayAhead;
        final int weekday;
        final int part;

        Match(Kind kind, int contactIndex, boolean tomorrow) {
            this(kind, contactIndex, tomorrow, -1, 0, PART_NONE);
        }

        Match(Kind kind, int contactIndex, boolean tomorrow,
              int dayAhead, int weekday, int part) {
            this.kind = kind;
            this.contactIndex = contactIndex;
            this.tomorrow = tomorrow;
            this.dayAhead = dayAhead;
            this.weekday = weekday;
            this.part = part;
        }
    }

    private static Match answer(Kind kind) { return new Match(kind, -1, false); }

    /** Clasifica una frase oída o escrita, tal cual. */
    static Match match(String phrase, List<Person> people) {
        return match(words(phrase), people);
    }

    /** Minúsculas, sin acentos ni puntuación: «Che ore è?» -> [che, ore, e]. */
    static List<String> words(String phrase) {
        List<String> out = new ArrayList<>();
        if (phrase == null) return out;
        for (String token : normalize(phrase).split(" ")) {
            if (!token.isEmpty()) out.add(token);
        }
        return out;
    }

    static String normalize(String text) {
        if (text == null) return "";
        String flat = Normalizer.normalize(text.toLowerCase(Locale.ITALY),
                Normalizer.Form.NFD).replaceAll("\\p{M}", "");
        return flat.replaceAll("[^a-z0-9]+", " ").trim();
    }

    /** ¿Aparece la frase (tokens seguidos)? Un token con * final es prefijo. */
    static boolean hasPhrase(List<String> words, String phrase) {
        List<String> needle = new ArrayList<>();
        for (String token : phrase.split(" ")) {
            boolean prefix = token.endsWith("*");
            String clean = normalize(prefix ? token.substring(0, token.length() - 1) : token);
            if (!clean.isEmpty()) needle.add(prefix ? clean + "*" : clean);
        }
        if (needle.isEmpty() || needle.size() > words.size()) return false;
        for (int start = 0; start + needle.size() <= words.size(); start++) {
            boolean ok = true;
            for (int i = 0; i < needle.size() && ok; i++) {
                String want = needle.get(i);
                String got = words.get(start + i);
                ok = want.endsWith("*")
                        ? got.startsWith(want.substring(0, want.length() - 1))
                        : got.equals(want);
            }
            if (ok) return true;
        }
        return false;
    }

    static boolean hasAny(List<String> words, String... phrases) {
        for (String phrase : phrases) if (hasPhrase(words, phrase)) return true;
        return false;
    }

    static Match match(List<String> w, List<Person> people) {
        if (hasAny(w, "dove sono", "dove mi trovo", "mi sono perso", "mi sono persa", "che via e questa",
                "in che via sono", "sono smarrito", "sono smarrita")) return answer(Kind.WHERE);
        if (hasAny(w, "sono cadut*", "non mi alzo", "non posso alzarmi", "non riesco ad alzarmi",
                "sto male", "mi sento male", "mi sento malissimo", "ho un dolore", "mi fa male",
                "non respiro", "non riesco a respirare", "ho le vertigini", "mi gira la testa",
                "soccorso", "emergenza", "ambulanza", "112", "centododici")) return answer(Kind.HELP);
        if (hasAny(w, "chiamami", "chiama", "chiamare", "telefona", "telefonare", "parlare con", "chiameresti",
                "metti in contatto con", "fai una chiamata")) {
            if (hasAny(w, "non", "annulla", "nessuno", "lascia stare")) return answer(Kind.UNKNOWN);
            int who = uniqueContact(w, people);
            return who < 0 ? answer(Kind.CALL_WHO) : new Match(Kind.CALL, who, false);
        }
        if (hasAny(w, "aiuto", "aiutami", "ho bisogno di aiuto")) return answer(Kind.HELP);
        if (hasAny(w, "torcia", "luce", "pila")) {
            if (hasAny(w, "spegni*", "spegnere", "togli", "disattiva")) return answer(Kind.TORCH_OFF);
            if (hasAny(w, "torcia", "accendi*", "accendere", "attiva", "fammi luce")) return answer(Kind.TORCH_ON);
        }
        if (hasAny(w, "ripeti*", "ripetere", "di nuovo", "piu piano", "piu lento", "non ho capito",
                "non ho sentito", "cosa hai detto", "che hai detto")) return answer(Kind.REPEAT);
        if (hasAny(w, "farmac*", "medicin*", "medicament*", "compress*", "pillol*", "pastigli*",
                "cosa devo prendere", "ho gia preso", "sciroppo")) return answer(Kind.MEDS);
        if (hasAny(w, "messagg*", "chiamate perse", "chiamata persa", "chi mi ha chiamato",
                "sms", "avvis*", "whatsapp")) return answer(Kind.MESSAGES);
        if (hasAny(w, "meteo", "che tempo", "il tempo", "previsioni", "piov*", "pioggia", "nevica*", "neve",
                "temporale", "sole", "vento", "freddo", "caldo", "ombrello", "temperatura", "gradi"))
            return new Match(Kind.WEATHER, -1, hasPhrase(w, "domani"));
        if (hasAny(w, "notizie", "giornale", "ultim ora", "telegiornale", "novita", "cronaca")) return answer(Kind.NEWS);
        if (hasAny(w, "batteria", "carica", "caricare", "ricaricare")) return answer(Kind.BATTERY);
        int part = hasAny(w, "mattina", "mattino", "stamattina", "stamane") ? PART_MORNING
                : hasAny(w, "pomeriggio") ? PART_AFTERNOON
                : hasAny(w, "sera", "stasera", "notte", "stanotte") ? PART_NIGHT : PART_NONE;
        int ahead = hasAny(w, "dopodomani", "dopo domani") ? 2 : hasPhrase(w, "domani") ? 1 :
                hasAny(w, "oggi", "stamattina", "stamane", "stasera", "stanotte", "questo pomeriggio",
                        "questa mattina", "questa sera", "questa notte") ? 0 : -1;
        String[] days = {"lunedi","martedi","mercoledi","giovedi","venerdi","sabato","domenica"};
        int weekday = 0;
        for (int i = 0; i < days.length; i++) if (hasPhrase(w, days[i])) weekday = i + 1;
        if (!hasAny(w, "dolore", "febbre", "paura", "mi sento solo", "mi sento sola") &&
                (hasAny(w, "agenda", "calendario", "appuntament*", "impegn*", "visita", "dentista", "compleanno",
                        "quando devo", "quando ho", "a che ora ho", "ho il medico", "ho il dottore")
                 || ((ahead >= 0 || weekday != 0 || hasPhrase(w, "settimana"))
                        && hasAny(w, "cosa ho", "che ho", "che cosa c e", "cosa devo fare", "ho qualcosa"))))
            return new Match(Kind.AGENDA, -1, ahead == 1, ahead, weekday, part);
        if (hasAny(w, "buongiorno", "buon giorno", "riepilogo", "la mia giornata", "come sara la giornata"))
            return answer(Kind.SUMMARY);
        boolean time = hasAny(w, "ora", "ore", "orario", "orologio");
        boolean date = hasAny(w, "giorno", "data", "mese", "che anno", "quanti ne abbiamo");
        if (date && time) return answer(Kind.TIME_AND_DATE);
        if (time) return answer(Kind.TIME);
        if (date) return answer(Kind.DATE);
        if (hasAny(w, "radio", "stazione radio", "ascoltare la musica")) return answer(Kind.RADIO);
        if (hasAny(w, "cosa posso chiederti", "che posso chiederti", "come funziona", "cosa puoi fare",
                "guida", "cosa sai fare", "cosa ti posso chiedere", "come si usa")) return answer(Kind.CAPABILITIES);
        if (hasAny(w, "grazie", "ti ringrazio")) return answer(Kind.THANKS);
        if (hasAny(w, "ciao", "salve", "buonasera", "buona sera", "buonanotte")) return answer(Kind.GREETING);
        return answer(Kind.UNKNOWN);
    }

    /** Never guess between two people with the same name or relationship. */
    private static int uniqueContact(List<String> words, List<Person> people) {
        int found = -1;
        for (Person p : people) {
            String name = normalize(p.name);
            String role = normalize(p.relation);
            boolean named = !name.isEmpty() && hasPhrase(words, name);
            boolean related = !role.isEmpty() && !"famiglia".equals(role) && hasPhrase(words, role);
            if (!named && !related) continue;
            if (found >= 0) return -1;
            found = p.index;
        }
        return found;
    }
}
