#pragma once
// Declaraciones anticipadas de los tipos locales del sketch.
// arduino-builder genera prototipos de TODAS las funciones del .ino y los
// inserta junto al bloque de #include, ANTES de los struct definidos mas
// abajo en el propio sketch: cualquier firma que usa un tipo local
// (AnchorCfgSnapshot, AnchorCfgRecord, AnchorCfgUpload, TdmaTick) rompia el
// build real de ESP32 con "X does not name a type" (host con mocks no lo
// veia: alli el orden lo controla el test). Declarados aqui, los prototipos
// generados compilan (todas las firmas los usan por puntero/referencia; el
// retorno por valor de tdmaTick es legal con tipo incompleto en una
// declaracion). Las definiciones completas siguen en el .ino y se extraen
// verbatim a los tests de host.
struct AnchorCfgSnapshot;
struct AnchorCfgRecord;
struct AnchorCfgUpload;
struct TdmaTick;
// RxWaitAction se devuelve POR VALOR en rxWaitAction(): un forward-declare
// de enum sin tipo subyacente fijo no basta para el prototipo generado, asi
// que la definicion completa vive aqui (verificado compilando con
// arduino-cli/esp32 2.0.17: sin esto, "'RxWaitAction' does not name a type").
enum RxWaitAction { RX_WAIT_ACCEPT, RX_WAIT_REARM_GRACE, RX_WAIT_REARM_ONLY };
