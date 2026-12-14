package org.lazarillo.os;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.After;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import java.time.LocalDate;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Locale;

/**
 * Italiano de AbueloOS 3.4.1 portado a LazarilloOS: idioma con español
 * de respaldo, hora hablada, intenciones y recibos. Lo que se protege:
 * sin italiano seleccionado nada cambia (español), una negación nunca
 * llama, la ayuda gana a la llamada y entre dos personas con el mismo
 * parentesco no se adivina.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class ItalianLanguageTest {

    @After
    public void resetLanguage() {
        Language.select((String) null);
    }

    @Test
    public void espanolEsElRespaldo() {
        Language.select("fr");
        assertFalse(Language.italian());
        assertEquals(new Locale("es", "ES"), Language.locale());
        assertEquals("las ocho y media de la mañana", SpokenTime.of(8, 30));
        Language.select("it");
        assertTrue(Language.italian());
        assertEquals(Locale.ITALY, Language.locale());
        assertEquals("ciao", Language.pick("hola", "ciao"));
    }

    @Test
    public void horaHabladaEnItaliano() {
        Language.select("it");
        assertEquals("le otto e mezza di mattina", SpokenTime.of(8, 30));
        assertEquals("l’una del pomeriggio", SpokenTime.of(13, 0));
        assertEquals("È mezzanotte.", ItalianTime.sentence(0, 0));
        assertEquals("È mezzogiorno.", ItalianTime.sentence(12, 0));
        assertEquals("Sono le nove meno un quarto di sera.", ItalianTime.sentence(20, 45));
        assertEquals("Manca un minuto.", ItalianTime.remaining(1));
        assertEquals("Mancano 2 ore e mezza.", ItalianTime.remaining(150));
        assertTrue(ItalianTime.date(LocalDate.of(2026, 12, 14)).startsWith("Oggi è lunedì"));
        assertEquals("di mattina", SpokenTime.dayPeriod(9));
    }

    private static ItalianIntents.Kind kind(String phrase) {
        return ItalianIntents.match(phrase, Collections.emptyList()).kind;
    }

    @Test
    public void intencionesBasicas() {
        assertEquals(ItalianIntents.Kind.TIME, kind("Che ore sono?"));
        assertEquals(ItalianIntents.Kind.DATE, kind("Che giorno è?"));
        assertEquals(ItalianIntents.Kind.TIME_AND_DATE, kind("Che giorno e che ora è?"));
        assertEquals(ItalianIntents.Kind.WEATHER, kind("Meteo"));
        assertEquals(ItalianIntents.Kind.NEWS, kind("Notizie"));
        assertEquals(ItalianIntents.Kind.MEDS, kind("Mi dici le medicine di oggi?"));
        assertEquals(ItalianIntents.Kind.MESSAGES, kind("Chi mi ha chiamato?"));
        assertEquals(ItalianIntents.Kind.TORCH_ON, kind("Accendi la torcia"));
        assertEquals(ItalianIntents.Kind.TORCH_OFF, kind("Spegni la luce"));
        assertEquals(ItalianIntents.Kind.BATTERY, kind("Quanta batteria mi resta?"));
        assertEquals(ItalianIntents.Kind.CAPABILITIES, kind("Cosa posso chiederti?"));
        assertEquals(ItalianIntents.Kind.THANKS, kind("Grazie!"));
        assertEquals(ItalianIntents.Kind.GREETING, kind("Ciao"));
        assertEquals(ItalianIntents.Kind.UNKNOWN, kind("Blabla"));
        assertTrue(ItalianIntents.match("Domani piove?", Collections.emptyList()).tomorrow);
        ItalianIntents.Match agenda =
                ItalianIntents.match("Che appuntamenti ho giovedì pomeriggio?",
                        Collections.emptyList());
        assertEquals(ItalianIntents.Kind.AGENDA, agenda.kind);
        assertEquals(4, agenda.weekday);
        assertEquals(ItalianIntents.PART_AFTERNOON, agenda.part);
        assertEquals(2, ItalianIntents.match("Cosa ho dopodomani?",
                Collections.emptyList()).dayAhead);
    }

    @Test
    public void ayudaGanaYLaNegacionNoLlama() {
        List<ItalianIntents.Person> people = Arrays.asList(
                new ItalianIntents.Person(0, "Anna", "figlia"),
                new ItalianIntents.Person(1, "Maria", "figlia"));
        assertEquals(ItalianIntents.Kind.HELP, kind("Sono caduta"));
        assertEquals(ItalianIntents.Kind.HELP, kind("Chiama il 112"));
        assertEquals(ItalianIntents.Kind.HELP,
                ItalianIntents.match("Mi sento male, chiama Anna", people).kind);
        assertEquals(ItalianIntents.Kind.UNKNOWN, kind("Non chiamare"));
        assertEquals(ItalianIntents.Kind.CALL_WHO, kind("Chiama"));
        assertEquals(1, ItalianIntents.match("Chiama Maria", people).contactIndex);
        // Dos «figlia»: no se adivina, se pregunta.
        assertEquals(ItalianIntents.Kind.CALL_WHO,
                ItalianIntents.match("Chiama mia figlia", people).kind);
    }

    @Test
    public void recibosEnItalianoSinTocarNombres() {
        assertEquals("Pulsante «Musica» aggiunto all’inizio",
                ItalianReceipt.show("Botón «Musica» puesto en inicio"));
        assertEquals("Non posso aprire Prova.",
                ItalianReceipt.show("No se pudo abrir Prova."));
        assertEquals("LazarilloOS non gestisce questo telefono.",
                ItalianReceipt.show("No se pudo: LazarilloOS no es el administrador de este móvil."));
        assertEquals("Test preservato", ItalianReceipt.show("Test preservato"));
        assertEquals("", ItalianReceipt.show(null));
    }

    @Test
    public void numerosDeTelefonoEnItaliano() {
        Language.select("it");
        assertEquals("sei due due, tre tre uno",
                VoiceSpeaker.humanizePhoneNumbersForSpeech("+39 622 331"));
        Language.select("es");
        assertEquals("seis dos dos, tres tres uno",
                VoiceSpeaker.humanizePhoneNumbersForSpeech("+34 622 331"));
    }

    @Test
    public void spokenDigitsFollowTtsLanguageIncludingUnavailableItalianFallback() {
        android.content.Context app = org.robolectric.RuntimeEnvironment.getApplication();
        android.content.res.Configuration it = new android.content.res.Configuration(app.getResources().getConfiguration());
        it.setLocales(new android.os.LocaleList(Locale.ITALY));
        android.content.Context italianContext = app.createConfigurationContext(it);
        Locale es = new Locale("es", "ES");
        org.robolectric.shadows.ShadowTextToSpeech.addLanguageAvailability(es);
        VoiceSpeaker.speak(italianContext, "+39 622 331");
        android.speech.tts.TextToSpeech engine = org.robolectric.shadows.ShadowTextToSpeech.getLastTextToSpeechInstance();
        org.robolectric.shadows.ShadowTextToSpeech shadow = org.robolectric.Shadows.shadowOf(engine);
        shadow.getOnInitListener().onInit(android.speech.tts.TextToSpeech.SUCCESS);
        assertEquals(es, shadow.getCurrentLanguage());
        assertEquals("seis dos dos, tres tres uno", shadow.getLastSpokenText());

        org.robolectric.shadows.ShadowTextToSpeech.addLanguageAvailability(Locale.ITALY);
        VoiceSpeaker.speak(italianContext, "+39 622 331");
        assertEquals(Locale.ITALY, shadow.getCurrentLanguage());
        assertEquals("sei due due, tre tre uno", shadow.getLastSpokenText());
        VoiceSpeaker.stop();
    }

}
