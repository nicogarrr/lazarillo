# contracts/ - contrato unico de datos UWB + CSI

Un solo repo conectado necesita una sola definicion de los mensajes que
cruzan entre modulos. Aqui vive: schemas JSON versionados, ejemplos dorados
y pruebas de contrato que validan los bytes REALES que emite el firmware
UWB (sketch completo compilado contra los mocks del banco host, sin
hardware) mas los ejemplos de los mensajes nuevos (CSI y fusion).

- Documento del contrato: [CONTRATO_DATOS.md](CONTRATO_DATOS.md)
- IDs canonicos y etiquetas de evidencia: [identifiers.py](identifiers.py)
- Schemas: [schemas/](schemas/)
- Ejemplos validos e invalidos: [examples/](examples/)
- Pruebas: [tests/](tests/)

## Identificadores canonicos

`identifiers.py` es la UNICA fuente de verdad de los IDs de esquema
(`SCHEMA_PRODUCT`, `SCHEMA_SERVICE`, `SCHEMA_SNAPSHOT`,
`SCHEMA_CSI_OBSERVATION`, `SCHEMA_UWB_STATUS`, `SCHEMA_UWB_WS`,
`SCHEMA_FUSION_ALERT`) y de las etiquetas de evidencia
(`SIMULADO` / `MEDIDO` / `MIXTO` y sus variantes cualificadas). Los modulos
de installer/product/service IMPORTAN esas constantes; no escriben el literal
por su cuenta. `validate_schema_id(value, kind)` permite comprobar un `schema`
de una config contra su constante sin duplicar el texto. Es un modulo hoja:
no importa nada de `mqtt/` (otro carril).

## Ejecutar las pruebas

```bash
export ARDUINOJSON_SRC=/tmp/lazarillo-arduinojson/src   # como el banco host
python3 -m pip install jsonschema==4.26.0               # unica dependencia nueva
bash contracts/tests/run_contract_tests.sh
```

Que cubre cada prueba: ver la cabecera de `tests/validate_contract.py`.
Nada de esto toca hardware real ni publica a un broker MQTT: el mensaje UWB
se captura del PubSubClient mockeado.
