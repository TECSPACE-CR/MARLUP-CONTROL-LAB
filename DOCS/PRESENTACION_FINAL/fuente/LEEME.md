# Fuente de la presentación final

Scripts con los que se generaron `MARLUP_presentacion_final.pptx` (python-pptx) y `MARLUP_guion_final.docx`.

| Archivo | Qué hace |
|---|---|
| `contenido.py` | Texto, tiempos y quién habla en cada diapositiva |
| `ecuaciones.py` | Ecuaciones en LaTeX: las compila con pdflatex (MiKTeX) y las exporta a PNG de 600 dpi, transparentes |
| `build_pptx.py` | Arma la presentación con las figuras de `DOCS/AVANCES/AVANCE 3/figuras`, los renders de `RENDER/` y las ecuaciones |
| `build_docx.py` | Arma el guion |
| `parche_ecuaciones.py`, `parche2.py`, `escribir_transcripcion.py`, `f0_segmentos.py` | Pasos de una sola vez (ajustes de ecuaciones y la transcripción); se guardan como registro |

Para cambiar una ecuación: editar su LaTeX en `ecuaciones.py` y correr `ecuaciones.py` y luego `build_pptx.py`.

Algunos de estos scripts se escribieron en una carpeta temporal y tienen rutas absolutas a ella
(`.claude\jobs\53a71c64\tmp\pres`): antes de volver a correrlos, cambiar esas rutas por esta carpeta.
