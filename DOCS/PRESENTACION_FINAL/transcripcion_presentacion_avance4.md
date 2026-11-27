# Transcripción: video de la presentación del Avance 4 (grupo 6)

- **Video:** `DOCS/AVANCES/AVANCE 4/video_actividad_4_grupo_6.mp4`, 1920 × 1080, **duración 12:19,7** (739,7 s). Habla desde 0:00,7 hasta 12:17,5.
- **Transcripción:** TurboScribe (la hizo Aarón en línea; el archivo SRT/TXT está en `Downloads/video actividad 4 grupo 6.zip`). El intento local con faster-whisper (`small`, int8) no llegó a correr: el modelo no se pudo descargar porque el disco C: quedó sin espacio.
- **Texto literal**, sin corregir. Errores del reconocimiento: *Marlock* = MARLUP, *PEI* = PI, *Inderloop* / *process in the loop* = Model / Processor-in-the-Loop, *modelo CAL* = modelo CAD, *antiwindow* = anti-windup, *para alimentación* = prealimentación, *rellenas por segundo* = radianes por segundo, *dos necesidades del transmisor y el receptor* = los dos LED (TX y RX), *mi controlador* = microcontrolador.
- **Hablantes.** Nadie dice su nombre en el video. Se separaron por la frecuencia fundamental de la voz y el espectro promedio de cada segmento: de 0:00 a 5:38 la voz es masculina (F0 mediana ≈ 120 Hz) y de 5:42 al final es femenina (≈ 195 Hz): **Mónica**, que además presenta el PiL desde su computadora (el teclado de la foto dice *Monika*). El espectro de 0:00–1:52 difiere del de 1:53–5:38 (distancia 0,27–0,29 contra 0,12 entre 1:53–3:56 y 4:02–5:38), así que probablemente son **dos voces masculinas**; cuál es Aarón y cuál Eduardo no se puede saber por el audio: **confirmar con el equipo**.
- **Cambios de diapositiva** detectados en el video (detección de escena): 0:36, 1:20, 1:52, 2:29, 4:00, 4:38, 5:41, 7:08, 8:08, 8:53, 9:49, 10:47.

| Hablante | Tramo | Tiempo hablado | Diapositivas |
|---|---|---|---|
| Hablante 1 (masculina) | 0:00 – 1:52 | 1:52 (15 %) | 1–3 |
| Hablante 2 (masculina) | 1:53 – 5:38 | 3:46 (31 %) | 4–7 |
| Mónica | 5:42 – 12:17 | 6:35 (54 %) | 8–13 |

## Diapositiva 1: Portada (00:00)

**[00:00] Hablante 1 (voz masculina):** Buenas Profe, somos el grupo 6. En esta presentación les vamos a mostrar la validación ya final del sistema de control de Marlock.

**[00:09] Hablante 1 (voz masculina):** Como ya vimos en entregas anteriores, el objetivo entonces es compensar el movimiento que produce el oleaje sobre la base. En esta entrega nos vamos a enfocar más que todo en las correcciones que nos habían dicho las pasadas. Entonces nos vamos a enfocar ya en el controlador PEI, en cómo lo diseñamos, los criterios y las pruebas que usamos para ver que funciona. Y luego en el diseño del modelo Inderloop y las pruebas entre estos.

## Diapositiva 2: Arquitectura del control (00:36)

**[00:39] Hablante 1 (voz masculina):** El funcionamiento general entonces de manera bastante directa. Usamos una unidad de medición que sería entonces el movimiento de la base con los valores de roll y pitch. Con esos valores entonces la cinemática inversa, el bloque de cinemática inversa, va a calcular los movimientos de los tres cilindros. Cada cilindro va a tener su propia referencia de posición y su controlador PEI.

**[01:06] Hablante 1 (voz masculina):** Los PEI no controlan directamente el ángulo de la mesa, sino el movimiento de cada cilindro. Y la mesa en realidad no es como que la medimos, sino es para alimentación, que luego vamos a explicar ahí en toque porque tenemos unos errores sobre eso.

## Diapositiva 3: Cinemática inversa (01:20)

**[01:22] Hablante 1 (voz masculina):** La cinemática inversa entonces convierte la inclinación que queremos corregir en tres coordenadas para el cilindro. Ese cálculo entonces se hace en base a la geometría del modelo CAL.

**[01:36] Hablante 1 (voz masculina):** Cerca de la posición de trabajo entonces tenemos un grado de inclinación que puede requerir unos 12 milímetros más o menos en el cilindro para compensar más. Esas posiciones son las referencias que va a recibir cada controlador PEI en cada pistón y eso es con lo que vamos a actuar.

## Diapositiva 4: Modelo del actuador (01:52)

