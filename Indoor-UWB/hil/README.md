# HIL UWB/CSI (arnes sin hardware)

`hil_validate.py` valida capturas ya hechas: CSV de ranging/positions, JSONL
de `uwb/tag/<id>/status`, CSV CSI exportado y verdad de terreno externa. No
abre MQTT ni habla con placas; un PASS es formato/umbral, no precision medida.

```bash
python3 Indoor-UWB/hil/test_hil_validate.py
python3 Indoor-UWB/hil/hil_validate.py --help
```

Formatos, matriz de pruebas reales y bloqueos (placas, captura, verdad):
[`../../docs/HIL-UWB.md`](../../docs/HIL-UWB.md). Las capturas reales van a
`captures/` (ignorada por git) o fuera del repo.
