# Revisión de la presentación del Avance 4 (MARLUP, grupo 6)

Material revisado: `DOCS/AVANCES/AVANCE 4/Proyecto MARLUP presentación.pdf` (13 diapositivas), el video
`video_actividad_4_grupo_6.mp4` (12:20) y su transcripción (`transcripcion_presentacion_avance4.md`), el
informe (`informe_actividad_4_grupo_6.pdf`, idéntico en texto a `AVANCE 3/informe_avance3.pdf`), `README.md`,
`MODELOS/CINEMATICA/BITACORA.md` y el enunciado de la Actividad 4 (secciones 9, 11 y 12, y rúbrica de la Parte II).

El clip `simulacion_marlup.mp4` dura 15,0 s (908 × 514, 30 fps) y **no tiene audio**: es la animación de
Mechanics Explorer con la base moviéndose con el oleaje nominal y la mesa nivelada. Es el video que debía ir
en la diapositiva 12 en lugar de la imagen fija (ver abajo); en la presentación nueva va incrustado en la
diapositiva 12.

## Resumen: los problemas principales

1. **Falta la comparación MiL / PiL / "prototipo" con métricas** (criterio de 20 % de la rúbrica). La
   diapositiva 11 muestra la tabla de bytes de la comunicación y dice "RMSE despreciable", sin Mp, ts, e_ss
   ni esfuerzo de control. *Corrección:* tabla MiL · PiL ideal · PiL no ideal con Mp, ts, e_ss y u RMS para el
   escalón, y pico y u RMS para el oleaje (diapositiva 14 nueva).
2. **Falta la tabla de requisitos anteproyecto contra final** (criterio de 10 %; sección 11 del enunciado).
   No se dice que el requisito pasó de 0,2° con Hs = 0,5 m a 1° con Hs = 2 m, ni por qué. *Corrección:*
   diapositiva 15 nueva.
3. **El método de diseño del PI que se cuenta no es el que se usó.** La diapositiva 5 y el audio (2:30–3:56)
   dicen que Kp = 27,5 sale de una región de polos (ζ = 0,59, ωn = 3,4 rad/s). Según `diseno_pi.m` y la
   bitácora, el PI se eligió con la G(s) identificada y una regla fijada antes (Mp ≤ 10 %, ts ≤ 2 s, e_ss,
   MG, MF), y Kp = 27,5 es el mayor que cumple Mp ≤ 10 % en el escalón de 10 mm del modelo no lineal
   (`exp11`). Además, la figura de la propia diapositiva tiene un polo del lazo cerrado casi en el origen
   (cancelado por el cero del PI en 0,04 rad/s), **fuera** de la región admisible que dibuja. *Corrección:*
   contar el método real (diapositiva 8 nueva) y quitar la región de polos.
4. **La cinemática inversa no menciona la corrección que hizo funcionar la prealimentación** (g = 0,188 →
   1,007/1,003, 16 nov). Es la decisión técnica más importante del proyecto y la diapositiva 3 duró 32 s.
   *Corrección:* diapositiva 6 nueva con la figura del informe y el recuadro de la corrección.
5. **Participación desbalanceada.** En el audio se distinguen tres voces: Hablante 1 (masculina) 1:52
   (15 %), Hablante 2 (masculina) 3:46 (31 %) y Mónica 6:35 (54 %). La rúbrica (Presentación y defensa, 10 %)
   baja a "Bueno" con "desbalance en la participación de los integrantes". *Corrección:* reparto nuevo:
   Aarón 3:50 (6 diapositivas), Mónica 4:00 (5), Eduardo 4:15 (6).
6. **Resultados mezclados con conclusiones y sin recomendaciones ni cierre.** La diapositiva 13 junta las
   perturbaciones mayores y las conclusiones; el video termina en "la compensación plantea", sin
   agradecimiento ni invitación a preguntas. *Corrección:* diapositivas 13 (15°), 16 (conclusiones y
   recomendaciones) y 17 (créditos y preguntas) separadas.
7. **La diapositiva 12 tiene una imagen fija donde debía ir el video** de la simulación (pedido del equipo).
   Se dice "aquí está el video, lo voy a volver a poner" (10:08) y no se ve. *Corrección:* el video
   `simulacion_marlup.mp4` incrustado en la diapositiva 12 nueva, con fotograma de portada.

## Diapositiva por diapositiva

### 1. Portada (0:00–0:36, Hablante 1)
- "Aaron" sin tilde; falta el número de grupo, el curso, el profesor y la fecha. El render es la vista vieja
  de Simscape (cilindros verdes, fondo gris).
