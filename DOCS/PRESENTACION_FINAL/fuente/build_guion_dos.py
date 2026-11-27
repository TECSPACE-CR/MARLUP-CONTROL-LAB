# -*- coding: utf-8 -*-
"""Guion tentativo para dos integrantes (Aarón y Mónica), con el mismo contenido del guion final.

Reparto por bloques continuos, para que los cambios de turno sean limpios:
  Aarón:  diapositivas 1 a 7 (introducción, planta, oleaje, arquitectura, cinemática, actuador) y 15-16
  Mónica: diapositivas 8 a 14 (diseño del PI, PiL, resultados y requisitos)
Uso: python build_guion_dos.py <salida.docx>
"""
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)

import contenido  # noqa: E402

A, M = contenido.A, contenido.M
REPARTO = {i: A for i in (1, 2, 3, 4, 5, 6, 7, 15, 16)}
REPARTO.update({i: M for i in (8, 9, 10, 11, 12, 13, 14)})

nuevas = []
for i, (titulo, _, seg, guion) in enumerate(contenido.DIAPOS, start=1):
    if i == 1:
        guion = guion.replace("Somos Aarón, Mónica y Eduardo, del grupo 6.",
                              "Somos Aarón Salas y Mónica Solís, del grupo 6, junto con Eduardo Valle.")
    nuevas.append((titulo, REPARTO[i], seg, guion))
contenido.DIAPOS[:] = nuevas   # build_docx hace 'from contenido import DIAPOS': ve esta lista

fuente = open(os.path.join(AQUI, "build_docx.py"), encoding="utf-8").read()
# build_docx recarga 'contenido', lo que desharía el reparto de arriba
fuente = fuente.replace("importlib.reload(contenido)", "pass")
fuente = fuente.replace('for q in ("Aarón", "Mónica", "Eduardo"):', 'for q in ("Aarón", "Mónica"):')
fuente = fuente.replace('"MARLUP · Guion de la presentación final"',
                        '"MARLUP · Guion de la presentación final (versión tentativa para dos integrantes)"')
sys.argv = [os.path.join(AQUI, "build_docx.py")] + sys.argv[1:]
exec(compile(fuente, "build_docx.py", "exec"), {"__name__": "__main__", "__file__": sys.argv[0]})
