# -*- coding: utf-8 -*-
"""Contenido común del guion y de las notas de la presentación final de MARLUP."""

A, M, E = "Aarón", "Mónica", "Eduardo"

# (título, quien habla, segundos, guion)
DIAPOS = [
    ("MARLUP: validación final del sistema de control", A, 25,
     "Buenos días, profe. Somos Aarón, Mónica y Eduardo, del grupo 6. Les presentamos el cierre de "
     "MARLUP: una plataforma que mantiene nivelada una mesa de lanzamiento sobre un flotador en el mar. "
     "Hoy les mostramos el controlador final, cómo lo ejecutamos en un microcontrolador real y qué tan "
     "bien nivela la mesa."),
    ("Problema y objetivo", A, 45,
     "El problema es sencillo de plantear. El flotador sigue la pendiente de la ola, y con un oleaje de "
     "dos metros de altura significativa y diez segundos de periodo la base llega a inclinarse casi tres "
     "grados. Para lanzar un cohete necesitamos la mesa horizontal. Nuestro objetivo final es que la mesa "
     "no pase de un grado en roll ni en pitch con ese oleaje, y con el controlador corriendo en el "
     "microcontrolador, no en la computadora. Nuestro prototipo es un Processor-in-the-Loop: los tres "
     "pistones y la plataforma se simulan con un modelo de Simscape Multibody, y el controlador corre en un "
     "Arduino UNO."),
    ("La planta", A, 35,
     "Esta es la planta completa, renderizada con las piezas reales del CAD. Abajo, el flotador hexagonal "
     "de tres metros. Encima, la base metálica con tres cilindros hidráulicos Rexroth de 40 milímetros, "
     "cada uno con su válvula proporcional. Los cilindros sostienen la mesa de 1,30 metros, y sobre la "
     "mesa va la lanzadera de cohetes, que nos facilitó el Grupo de Ingeniería Aeroespacial de la UCR. "
     "Lo que controlamos es la posición de cada vástago."),
    ("Oleaje de Pierson–Moskowitz", M, 40,
     "Para perturbar la planta usamos el espectro de Pierson–Moskowitz, el modelo estándar de mar "
     "desarrollado. Con dos metros y diez segundos el pico de energía está en 0,1 hertz. La superficie se "
     "sintetiza con cien frecuencias y cincuenta direcciones con fases fijas, así todas las corridas ven "
     "el mismo mar. La base se apoya en el plano tangente a la ola, y su inclinación es la pendiente: con "
     "este mar llega a 2,87 grados en pitch. Para exigir más usamos olas lentas, de doce segundos, que "
     "inclinan la base 5, 10 y 15 grados."),
    ("Arquitectura de control: dos lazos", M, 50,
     "Esta es la arquitectura final, con dos lazos. El lazo interno es el de posición: cada pistón tiene "
     "su PI, que compara la referencia con la posición que mide su encoder y mueve la válvula. El lazo de "
     "inclinación usa la IMU de la base: mide su roll y su pitch, y la cinemática inversa calcula qué largo "
     "debe tener cada cilindro para que la mesa quede horizontal, es decir, le ordena a la mesa la "
     "rotación inversa de la base. Así la IMU mide la perturbación, que es la inclinación de la base, y la "
     "corrige antes de que llegue a la mesa. Lo que queda es el atraso de los cilindros al seguir la ola. "
     "Los tres PI corren en el Arduino cada diez milisegundos."),
    ("Cinemática inversa", A, 65,
     "Esta figura es el modelo cinemático del informe. A la izquierda, los marcos de la base y de la mesa "
     "en la pose nominal; a la derecha, cómo se calcula la pata 1: la longitud del cilindro es la "
     "distancia entre su anclaje en la base y su anclaje en la mesa, después de aplicar la rotación "
     "inversa de la base. Aquí tuvimos el hallazgo más importante del proyecto. Las patas se unen a la "
     "mesa con un pasador, así que la mesa gira alrededor del centro de la base, no del suyo. La "
     "cinemática que teníamos suponía lo contrario, y por eso la mesa giraba solo un 19 por ciento del "
     "ángulo que le ordenábamos. El 16 de noviembre la corregimos para que la mesa gire sobre el centro de "
     "la base, y ahora sigue el cien por ciento del ángulo ordenado, en roll y en pitch. Con eso el lazo de "
     "inclinación ya funciona."),
    ("Modelo del actuador", E, 45,
     "Cada actuador es un cilindro de doble efecto Bosch Rexroth CDH1, con pistón de 40 milímetros y "
     "vástago de 28, y una válvula proporcional 4/3 a 160 bar. Lo modelamos en Simscape con bloques "
     "hidráulicos: el orificio de la válvula, la compresibilidad del aceite y una masa de 20 kilos con "
     "fricción. Para diseñar el PI aplicamos escalones en la válvula sobre el modelo no lineal "
     "y ajustamos esta función de transferencia: un integrador, un retardo de 8,8 milisegundos y una "
     "constante de tiempo de 8,5 milisegundos. La ganancia, 0,636 metros por segundo, es el promedio de "
     "extensión y retracción."),
    ("Diseño del PI", E, 55,
     "Con esa planta fijamos los requisitos antes de diseñar: sobreimpulso de 10 por ciento como máximo, "
     "establecimiento en menos de dos segundos, error en régimen menor a 2,3 milímetros y márgenes de 10 "
     "decibeles y 60 grados. Como lo que queda en la mesa es el atraso de los cilindros, conviene el lazo "
     "más rápido que cumpla. Ese es Kp igual a 27,5 y Ki igual a 1. En el escalón de 10 milímetros, con el "
     "sensor no ideal, da 7,2 por ciento de sobreimpulso y 0,20 segundos de establecimiento, con márgenes "
     "de 14,1 decibeles y 67,9 grados. Si subimos Kp, este escalón pasa del 10 por ciento: esa es la "
     "restricción que manda. El PI se discretizó por Tustin a 10 milisegundos, con anti-windup por "
     "clamping."),
    ("Prototipo: PiL en el ATmega328P", M, 55,
     "Este es nuestro prototipo. La planta, el oleaje y el sensor se simulan en Simulink; los tres PI "
     "corren en el ATmega328P del Arduino UNO. Embedded Coder genera el código C de un solo modelo, "
     "ctrl_pi3, sin firmware escrito a mano, y un bloque Model en modo PIL intercambia los datos en "
     "lockstep: cada diez milisegundos Simulink manda las tres referencias y las tres posiciones, y el "
     "Arduino devuelve los tres comandos. Son 36 bytes, unos 3,1 milisegundos a 115 200 baudios. Medimos "
     "el tiempo de cálculo con el perfil de ejecución: 316 microsegundos en promedio y 332 como máximo, "
     "el 3,3 por ciento del periodo."),
    ("Seguimiento de consigna", E, 40,
     "Primer criterio de la rúbrica: el seguimiento de consigna. Aquí el escalón grande, de 0 a 400 "
     "milímetros, con el controlador en el Arduino y el sensor no ideal. La válvula se satura al inicio, "
     "el vástago avanza a su velocidad máxima y el anti-windup evita que el integrador se cargue: llega "
     "con 0,75 por ciento de sobreimpulso, se establece en 0,95 segundos y el error final es de 0,03 "
     "milímetros."),
    ("No idealidades del encoder", E, 35,
     "El sensor de cada cilindro tiene cuatro no idealidades: linealidad y histéresis de la hoja de datos, "
     "la cuantización del ADC de 10 bits, que da 0,44 milímetros por cuenta, y un ruido gaussiano de 10 "
     "cuentas, independiente en cada cilindro, que representa un cableado largo junto a las "
     "electroválvulas. El ruido es lo que más se nota, como vamos a ver en el oleaje."),
    ("Rechazo de perturbación: oleaje nominal", M, 50,
     "Segundo criterio: rechazo de perturbación. En el video la base se mueve con el oleaje nominal y la "
     "mesa se mantiene horizontal. En números: la base llega a 2,87 grados en pitch y la mesa queda en "
     "0,35 en MiL; en roll, de 1,50 a 0,16. El PiL ideal da exactamente lo mismo. Con el encoder ruidoso "
     "la mesa sube a 0,58 grados en pitch y 0,38 en roll, y el comando de las válvulas pasa de 0,044 a "
     "0,135 RMS. Todo queda por debajo del requisito de un grado, y ninguna válvula se satura."),
    ("Caso exigente: base inclinada 15°", M, 45,
     "Y el caso más exigente: olas que inclinan la base 15 grados en pitch y 8 en roll. A la izquierda, el "
     "render en el instante del pico: la base inclinada sobre la ola y la mesa nivelada. A la derecha, 30 "
     "segundos con el controlador en el Arduino y el sensor ruidoso: la mesa queda en 1,88 grados en pitch "
     "y 1,18 en roll. Ya no cumple el grado, pero el RMS de la inclinación baja casi 20 decibeles, más de "
     "ocho veces, y los vástagos quedan a 15 milímetros del tope."),
    ("Requisitos: anteproyecto, final y valor en el PiL", E, 60,
     "Esta tabla resume los requisitos y el valor que medimos en el PiL con el encoder ruidoso, que es el "
     "caso más realista. En el anteproyecto pedíamos 0,2 grados con olas de medio metro; lo cambiamos a un "
     "grado con olas de dos metros, cuatro veces más altas: un estado de mar 4, una perturbación "
     "considerable para una plataforma de lanzamiento. La mesa queda en 0,58 grados. Los requisitos del "
     "lazo de posición se mantienen y se cumplen con margen: 0,75 por ciento de sobreimpulso, 0,95 "
     "segundos y 0,03 milímetros de error. Agregamos dos: los márgenes de estabilidad, por el retardo del "
     "actuador, y el tiempo de cálculo en el microcontrolador, que exige el PiL. Sobre la comparación MiL "
     "contra PiL: el PiL ideal es idéntico al MiL, error cuadrático cero; por eso reportamos el PiL no "
     "ideal como valor medido."),
    ("Conclusiones y recomendaciones", A, 50,
     "Para cerrar. Los tres PI corren en el ATmega328P en 0,33 milisegundos de los diez del periodo y "
     "reproducen exactamente la simulación. La clave fue la cinemática: la mesa giraba solo un 19 por "
     "ciento de lo ordenado porque suponíamos que giraba sobre su propio centro; corregido, sigue el cien "
     "por ciento. Con olas de dos metros la mesa queda bajo un grado: 0,35 en MiL y 0,58 en el PiL con "
     "ruido; con la base a 15 grados, 1,88. Recomendamos ensayar con hardware real o en HiL, medir la "
     "latencia del ciclo completo, revisar el oleaje direccional y dar más caudal a las válvulas."),
    ("Créditos y preguntas", A, 20,
     "Agradecemos al Grupo de Ingeniería Aeroespacial de la UCR, el equipo CRATER, por los planos de la "
     "lanzadera. Todo el proyecto es reproducible desde el repositorio. Muchas gracias; quedamos atentos "
     "a sus preguntas."),
]

