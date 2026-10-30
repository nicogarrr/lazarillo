# contracts/ - contrato unico de datos UWB + CSI

Un solo repo conectado necesita una sola definicion de los mensajes que
cruzan entre modulos. Aqui vive: schemas JSON versionados, ejemplos dorados
y pruebas de contrato que validan los bytes REALES que emite el firmware
UWB (sketch completo compilado contra los mocks del banco host, sin
hardware) mas los ejemplos de los mensajes nuevos (CSI y fusion).

- Documento del contrato: [CONTRATO_DATOS.md](CONTRATO_DATOS.md)
- Schemas: [schemas/](schemas/)
- Ejemplos validos e invalidos: [examples/](examples/)
- Pruebas: [tests/](tests/)

## Ejecutar las pruebas

```bash
export ARDUINOJSON_SRC=/tmp/lazarillo-arduinojson/src   # como el banco host
python3 -m pip install jsonschema==4.26.0               # unica dependencia nueva
bash contracts/tests/run_contract_tests.sh
```

Que cubre cada prueba: ver la cabecera de `tests/validate_contract.py`.
Nada de esto toca hardware real ni publica a un broker MQTT: el mensaje UWB
se captura del PubSubClient mockeado.
