# Lazarillo

**Cuidar en casa sin convertirla en un hospital.**

Un móvil Android con botones grandes para la persona mayor, una app para su familia y un sistema experimental para estudiar la localización por habitación sin cámaras de vigilancia.

[Ver las apps](#así-se-ve) · [Qué está probado](#qué-está-probado) · [Probar sin hardware](#probar-sin-hardware) · [Read the existing English README on GitHub](README.en.md)

![Ilustración de una vivienda con anclas UWB y dos móviles, LazarilloOS y Familia](docs/assets/readme/5-portada.svg)

> **En validación.** Lazarillo no sustituye a la teleasistencia ni al 112. El canal real de avisos a la familia está detrás de una opción desactivada por defecto. La demo local no envía avisos a nadie. Los resultados de radio de 2025 no acreditan la precisión en una vivienda.

## Qué es Lazarillo

- **LazarilloOS.** Android simplificado para llamar, ver fotos, escuchar la radio, consultar recordatorios y pedir ayuda. Los perfiles ordenan las funciones sin quitar el botón **AYUDA**. El repositorio incluye pictogramas opcionales y [soporte parcial en italiano](apps/lazarilloos/ITALIANO.md); la captura de abajo muestra el estilo ilustrado.
- **LazarilloOS Familia.** Apps Android e iOS para gestionar el acompañamiento desde el móvil de la familia. Hay código para contactos, recordatorios, agenda y avisos; la paridad y el funcionamiento dependen de la plataforma y de la configuración. iOS no se da por verificado en dispositivo.
- **Localización en casa.** Anclas y tag UWB DW3000 para estimar posición; Wi-Fi CSI como señal auxiliar en investigación. No se usan imágenes para localizar. La cámara del móvil y las fotos son funciones aparte. Una ausencia de señal no prueba que la habitación esté vacía ni que la persona esté bien.

## Así se ve

Estas son **capturas del banco local**, con datos de ejemplo. No muestran una cuenta familiar real.

<p align="center">
  <img src="docs/assets/readme/3-kiosco.png" width="235" alt="Perfil Esencial de LazarilloOS con las fichas Llamar, Fotos, Radio y Ayuda">
  <img src="docs/assets/readme/2-familia.png" width="235" alt="Vista Estado de Familia, recorte de la captura de prueba con batería, timbre y pulsera de ejemplo">
</p>

**LazarilloOS:** acciones grandes y reconocibles. **Familia:** estado y procedencia de los datos. La segunda captura está recortada para mostrar el panel relevante; no es un rediseño de la app.

## Cómo encaja todo

![Esquema: anclas y tag alimentan el banco de posición; el móvil sincroniza con Familia a través de Supabase cuando hay red](docs/assets/readme/arquitectura.svg)

La radio y la app son vías distintas. UWB aporta estimaciones de posición; CSI no decide ni cierra avisos. LazarilloOS encola operaciones compatibles cuando no hay conexión. La nube usa Supabase Auth y reglas de acceso por familia (RLS); los avisos reales y la verificación del despliegue requieren su propio piloto. Lee la [arquitectura](docs/ARQUITECTURA.md) y el [modelo de seguridad](docs/SEGURIDAD.md).

## Qué está probado

**Medido · TFG 2025.** P95 de **27,6 cm en x/y** y latencia media de **98 ms**, en una pista de futsal, con cinco anclas y un tag. No son resultados en una vivienda ni del firmware actual. [Informe de validación](Indoor-UWB/docs/RESUMEN_VALIDACION.md).

**Planos del banco.** Las tres plantas de 65, 78,1 y 88 m² se dibujan a la misma escala a partir de los [layouts sintéticos del repositorio](Indoor-UWB/tests/sim/houses/README.md). Las posiciones de las anclas son configuraciones de ensayo, no recomendaciones de instalación. Los layouts son [CC0-1.0](Indoor-UWB/tests/sim/houses/ATTRIBUTION.md).

![Tres pisos sintéticos a la misma escala; los círculos identifican anclas altas y los rombos, anclas bajas](docs/assets/readme/4-planos.svg)

**Simulado · Túnel UWB.** En el piso sintético de 65 m², al apagar un ancla baja el solver aún obtuvo 2.793 de 2.800 soluciones, pero las celdas con RMSE vertical ≥20 cm pasaron de 2 a 21 sobre 70. Sin las dos anclas bajas no hubo soluciones 3D y el RMSE no se calcula. La imagen muestra el escenario con un ancla baja apagada; el canal no modela paredes ni muebles. [Modelo y reproducción](Indoor-UWB/tests/sim/houses/README.md).

![Render Blender de simulación: mapa del error vertical para un piso sintético al apagar el ancla A5](docs/assets/readme/1-uwb-mapa-ligero.webp)

**Probado en banco, no en campo.** El proyecto registra verificaciones de Android en host, migraciones PostgreSQL local y simulación indoor. Consulta [el corte fechado de evidencia](docs/ESTADO-2026-12.md) para saber qué revisión se probó y qué quedó fuera. No tomes esos resultados como una CI verde de la revisión actual.

**Pendiente.** Validar dispositivos y la nube reales, el firmware actual en vivienda, el flujo de avisos con una familia y sus acuses, y la distribución de las apps. La pulsera BLE simulada, la cápsula wearable y la detección de caídas no constituyen una solución clínica validada. [Criterios de piloto](docs/VALIDACION-PILOTO.md) · [Roadmap](docs/ROADMAP.md)

## Probar sin hardware

Desde la raíz del repo, instala Python 3 y Rust con Cargo según la [guía de arranque](docs/GUIA_ARRANQUE.md). Compila primero el solver que necesita la demo:

```bash
cargo build \
  --manifest-path Indoor-UWB/modules/csi/fusion/range-constraint/Cargo.toml \
  --bin lazarillo_refine
```

Después, ejecuta la demo:

```bash
python3 Indoor-UWB/product/lazarillo.py \
  --config Indoor-UWB/product/config.sim.json \
  --input Indoor-UWB/product/examples/demo.jsonl
```

El ejemplo usa datos sintéticos y no requiere provisionar un móvil ni conectar una cuenta familiar. Para ir más allá:

- **Pruebas del núcleo:** `bash scripts/test_lazarillo.sh quick`.
- **Android en host:** `bash apps/lazarilloos/tests/run.sh` y `bash apps/familia-android/tests/run.sh`, con Android SDK y Java configurados según la guía.
- **SQL local:** `bash supabase/tests/run_local_tests.sh`, en PostgreSQL local.
- **Dispositivos:** [Integración](INTEGRACION.md) y [guía de instalación](docs/INSTALACION-SIN-ORDENADOR.md). No confundir un build de prueba con una instalación verificada.

## Explorar el repositorio

| Si buscas... | Empieza en... |
| --- | --- |
| Móvil de la persona mayor | [LazarilloOS](apps/lazarilloos/) |
| Apps para su familia | [Android](apps/familia-android/) · [iOS](apps/familia-ios/) |
| Anclas, tag y experimentos | [Firmware](Indoor-UWB/firmware/) · [CSI](Indoor-UWB/modules/csi/) · [Túnel](docs/TUNEL_VIENTO.md) |
| Sincronización y permisos | [Supabase](supabase/) · [Arquitectura de LazarilloOS](docs/ARQUITECTURA-LAZARILLOOS.md) |
| Estado, prioridades y diseño físico | [Estado](docs/ESTADO-2026-12.md) · [Plan del TFM](docs/TFM-PLAN.md) · [Hardware](hardware/) |

## Contribuir y licencias

Consulta [cómo contribuir](CONTRIBUTING.md) y la [política de seguridad](SECURITY.md). Incluye la revisión probada, el alcance de tus pruebas y si el resultado es medido, simulado o un diseño. No incluyas datos de usuarios ni secretos.

El repositorio es visible, pero **no tiene una licencia abierta global**. Las apps son MIT; parten de [AbueloOS](https://github.com/htsecurity/movil-abuelos), con sus avisos conservados. El driver DW3000 y el firmware que lo enlaza están sujetos a GPLv3. El código original del TFM no tiene una licencia general concedida. Consulta el [mapa de licencias](LICENSE) y las [atribuciones](NOTICE) antes de copiar o redistribuir.
