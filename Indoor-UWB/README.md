# TFG-UWB: Indoor UWB Tracking Platform (Firmware & Tools)

## Introduction

### UWB Hardware (Makerfabs)
This project is designed to work with **Makerfabs ESP32 UWB** boards.

#### Hardware Used
* 7x **[ESP32 UWB DW3000](https://www.makerfabs.com/esp32-uwb-dw3000.html)** boards (6 anchors + 1 tag)



Firmware Programming
--------------------
1. Install Arduino IDE 2.x and add the **ESP32** board package.  
2. Select **ESP32 WROVER Module** board with PSRAM enabled.  
3. Compile and upload the following firmware:
   * `firmware/anchors/anchor/anchor.ino` — a single firmware for all anchors; set the anchor's unique ID in the line `static int ID_PONG = 5;` (1-6) before uploading to each anchor.
   * `firmware/tag/uwb_tag/uwb_tag.ino` for the mobile tag.
4. Configure Wi-Fi network parameters in each file and, if necessary, the anchor identifier (`ID_PONG`).

System Usage
------------
1. Place anchors around the court according to the designed geometry.  
2. Start the capture script:
   ```bash
   python mqtt/uwb_data_collector.py
   ```
   CSV files will be generated in the `uwb_data/` folder.
3. After the session, replay the data with:
   ```bash
   python replay/movement_replay.py path/to/file.csv
   ```
   (`csv_file` is a positional argument; run it without arguments for interactive file selection.) The player allows pausing, adjusting speed, and applying filters in real time.

4. **Analyze Data**:
   ```bash
   python analyze_performance.py uwb_data/uwb_positions_XXXXXXXX_XXXXXX.csv --gt-x 3.9 --gt-y 2.0
   ```
   Provides statistical metrics (jitter, frequency, position error against a ground-truth point) and writes `analysis_report.txt`.

5. **Compare Datasets**:
   ```bash
   python scripts/precision_analysis.py before.csv after.csv
   ```
   Compares two CSV files side-by-side to evaluate improvements or changes in configuration.

Technical Architecture (Firmware)
---------------------------------
The firmware (`uwb_tag.ino`) is built on a **Dual-Core FreeRTOS** architecture to maximize performance and stability.

### 1. Dual-Core Distribution
The ESP32 has two cores (Core 0 and Core 1). We utilize both to decouple critical tasks:
*   **Core 1 (Real-Time Physics)**: Dedicated exclusively to UWB ranging and position calculation. It runs the `TaskUWB` loop without interruption from WiFi or network jitter.
*   **Core 0 (Communications)**: Handles WiFi, MQTT, and the WebServer (`TaskComms`). This ensures that network latency never blocks the UWB measurement process.

### 2. FreeRTOS Implementation
*   **TaskUWB**: Runs at high priority. Manages the DW3000 chip, handles the DS-TWR state machine, and calculates position using WLSQ + Kalman Filter.
*   **TaskComms**: Runs at lower priority. Reads calculated positions from a queue and broadcasts them via MQTT and WebSockets.
*   **Inter-Task Communication**:
    *   **Queue (`uwbQueue`)**: Used to pass `TagDataPacket` structures from Core 1 to Core 0 safely.
    *   **Mutex (`dataMutex`)**: Protects shared global variables to prevent race conditions when reading/writing status data.

### 3. DS-TWR Protocol (Distance Measurement)
We implement the **Double-Sided Two-Way Ranging (DS-TWR)** protocol. Unlike
Single-Sided TWR, it cancels first-order clock drift between tag and anchors.
It is **not** a sub-10 cm guarantee: see the measured figures below.
*   **Step 1 (Poll)**: Tag sends a Poll message.
*   **Step 2 (Response)**: Anchor replies with a Response message.
*   **Step 3 (Final)**: Tag sends a Final message containing timestamps.
*   **Step 4 (Report)**: Anchor calculates the time-of-flight and sends a Report back to the Tag with the distance. The tag accepts the report only if `getSenderID()` matches the anchor being ranged (a report from another anchor is ignored).

Data Format
-----------
* Ranging: `uwb_ranging_YYYYMMDD_HHMMSS.csv`  
  * Columns: `Tag_ID,Timestamp_ms,Anchor_ID,Raw_Distance_m,Filtered_Distance_m,Signal_Power_dBm,Anchor_Status`
* Positions: `uwb_positions_YYYYMMDD_HHMMSS.csv`  
  * Columns: `timestamp,tag_id,x,y,z,anchor_1_dist,anchor_2_dist,anchor_3_dist,anchor_4_dist,anchor_5_dist,anchor_6_dist,device_timestamp`  
  (Older captures may lack `z` and/or `device_timestamp`.)

System Performance (current state, 2026-12-09)
------------------------------------------------
There is **no new hardware validation**. The figures below come from the
firmware plus the host/emulator bank, or from older real captures where
stated; they are not a guarantee for a new deployment. Evidence and limits
are tracked in [`docs/RESUMEN_VALIDACION.md`](docs/RESUMEN_VALIDACION.md).

* **Update rate**: TDMA with **2 tags, 33 ms slot** -> 66 ms cycle ->
  **~15 Hz per tag**. The old "~36 Hz" claim does not match this firmware.
* **Static (emulator, 6 anchors at 0.8/1.8 m)**: xy CEP95 ~0.05 m;
  **z RMSE 0.32-0.48 m**. Height is the weak axis with this geometry.
* **Walking (emulator)**: xy CEP95 ~0.19 m, z RMSE ~0.22 m.
* **Not proven**: sub-10 cm hardware accuracy, 36 Hz, <25 ms latency,
  more than 2 tags on real boards, WiFi/SPI coexistence, antenna-delay
  calibration. Do not quote these as measured.

### TDMA and configuration notes
* **4 track tags**: set `TDMA_NUM_TAGS 4` in `firmware/tag/uwb_tag/uwb_tag.ino`
  and give each tag its own `TAG_ID` (1..4). The slot stays at 33 ms, so the
  per-tag rate drops to ~7.6 Hz (1000 / (4 * 33 ms)). The emulator shows that
  4-6 tags at 33 ms degrade sprint accuracy; see `docs/RESUMEN_VALIDACION.md`.
* **Compile-time deployment**: anchor IDs (`ID_PONG`), anchor positions
  (`anchorsPos`) and `NUM_ANCHORS` are constants. Changing a room or the
  anchor order requires recompiling/reflashing.
* **No NVS**: the firmware stores no configuration or calibration in flash.
  A reboot returns to the values compiled into the sketch. `ANCHOR_BIAS_M`
  is zero by default; do not invent bias/antenna-delay values, measure them
  with `tools/calibrate_anchor_bias.py` and review the result before editing
  the array.

Technical Resources
-------------------

### Makerfabs Documentation & Support
* **[ESP32 UWB DW3000 Wiki](https://wiki.makerfabs.com/)** - Official documentation and tutorials
* **[GitHub Repository](https://github.com/Makerfabs/Makerfabs-ESP32-UWB-DW3000)** - Official firmware examples
* **[DW3000 Datasheet](https://www.makerfabs.com/)** - Technical specifications from Qorvo/DecaWave
* **[UWB Indoor Positioning Tests](https://www.makerfabs.com/)** - Performance benchmarks and calibration guides

License
-------
This project is distributed for academic purposes for the Final Degree Project at the University of Oviedo. Commercial use is prohibited without express authorization from the author.

Contact
-------
Author: Nicolás Iglesias García  
Email: nicoiglesiasgarcia10@gmail.com  / uo288336@uniovi.es
Polytechnic School of Engineering of Gijón, University of Oviedo
