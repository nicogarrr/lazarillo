# ESPectre como fuente auxiliar de movimiento

ESPectre usa CSI para detectar movimiento en la placa. Es un candidato para
comparar con el nodo CSI propio, no un sustituto de UWB o de las alarmas.
No se deduce presencia de una persona quieta ni ausencia. Que Espressif cite
la respiración como aplicación de investigación de CSI no implica que
ESPectre la mida.

Se implementa el consumo del protocolo documentado, con un esquema separado
para no inventar `seq`, `boot_id`, ocupación ni identidad. Estado del cambio:
replay y suscripción dedicada del servicio probados en host con fixtures y
loopback aislado. No se ha configurado ni activado una vivienda.
Ver [prueba y piloto](../../../espectre/README.md).

## Fuentes [LEÍDO]

- https://github.com/francescopace/espectre/ (API Native MQTT v1: `docs/API.md`)
- https://espectre.dev/guides/hardware/ (familias de chip; no valida cada placa)
- https://esphome.io/components/espectre/ (procesamiento local y límite de quietud)
- https://github.com/espressif/esp-csi/blob/master/docs/en/CSI-Applications.md (investigación)
