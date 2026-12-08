# Marca: LazarilloOS

Decisión de Nico (8 dic 2026): el producto que venía llamándose **AbueloOS**
pasa a llamarse **LazarilloOS**.

Nota de riesgo: ya existe una app "Lazarillo" (Lazarillo LLC) con marca
registrada en EE.UU. y Chile. Nico lo sabe y mantiene la decisión; por eso el
nombre visible vive en UN único sitio por superficie y cambiarlo es tocar una
línea.

## Única fuente del nombre por superficie

| Superficie | Dónde está el nombre | Valor |
|---|---|---|
| App del mayor (Android) | `apps/abueloos/res/values/strings.xml` → `brand_name` | `LazarilloOS` |
| App Familia (Android) | `apps/familia-android/res/values/strings.xml` → `app_name` | `LazarilloOS Familia` |
| App Familia (iOS) | `apps/familia-ios/Sources/Theme.swift` → `Brand.name` / `Brand.familyAppName` | `LazarilloOS` / `LazarilloOS Familia` |
| Documentación | Texto de README y `docs/` | `LazarilloOS` |

Regla: ningún texto visible lleva el nombre escrito a mano en código; se usa
la fuente de arriba. Al cambiar la marca se tocan esas líneas y los docs, nada más.

## Lo que NO cambia (identificadores internos)

- Paquetes Java/Swift (`org.abueloos.*`, tipos `AbueloOS*`): renombrarlos rompe
  builds, firmas y historial sin beneficio visible.
- `LICENSE.abueloos` y las referencias al origen (htsecurity/movil-abuelos, MIT):
  la procedencia se conserva tal cual.
- `User-Agent` de red (`AbueloOSFamilia-Android/1.0`): lo leen los logs del
  servidor; cambiarlo rompe la continuidad de diagnóstico.
- Nombre corto de cara al mayor: la app del móvil se muestra como "Abuelo"
  (`app_name`/`brand` de `apps/abueloos`), nombre amigable decidido aparte de la
  marca de producto. Si se quiere cambiar, también es una línea en strings.xml.
- Nombres de archivos históricos citados en docs (p. ej.
  `AbueloOS-perfiles-diseno-v2.5.pdf`): son referencias a documentos reales.
