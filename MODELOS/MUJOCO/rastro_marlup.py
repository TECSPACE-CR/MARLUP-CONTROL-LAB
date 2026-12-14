"""
Rastro de la trayectoria de la base: polilínea roja en la escena 3D.

Guarda la posición del origen del cuerpo `base` cada PASO s y la dibuja como líneas de la GPU (mjGEOM_LINE,
ancho fijo en píxeles) después de update_scene. Con la cámara fija deja ver cuánto deriva y oscila la base
con la ola (deriva horizontal más heave). Es solo visual.
"""

import mujoco
import numpy as np

PASO = 0.05                      # [s] entre puntos del rastro
ROJO = np.array((0.95, 0.05, 0.05, 1.0), np.float32)


class Rastro:
    def __init__(self, m, cuerpo="base", paso=PASO, ancho=3.0, rgba=ROJO):
        self.b = m.body(cuerpo).id
        self.paso, self.ancho, self.rgba = paso, ancho, rgba
        self.p = []
        self.t_ult = -np.inf

    def registrar(self, d):
        """Agrega la posición actual si pasó al menos `paso` desde el último punto."""
        if d.time - self.t_ult >= self.paso - 1e-9:
            self.p.append(d.xpos[self.b].copy())
            self.t_ult = d.time

    def dibujar(self, scn):
        """Agrega los segmentos a una escena (después de update_scene). Si no caben, quedan los más recientes."""
        n = min(len(self.p) - 1, scn.maxgeom - scn.ngeom)
        if n <= 0:
            return 0
        z3, eye = np.zeros(3), np.eye(3).ravel()
        for i in range(len(self.p) - 1 - n, len(self.p) - 1):
            gg = scn.geoms[scn.ngeom]
            scn.ngeom += 1
            mujoco.mjv_initGeom(gg, mujoco.mjtGeom.mjGEOM_LINE, z3, z3, eye, self.rgba)
            mujoco.mjv_connector(gg, mujoco.mjtGeom.mjGEOM_LINE, self.ancho, self.p[i], self.p[i + 1])
        return n
