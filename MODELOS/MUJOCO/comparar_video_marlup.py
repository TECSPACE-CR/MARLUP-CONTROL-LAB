"""
Video comparativo en pantalla dividida vertical de MARLUP en MuJoCo:
  - ARRIBA : Controlador clásico del proyecto (Cinemática Inversa exacta 3-RPS + 3 PI de 10 ms).
  - ABAJO  : Modelo de IA entrenado con Aprendizaje por Refuerzo (PPO, Stable-Baselines3) + mismos 3 PI.

Ambos sistemas flotan sobre la exacta misma realización de oleaje irregular Pierson-Moskowitz (Hs = 2 m,
Tp = 8 s por defecto), sincronizados paso a paso (1 ms). Incluye telemetría HUD individual y osciloscopio
en tiempo real (±5° con banda verde de requisito ±1°) en cada mitad.

Uso:
    python comparar_video_marlup.py                        # graba comparacion_ik_vs_rl.mp4 y lo abre
    python comparar_video_marlup.py --t 40 --desde 8       # 32 s de acción pura tras gran parte de la rampa
    python comparar_video_marlup.py --hs 1.5 --tp 7 --camara sigue
"""

import argparse
import os
from collections import deque
from pathlib import Path

import imageio.v2 as imageio
import mujoco
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import agua_marlup
import entorno_marlup as em
import entrenar_rl_marlup
import generar_marlup as g
import mar_marlup
import rastro_marlup
import simular_marlup as sim
import video_marlup

AQUI = Path(__file__).resolve().parent
ANCHO = 1280
ALTO_MITAD = 544  # total = 1280 x 1088 (múltiplo exacto de 16 para H.264)
VENTANA_HIST = 12.0  # [s] ventana deslizante del osciloscopio
ESCALA_HIST_DEG = 4.5  # [°] escala vertical del osciloscopio de la mesa (destaca ±1°)


