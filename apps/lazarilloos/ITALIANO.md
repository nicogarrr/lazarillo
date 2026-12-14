# LazarilloOS in italiano

Adattato dalla guida di AbueloOS 3.4.1 (htsecurity/movil-abuelos, MIT;
vedi `LICENSES/AbueloOS-MIT.txt` alla radice del repo).

Se il telefono della persona anziana è impostato in italiano, LazarilloOS
mostra in italiano le etichette principali — **Chiama**, **Foto**,
**Fotocamera**, **Radio**, **La mia banca**, **Emergenza** — e la voce
parla italiano: l'ora si dice «le otto e mezza di mattina» e i numeri di
telefono si leggono cifra per cifra in italiano. Se il telefono è in
un'altra lingua, l'app usa lo spagnolo, come prima. I nomi, le foto, le
note e i promemoria della famiglia rimangono come li hai inseriti.

## Cosa è già in italiano e cosa no

- **In italiano**: tutte le stringhe di `res/values` hanno la loro
  versione in `res/values-it` (56 su 56), l'ora parlata e la voce di
  sistema (serve una voce italiana installata sul telefono, utilizzabile
  senza Internet; se manca, Android ripiega sulla voce disponibile).
- **Ancora in spagnolo**: i testi scritti direttamente nel codice delle
  schermate (agenda, promemoria, pannello famiglia e simili) non passano
  ancora dalle stringhe tradotte. Vanno estratti in `res/values` prima di
  poterli tradurre; finché non succede, quelle schermate restano in
  spagnolo anche su un telefono italiano.
- L'app separata della famiglia e le stazioni radio mantengono le lingue
  precedenti. Il cambio di lingua non modifica la rete telefonica né le
  regole sui numeri esteri.

## Scegliere la lingua solo per LazarilloOS

Oggi l'app segue la lingua di sistema. Il file
`res/xml/locales_config.xml` dichiara già spagnolo e italiano, ma perché
Android 13 o successivo li mostri nel selettore di lingua per-app serve
anche dichiararlo nel manifest
(`android:localeConfig="@xml/locales_config"` in `<application>`), cosa
che questo port non ha toccato di proposito.

## Per chi sviluppa

- `Language` decide italiano/spagnolo per le regole pure (ora, voce,
  intenzioni); `VoiceSpeaker` lo allinea alla locale risolta da Android
  a ogni frase, `SpokenTime` delega a `ItalianTime`.
- `ItalianIntents` interpreta domande in italiano («che ore sono»,
  «chiama Maria», «mi sento male») ma **non è collegato a nessuna
  schermata**: LazarilloOS non ha la schermata Ask di AbueloOS, la sua
  voce è conferma sì/no. È portato e testato per quando esista.
- `ItalianReceipt` traduce le ricevute degli ordini a distanza; anche lui
  è senza superficie in LazarilloOS finché non esista quella schermata.
- Controllo di parità delle stringhe:
  `python3 tools/language_resources_test.py` (chiavi e segnaposto es/it).
