# ESPectre: movimiento auxiliar en Lazarillo

Este puente independiente acepta en el replay local de Lazarillo eventos MQTT
v1 de ESPectre Native, con los tópicos `espectre/v1/devices/<id>/health` y
`espectre/v1/devices/<id>/motion`. En vivo usa un suscriptor dedicado; el
replay no abre conexiones. El firmware y sus
modelos son externos; no se incluyen ni se enlazan.

## Prueba local, apagada por defecto

Añade a una copia de `Indoor-UWB/product/config.sim.json` el campo opcional
`"espectre_devices": {"3cf79180d3a0aca4": "salon"}`. El identificador debe
ser el de la placa y la habitación debe existir en el plano. El ejemplo usa
un identificador tomado de la documentación, no una placa de la vivienda.
Con el campo ausente o vacío no se admite ningún mensaje de ESPectre.

Ejecuta el replay normal del producto con sobres JSONL que incluyan
`received_s`, `frame_id`, `topic`, `payload` y, si procede, `retained`. Se
requiere `health` online antes de recibir movimiento. Solo se admite el
prefijo Native por defecto. El estado `idle` significa que el detector no
ha señalado movimiento. No equivale a sala vacía. Un `health` offline
invalida la última observación. La ventana de 2 s de la consulta auxiliar
mide solo tiempo desde recepción. El timestamp de la placa no es fecha ni
prueba la antigüedad del evento. Duplicados y timestamps no crecientes se
rechazan; tras comprobar un reinicio físico, se inicia una sesión local
nueva. No se inventa un ID de arranque.

Las observaciones están separadas del CSI propio y de UWB. No entran en
ocupación, interfaz, alertas, datos familiares ni control de alarmas. No
identifican ni cuentan personas, y no detectan caídas ni vitales.

Desde la raíz:

```sh
python3 -m unittest discover -s Indoor-UWB/modules/espectre -v
```

## Servicio local

Con el mapa habilitado y `service.mqtt.mode: tcp`, el servicio añade un
cliente MQTT de solo lectura, con los tópicos exactos de cada placa, en el
mismo broker loopback ya configurado. Respeta las opciones TLS y credenciales
existentes. Configura ACL de lectura en el consumidor y de publicación por
placa. No habilita el acceso de la vivienda ni modifica el broker. El cliente
no usa la cola UWB ni registra los mensajes en disco. La entrada principal
filtra antes de encolar, y su núcleo no reenvía el espacio ESPectre al replay.
El suscriptor dedicado solo acepta `health` y `motion` de placas configuradas;
eso no autentica el emisor por sí solo. La ACL del broker sigue siendo necesaria. `espectre_advisory()`
permite inspección local en proceso; no se expone por HTTP ni a las apps.
Al desconectar del broker, deja de mostrar observaciones; al reconectar,
requiere disponibilidad y nuevos eventos. Si falla el arranque auxiliar,
se descarta su estado y se intenta cerrar ese cliente; UWB y el núcleo
siguen. Los fallos aparecen en el diagnóstico de conexión sin mensajes de
excepción ni datos de placa. El bit MQTT retained solo permite
rechazar reentregas marcadas; no prueba cuándo se capturó el dato.

**SIMULADO:** fixtures documentales, replay real y prueba del cliente TCP
real contra un broker mínimo de prueba en loopback. No prueba un broker de
producción, Wi-Fi, placa ni rendimiento de detección.

## Siguiente validación: una habitación, sin compra

Solo con una placa libre y autorización de quienes usan la habitación.
La familia de chip ESP32 original está soportada; eso no valida la placa
Makerfabs completa ni su firmware. No tocar la placa UWB en uso. Usar un
broker de prueba local con permisos limitados y registro mínimo, sin
capturar CSI crudo ni vídeo. Con marcas manuales, alternar caminatas,
quietud, sala vacía y movimiento en la habitación contigua. Comparar con
el CSI propio: latencia mediana y P95, movimientos perdidos y falsos
positivos por hora. Verificar también desconexión y reinicio. No usar los
resultados como validación clínica ni conectar alarmas en el piloto.
