# MARLUP en MuJoCo

Modelo multicuerpo de la plataforma de nivelación sobre su **base flotante**, con las mallas reales del CAD.
Requiere MuJoCo ≥ 3.0, numpy, matplotlib y pillow (probado con MuJoCo 3.3.3).

**Mallas necesarias (no están en git):** `RENDER/cad/*.stl` (54 piezas de `ably.SLDASM`, en `.gitignore`)
y `CAD/Flotador MARLUP.STL`. Desde un worktree se buscan en el checkout principal. Sin ellas: `--sin-mallas`.

```
python simular_marlup.py                       # base flotante, oleaje Hs 2 m / Tp 8 s, 3-RPS, 40 s
python simular_marlup.py --ver                 # con el visor 3D en tiempo real
python simular_marlup.py --hs 1 --tp 6 --dir 0 # otro estado de mar
python simular_marlup.py --captura 20          # guarda una vista 3D en t = 20 s
python simular_marlup.py --video                # graba video_marlup_rps.mp4 con panel de estado (~2 min)
python simular_marlup.py --video --exagerar-olas 3   # olas dibujadas x3 (solo visual: el flotador sigue la real)
python simular_marlup.py --video --camara sigue       # cámara que sigue a la base (por defecto queda fija)
python simular_marlup.py --video --sin-rastro         # sin la línea roja de la trayectoria de la base
python simular_marlup.py --base impuesta       # roll/pitch/heave impuestos a la base (sin hidrodinámica)
python simular_marlup.py --modelo cad|upu      # otras topologías de juntas
python simular_marlup.py --plato-macizo        # plato de aluminio macizo de 176 kg (vuelca)
python generar_marlup.py --junta rps --meshdir ../../RENDER/cad    # regenera marlup_rps.xml
```

| Archivo | Qué es |
|---|---|
| `cad_marlup.py` | Lee los STL del CAD (numpy, sin Blender), agrupa las piezas como `RENDER/plataforma_cad.py`, mide pivotes y carrera, y lleva cada pieza a la pose nominal. |
| `generar_marlup.py` | Genera el MJCF. **Fuente de verdad:** los `marlup_*.xml` no se editan a mano. |
| `hidro_marlup.py` | Volumen desplazado y centro de carena: recorta la malla real del flotador contra el plano del agua. |
| `mar_marlup.py` | Oleaje irregular, empuje, amortiguamiento, amarre, equilibrio inicial y GM. |
| `agua_marlup.py` | Superficie del mar visible: malla de 64×64 con sombreado suave en una ventana de 160 m que sigue a la base. Se inyecta al simular y es solo visual; ~20 ms por cuadro. La alternativa más cara, hfield, se comparó en `hoja_opciones_olas.png`. |
| `rastro_marlup.py` | Rastro rojo de la trayectoria de la base (líneas de la GPU cada 0.05 s) en el video, la captura y el visor. Con la cámara fija (por defecto) se ve cómo deriva y orbita con la ola: con Hs 2 m recorre ~1.5 m en x, ~1.1 m en y y ~1.7 m en heave. |
| `video_marlup.py` | Grabación MP4: vista que sigue a la base, panel con ángulos, carrera, fuerza y mando de cada cilindro, e historia de 12 s de roll y pitch. |
| `simular_marlup.py` | Lazo completo: IMU de la base → IK → PI de 10 ms (Kp = 20, Ki = 1) → válvulas → cilindros. Imprime métricas y guarda `sim_marlup_*.png`. |
| `marlup_rps.xml` | 3-RPS con base flotante (modelo por defecto). También hay `marlup_cad.xml`, `marlup_upu.xml`, `marlup_rps_impuesta.xml` y `marlup_rps_simple.xml` (primitivas). |

Los XML con base flotante necesitan `simular_marlup.py`: el empuje lo aplica Python en cada paso. Abiertos solos
en el visor de MuJoCo, se hunden.

## Geometría medida en las mallas

