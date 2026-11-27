# Render de la planta completa de MARLUP

Escena de Blender 5.2 con la planta completa: el flotador hexagonal de 3 m, la plataforma de
nivelación de tres cilindros hidráulicos y la lanzadera de cohetes sobre la mesa, en el mar.

| Archivo | Qué hace |
|---|---|
| `escena_marlup.py` | Arma la escena: importa el flotador (`CAD/Flotador MARLUP.STL`), llama a los dos módulos, el mar, el cielo, la luz, las cámaras y el render en Cycles |
| `plataforma_cad.py` | **Plataforma con las piezas reales del CAD** (las mismas de los `File Solid` de `Model_aaron.slx`): importa los 54 cuerpos de `cad/*.stl`, pasa de mm y Y arriba a m y Z arriba, centra la base en el flotador y devuelve la altura y el radio de la mesa. La escena la usa si `cad/` tiene STL |
| `plataforma.py` | Respaldo paramétrico (si no hay `cad/`): R_base = 0.7608 m, R_mesa = 0.143 m, Z0 = 1.377 m, patas a −30°, 90° y 210°, cilindros CDH1 40/28 a media carrera |
| `lanzadera.py` | Lanzadera modelada con primitivas a partir de los planos, escalada para que su huella mida el diámetro de la mesa (`diametro_objetivo`; con la mesa del CAD, 0.33 m, el factor es 0.12) y centrada sobre ella |
| `marlup_cam1.png`, `marlup_cam2.png`, `marlup_cam4.png` | Renders de 1920 × 1080: tres cuartos, vista baja y aérea |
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

- **De dónde salen las mallas del CAD.** `CAD/ably.SLDASM` (SolidWorks) se subió a Fusion (proyecto
  PRINT LAB, carpeta *MARLUP render*) con `DataFolder.uploadAssembly` y se exportó un STL por cuerpo, en
  coordenadas del ensamble y en mm. Los STL (25 MB) no se versionan (`RENDER/cad/` está en `.gitignore`):
  para regenerarlos, abrir `ably.SLDASM` en Fusion y exportar con *Guardar como malla*, un archivo por
  cuerpo, a `RENDER/cad/`. MATLAB lee los `.SLDPRT` en Simscape, pero con un lector compilado que no
  entrega los triángulos, e `importrobot` descarta esos cuerpos.
- El ensamble está en su pose del CAD; las longitudes de las patas no se ajustan a la IK en t = 0 (la
  inclinación de la base en ese instante es de 0.3°).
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
