# Radio-Vision (mariobro-3): referencia para el TFM Lazarillo

Analisis de que aprovechar del repo Radio-Vision para el TFM (UWB con altura z
fiable + fusion con CSI), decidido el 2026-10-29.

## Licencia: SIN LICENCIA publicada

Revisado el 2026-10-29: el repo no tiene fichero LICENSE en la raiz, las
cabeceras de los fuentes no llevan SPDX y la API de GitHub devuelve
`license: null`. Sin licencia, el codigo es "todos los derechos reservados" del
autor: **no se copia nada de este repo a Lazarillo**. Se usa solo como
referencia bibliografica y como patron de diseno descrito con palabras propias.

Unica excepcion interna: `rv demo/WiFi-Motion-Detection/` si tiene licencia
MIT, pero no es obra del autor del repo: es un fork de
StevenMHernandez/ESP32-CSI-Tool (copyright 2021 Ruichun Ma; 2025 Cole Studer).
Si alguna vez se reutiliza esa parte, se cita el repo original upstream, no
esta copia.

Si en el futuro hace falta reutilizar codigo de Radio-Vision, hay dos vias:
pedir a mariobro-3 que anada una licencia permisiva (p. ej. MIT), o enlazar el
repo como submodulo fijado a un commit (un submodulo es una referencia, no una
copia). La decision del submodulo ya esta contemplada en el PR del plan del TFM.

## Cita

- Repo: https://github.com/mariobro-3/Radio-Vision
- Commit fijado: `8ed539ef9fb642c4cad43bf7f47b27889f67466b` (rama `master`, 2026-10-27)
- Consultado: 2026-10-29

Entrada para la bibliografia de la memoria:

```bibtex
@misc{radiovision2026,
  author = {{mariobro-3}},
  title  = {{RadioVision: active Wi-Fi channel sounding for motion sensing on the ESP32-S3}},
  year   = {2026},
  howpublished = {\url{https://github.com/mariobro-3/Radio-Vision}},
  note   = {Commit 8ed539e. Sin licencia publicada; consultado el 29/10/2026}
}
```

## Que es

Sounder activo de canal Wi-Fi en ESP32-S3 para detectar movimiento: una placa
(iluminador) transmite un codigo de espectro ensanchado con clave (Zadoff-Chu,
Gold o m-secuencia) y otra (sensor) captura IQ crudo, reconstruye la respuesta
al impulso del canal (CIR) compleja y detecta personas como cambios en una
caracteristica del canal invariante a ganancia y a temporizacion. Todo el DSP
es un nucleo C99 portable (`rv_dsp`) que compila igual en el host (para
validar) y en el ESP32-S3.

## Lo que si nos sirve (y por que)

1. **La idea de la caracteristica invariante a ganancia (AGC) y a
   temporizacion** (`rv_cir_feature` + `rv_detector`, concepto, no el codigo).
   En vez de detectar sobre la amplitud cruda (que el AGC del receptor
   reescala y que colapsa a AUC 0.53 con solo 3 dB de salto de ganancia),
   recorta la CIR a sus primeros taps, hace una DFT corta, se queda con la
   magnitud |H[m]| (invariante a retardos comunes, porque un retardo es solo
   una rampa de fase) y la normaliza por su media (invariante a ganancia).
   Por que nos sirve: RuView usa estadisticos de amplitud CSI que sufren el
   mismo fallo, y la CIR del DW3000 UWB tambien depende de la ganancia de
   recepcion; una caracteristica de forma normalizada es candidata directa a
   estabilizar la deteccion y las features de las que salga la altura z.

2. **El patron de validacion "mismo nucleo en host y en dispositivo"**
   (`validate/`): el mismo `rv_dsp.c` se compila como libreria compartida y se
   llama desde Python por ctypes sobre un simulador de canal, asi los numeros
   validados son los del firmware, no los de un modelo aparte. Por que nos
   sirve: es exactamente el arnés que conviene para el DSP del TFM (UWB y
   fusion), y es material fuerte para el capitulo de metodologia de la
   memoria. Lo hemos ejecutado y reproduce las metricas publicadas (ver abajo).