- No se presenta a los integrantes por nombre (nadie se nombra en todo el video).
- *Corrección:* portada con nombres completos, EL5409, prof. Adolfo Chaves Jiménez, grupo 6, fecha, y el
  render nuevo `RENDER/marlup_cam1.png`. Saludo con los tres nombres.

### 2. Arquitectura del control (0:36–1:20, Hablante 1)
- El diagrama ya es la arquitectura B vigente (IMU en la base → R_bᵀ → 3 PI), correcto.
- Falta antes una diapositiva de **problema y objetivo** (por qué nivelar, cuánto se inclina la base,
  cuál es el requisito), de la **planta** (flotador, cilindros, mesa, lanzadera) y del **oleaje P-M**.
- Audio: "la mesa ... es para alimentación [prealimentación], que luego vamos a explicar ... porque tenemos
  unos errores sobre eso" (1:12–1:20): se promete explicar y nunca se explica, y suena a que el diseño tiene
  errores. *Corrección:* decir en una frase por qué basta la prealimentación (con g ≈ 1 la rotación inversa
  nivela la mesa; queda el atraso de los cilindros).

### 3. Cinemática inversa (1:20–1:52, Hablante 1): la figura que se reemplaza
- **La figura vieja** es un gráfico de MATLAB "Carrera exigida: 12,1 mm/° en roll, 10,5 mm/° en pitch":
  elongación de los tres cilindros (mm) contra roll y pitch de la base de 0 a 3°. No está en el informe; en
  el panel de roll la curva del cilindro 1 queda tapada por la del 3, y en pitch el cilindro 2 no se mueve
  (no se explica por qué). Los valores (≈ 12 mm/°) son coherentes con la cinemática corregida, pero no
  muestran la geometría ni la corrección.
- No se menciona g = 0,188 ni su corrección: con la cinemática vieja la mesa solo realizaba
  R_T/R_B = 0,143/0,761 = 0,188 del ángulo ordenado; desde el 16 nov `d = R·(p_P + [0; 0; z]) − b` da
  g = 1,007 (roll) y 1,003 (pitch).
