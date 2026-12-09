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

Nota de riesgo: ya existe una app "Lazarillo" (Lazarillo LLC) con marca
registrada en EE.UU. y Chile. Nico lo sabe y mantiene la decisión.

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
