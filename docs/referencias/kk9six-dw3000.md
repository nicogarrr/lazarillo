# kk9six/dw3000: referencia de protocolo TWR multinodo para el TFM Lazarillo

Analisis de que aprovechar del repo kk9six/dw3000, decidido el 2026-10-31.

## Licencia: SIN LICENCIA publicada

Revisado el 2026-10-31: el repo no tiene fichero LICENSE en la raiz y no hay
cabeceras SPDX. Sin licencia es "todos los derechos reservados": **no se copia
nada de este repo a Lazarillo**. Solo ideas citadas, reimplementables en
codigo propio. (Ojo: el repo empaqueta en `lib/Dw3000` la libreria Makerfabs
ESP32-UWB-DW3000, que es obra de terceros ya evaluada aparte; esa parte no es
de kk9six.)

El repo acompana al paper UMotion (CVPR 2025, ver cita abajo): fusion
IMU+UWB guiada por incertidumbre. El codigo es la capa UWB de ese trabajo.

## Ideas que si aportan (descritas con palabras propias)

1. **Modo matriz de distancias (DM)**: los nodos no solo miden tag-ancla;
   escuchan los intercambios ajenos (`poll_rx_from_others_ts`) y cada nodo
   acaba con la matriz completa entre TODOS los nodos. Es exactamente la
   pieza que falta para las **anclas autocalibradas** de Nico: con las
   distancias ancla-ancla medidas por radio, el autocalibrado puede reducir medidas manuales, pero aún exige
   escala, marco/gauge, calidad de rangos, bias y control independiente. Ya existe simulacion propia
   (`tests/sim/anchor_autocal.py`); esto indica el protocolo de aire para
   alimentarla. **Adoptar como idea; reimplementar en el firmware propio.**
2. **SS-TWR secuencial con respuestas escalonadas**: el tag interroga a las
   anclas de una en una en la misma ronda y cada ancla responde con retardo
   fijo escalonado (580 us x indice) para no colisionar; ante error se emite
   un codigo de reset y se reinicia la ronda. Protocolo simple y
   determinista para 4-6 anclas (capacidad de casa/equipo aún no validada por radio real). Compara con el barrido actual del firmware: medir ambos en
   el tunel de viento antes de tocar nada.
3. **Correccion de deriva de reloj por offset leido del chip**
   (`dwt_readclockoffset` -> factor `(1 - offsetRatio)` sobre t_reply).
   Convergente con la correccion APS013 que ya adoptamos el 29-oct; sirve
   como segunda implementacion de referencia para el banco de deriva.
4. **Fusion por incertidumbre (del paper, no del repo)**: la contribucion de
   UMotion es ponderar IMU vs UWB segun incertidumbre estimada. Converge con
   la arquitectura ya decidida (UWB primario + IMU en el tag). Citar el paper
   en la memoria; el codigo de fusion del paper no esta en este repo.

## Ideas que NO aportan (descartadas)

- La libreria `lib/Dw3000` empaquetada: ya evaluamos la original de
  Makerfabs (API Qorvo) el 29-oct; esta copia no anade nada y no tiene
  licencia propia clara.
- Constantes de antena fijas (16385) sin calibrar: Lazarillo ya tiene
  calibracion propia.

## Estado de pruebas

No se compilo: es firmware PlatformIO para placa Makerfabs concreta y su
valor aqui es de protocolo, ya cubierto por nuestras simulaciones y host
tests. Verificado [LEIDO] sobre el HEAD del repo.

## Cita

- Repo: https://github.com/kk9six/dw3000
- Commit fijado: `1857deab6e7ba3eaf1b24b2ec17f8428526b0aec` (consultado 2026-10-31)

```bibtex
@inproceedings{liu2025umotion,
  title={UMotion: Uncertainty-driven Human Motion Estimation from Inertial and Ultra-wideband Units},
  author={Liu, Huakun and Ota, Hiroki and Wei, Xin and Hirao, Yutaro and Perusquia-Hernandez, Monica and Uchiyama, Hideaki and Kiyokawa, Kiyoshi},
  booktitle={Proceedings of the Computer Vision and Pattern Recognition Conference},
  pages={7085--7094},
  year={2025}
}
```
