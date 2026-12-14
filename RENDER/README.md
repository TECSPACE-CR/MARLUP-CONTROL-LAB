# Render de la planta completa de MARLUP

Escena de Blender 5.2 con la planta completa: el flotador hexagonal de 3 m, la plataforma de
nivelación de tres cilindros hidráulicos y la lanzadera de cohetes sobre la mesa, en el mar.

| Archivo | Qué hace |
|---|---|
| `escena_marlup.py` | Arma la escena: importa el flotador (`CAD/Flotador MARLUP.STL`), llama a los dos módulos, el mar, el cielo, la luz, las cámaras y el render en Cycles |
| `plataforma_cad.py` | **Plataforma con las piezas reales del CAD** (las mismas de los `File Solid` de `Model_aaron.slx`): importa los 54 cuerpos de `cad/*.stl`, pasa de mm y Y arriba a m y Z arriba, centra la base en el flotador y devuelve la altura y el radio de la mesa. La escena la usa si `cad/` tiene STL |
| `plataforma.py` | Respaldo paramétrico (si no hay `cad/`): R_base = 0.7608 m, R_mesa = 0.143 m, Z0 = 1.377 m, patas a −30°, 90° y 210°, cilindros CDH1 40/28 a media carrera |
| `lanzadera.py` | Lanzadera modelada con primitivas a partir de los planos, escalada para que su huella mida el diámetro de la mesa (`diametro_objetivo`; con la mesa de 1.30 m el factor es 0.47, 1.37 m de alto) y centrada sobre ella |
| `oleaje_caso.py` | Genera el estado de mar del bloque P-M para otro Hs y Tp con las mismas fases de rng(42) y busca el instante de pitch máximo: `python RENDER/oleaje_caso.py --hs 15.49 --tp 12 --salida datos_15g` |
| `marlup_cam{1,2,4}.png` | Caso nominal (Hs = 2 m, Tp = 10 s) en t = 0: tres cuartos, vista baja y aérea, 1920 × 1080 |
| `marlup_15g_cam{1,2,4}.png` | Caso de la base de 15° (Hs = 15.49 m, Tp = 12 s) en t = 18.10 s: pitch de la base −15.0°, roll −8.0° |
| `datos_15g/` | Estado de mar del caso de 15° (`caso.txt` guarda el instante y la pose) |

**Mesa.** Sobre el apex (`Triangular.SLDPRT`, la pieza donde se sujeta la mesa) va el plato del bloque
`PLATO SUPERIOR DEL ROBOT/Cylindrical Solid` de `Model_aaron.slx`: Ø 1.30 m × 49 mm. No está en
`ably.SLDASM`; en Simscape cuelga del apex con `Rigid Transform2` (solo una rotación de 90° en X). En el
render se apoya sobre la cara superior del apex.

**Pose del mecanismo.** `plataforma_cad.posar()` pone la plataforma en la pose que ordena la cinemática
inversa (arquitectura B): la base gira con la ola, la mesa queda fija y nivelada, y cada pata va de su
junta universal inferior (que gira con la base) a la superior; la camisa sigue a la junta inferior y el
vástago a la superior. Las piezas se asignan a base, mitad inferior, mitad superior o mesa según su
posición sobre el eje de su camisa.
| `datos/oleaje_*.csv` | Estado de mar exacto del bloque P-M SPECTRUM (Hs = 2 m, Tp = 10 s, 100 × 50 componentes, rng(42)), exportado de MATLAB |

## Cómo correrlo

```powershell
$bl = "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
& $bl -b --factory-startup -P RENDER\escena_marlup.py -- --stl "CAD\Flotador MARLUP.STL" `
      --out RENDER\marlup_cam1.png --res 1920x1080 --samples 128 --camara 1 --blend RENDER\marlup.blend
```

Caso de 15°: agregar `--oleaje datos_15g` (toma el instante de `datos_15g/caso.txt`; `--t` lo cambia).

`--camara`: 1 tres cuartos, 2 vista baja, 3 cenital, 4 aérea. El mar es la superficie Pierson–Moskowitz del modelo en t = 0 (heave −2.1 mm, pitch 0.31°, roll 0.27°); el flotador se apoya en el plano tangente y la mesa queda nivelada. Con `--res 960x540 --samples 16` sale una vista
previa en unos 8 s; el render final tarda unos minutos en CPU. Corre igual en Colab
(`blender -b ...` con la carpeta copiada desde Drive).

## Limitaciones

- **De dónde salen las mallas del CAD.** `CAD/ably.SLDASM` (SolidWorks) se subió a Fusion (proyecto
  PRINT LAB, carpeta *MARLUP render*) con `DataFolder.uploadAssembly` y se exportó un STL por cuerpo, en
  coordenadas del ensamble y en mm. Los STL (25 MB) no se versionan (`RENDER/cad/` está en `.gitignore`):
  para regenerarlos, abrir `ably.SLDASM` en Fusion y exportar con *Guardar como malla*, un archivo por
  cuerpo, a `RENDER/cad/`. MATLAB lee los `.SLDPRT` en Simscape, pero con un lector compilado que no
  entrega los triángulos, e `importrobot` descarta esos cuerpos.
- Las elongaciones de `posar()` se miden desde la pose del CAD, que no está a media carrera: sus patas
  miden 1455, 1474 y 1380 mm entre juntas. En el caso de 15° salen +109, −256 y +99 mm; el modelo de
  Simscape, que arranca en x0 = 0.23 m, reporta hasta 207 mm. El ensamble CAD no está en la pose nominal
  de la simulación.
- **El bloque P-M entrega menos Hs del que se le pide:** el recorte direccional (D(θ) = 0 para
  θ > π/2, con θ en (0, 2π]) deja solo un cuarto del abanico. Con Hs = 2 m la superficie tiene Hs real de
  1.12 m; con 15.49 m, de 8.64 m. Pendiente de revisar con el equipo.
- La lanzadera sigue siendo paramétrica: su CAD real (`Ensamble Lanzadera.SLDASM`) no se ha convertido.
- La lanzadera real es mucho más grande (huella de 1.38 m de radio a escala 1:1); aquí va escalada a la
  mesa. El acople entre ambas no está modelado.
- En la vista aérea (cámara 4) el patrón de olas casi no se distingue: la ola dominante mide ~156 m
  (Tp = 10 s) y la cámara abarca menos; falta alejarla y darle algo de rugosidad al agua.

## Créditos de la lanzadera

La lanzadera de cohetes y su ensamblaje CAD fueron facilitados por el **Grupo de Ingeniería
Aeroespacial (GIA)** de la Escuela de Ingeniería Mecánica de la Universidad de Costa Rica, cuyo equipo
de cohetería experimental es **CRATER** (*Costa Rican Aerospace Team for Experimental Rocketry*). No se
encontró una publicación sobre el diseño de la lanzadera; la fuente es el juego de planos:

> M. Alfaro Benavides, "Lanzadera de Cohetes", planos de ensamble y de partes (4 láminas),
> curso IM-0203, Facultad de Ingeniería, Universidad de Costa Rica, 29 sep. 2015. Ensamblaje CAD
> facilitado por el Grupo de Ingeniería Aeroespacial (GIA-UCR), comunicación personal, nov. 2026.
