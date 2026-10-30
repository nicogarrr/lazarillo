# tests/imu — contrato IMU opcional (sin hardware)

Tests sinteticos del contrato IMU para la fusion UWB+CSI. Spec:
`../../docs/CONTRATO_IMU.md`. Codigo bajo prueba: `../../modules/imu/`.

```bash
python3 tests/imu/test_imu_contract.py   # validador + monitor (22 tests)
python3 tests/imu/test_imu_fusion.py     # escenarios de fusion (10 tests)
```

Stdlib only (sin numpy ni paho), deterministico (semillas fijas), exit 0
solo si todo pasa. Todo [SIMULADO PARAMETRICO]: prueba la maquina de
estados del contrato, no sensibilidad real de caidas.

Nota de integracion: no se toca `tests/run_all.sh` (el runner lo posee el
piloto de la integracion); para engancharlo basta anadir:

```bash
python3 imu/test_imu_contract.py
python3 imu/test_imu_fusion.py
```
