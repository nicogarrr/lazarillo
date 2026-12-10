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