**[01:53] Hablante 2 (voz masculina):** Para el modelo del actuador, para diseñarlo necesitábamos entonces una forma matemática de representar cómo responde el cilindro. Entonces hicimos pruebas del modelado hidráulico aplicando ya escalones a la válvula cuando tenemos solamente una. A partir de esa respuesta entonces obtuvimos la función de transferencia aproximada de un actuador. Un integrador con una constante de tiempo y un retardo pequeño fue en lo que caímos.

**[02:18] Hablante 2 (voz masculina):** Y esa función de transferencia fue la que usamos ya ahora sí para diseñar el PEI y no hacerlo como lo estábamos haciendo antes de que estábamos haciendo solamente pruebas para definir las ganancias.

## Diapositiva 5: Controlador PI y criterios (02:29)

**[02:30] Hablante 2 (voz masculina):** Ahora sí entonces sobre el controlador PEI. Cada cilindro entonces usa su propio controlador PEI. El error va a ser la diferencia entre la referencia real del cilindro y la posición real del cilindro. Entonces el controlador PEI va a tener una parte proporcional integral, el sobre impulso, bueno ya usando los valores que definimos para calcularlo, el sobre impulso tenía que ser menor al 10%, el tiempo establecimiento menor a 2 segundos, el error menor a 2.3 milímetros y queríamos un margen de ganancia de al menos 10 decibeles y margen de fase de al menos 60 grados.

**[03:15] Hablante 2 (voz masculina):** Para relacionar entonces esos requisitos con la teoría de control usamos las ecuaciones típicas de segundo orden de la fórmula antes de sobre impulso. El PEI del 10% nos dio un factor de amortiguamiento de 0.59 y de la fórmula de tiempo establecimiento entonces conseguimos la frecuencia de 3.4 rellenas por segundo. Con esos dos números ya pudimos definir la región del plano donde iban a caer los polos del sistema. Entonces a partir de esa región y de la función de transferencia es que llegamos ya ahora sí al controlador PEI que tenemos actualmente con una ganancia de 27.5 y una ganancia integral de 1.

## Diapositiva 6: Desempeño del controlador (04:00)

**[04:02] Hablante 2 (voz masculina):** Con estas ganancias ya verificamos entonces el funcionamiento del modelo, el modelo completo con el sensor no ideal y un escalón de 10 milímetros que es el tamaño típico para la corrección de nivelación, el sobre impulso que es de 7.2% y el tiempo establecimiento de 0.20 segundos.

**[04:21] Hablante 2 (voz masculina):** En frecuencia entonces el margen de ganancia queda en 14.1 decibeles y el margen de fase en 67.9 grados y el controlador terminó cumpliendo todos los márgenes que habíamos decidido al inicio y ya de manera diseñada.

## Diapositiva 7: Saturación, anti-windup y discretización (04:38)

**[04:40] Hablante 2 (voz masculina):** Entonces aquí vamos a ver unas implementaciones que tuvimos que hacer entonces saturación, antiwindow y la discretización de los datos. Entonces el comando que sale del PEI está limitado entre menos 1 y 1 porque representa entonces el comando de la válvula, no podemos ver valores menores.

**[04:59] Hablante 2 (voz masculina):** Como ese comando tiene entonces un límite implementamos antiwindow para evitar que la parte integral siga acumulando error cuando la válvula ya está al máximo. En nuestro caso como la ganancia integral es muy baja, su efecto es pequeño, lo que se ve en esta gráfica es sobre todo la válvula saturando al inicio y el comando bajando cuando el error ya se cierra.

**[05:21] Hablante 2 (voz masculina):** Después discretizamos el controlador para poder correrlo ya en el microcontrolador con un periodo de muestra de 10 milisegundos. Entonces tenemos bastante margen de tiempo como para que se hagan las actualizaciones del sistema para la siguiente medición y ahora lo comunico.

## Diapositiva 8: Processor in the Loop (05:41)

**[05:42] Mónica:** Bueno para el siguiente paso fue el process in the loop, pero para comprobar que el microcontrolador funcionaba igual fuera de Simulink utilizamos la técnica de process in the loop, la planta sigue estando simulada en Simulink pero los 3 PEI se calculan realmente en el microcontrolador del arduino que es el ATmega328p.

**[06:05] Mónica:** Este microcontrolador es de 8 bits y este nos permitió comprobar si el código que corre el microcontrolador hace lo mismo que el controlador que diseñamos. Aquí en el video lo voy a volver a mostrar.

**[06:23] Mónica:** Lo que se ve es la comunicación en vivo, en cada periodo Simulink le manda al microcontrolador las referencias y las posiciones. El microcontrolador calcula y devuelve los tres comandos y la simulación espera esa respuesta antes de avanzar. Además el cálculo de los 3 PEI tarda alrededor de 316 microsegundos en promedio y 332 como máximo y eso es solamente el 3 .3% del periodo de 10 milisegundos así que el microcontrolador le sobra bastante tiempo. En el video se puede observar que las dos necesidades del transmisor y el receptor del microcontrolador del arduino están funcionando correctamente lo que significa que la simulación está bien conectada al controlador.