def _fuente(tam, negrita=False):
    for nombre in ("consolab.ttf", "arialbd.ttf") if negrita else ("consola.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(f"C:/Windows/Fonts/{nombre}", tam)
        except OSError:
            continue
    return ImageFont.load_default()


class MundoSimulado:
    """Instancia independiente de MARLUP flotante en MuJoCo con su propio renderizador, mar y rastro."""

    def __init__(self, xml, flot, hs, tp, direc, estilo_mar, curvas, camara_fija, distancia):
        self.m = mujoco.MjModel.from_xml_string(xml)
        self.d = mujoco.MjData(self.m)
        mujoco.mj_forward(self.m, self.d)

        self.ola = mar_marlup.Oleaje(hs, tp, direc, semilla=1, rampa=10.0)
        self.hid = mar_marlup.Hidrodinamica(self.m, self.d, flot, self.ola)
        self.hid.mover_agua = False

        self.sup = agua_marlup.Superficie(self.m, self.ola, estilo=estilo_mar, curvas=curvas)
        self.rastro = rastro_marlup.Rastro(self.m)
        self.base_id = self.m.body("base").id
        self.mesa_id = self.m.body("mesa").id
        self.fija = (self.d.xpos[self.base_id].copy() + (0.0, 0.0, 0.18)) if camara_fija else None

        self.act_valv = [self.m.actuator(f"valvula{i}").id for i in (1, 2, 3)]
        self.qadr = {f"x{i}": self.m.jnt_qposadr[self.m.joint(f"x{i}").id] for i in (1, 2, 3)}
        self.integ = np.full(3, 0.082, dtype=np.float64)
        self.e_ant = np.zeros(3, dtype=np.float64)
        self.x_ref = np.full(3, g.X0, dtype=np.float64)
        self.u = np.zeros(3, dtype=np.float64)
        self.eta = 0.0

        self.renderer = mujoco.Renderer(self.m, ALTO_MITAD, ANCHO)
        self.cam = mujoco.MjvCamera()
        self.cam.distance, self.cam.azimuth, self.cam.elevation = distancia, 135, -10

        self.hist = deque()
        self.max_mesa = 0.0
        self.suma_sq = 0.0
        self.n_muestras = 0

    def aplicar_pi(self, x_ref_nuevo):
        _, self.eta = self.hid.aplicar(self.d)
        self.x_ref = np.asarray(x_ref_nuevo, dtype=np.float64)
        x = np.array([self.d.qpos[self.qadr[f"x{i}"]] for i in (1, 2, 3)])
        e = self.x_ref - x
        nuevo = self.integ + sim.KI * sim.TS * 0.5 * (e + self.e_ant)
        un = sim.KP * e + nuevo
        self.u = np.clip(un, -1.0, 1.0)
        libre = (self.u == un) | (np.sign(e) != np.sign(un))
        self.integ[libre] = nuevo[libre]
        self.e_ant = e
        for i in range(3):
            self.d.ctrl[self.act_valv[i]] = self.u[i]

    def paso_mj(self):
        self.rastro.registrar(self.d)
        mujoco.mj_step(self.m, self.d)

    def estado_hud(self):
        rb, pb = np.degrees(sim.angulos(self.d.xmat[self.base_id].reshape(3, 3)))
        rm, pm = np.degrees(sim.angulos(self.d.xmat[self.mesa_id].reshape(3, 3)))
        if self.d.time >= 5.0:
            self.max_mesa = max(self.max_mesa, abs(rm), abs(pm))
            self.suma_sq += 0.5 * (rm * rm + pm * pm)
            self.n_muestras += 1
        rms = float(np.sqrt(self.suma_sq / max(1, self.n_muestras)))
        x = np.array([self.d.qpos[self.qadr[f"x{i}"]] for i in (1, 2, 3)])
        F = self.d.actuator_force[self.act_valv].copy()
        return {
            "t": float(self.d.time),
            "eta": float(self.eta),
            "base": (rb, pb),
            "mesa": (rm, pm),
            "max_mesa": self.max_mesa,
            "rms_mesa": rms,
            "x": x,
            "u": self.u.copy(),
            "F": F,
        }

    def renderizar_mitad(self, titulo, color_acento, fuentes, sup_origen=None):
        f_tit, f_med, f_peq = fuentes
        s = self.estado_hud()
        self.hist.append((s["t"], s["mesa"][0], s["mesa"][1]))
        while self.hist and self.hist[0][0] < s["t"] - VENTANA_HIST:
            self.hist.popleft()

        self.cam.lookat[:] = self.fija if self.fija is not None else (self.d.xpos[self.base_id] + (0.0, 0.0, 0.18))
        dx = self.sup.x[1] - self.sup.x[0]
        o = self.d.xpos[self.base_id]
        cx, cy = round(float(o[0]) / dx) * dx, round(float(o[1]) / dx) * dx
        if sup_origen is not None and tuple(sup_origen.d.mocap_pos[sup_origen.sup.mocap][:2]) == (cx, cy):
            va, nv = self.sup.va, self.sup.nv
            na = self.sup.na
            self.m.mesh_vert[va : va + nv] = sup_origen.m.mesh_vert[va : va + nv]
            self.m.mesh_normal[na : na + nv] = sup_origen.m.mesh_normal[na : na + nv]
            if self.sup.tid >= 0:
                ta, tn = self.sup.ta, self.sup.tn
                self.m.tex_data[ta : ta + tn] = sup_origen.m.tex_data[ta : ta + tn]
            self.sup.segmentos = sup_origen.sup.segmentos
            self.d.mocap_pos[self.sup.mocap] = (cx, cy, 0.0)
            self.d.mocap_quat[self.sup.mocap] = (1.0, 0.0, 0.0, 0.0)
            mujoco.mj_kinematics(self.m, self.d)
        else:
            self.sup.actualizar(self.d)
        self.sup.subir(self.renderer._mjr_context)
        self.renderer.update_scene(self.d, self.cam)
        self.sup.dibujar_lineas(self.renderer.scene)
        self.rastro.dibujar(self.renderer.scene)

        img = Image.fromarray(self.renderer.render()).convert("RGBA")
        capa = Image.new("RGBA", img.size, (0, 0, 0, 0))
        dr = ImageDraw.Draw(capa)

        blanco = (242, 244, 248, 255)
        gris = (175, 182, 194, 255)
        ok = (15, 215, 105, 255)
        mal = (245, 75, 65, 255)

        # --- Tarjeta HUD izquierda ---
        w_tit = max(430, int(dr.textlength(titulo, font=f_tit)) + 42)
        dr.rounded_rectangle((14, 12, 430, 294), 11, fill=(10, 14, 24, 198))
        dr.rounded_rectangle((14, 12, w_tit, 44), 11, fill=(*color_acento, 238))
        dr.rectangle((14, 32, 430, 44), fill=(*color_acento, 238))
        dr.text((26, 17), titulo, font=f_tit, fill=(10, 14, 22, 255))

        br, bp = s["base"]
        mr, mp = s["mesa"]
        dr.text((26, 52), f"t = {s['t']:5.2f} s     η = {s['eta']:+.2f} m", font=f_med, fill=blanco)
        dr.text((26, 76), f"BASE  roll {br:+6.1f}°   pitch {bp:+6.1f}°", font=f_med, fill=gris)
        col_inst = ok if max(abs(mr), abs(mp)) <= 1.0 else mal
        dr.text((26, 100), f"MESA  roll {mr:+6.2f}°   pitch {mp:+6.2f}°", font=f_med, fill=col_inst)
        col_acum = ok if s["max_mesa"] <= 1.0 else mal
        dr.text(
            (26, 125),
            f"máx: {s['max_mesa']:4.2f}°   RMS: {s['rms_mesa']:4.2f}°  (req. ≤ 1.0°)",
            font=f_peq,
            fill=col_acum,
        )

        for i in range(3):
            y = 152 + 45 * i
            xi, ui, Fi = s["x"][i], s["u"][i], s["F"][i]
            dr.text((26, y), f"Pata {i + 1}", font=f_peq, fill=blanco)
            x0, x1 = 96, 256
            dr.rectangle((x0, y + 2, x1, y + 17), outline=gris, width=1)
            frac = min(max(xi / g.STROKE, 0.0), 1.0)
            dr.rectangle((x0 + 1, y + 3, x0 + 1 + frac * (x1 - x0 - 2), y + 16), fill=(70, 140, 235, 255))
            xm = x0 + (g.X0 / g.STROKE) * (x1 - x0)
            dr.line((xm, y, xm, y + 19), fill=gris)
            pf = 100.0 * abs(Fi) / g.F_EXT
            dr.text((x1 + 8, y), f"{1000 * xi:3.0f} mm  u {ui:+.2f}", font=f_peq, fill=blanco)
            dr.text((96, y + 20), f"F {Fi / 1000:+5.2f} kN ({pf:2.0f}%)", font=f_peq, fill=gris)

        # --- Osciloscopio deslizante derecha inferior (±4.5°, banda verde ±1°) ---
        ox0, oy0, ox1, oy1 = 790, 354, 1266, 532
        dr.rounded_rectangle((ox0, oy0, ox1, oy1), 10, fill=(10, 14, 24, 202))
        dr.text((ox0 + 14, oy0 + 6), "Mesa (últimos 12 s) · banda ±1°", font=f_peq, fill=gris)

        gx0, gx1 = ox0 + 44, ox1 - 14
        gy0, gy1 = oy0 + 28, oy1 - 10
        gyc = 0.5 * (gy0 + gy1)
        semi = 0.5 * (gy1 - gy0) - 4

        def py(deg):
            d_clip = max(-ESCALA_HIST_DEG, min(ESCALA_HIST_DEG, deg))
            return gyc - (d_clip / ESCALA_HIST_DEG) * semi

        dr.rectangle((gx0, py(1.0), gx1, py(-1.0)), fill=(0, 205, 95, 75))
        for v in (-4, -2, -1, 0, 1, 2, 4):
            yv = py(v)
            alfa_l = 110 if v in (-1, 0, 1) else 40
            col_l = (60, 230, 130, alfa_l) if abs(v) == 1 else (255, 255, 255, alfa_l)
            dr.line((gx0, yv, gx1, yv), fill=col_l, width=1)
            if v in (-4, -1, 0, 1, 4):
                dr.text((ox0 + 8, yv - 7), f"{v:+d}°" if v else " 0°", font=f_peq, fill=gris)

        if len(self.hist) > 1:
            t1 = s["t"]

            def px(t_val):
                return gx0 + ((t_val - (t1 - VENTANA_HIST)) / VENTANA_HIST) * (gx1 - gx0)

            h = np.asarray(self.hist)
            pts_r = [(px(r[0]), py(r[1])) for r in h]
            pts_p = [(px(r[0]), py(r[2])) for r in h]
            dr.line(pts_r, fill=(55, 165, 255, 255), width=2)
            dr.line(pts_p, fill=(255, 195, 45, 255), width=2)

        # Leyenda compacta roll / pitch
        dr.line((gx1 - 145, oy0 + 14, gx1 - 125, oy0 + 14), fill=(55, 165, 255, 255), width=3)
        dr.text((gx1 - 120, oy0 + 6), "roll", font=f_peq, fill=blanco)
        dr.line((gx1 - 70, oy0 + 14, gx1 - 50, oy0 + 14), fill=(255, 195, 45, 255), width=3)
        dr.text((gx1 - 45, oy0 + 6), "pitch", font=f_peq, fill=blanco)

        return np.asarray(Image.alpha_composite(img, capa).convert("RGB"))

    def cerrar(self):
        self.renderer.close()


def grabar_comparacion(a):
    carpeta = g.carpeta_cad_por_defecto()
    G = g.geometria_cad(str(carpeta)) if carpeta else g.geometria_parametrica()
    flot = em._obtener_flotador("lut")

    curvas, _ = agua_marlup.resolver_curvas(a.curvas)
    xml = g.generar("rps", G, base="flotante")
    xml = agua_marlup.insertar(xml, estilo=a.estilo_mar, curvas=curvas)
    if a.cielo == "atardecer":
        xml = agua_marlup.poner_cielo(xml)

    fija = a.camara == "fija"
    arriba_ik = MundoSimulado(xml, flot, a.hs, a.tp, a.dir, a.estilo_mar, curvas, fija, a.distancia)
    abajo_rl = MundoSimulado(xml, flot, a.hs, a.tp, a.dir, a.estilo_mar, curvas, fija, a.distancia)

    ruta_rl = a.modelo_rl or (AQUI / "marlup_rl_ppo.zip")
    modelo_rl, algo_rl = entrenar_rl_marlup.cargar_modelo(ruta_rl)
    n_obs_rl = int(modelo_rl.observation_space.shape[0])

    dt = arriba_ik.m.opt.timestep
    n_pi = round(sim.TS / dt)
    n_cuadro, fps = video_marlup.intervalo(dt, a.fps)

    fuentes = (_fuente(19, True), _fuente(17), _fuente(14))
    tit_arriba = f"ARRIBA · CONTROLADOR CLÁSICO (IK Exacta + 3 PI) · Hs {a.hs:g} m"
    tit_abajo = f"ABAJO · MODELO DE IA (RL {algo_rl.upper()} · 6 GDL + 3 PI) · Hs {a.hs:g} m"
    col_arriba = (245, 155, 45)
    col_abajo = (45, 205, 255)

    salida_mp4 = Path(a.salida)
    salida_png = salida_mp4.with_suffix(".png")
    writer = imageio.get_writer(str(salida_mp4), fps=fps, codec="libx264", quality=8, macro_block_size=16)

    total_pasos = round(a.t / dt)
    cuadros = 0
    mejor_pico_ik = -1.0
    cuadro_pico = None

    print(
        f"Grabando comparación: {salida_mp4.name} ({ANCHO}x{2 * ALTO_MITAD} @ {fps:.1f} fps, t={a.desde:g}..{a.t:g} s)",
        flush=True,
    )

    for k in range(total_pasos):
        if k % n_pi == 0:
            # 1) Controlador clásico (arriba): IK exacta + PI
            alpha_ik, theta_ik = sim.angulos(arriba_ik.d.xmat[arriba_ik.base_id].reshape(3, 3))
            xr_ik = sim.ik_rps(G, alpha_ik, theta_ik)
            arriba_ik.aplicar_pi(xr_ik)

            # 2) Modelo de IA (abajo): política RL (6 GDL -> 3 distancias lineales [m]) + PI
            x_act = np.array([abajo_rl.d.qpos[abajo_rl.qadr[f"x{i}"]] for i in (1, 2, 3)])
            obs = sim._obs_rl(abajo_rl.m, abajo_rl.d, abajo_rl.base_id, True, abajo_rl.hid.z_eq, abajo_rl.qadr, x_act, n_obs_rl)
            pred, _ = modelo_rl.predict(obs, deterministic=True)
            abajo_rl.aplicar_pi(pred)

        if k % n_cuadro == 0 and arriba_ik.d.time >= a.desde:
            img_sup = arriba_ik.renderizar_mitad(tit_arriba, col_arriba, fuentes)
            img_inf = abajo_rl.renderizar_mitad(tit_abajo, col_abajo, fuentes, sup_origen=arriba_ik)
            frame = np.vstack([img_sup, img_inf])
            # Línea divisoria horizontal limpia entre ambos mundos
            frame[ALTO_MITAD - 2 : ALTO_MITAD + 2, :] = (230, 235, 245)
            writer.append_data(frame)
            cuadros += 1

            rm_ik, pm_ik = np.degrees(sim.angulos(arriba_ik.d.xmat[arriba_ik.mesa_id].reshape(3, 3)))
            pico = max(abs(rm_ik), abs(pm_ik))
            if arriba_ik.d.time > 12.0 and pico > mejor_pico_ik:
                mejor_pico_ik = pico
                cuadro_pico = frame.copy()

        arriba_ik.paso_mj()
        abajo_rl.paso_mj()

    writer.close()
    s_ik = arriba_ik.estado_hud()
    s_rl = abajo_rl.estado_hud()
    arriba_ik.cerrar()
    abajo_rl.cerrar()

    if cuadro_pico is not None:
        Image.fromarray(cuadro_pico).save(salida_png)
        print(f"  captura en pico de ola guardada en: {salida_png}", flush=True)

    print(
        f"  video listo: {salida_mp4} ({cuadros} cuadros, {cuadros / fps:.1f} s)\n"
        f"  ARRIBA (IK + PI) : máx = {s_ik['max_mesa']:.2f}° | RMS = {s_ik['rms_mesa']:.2f}°\n"
        f"  ABAJO  (IA · RL) : máx = {s_rl['max_mesa']:.2f}° | RMS = {s_rl['rms_mesa']:.2f}°",
        flush=True,
    )

    if not a.no_abrir and hasattr(os, "startfile"):
        if salida_png.exists():
            os.startfile(salida_png)
        os.startfile(salida_mp4)
    return salida_mp4, salida_png


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--t", type=float, default=40.0, help="duración total simulada [s]")
    ap.add_argument("--desde", type=float, default=8.0, help="instante desde el que se graba video [s]")
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--hs", type=float, default=2.0, help="altura significativa de ola [m]")
    ap.add_argument("--tp", type=float, default=8.0, help="periodo de pico de ola [s]")
    ap.add_argument("--dir", type=float, default=45.0, help="dirección media del oleaje [°]")
    ap.add_argument("--camara", choices=("fija", "sigue"), default="fija")
    ap.add_argument("--distancia", type=float, default=6.4)
    ap.add_argument("--estilo-mar", choices=tuple(agua_marlup.ESTILOS), default="deep")
    ap.add_argument("--cielo", choices=("atardecer", "dia"), default="atardecer")
    ap.add_argument("--curvas", choices=agua_marlup.CURVAS, default="auto")
    ap.add_argument("--modelo-rl", type=Path, help="ruta al .zip de Stable-Baselines3 (por defecto marlup_rl_ppo.zip)")
    ap.add_argument("-o", "--salida", type=Path, default=AQUI / "comparacion_ik_vs_rl.mp4")
    ap.add_argument("--no-abrir", action="store_true", help="no abrir el video al terminar")
    a = ap.parse_args()
    grabar_comparacion(a)


if __name__ == "__main__":
    main()