| | CAD (mallas) | `marlup_ik` |
|---|---|---|
| Pivotes inferiores | r = 0.760 m en −30/90/210°, 0.28 m sobre el fondo del bastidor | R_B = 0.7608 |
| Pivotes superiores | r = 0.155 m (girados −0.6°) | R_T = 0.143 |
| Largo entre crucetas con x = 0 | L_min = 0.995 m (las tres patas) | — |
| Largo nominal (x = 0.23) | **1.225 m**, mesa a 1.345 m | L0 = 1.509 (x = 0.51 > carrera) |

La pose exportada del CAD tiene las patas casi extendidas (x = 0.46 / 0.39 / 0.48 m). El modelo arranca en la pose
nominal: mesa horizontal y centrada, x = 0.23 m en las tres patas.

**Masas** (MuJoCo, desde las mallas cerradas con acero de 7850 kg/m³):
- camisa con su cardán: 44 kg; vástago y pistón: 17 kg; bastidor: 206 kg; ápice: 31 kg;
- flotador: 200 kg, **supuesto**;
- plato Ø1.3 m: 36 kg, **supuesto** (equivale a 10 mm de aluminio; macizo de 49 mm serían 176 kg);
- lanzadera: 60 kg, **supuesto**;
- total: 731 kg.

## Base flotante

- **Flotador:** `CAD/Flotador MARLUP.STL`, un hexágono de r = 1.5 m y 0.89 m de alto con pontones tubulares
  y 1.48 m³ de volumen. Cuelga con su cara superior en el fondo de las vigas. La tapa superior (49 mm) se ve gris
  metálica y el resto naranja.
- **Empuje:** en cada paso de 10 ms se recorta la malla (agrupada a 1 cm: 16 556 triángulos, −1.3 % de volumen)
  contra el plano local de la ola y se aplica ρ·g·V en el centro de carena.
- **Oleaje:** Pierson-Moskowitz con 24 componentes, dispersión de ±30° alrededor de la dirección media y rampa
  de 10 s. Como λ ≈ 100 m ≫ 3 m, bajo el flotador la superficie se toma como un plano.
- **Supuestos:** amortiguamiento lineal con ζ = 0.15 en heave, roll y pitch, y amarre horizontal y en yaw con
  T = 30 s. No modela masa añadida, radiación dependiente de la frecuencia ni corrientes.
- **Equilibrio:** calado 0.50 m (francobordo 0.39 m), V = 0.713 m³, área de flotación 1.46 m², **GM = +0.12 m**,
  T_heave = 1.4 s, **T_roll = 5.0 s**.

## Resultados (40 s, 3-RPS, IK exacta)

| Escenario | Base máx (roll / pitch) | Mesa máx (roll / pitch) |
|---|---|---|
| Base impuesta ±5° | 5.0° / 4.8° | **0.87° / 0.69°**: cumple 1° |
| Flotante, Hs 1 m, Tp 8 s | 6.4° / 6.6° | 1.5° / 1.6° |
| Flotante, Hs 2 m, Tp 8 s | 14.1° / 15.3° | 3.7° / 3.8° |
| Flotante con plato macizo (176 kg) | **vuelca**: GM = −0.20 m | — |

**Hallazgos:**
1. **Estabilidad:** con el plato macizo del Simscape, el GM es negativo para cualquier masa razonable del flotador
   y la plataforma vuelca. El plato tiene que ser liviano, o hay que lastrar el flotador.
2. **Resonancia de roll:** T_roll = 5 s cae dentro del espectro de una ola de Tp = 8 s, así que con Hs = 2 m la base
   escora ±15°, el triple de los ±5° supuestos hasta ahora. La mesa queda ~4 veces por debajo de la base, pero el
   PI (ancho de banda de ~5.8 rad/s) no alcanza 1° con esos ángulos y velocidades: el error es por retardo, no por
   saturación (|u| ≤ 0.26).
3. **Topología de las juntas:** solo el 3-RPS nivela. Con cardán abajo y pasador arriba (`cad`, como el Simscape)
   el mecanismo queda trabado con la geometría real (0 GDL). Con cardán arriba y abajo (`upu`, como sugieren las
   crucetas de las mallas, con ejes supuestos) es traslacional y no inclina la mesa.
4. **`marlup_ik`** (L0 = 1.509, giro alrededor del centro de la base) diverge en el 3-RPS: sobrecompensa ~3×.
