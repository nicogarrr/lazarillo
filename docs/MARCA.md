# Marca: Lazarillo / LazarilloOS

Decisión de Nico (9 dic 2026, 18:18): **revoca** la nota del 8 dic que
mantenía "Abuelo" como nombre amigable de cara al mayor. Desde hoy:

- **Lazarillo** es el nombre del producto completo.
- **LazarilloOS** es la app del móvil del mayor.
- **LazarilloOS Familia** es la app de la familia (Android e iOS).
- La persona usuaria se nombra en pantalla como **"mayor"** (el nombre real lo
  configura la familia; el valor por defecto ya no es "Abuelo").

No queda NINGÚN "Abuelo"/"AbueloOS" visible en pantalla en ninguna app.
Quien añada texto visible usa estas tres marcas o "mayor", nunca "Abuelo".

Nota de riesgo: Lazarillo LLC usa comercialmente la marca "Lazarillo" para una
app de navegación accesible (Google Play/App Store). La nota de Nico del 8-dic
afirma registro en EE.UU. y Chile; esta auditoría no ha verificado el registro
en fuentes abiertas, lo que no prueba que no exista. Nico mantiene la decisión
de LazarilloOS y el nombre visible sigue en UN único sitio por superficie para
poder cambiarlo tocando una línea. Ver
[riesgo de marca y mercado](#riesgo-de-marca-y-mercado-2026-12-09) y el
[estudio de mercado](MERCADO.md).

## Propuesta v2 y nombres (8-dic-2026)

La propuesta de producto v2 (8-dic-2026) usaba los nombres **Lazarillo** y
**AbueloOS**: Lazarillo como producto/servicio y AbueloOS como el kiosco
Android. Es un snapshot de propuesta, no el estado actual: la decisión vigente
del repo (9-dic-2026) es **LazarilloOS** y no queda "Abuelo"/"AbueloOS" visible
en pantalla. No mezclar la propuesta con la marca actual en la misma superficie.

| Uso | Nombre | Estado |
|---|---|---|
| Marca actual del repo | Lazarillo / LazarilloOS / LazarilloOS Familia | Decisión de Nico (9-dic-2026); implementada en `strings.xml`/`Theme.swift`. |
| Propuesta v2 | Lazarillo + AbueloOS | Snapshot de propuesta; no es el estado del repo. |
| Identificadores internos | `org.abueloos.*`, tipos `AbueloOS*` | No cambian; no son marca visible. |

Si se adopta v2 como producto, hay que decidir si Lazarillo es la marca
comercial y qué nombre visible tiene el kiosco. Esa decisión no está tomada.
El riesgo de Lazarillo LLC aplica a Lazarillo; si se usa otra marca visible,
debe entrar en el mismo clearance. No invertir en marca (dominio, tienda de
apps, packaging) antes de hacer clearance o rename. Ver
[riesgo de marca y mercado](#riesgo-de-marca-y-mercado-2026-12-09).

## Riesgo de marca y mercado (2026-12-09)

Lazarillo LLC existe y usa la marca comercialmente: es la desarrolladora de la
app "Lazarillo - Accessible GPS" (Google Play y App Store), una solución de
navegación accesible para personas ciegas y con baja visión, con más de 100.000
descargas en Android y presencia en varios países. La nota de Nico del 8-dic
afirma registro en EE.UU. y Chile; esta auditoría no ha verificado el registro
en fuentes abiertas, lo que no prueba que no exista.

El riesgo no es solo el nombre: Lazarillo LLC trabaja en el mismo territorio
semántico (accesibilidad) y puede generar confusión en España y en la UE. Antes
de invertir en marca (dominio, tienda de apps, materiales, campañas o packaging),
hacer un clearance con un profesional en España/UE y, si se prevé EE. UU.,
también allí. Si el clearance es desfavorable, valorar un rename. Esta nota no
es asesoría legal.

La decisión de producto vigente en el repo no cambia: **LazarilloOS**. La
propuesta v2 no ha cambiado esa decisión; si se adopta, se revisa aquí y se
ejecuta con la misma disciplina de fuente única. El rename, si se decide, se
ejecuta tocando esas líneas. Contexto y fuentes: [MERCADO.md](MERCADO.md),
resumen ejecutivo, competencia, marca y la sección
[Propuesta Lazarillo + AbueloOS v2](MERCADO.md#7-propuesta-lazarillo--abueloos-v2-8-dic-2026).

## Única fuente del nombre por superficie

| Superficie | Dónde está el nombre | Valor |
|---|---|---|
| App del mayor (Android) | `apps/abueloos/res/values/strings.xml` → `brand_name`, `app_name`, `brand` | `LazarilloOS` |
| App Familia (Android) | `apps/familia-android/res/values/strings.xml` → `app_name` | `LazarilloOS Familia` |
| App Familia (iOS) | `apps/familia-ios/Sources/Theme.swift` → `Brand.name` / `Brand.familyAppName` | `LazarilloOS` / `LazarilloOS Familia` |
| Documentación | Texto de README y `docs/` | `Lazarillo` / `LazarilloOS` |

Regla: ningún texto visible lleva el nombre escrito a mano en código; se usa
la fuente de arriba. Al cambiar la marca se tocan esas líneas y los docs, nada más.

## Lo que NO cambia (identificadores internos)

- Paquetes Java/Swift (`org.abueloos.*`, tipos `AbueloOS*`, `AbueloStore`,
  `AbueloCoreService`, directorio `apps/abueloos`): renombrarlos rompe builds,
  firmas, Device Owner e historial sin beneficio visible.
- Nombres de función RPC del backend (`abuelo_create_family`, etc.): los llama
  el servidor y las apps instaladas; renombrarlos exige migración coordinada.
- Alias de Keystore (`abueloos_secret_v1`) y nombres de SharedPreferences:
  cambiarlos dejaría ilegibles los secretos y ajustes ya guardados.
- `LICENSE.abueloos` y las referencias al origen (htsecurity/movil-abuelos, MIT):
  la procedencia se conserva tal cual.
- `User-Agent` de red (`AbueloOSFamilia-Android/1.0`): lo leen los logs del
  servidor; cambiarlo rompe la continuidad de diagnóstico. (Pendiente de
  decisión de Nico: si quiere cambiarlo también, es una línea, con aviso de
  que los logs históricos quedan con el nombre viejo.)
- Nombres de archivos históricos citados en docs (p. ej.
  `AbueloOS-perfiles-diseno-v2.5.pdf`): son referencias a documentos reales.
- El nombre **AbueloOS** de la propuesta v2 es el nombre de la pieza kiosco, no
  un rename del repo: los paquetes, tipos y la marca visible actual siguen como
  están hasta que se decida lo contrario.