- Audio: "modelo CAL" (CAD), "tres coordenadas para el cilindro" (son tres longitudes).
- *Corrección:* usar **exactamente la Fig. 3 del informe** (`AVANCE 3/figuras/cinematica.png`, "Modelo
  cinemático"), la ecuación ℓᵢ = ‖R_bᵀ(pᵢ + Z₀k̂) − bᵢ‖, x_ref,i = ℓᵢ − ℓ₀ + x₀, la geometría
  (R_B = 0,761 m, R_T = 0,143 m, Z₀ = 1,377 m, ℓ₀ = 1,509 m) y el recuadro g: 0,188 → 1,00. Darle ~1 min.

### 4. Modelo del actuador (1:52–2:29, Hablante 2)
- Muestra el esquema hidráulico pero **no la función de transferencia** G(s) = 0,636 e^(−0,0088 s) /
  [s(0,0085 s + 1)], que es la base del diseño. El texto dice "ajustamos una función de transferencia" sin
  mostrarla.
- Audio: "escalones a la válvula cuando tenemos solamente una" (confuso).
- *Corrección:* G(s) en grande, de dónde sale cada número (0,740/0,532 m/s, retardo 8,8 ms, τ = 8,5 ms) y
  cómo se identificó (escalones ±0,02 … ±0,1 en x₀ = 0,23 m).

### 5. Controlador PI y criterios (2:29–4:00, Hablante 2): 1:31, la más larga
- Ver el problema 3 del resumen: método narrado distinto del real; región de polos contradicha por la propia
  figura (polo cerca del origen fuera de la región); fórmulas de segundo orden aplicadas a un lazo de tipo 2
  con retardo. "3,4 rellenas por segundo" (rad/s).
- Hay una pausa de ~6 s al cambiar de diapositiva (3:56–4:02).
- *Corrección:* una sola diapositiva de diseño con Kp = 27,5, Ki = 1, los requisitos fijados antes, el
  escalón de 10 mm y los márgenes; explicar que Kp sube hasta que el escalón de 10 mm toca el 10 % de
  sobreimpulso. ~55 s.

### 6. Desempeño del controlador (4:00–4:38, Hablante 2)
- Números correctos y trazables (Tabla II del informe): Mp 7,2 %, ts 0,20 s, MG 14,1 dB, MF 67,9°.
- Se puede fusionar con la 5: son el mismo mensaje. "Cumple todos los criterios definidos" sin poner los
  criterios al lado.

### 7. Saturación, anti-windup y discretización (4:38–5:41, Hablante 2)
- La figura (posición y comando de 0 a 4 s, con y sin anti-windup) **no está en el informe** ni dice con qué
  Kp se hizo; la curva "sin anti-windup" queda en ~0,405 m, un error de régimen de 5 mm que no se explica y
  que contradice lo dicho ("como la ganancia integral es muy baja, su efecto es pequeño").
- No se dice el método de discretización (Tustin) ni el tipo de anti-windup (clamping), que sí están en el
  informe (ec. 6).
- Cierra con "y ahora lo comunico" (5:38) y una pausa de 4 s.
- *Corrección:* una línea en la diapositiva del PI: "Tustin, Ts = 10 ms, anti-windup por clamping,
  u ∈ [−1, 1]"; si se muestra el efecto del anti-windup, usar el escalón de 0 a 0,40 m del informe.

### 8. Processor in the Loop (5:41–7:08, Mónica)
- Bien: 316 µs y 332 µs (3,3 % del periodo), foto real del Arduino, explicación del lockstep.
- La barra "presupuesto de cómputo" ocupa media diapositiva para un solo número.
- Audio: "lo voy a volver a mostrar" y ~7 s esperando el video (6:16–6:23); "las dos necesidades del
  transmisor y el receptor" (los LED TX/RX) no prueba que el lazo funcione.
- Falta decir qué viaja y cuánto tarda: 36 B por paso, 3,1 ms a 115 200 baud + 0,33 ms de cálculo.
- *Corrección:* diapositiva 9 nueva con la foto, el diagrama `pil_bloques.png` y tres cifras.

### 9. Seguimiento de consigna (7:08–8:08, Mónica)
- Números correctos (Tabla II: Mp 0,7 %, ts 0,95 s, e_ss 0,03 mm). Falta el esfuerzo de control (u RMS 0,51)
  y la comparación con el MiL (que es idéntico al PiL ideal).

### 10. No idealidades de los sensores (8:08–8:53, Mónica)
- Tabla correcta (Tabla IV). El texto dice que aumentan el esfuerzo de control sin dar el número: u RMS de
  0,044 a 0,135 y pico de pitch de 0,35° a 0,58° con el ruido de 10 LSB.
- Los círculos negros del fondo tapan parte de la tabla y distraen.

### 11. MiL contra PiL (8:53–9:49, Mónica)
- Ver el problema 1. Además dice "RMSE despreciable"; el informe dice que el RMSE es **nulo** (el PiL ideal es
  idéntico al MiL, y el MiL no ideal, idéntico al PiL no ideal con la misma semilla). Es un resultado más
  fuerte y hay que decirlo así.

### 12. Rechazo de perturbación con oleaje nominal (9:49–10:47, Mónica)
- **Va el video `simulacion_marlup.mp4`, no la imagen fija.**
- Las cifras grandes (2,87° → 0,58°, 1,50° → 0,38°) son del PiL con encoder ruidoso; no aparece el
  resultado del controlador (MiL = PiL ideal: 0,35° y 0,16°). Mostrar los dos.
- La tabla de 5°/10°/15° pertenece a la diapositiva siguiente; su título habla de "atenuación del RMS" pero
  las columnas son picos.
- No se menciona que ninguna válvula se satura.

### 13. Perturbaciones mayores y conclusiones (10:47–12:20, Mónica): 1:33
- Audio: "con una de 10 [grados] en 1,25"; la diapositiva y el informe dicen **1,21°**.
- "En todos los casos la inclinación se reduce más de ocho veces": es cierto para el **RMS** (−18,3 a
  −20,4 dB), no para el pico (nominal: 2,87/0,58 = 4,9 veces). Decir "el RMS".
- No se dice que a 10° y 15° **no se cumple** el requisito de 1° (1,21° y 1,88°) ni por qué (atraso de los
  cilindros; harían falta 0,7 m/s y la válvula abierta da 0,43 m/s).
- Conclusiones en el mismo recuadro, sin recomendaciones; frases informales ("por dicha", "bastante bajito
  la verdad", "mucho mejor de lo que se esperaba"). Final abrupto.
- *Corrección:* diapositiva 13 nueva para 15° (render `marlup_15g_cam1.png` + `pil_nivelacion.png`), y
  conclusiones y recomendaciones aparte.

## Cifras: diapositivas viejas contra el estado actual

| Dato | Diapositiva vieja | Estado actual (fuente) | Acción |
|---|---|---|---|
| Arquitectura | B (diap. 2) | B, prealimentación pura (README, bitácora 16 nov) | Sin cambio |
| PI | Kp 27,5, Ki 1 (diap. 5) | Kp 27,5, Ki 1, Ts 10 ms, Tustin + clamping (informe) | Agregar Tustin y clamping |
| Método de diseño | región de polos ζ 0,59, ωn 3,4 | G(s) identificada + regla Mp/ts/e_ss/MG/MF + frontera de Kp (`diseno_pi.m`, `exp11`) | Corregir |
| Escalón de 10 mm | 7,2 %, 0,20 s | 7,2 %, 0,20 s (Tabla II); la bitácora dice 7,5 %, 0,21 s sin el sensor no ideal | Usar 7,2 % (informe) |
| Márgenes | 14,1 dB, 67,9° | iguales (informe) | Sin cambio |
| Pitch nominal | 2,87° → 0,58° (PiL ruidoso) | base 2,87°; MiL = PiL ideal 0,35°; PiL ruidoso 0,58° (informe, `exp13`) | Mostrar también 0,35° |
| Roll nominal | 1,50° → 0,38° | 1,50° → 0,16° (MiL); 0,38° (PiL ruidoso) | Mostrar también 0,16° |
| Base de 15° | 1,88° / 1,18° | iguales (Tabla V); MiL 1,79° / 0,87° | Agregar el MiL |
| Cinemática | sin mencionar g | g 0,188 → 1,007/1,003 (bitácora 16 nov) | Agregar |

**Discrepancias en el repositorio** (para corregir fuera de la presentación): el `README.md` (*Estado actual*)
dice pitch 2,88° → 0,35° y roll 1,52° → 0,16°; el informe y `exp13` dan 2,87° y 1,50° (2,88 y 1,52 vienen de
`exp6`). La presentación nueva usa los valores del informe. La sección *Bitácora* del README termina el
13 nov con Kp = 20 y K = 15, ya superados.

## Tiempo y forma (video)

| Diap. | Tramo | Duración | Comentario |
|---|---|---|---|
| 1 | 0:00–0:36 | 36 s | |
| 2 | 0:36–1:20 | 44 s | |
| 3 | 1:20–1:52 | 32 s | tema clave, demasiado corta |
| 4 | 1:52–2:29 | 37 s | |
| 5 | 2:29–4:00 | 91 s | larga y con el método equivocado |
| 6 | 4:00–4:38 | 38 s | pausa de 6 s al entrar |
| 7 | 4:38–5:41 | 63 s | |
| 8 | 5:41–7:08 | 87 s | 7 s esperando el video |
| 9 | 7:08–8:08 | 60 s | |
| 10 | 8:08–8:53 | 45 s | |
| 11 | 8:53–9:49 | 56 s | |
| 12 | 9:49–10:47 | 58 s | |
| 13 | 10:47–12:20 | 93 s | resultados y conclusiones juntos |

- Ritmo correcto (≈ 145 palabras por minuto), pero con muchas muletillas: "entonces" 28 veces (17 en el
  tramo del Hablante 2).
- Duración total de 12:20 para 13 diapositivas; la presentación nueva dura 12:05 con 17 diapositivas, porque
  quita los párrafos largos y reparte el tiempo.
- Se lee mucho de la diapositiva; varias tienen párrafos de 3–4 líneas.

## Pendiente de decisión del equipo (no va en las diapositivas)

**El bloque de oleaje entrega menos altura de la que se le pide.** El recorte direccional del bloque P-M
(D(θ) = 0 para θ > π/2, con θ en (0, 2π]) deja solo un cuarto del abanico de direcciones, así que al pedir
Hs = 2 m la superficie simulada tiene **Hs real ≈ 1,12 m**, y al pedir 15,49 m, **≈ 8,64 m**
(`RENDER/README.md`, *Limitaciones*; ya se había visto el 12 nov con 0,5 m → 0,22 m). Las inclinaciones de la
base que se reportan (2,87°, 15°) son las medidas en la simulación y siguen valiendo como perturbación, pero
el rótulo "Hs = 2 m" no describe el mar que realmente se simuló. Opciones: (a) corregir el recorte y repetir
las corridas; (b) dejarlo y reportar el estado de mar por la inclinación de la base y el Hs efectivo;
(c) mencionarlo como limitación en el informe. Si el profesor pregunta por el oleaje, conviene que el equipo
haya decidido antes qué responder.