3. **La metodologia de calibracion**: estimador EMA de la escena estatica
   (sala vacia), maquina de estados de calibracion e histeresis multi-rafaga
   antes de declarar movimiento. Por que nos sirve: RuView necesita una
   calibracion equivalente (su via entrenada pide ~600 frames de sala vacia y
   la heuristica se autocalibra en ~60 s); este diseno es una referencia
   concreta y medible para esa pieza.

4. **El simulador fisico de canal** (`validate/rv_sim.py`, concepto): canal
   bistatico con LOS, reflectores estaticos, persona en movimiento
   (micro-Doppler por fase de portadora), ruido termico, CFO entre cristales
   libres, saltos de AGC por rafaga y offset de muestreo sub-muestra. Por que
   nos sirve: permite generar escenas sinteticas etiquetadas y probar el
   pipeline sin hardware, complementando el etiquetado con tag UWB del plan
   del TFM.

5. **docs/AUDIT.md como modelo de auditoria**: desmonta con severidad y
   reproduccion numerica por que el enfoque CSI pasivo original falla (la
   metrica de varianza de amplitud no es invariante a AGC). Por que nos sirve:
   es el formato de rigor a imitar al auditar RuView y otras fuentes del
   estado del arte.

6. **docs/COMPLIANCE.md como plantilla regulatoria**: analisis de que modos
   pueden radiar legalmente (Part 15 certificado vs path crudo, puerta de
   compilacion RV_TX_ACK). Por que nos sirve: la memoria del TFM necesita una
   seccion regulatoria; el UWB (DW3000) cae bajo ETSI EN 302 065 / FCC 15F,
   que es otra regulacion, pero la estructura del analisis es reutilizable.

Nota: `docs/AUDIT.md`, `docs/COMPLIANCE.md`, `validate/build_and_validate.sh` y
`validate/rv_sim.py` son rutas del repo externo `mariobro-3/Radio-Vision` en el
commit fijado, **no archivos de este repo**: su codigo no se copio (sin licencia
publicada). Ver `UPSTREAM.md` y `docs/PROCEDENCIA_Y_LICENCIAS.md`. Estas citas
no son evidencia de funcionamiento en placa.

## Lo que se descarto (y por que)

- **El codigo `rv_dsp` en si**: sin licencia, no copiable. Solo se cita el
  concepto.
- **`rv_radio` (path raw-IQ por registros no documentados)**: especifico de la
  radio Wi-Fi del ESP32-S3, no aplica al DW3000 UWB, y el propio autor avisa
  de que no es legal radiar por el al aire libre sin licencia de radioaficionado.
- **La capa de datos DSSS cifrada**: no aporta nada a localizacion ni a
  altura z.
- **El escalado mesh por codigos CDMA** (una raiz ZC por iluminador,
  aislamiento medido 27.1 dB): idea elegante, pero el UWB tiene sus propios
  mecanismos de acceso multiple; queda como referencia conceptual, nada que
  adoptar ahora.
- **`rv demo/` (WiFi-Motion-Detection, MIT)**: el propio autor lo marca como
  experimento anterior superado por la v2; si hace falta, se cita el upstream
  (ESP32-CSI-Tool).
- **Los videos de demostracion (~15 MB)**: sin licencia y sin valor para el
  repo.

## Comprobacion minima realizada

El 2026-10-29 se ejecuto el arnés de validacion en host
(`validate/build_and_validate.sh`, gcc + Python/numpy/matplotlib) sobre el
commit fijado. **Reproduce las metricas publicadas**: AUC 0.998 con reloj
compartido, 0.781 con cristales libres, 0.792 anadiendo saltos de AGC de 3 dB,
0.741 con CFO de 2 kHz, y 0.534 (azar) para el detector clasico de varianza de
amplitud bajo AGC; NMSE de CIR -12.1 dB a 0 dB de entrada; ganancia de proceso
40.8 dB (teoria 40.9); aislamiento entre codigos 27.1 dB; degradacion suave
0.967 -> 0.750 de AUC al pasar de 1 a 8 iluminadores.

**No verificado**: compilacion del firmware con ESP-IDF, la prueba de identidad
host/dispositivo en QEMU, y nada en hardware real. Las cifras anteriores son
del simulador del propio repo.

---

Documento de analisis propio del proyecto Lazarillo; no contiene codigo ni
texto copiado de Radio-Vision.
