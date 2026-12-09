# Guía de impresión, montaje y pruebas

> Documento de referencia. No se ha impreso ni validado. No prometas IP67,
> CE, SOS garantizado ni detección de caídas fiable con estos archivos.

## 1. Impresión

| Parámetro | Valor de partida |
|---|---|
| Material tag/ancla | PETG (interior) o ASA (UV/exterior) |
| Junta/correa | TPU 95A/85A o silicona |
| Altura de capa | 0,20 mm |
| Paredes | 3–5 |
| Capas superior/inferior | 5 |
| Relleno | 20–30% gyroid; 100% en inserts/junta |
| Soportes | Evitar en la ranura de junta; usar árbol si hace falta |
| Tolerancias | XY ±0,2–0,3 mm; agujeros +0,2; snap 0,2–0,3 |
| PCB/batería | +0,3 mm de holgura; batería +0,5 mm por hinchazón |

Imprime primero un **cupón de ajuste** (`../cad/tests/fit_coupon.scad`) con la
cavidad del PCB, la batería, el boss M2 y la ranura de junta. Si el cupón no
encaja, ajusta `../cad/lib/params.scad` antes de la caja completa. Seca PA/TPU
antes de imprimir. No uses PLA para el tag si va a estar al sol o cerca de una
fuente de calor.

## 2. Montaje

1. Imprime caja, tapa, cupón y soporte. Verifica el ajuste en seco.
2. Instala inserts M2 con soldador a 220–240 °C; no fuerces.
3. Monta pogo, imanes y junta. Comprueba polaridad del pogo y que los imanes
   no atraigan la batería.
4. Fija la PCB con separadores/foam; deja el keepout de antena libre de metal,
   batería y dedos. Separa la antena del cuerpo 5–10 mm.
5. Conecta la batería con protección; mide polaridad antes de encender.
6. Cierra en cruz, sin apretar de más (M2 0,15–0,25 Nm; M3 0,3–0,4 Nm).
7. Flashea y provisiona el ID; prueba botón, IMU, barómetro, vibración y
   carga antes de cerrar definitivamente.
8. Etiqueta serial/lote y registra el resultado.

## 3. Pruebas mínimas

| Prueba | Cómo | Criterio |
|---|---|---|
| Ajuste mecánico | Cupón + caja cerrada | Sin holgura ni grietas; tapa a ras |
| Carga | Dock pogo, 5 V | Carga estable; no calienta en exceso |
| Pogo | 20 ciclos de encaje | Contacto fiable; sin chispas |
| IMU | Mover/inclinar | Lecturas coherentes; sin saturación |
| Barómetro | Subir/bajar 0,5 m | Cambio de altitud visible; venteo libre |
| Botón | 50 pulsaciones | Sin doble pulsación ni atasco |
| Vibración/pitido | Evento de prueba | Se percibe con el tag puesto |
| Rango UWB | 1/3/5 m, con y sin caja | Registrar RSSI/fix; comparar |
| SOS simulado | Pulsación larga | Pre-alarma y cancelación; sin llamada real |
| IP67 (si se declara) | IEC 60529, 1 m/30 min | Solo tras ensayo; no asumir |

### Registro de pruebas

Cada impresión y ensayo se anota en `TEST_LOG.csv` (misma carpeta). Columnas:
`fecha`, `pieza`, `material`, `ajuste`, `IP67`, `rango`, `notas`. Escribe
`NO PROBADO` o `NO MEDIDO` cuando no haya dato; no dejes celdas en blanco que
puedan leerse como un resultado. La plantilla está vacía: no contiene ensayos
reales.

## 4. Antena

- Mantén 10 mm libres alrededor del parche/antena; no pongas batería, metal,
  dedos ni PCB encima.
- La carcasa y la correa cambian el diagrama y la ganancia. Mide S11 con VNA
  (aire vs muñeca/cuello/pecho con phantom salino) y rango con un ancla.
- El cuerpo absorbe y refleja; sepáralo 5–10 mm y evita una capa de sudor.
- Si cambias material/geometría, recalibra antenna delay por unidad a
  distancias conocidas (Qorvo APS014) antes de comparar precisión.
- No prometas alcance ni z a partir del módulo desnudo.

## 5. IP67 y certificación

- IP67 = polvo estanco + inmersión 1 m/30 min según IEC 60529. FDM es porosa;
  hace falta junta, superficie de sellado, apriete controlado y ensayo.
- La variante `slim` no se presenta como IP67; la `rugged` es una base para
  probar, no una garantía.
- UWB es equipo radio: RED 2014/53/UE, EMC, seguridad eléctrica, SAR y
  evaluación del producto final con carcasa/antena. No basta el módulo.
- Batería: UN38.3, IEC 62133-2, protección, térmica y etiquetado.
- GPSR (2023/988), CRA (2024/2847) y garantía legal de 3 años/repuestos 10
  aplican al producto de consumo; el kit no evita responsabilidad.
- MDR solo si hay finalidad médica (detección de caída como producto médico,
  constantes vitales, diagnóstico). No es asesoría legal.
- Si vendes montado: expediente técnico, DoC, serie/lote, trazabilidad,
  actualizaciones firmadas, SBOM, seguro de responsabilidad y soporte.

## 6. Seguridad

- No uses cordón al cuello en demencia sin supervisión; usa cierre de
  seguridad o clip.
- Imanes y botones pequeños son riesgo de ingestión; manténlos fuera del
  alcance de niños.
- Níquel y piel: usa silicona/nylon; valora ISO 10993 si hay contacto
  prolongado.
- No dejes la batería cargando sin supervisión; usa protección y carga
  limitada.
- No prometas que el dispositivo “salva vidas”; es un prototipo.