## Diapositiva 9: Seguimiento de consigna (07:08)

**[07:10] Mónica:** Luego para el seguimiento de consignas utilizamos, haciendo las pruebas, primero hicimos una prueba de seguimiento de consignas con la referencia cambiando de 0 a 0.40 metros. Al inicio el error es bastante grande, entonces el controlador manda al máximo el comando posible a la válvula y el vástago avanza a su velocidad máxima, el pistón avanza a máxima velocidad. Conforme el cilindro se acerca a la referencia el error va disminuyendo y también disminuye el comando.

**[07:45] Mónica:** La respuesta tiene un sobre impulso de 0 .7% un tiempo de establecimiento de 0 .95 segundos y un error final de 0 .03 milímetros. Entonces con esta prueba lo que mostramos es que el controlador puede llevar el cilindro hasta la posición que se le pide y mantenerlo de forma estable en esa posición.

## Diapositiva 10: No idealidades de los sensores (08:08)

**[08:09] Mónica:** Luego las no idealidades de los sensores.

**[08:13] Mónica:** Para no dejar el modelo completamente ideal obviamente agregamos los errores en los sensores de posición y se incluyó la linealidad, la histéresis, la cuantización del convertidor analógico, digital y ruido. Los valores salen de las hojas de datos del cilindro y del micro controlador y al agregar estas no idealidades el controlador tiene que trabajar un poco más y se nota un aumento en el esfuerzo de control. Lo que más se nota es el ruido y aún así el sistema sigue bastante estable por dicha y sigue cumpliendo con los requisitos y todos los resultados que siguen con el sensor no ideal que es el caso más exigente.

## Diapositiva 11: MiL contra PiL (08:53)

**[08:55] Mónica:** Luego para comparar el model in the loop contra el process in the loop.

**[09:01] Mónica:** Esta prueba es como la que más se nota digamos como si está funcionando correctamente el controlador porque comparamos directamente el model in the loop contra el process in the loop. En el model in the loop tanto en la planta como el controlador se calcula en Simulink y en el process in the loop la planta sigue en Simulink pero el controlador es el que se ejecuta en el arduino.

**[09:26] Mónica:** Cuando hicimos la comparación condiciones ideales y después con las no idealidades de los sensores en ambos casos las respuestas quedan prácticamente una sobre la otra. El error cuadrático medio entre ambas es despreciable y eso es importante porque demuestra que el controlador que corre en el micro controlador se comporta igual que el que diseñamos en Simulink.

## Diapositiva 12: Rechazo de perturbación con oleaje nominal (09:49)

**[09:51] Mónica:** Luego para el rechazo perturbación con oleaje nominal se evaluó el sistema completo con el oleaje de diseño a una altura significativa de de ola de máximo dos metros y un periodo pico de 10 segundos.

**[10:08] Mónica:** Aquí está el vídeo, lo voy a volver a poner. Se puede apreciar digamos el movimiento de las olas y cómo se mueven los pistones para nivelar la mesa. La mesa queda bastante estable por dicha. Con esa perturbación la base llega aproximadamente a 2.87 grados de pitch. La mesa queda en un 0.58 grados. El roll pasa por algo parecido la base llega a 1.5 grados y la mesa queda alrededor de 0.38. Nuestro requisito era mantener la mesa por debajo de un grado de inclinación y con esta esta condición se cumple bastante bien dentro de este margen.

## Diapositiva 13: Perturbaciones mayores y conclusiones (10:47)

**[10:48] Mónica:** Y ya por último las perturbaciones mayores y bueno las conclusiones. Hicimos pruebas con inclinaciones un poco mayores para ver qué pasaba cuando le exigíamos más al sistema. Con una base de 5 grados la mesa quedaba en 0.67 con una de 10 en 1.25 y con una de 15 grados en 1.88. Las condiciones ya están fuera de la condición nominal de diseño pero lo que se puede apreciar es que aunque la perturbación crece bastante el sistema sigue manteniendo se sigue manteniendo estable. En todos los casos la inclinación de la mesa se reduce más de ocho veces respecto a la base.

**[11:27] Mónica:** Entre los principales resultados que obtuvimos están el controlador PI se diseñó sobre la función de transferencia identificada y cumple con los criterios que se establecieron al inicio del proyecto.

**[11:39] Mónica:** La implementación en mi controlador reproduce la simulación en la computadora con sensores ideales y no ideales.

**[11:47] Mónica:** Luego el sistema sigue correctamente la consigna de posición y mantiene un error final prácticamente nulo bastante bajito la verdad. Y por último bajo el oleaje nominal logramos reducir el pitch de la base desde 2 .87 grados hasta 0.58 de la mesa sin necesidad de medir la mesa. Entonces en general las pruebas demuestran que el controlador funciona bastante bien mucho mejor de lo que se esperaba y el sistema logra una compensación la compensación plantea.
