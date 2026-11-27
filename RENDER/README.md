# Render de la planta completa de MARLUP

Escena de Blender 5.2 con la planta completa: el flotador hexagonal de 3 m, la plataforma de
nivelación de tres cilindros hidráulicos y la lanzadera de cohetes sobre la mesa, en el mar.

| Archivo | Qué hace |
|---|---|
| `escena_marlup.py` | Arma la escena: importa el flotador (`CAD/Flotador MARLUP.STL`), llama a los dos módulos, el mar, el cielo, la luz, las cámaras y el render en Cycles |
| `plataforma.py` | Plataforma en la pose nominal, paramétrica: R_base = 0.7608 m, R_mesa = 0.143 m, Z0 = 1.377 m, patas a −30°, 90° y 210°, cilindros CDH1 40/28 a media carrera |
| `lanzadera.py` | Lanzadera modelada con primitivas a partir de los planos, escalada para que su huella mida el diámetro de la mesa (`diametro_objetivo`; factor 0.217 con la mesa de 0.60 m) |
| `marlup_cam1.png`, `marlup_cam4.png` | Renders de 1920 × 1080: vista de tres cuartos y vista aérea |
| `datos/oleaje_*.csv` | Estado de mar exacto del bloque P-M SPECTRUM (Hs = 2 m, Tp = 10 s, 100 × 50 componentes, rng(42)), exportado de MATLAB |

## Cómo correrlo

```powershell
$bl = "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
& $bl -b --factory-startup -P RENDER\escena_marlup.py -- --stl "CAD\Flotador MARLUP.STL" `
      --out RENDER\marlup_cam1.png --res 1920x1080 --samples 128 --camara 1 --blend RENDER\marlup.blend
```

`--camara`: 1 tres cuartos, 2 vista baja, 3 cenital, 4 aérea. El mar es la superficie Pierson–Moskowitz del modelo en t = 0 (heave −2.1 mm, pitch 0.31°, roll 0.27°); el flotador se apoya en el plano tangente y la mesa queda nivelada. Con `--res 960x540 --samples 16` sale una vista
previa en unos 8 s; el render final tarda unos minutos en CPU. Corre igual en Colab
(`blender -b ...` con la carpeta copiada desde Drive).

## Limitaciones

- La plataforma y la lanzadera son **paramétricas**, no la malla CAD: el ensamble real está en formato
  nativo de SolidWorks (`CAD/ably.SLDASM`, `CAD/Fwd__Planos_de_Lanzadera.zip`) y en esta máquina no
  hay SolidWorks. Para el modelo exacto, abrir los `.SLDASM` en Fusion 360, exportarlos a STL u OBJ y
  reemplazar la llamada a `plataforma.build` o `lanzadera.build` por un import de esa malla. MATLAB lee
  los `.SLDPRT` (Simscape los usa en `File Solid`), pero solo con un lector compilado sin salida de
  triángulos, y `importrobot` descarta esos cuerpos: la conversión tiene que hacerse en Fusion.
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
