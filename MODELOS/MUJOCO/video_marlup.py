"""
Graba la simulación de MARLUP en MP4 con un panel de estado superpuesto.

Cada cuadro: vista 3D (fija o siguiendo a la base, con el rastro rojo de su trayectoria) + panel (tiempo, ola, ángulos de base y mesa, carrera, fuerza y
mando de cada cilindro) + franja inferior con la historia de los últimos 12 s de roll y pitch.
Lo usa simular_marlup.py con --video.
"""

from collections import deque

import imageio.v2 as imageio
import mujoco
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import agua_marlup

ANCHO, ALTO = 1280, 720
FRANJA = 170                      # alto de la franja de historia
VENTANA = 12.0                    # s de historia en la franja
ESCALA_DEG = 16.0                 # ±escala vertical de la franja


def _fuente(tam, negrita=False):
    for nombre in (("consolab.ttf", "arialbd.ttf") if negrita else ("consola.ttf", "arial.ttf")):
        try:
            return ImageFont.truetype(f"C:/Windows/Fonts/{nombre}", tam)
        except OSError:
            continue
    return ImageFont.load_default()


class Grabadora:
    def __init__(self, m, ruta, fps, titulo, f_max, carrera, superficie=None, fija=None, rastro=None,
                 distancia=5.6):
        """fija: punto (3,) al que mira la cámara sin moverse; None la hace seguir a la base.
        rastro: rastro_marlup.Rastro que se dibuja en cada cuadro, o None."""
        self.m, self.ruta, self.titulo = m, ruta, titulo
        self.f_max, self.carrera = f_max, carrera
        self.r = mujoco.Renderer(m, ALTO, ANCHO)
        self.cam = mujoco.MjvCamera()
        self.cam.distance, self.cam.azimuth, self.cam.elevation = distancia, 135, -9
        self.fija, self.rastro = (None if fija is None else np.asarray(fija, float)), rastro
        self.base = m.body("base").id
        self.w = imageio.get_writer(str(ruta), fps=fps, codec="libx264", quality=8, macro_block_size=8)
        self.hist = deque()
        self.max_mesa = 0.0
        self.f, self.fb, self.fs = _fuente(20), _fuente(22, True), _fuente(15)
        self.n = 0
        self.sup = superficie             # agua_marlup.Superficie (oleaje visible) o None

    def cuadro(self, d, s):
        """s: dict con t, eta, base (roll, pitch) [rad], mesa (roll, pitch) [rad], x, u, F (3,)."""
        self.cam.lookat[:] = self.fija if self.fija is not None else d.xpos[self.base] + (0, 0, 0.15)
        if self.sup is not None:
            self.sup.actualizar(d)
            self.sup.subir(self.r._mjr_context)
        self.r.update_scene(d, self.cam)
        if self.sup is not None:
            self.sup.dibujar_lineas(self.r.scene)
        if self.rastro is not None:
            self.rastro.dibujar(self.r.scene)
        img = Image.fromarray(self.r.render()).convert("RGBA")
        capa = Image.new("RGBA", img.size, (0, 0, 0, 0))
        g = ImageDraw.Draw(capa)

        br, bp = np.degrees(s["base"])
        mr, mp = np.degrees(s["mesa"])
        self.max_mesa = max(self.max_mesa, abs(mr), abs(mp))
        self.hist.append((s["t"], br, bp, mr, mp))
        while self.hist and self.hist[0][0] < s["t"] - VENTANA:
            self.hist.popleft()

        # --- panel de estado ---
        g.rounded_rectangle((14, 14, 470, 300), 12, fill=(10, 14, 24, 190))
        ok = (0, 200, 90, 255)
        mal = (235, 70, 60, 255)
        blanco, gris = (240, 240, 240, 255), (170, 175, 185, 255)
        g.text((28, 24), f"t = {s['t']:5.2f} s     η = {s['eta']:+.2f} m", font=self.fb, fill=blanco)
        g.text((28, 56), f"BASE  roll {br:+6.1f}°   pitch {bp:+6.1f}°", font=self.f, fill=gris)
        col = ok if max(abs(mr), abs(mp)) <= 1.0 else mal
        g.text((28, 84), f"MESA  roll {mr:+6.1f}°   pitch {mp:+6.1f}°", font=self.f, fill=col)
        g.text((28, 110), f"máx. mesa hasta ahora: {self.max_mesa:.2f}°  (req. 1°)", font=self.fs,
               fill=ok if self.max_mesa <= 1 else mal)
        for i in range(3):
            y = 142 + 50 * i
            x, u, F = s["x"][i], s["u"][i], s["F"][i]
            g.text((28, y), f"Pata {i + 1}", font=self.f, fill=blanco)
            x0, x1 = 120, 300                           # barra de carrera 0..450 mm
            g.rectangle((x0, y + 3, x1, y + 21), outline=gris, width=1)
            frac = min(max(x / self.carrera, 0), 1)
            cerca = frac < 0.05 or frac > 0.95
            g.rectangle((x0 + 1, y + 4, x0 + 1 + frac * (x1 - x0 - 2), y + 20), fill=mal if cerca else (70, 130, 230, 255))
            g.line((x0 + (x1 - x0) / 2, y + 1, x0 + (x1 - x0) / 2, y + 23), fill=gris)
            g.text((x1 + 10, y), f"{1000 * x:3.0f} mm", font=self.f, fill=blanco)
            pf = 100 * abs(F) / self.f_max
            g.text((120, y + 24), f"F {F / 1000:+5.2f} kN ({pf:3.0f} %)   u {u:+.2f}", font=self.fs,
                   fill=mal if pf > 90 or abs(u) > 0.99 else gris)

        # --- franja de historia ---
        y0 = ALTO - FRANJA
        g.rectangle((0, y0, ANCHO, ALTO), fill=(10, 14, 24, 200))
        yc = y0 + FRANJA / 2

        def py(deg):
            return yc - deg / ESCALA_DEG * (FRANJA / 2 - 12)

        g.rectangle((60, py(1), ANCHO - 20, py(-1)), fill=(0, 200, 90, 70))
        for v in (-15, -10, -5, 0, 5, 10, 15):
            g.line((60, py(v), ANCHO - 20, py(v)), fill=(255, 255, 255, 40 if v else 90))
            g.text((22, py(v) - 8), f"{v:+d}°" if v else " 0°", font=self.fs, fill=gris)
        if len(self.hist) > 1:
            t1 = s["t"]

            def px(t):
                return 60 + (t - (t1 - VENTANA)) / VENTANA * (ANCHO - 80)

            h = np.array(self.hist)
            for col_i, color, ancho in ((1, (190, 190, 190, 255), 2), (2, (120, 120, 120, 255), 2),
                                        (3, (40, 150, 255, 255), 3), (4, (0, 220, 220, 255), 3)):
                g.line([(px(r[0]), py(r[col_i])) for r in h], fill=color, width=ancho)
        ley = (("base roll", (190, 190, 190, 255)), ("base pitch", (120, 120, 120, 255)),
               ("mesa roll", (40, 150, 255, 255)), ("mesa pitch", (0, 220, 220, 255)), ("±1°", (0, 200, 90, 255)))
        xl = 70
        for txt, c in ley:
            g.line((xl, y0 + 14, xl + 22, y0 + 14), fill=c, width=3)
            g.text((xl + 28, y0 + 6), txt, font=self.fs, fill=gris)
            xl += 150
        g.text((ANCHO - 20 - g.textlength(self.titulo, font=self.fs), y0 + 6), self.titulo, font=self.fs, fill=gris)

        if self.sup is not None and self.sup.lut is not None:         # barra de color del mar
            xb, yb, wb = ANCHO - 380, y0 - 52, 340
            g.rectangle((xb - 12, yb - 26, xb + wb + 12, yb + 26), fill=(10, 14, 24, 200))
            lut = self.sup.lut
            for i in range(wb):
                g.line((xb + i, yb, xb + i, yb + 14), fill=tuple(int(c) for c in lut[i * 255 // (wb - 1)]) + (255,))
            alt = self.sup.que == "altura"
            leyenda = "altura de la ola" if alt else "pendiente de la ola"
            if self.sup.curvas != "no":
                leyenda += f" · curvas cada {agua_marlup.PASO_CURVAS:g} m"
            g.text((xb, yb - 22), leyenda, font=self.fs, fill=gris)
            g.text((xb, yb + 15), f"-{agua_marlup.ETA_MAX:g} m" if alt else "0°", font=self.fs, fill=gris)
            fin = f"+{agua_marlup.ETA_MAX:g} m" if alt else f"{agua_marlup.PEND_MAX:g}°"
            g.text((xb + wb - g.textlength(fin, font=self.fs), yb + 15), fin, font=self.fs, fill=gris)

        img = Image.alpha_composite(img, capa).convert("RGB")
        self.w.append_data(np.asarray(img))
        self.n += 1

    def cerrar(self):
        self.w.close()
        self.r.close()
        return self.n


def intervalo(dt, fps):
    """Pasos de simulación por cuadro y fps real resultante."""
    n = max(1, round(1 / (fps * dt)))
    return n, 1 / (n * dt)