PREGUNTAS = [
    ("¿El lazo con la IMU es realmente una realimentación?",
     "La IMU mide la inclinación de la base, que es la perturbación; el lazo corrige la mesa a partir de "
     "esa medición, y el lazo interno cierra con el encoder de cada pistón. La mesa no se mide: lo que "
     "queda en ella es el atraso de los cilindros al seguir su referencia."),
    ("¿Por qué no se mide la inclinación de la mesa?",
     "Con la cinemática corregida, ordenar la rotación inversa de la base ya nivela la mesa. Probamos un lazo "
     "que medía la mesa: entre K = 4 y 6 se volvía inestable, y con K = 3 la mesa quedaba en 0,74°, peor que "
     "los 0,35° de la arquitectura final. Es además el esquema usual en compensación activa de oleaje "
     "(Wang et al., 2025)."),
    ("¿Por qué un PiL y no un prototipo físico?",
     "La planta son tres cilindros hidráulicos de 160 bar sobre un flotador de 3 m en el mar: no se puede "
     "construir en el curso. El profesor aceptó que el prototipo fuera el PiL de los tres pistones: el "
     "mismo MCU y el mismo flujo de generación de código de la Actividad 3, con la planta no lineal en "
     "Simscape y el sensor con sus no idealidades."),
    ("¿Por qué la mesa giraba solo un 19 % del ángulo y cómo se corrigió?",
     "Cada pata se une a la mesa con un solo pasador tangencial, así que la mesa gira alrededor del centro "
     "de la base. La cinemática vieja suponía que giraba sobre su propio centro, y la mesa giraba la "
     "relación entre el radio de la mesa y el de la base: 0,143/0,761 ≈ 0,19 del ángulo ordenado. La "
     "corrección calcula cada pata como d = R·(p_P + [0; 0; z]) − b; con un escalón de 1° la mesa giró "
     "1,007 veces lo ordenado en roll y 1,003 en pitch."),
    ("¿Qué efecto tiene el ruido del encoder?",
     "Es la no idealidad dominante: con 10 LSB (σ = 4,4 mm) el pico de pitch pasa de 0,35° a 0,58° y el "
     "comando RMS de 0,044 a 0,135, sin saturar. El lazo de posición filtra el ruido; el sesgo, igual en "
     "los tres cilindros, solo sube la mesa sin inclinarla."),
    ("¿Por qué no se cumple 1° con la base a 15°?",
     "Seguir la base exige mover los cilindros hasta 0,7 m/s y unos 207 mm; la válvula abierta da 0,43 m/s "
     "extendiendo. El residuo es el atraso del lazo de posición. Aun así el RMS baja 19,7 dB y nada "
     "satura. Más presión no ayuda mucho (250 bar: 1,79° → 1,66°): haría falta más caudal."),
    ("¿Por qué Kp = 27,5 y no más? ¿Por qué Ki tan bajo?",
     "La restricción activa es el sobreimpulso del escalón de 10 mm: con más Kp pasa del 10 %. Un Ki de 32 a "
     "48 seguiría mejor la ola (≈1° a 15°), pero sobrepasa 13–28 % en ese escalón. Con Ki = 1 el cero queda "
     "en 0,04 rad/s, lejos del cruce, y no resta fase."),
    ("¿La latencia serial afecta el resultado?",
     "No: el PiL avanza en lockstep, Simulink espera la respuesta antes de dar el paso. Un paso son 36 B a "
     "115 200 baud (3,1 ms) más 0,33 ms de cálculo, dentro de los 10 ms del periodo."),
    ("¿Por qué el PiL ideal da error exactamente cero?",
     "El código que genera Embedded Coder es la misma ecuación del modelo, en precisión simple en ambos "
     "lados de la interfaz; con la misma semilla de ruido también el MiL no ideal y el PiL no ideal "
     "coinciden (RMSE 0)."),
]
