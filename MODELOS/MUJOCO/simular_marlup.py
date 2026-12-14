"""
Simula MARLUP en MuJoCo: oleaje en la base, prealimentación por cinemática inversa y 3 PI de posición.

Arquitectura (la del README, prealimentación pura): IMU de la base -> cinemática inversa (mesa horizontal
en el mundo) -> x_ref de cada cilindro -> PI discreto a 10 ms (Kp = 20, Ki = 1, saturación ±1 con
anti-windup por clamping) -> válvula -> cilindro.

Uso:
    python simular_marlup.py                     # 3-RPS con las mallas de RENDER/cad, 40 s, gráfico PNG
    python simular_marlup.py --ver               # además abre el visor 3D de MuJoCo en tiempo real
    python simular_marlup.py --modelo cad        # cardán + pasador (Simscape): no inclina
    python simular_marlup.py --modelo upu        # cardán arriba y abajo (crucetas de las mallas)
    python simular_marlup.py --sin-mallas        # primitivas y geometría de marlup_ik
    python simular_marlup.py --ik marlup         # la marlup_ik del proyecto en vez de la exacta
    python simular_marlup.py --roll 8 --pitch 6 --heave 0.5 --t 60
"""

import argparse
import math
import os
import time
from pathlib import Path

import mujoco
import mujoco.viewer
import numpy as np

import agua_marlup
import generar_marlup as g
import hidro_marlup
import mar_marlup
import rastro_marlup
import video_marlup

AQUI = Path(__file__).resolve().parent
TS = 0.01  # periodo del PI [s]
KP, KI = 20.0, 1.0  # controlador único del proyecto (BITACORA, 13 nov 2026)


def rx(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def ry(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def ik_marlup(G, alpha, theta):
    """marlup_ik del proyecto, con sus constantes: la mesa gira R_b^T alrededor del centro de la base.

    Devuelve x_ref = l - L0 + x0, tal como la corre el controlador (no usa la geometría medida en el CAD).
    """
    R = (ry(theta) @ rx(alpha)).T
    ang = np.radians(g.PHI_DEG)
    b = np.column_stack([g.R_BASE * np.cos(ang), g.R_BASE * np.sin(ang), np.zeros(3)])
    p = np.column_stack([g.R_TOP * np.cos(ang), g.R_TOP * np.sin(ang), np.full(3, g.Z0)])
    return np.linalg.norm(p @ R.T - b, axis=1) - g.L0 + g.X0


def ik_rps(G, alpha, theta):
    """IK exacta del 3-RPS con la geometría del modelo y la mesa horizontal en el mundo (R_mesa = Rz(psi)).

    En el marco de la base, R_rel = R_b^T Rz(psi) y el centro c = (cx, cy, z_mesa). Cada rótula p_i debe
    quedar en el plano de su revoluta (perpendicular a t_i, por b_i): t_i · (c + R_rel p_i - b_i) = 0.
    Se resuelven (cx, cy, psi) por Newton y se devuelven las elongaciones x_i = l_i - l_min_i.
    """
    Rb_t = (ry(theta) @ rx(alpha)).T
    T = [G.marco(i)[:, 0] for i in range(3)]

    def pose(q):
        return Rb_t @ rz(q[2]), np.array([q[0], q[1], G.z_mesa])

    def res(q):
        R, c = pose(q)
        return np.array([T[i] @ (c + R @ G.p_mesa[i] - G.b[i]) for i in range(3)])

    q = np.zeros(3)
    for _ in range(20):
        r = res(q)
        if np.abs(r).max() < 1e-12:
            break
        J = np.column_stack([(res(q + h) - r) / 1e-7 for h in np.eye(3) * 1e-7])
        q -= np.linalg.solve(J, r)
    R, c = pose(q)
    return np.linalg.norm(c + G.p_mesa @ R.T - G.b, axis=1) - G.l_min


def angulos(R):
    """(roll, pitch) de una matriz de rotación con convención R = Rz Ry Rx."""
    return math.atan2(R[2, 1], R[2, 2]), math.asin(max(-1.0, min(1.0, -R[2, 0])))


def ola(t, a):
    """Movimiento del flotador: suma de senos con rampa de 3 s (roll, pitch, heave)."""
    k = min(1.0, t / 3.0)
    roll = math.radians(a.roll) * (0.8 * math.sin(2 * math.pi * t / 8.0) + 0.2 * math.sin(2 * math.pi * t / 3.7 + 1))
    pitch = math.radians(a.pitch) * (0.8 * math.sin(2 * math.pi * t / 10.3 + 0.5) + 0.2 * math.sin(2 * math.pi * t / 4.4))
    heave = a.heave * math.sin(2 * math.pi * t / 9.0 + 2)
    return k * roll, k * pitch, k * heave


def _obs_rl(m, d, base_id, flotante, z_eq, qadr, x_act, n_obs):
    """Construye el vector de observación 6D / 12D / 15D en unidades SI para políticas de Stable-Baselines3."""
    R_b = d.xmat[base_id].reshape(3, 3)
    rb, pb = angulos(R_b)
    yb = math.atan2(R_b[1, 0], R_b[0, 0])
    if flotante:
        pos = d.xpos[base_id]
        vb = m.jnt_dofadr[m.joint("base").id]
        vel = R_b.T @ d.qvel[vb : vb + 3]
        omega = d.qvel[vb + 3 : vb + 6]
        pose6 = (pos[0], pos[1], pos[2] - z_eq, rb, pb, yb)
    else:
        z_h = d.qpos[qadr["heave"]]
        vz = d.qvel[m.jnt_dofadr[m.joint("heave").id]]
        wx = d.qvel[m.jnt_dofadr[m.joint("roll").id]]
        wy = d.qvel[m.jnt_dofadr[m.joint("pitch").id]]
        vel = R_b.T @ np.array([0.0, 0.0, vz])
        omega = R_b.T @ np.array([wx, wy, 0.0])
        pose6 = (0.0, 0.0, z_h, rb, pb, yb)
    if n_obs == 6:
        return np.array(pose6, dtype=np.float32)
    if n_obs == 12:
        return np.array((*pose6, *vel, *omega), dtype=np.float32)
    return np.array((*pose6, *vel, *omega, *x_act), dtype=np.float32)


def simular(a):
    if a.sin_mallas:
        G = g.geometria_parametrica()
    else:
        carpeta = a.cad or g.carpeta_cad_por_defecto()
        if carpeta is None:
            raise SystemExit("no encontré RENDER/cad/*.stl: usa --cad <carpeta> o --sin-mallas")
        G = g.geometria_cad(str(carpeta))
    flotante = a.base == "flotante"
    ruta_flot = g.archivo_flotador_por_defecto()
    xml = g.generar(a.modelo, G, base=a.base, m_plato=None if a.plato_macizo else g.M_PLATO)
    if flotante:
        curvas, nombre_gpu = agua_marlup.resolver_curvas(a.curvas)
        if nombre_gpu is not None:
            print(f"  GPU: {nombre_gpu} -> curvas de nivel como {curvas}")
        xml = agua_marlup.insertar(xml, estilo=a.estilo_mar, curvas=curvas)  # superficie del mar (solo visual)
        if a.cielo == "atardecer":
            xml = agua_marlup.poner_cielo(xml)
    m = mujoco.MjModel.from_xml_string(xml)  # en sincronía con el generador
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    hid = None
    if flotante:
        flot = hidro_marlup.Flotador(str(ruta_flot), paso=0.01)
        ola_mar = mar_marlup.Oleaje(a.hs, a.tp, a.dir)
        hid = mar_marlup.Hidrodinamica(m, d, flot, ola_mar)
        print("  flotador:", hid.resumen())
        hid.mover_agua = False
    sup = agua_marlup.Superficie(m, ola_mar, exagerar=a.exagerar_olas, estilo=a.estilo_mar, curvas=curvas) if flotante else None
    base_id = m.body("base").id
    # cámara fija: mira al punto de partida de la base (ya en equilibrio) para que se note cómo se desplaza
    fija = d.xpos[base_id] + (0, 0, 0.15) if a.camara == "fija" else None
    rastro = rastro_marlup.Rastro(m) if a.rastro else None
    ik_f = ik_marlup if a.ik == "marlup" else ik_rps
    modelo_rl, n_obs_rl = None, 0
    if getattr(a, "control", "ik") == "rl":
        import entrenar_rl_marlup

        ruta_rl = a.modelo_rl or (AQUI / "marlup_rl_ppo.zip")
        modelo_rl, algo_rl = entrenar_rl_marlup.cargar_modelo(ruta_rl)
        n_obs_rl = int(modelo_rl.observation_space.shape[0])
        print(f"  control RL: {algo_rl.upper()} cargado desde {ruta_rl} (obs={n_obs_rl}D -> 3 pistones [m])")

    def ik(alpha, theta):
        return ik_f(G, alpha, theta)

    act = {
        n: mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_ACTUATOR, n)
        for n in ("ola_heave", "ola_pitch", "ola_roll", "valvula1", "valvula2", "valvula3")
    }
    qadr = {
        n: m.jnt_qposadr[mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, n)]
        for n in (("x1", "x2", "x3") if flotante else ("heave", "pitch", "roll", "x1", "x2", "x3"))
    }
    mesa = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_BODY, "mesa")

    n_pi = round(TS / m.opt.timestep)
    integ, e_ant = np.zeros(3), np.zeros(3)
    u = np.zeros(3)
    log = []

    visor = None
    if a.ver:
        visor = mujoco.viewer.launch_passive(m, d)
    t_real = time.perf_counter()
    k_foto = round(a.captura / m.opt.timestep) if a.captura is not None else -1
    grab = None
    if a.video:
        n_cuadro, fps = video_marlup.intervalo(m.opt.timestep, a.fps)
        etiq_ctrl = " · RL" if modelo_rl is not None else ""
        titulo = f"MARLUP · MuJoCo · 3-{a.modelo.upper()}{etiq_ctrl} · base {a.base}" + (
            f" · Hs {a.hs:g} m, Tp {a.tp:g} s" if flotante else ""
        )
        grab = video_marlup.Grabadora(
            m, a.video, fps, titulo, g.F_EXT, g.STROKE, superficie=sup, fija=fija, rastro=rastro, distancia=a.distancia
        )

    for k in range(round(a.t / m.opt.timestep)):
        t = d.time
        if not flotante:
            r_b, p_b, h_b = ola(t, a)
            d.ctrl[act["ola_roll"]], d.ctrl[act["ola_pitch"]], d.ctrl[act["ola_heave"]] = r_b, p_b, h_b

        if k % n_pi == 0:  # PI (y fuerzas del mar) a 10 ms
            if flotante:
                V_sum, eta = hid.aplicar(d)
                alpha, theta = angulos(d.xmat[base_id].reshape(3, 3))  # IMU de la base
            else:
                V_sum, eta = 0.0, 0.0
                alpha, theta = d.qpos[qadr["roll"]], d.qpos[qadr["pitch"]]
            x = np.array([d.qpos[qadr[f"x{i}"]] for i in (1, 2, 3)])
            if modelo_rl is not None:
                obs_rl = _obs_rl(m, d, base_id, flotante, hid.z_eq if hid is not None else 0.0, qadr, x, n_obs_rl)
                x_ref, _ = modelo_rl.predict(obs_rl, deterministic=True)
                x_ref = np.asarray(x_ref, dtype=np.float64)
            else:
                x_ref = ik(alpha, theta)
            e = x_ref - x
            nuevo = integ + KI * TS * (e + e_ant) / 2
            un = KP * e + nuevo
            u = np.clip(un, -1, 1)
            libre = (u == un) | (np.sign(e) != np.sign(un))
            integ[libre] = nuevo[libre]
            e_ant = e
            for i in range(3):
                d.ctrl[act[f"valvula{i + 1}"]] = u[i]
            rm, pm = angulos(d.xmat[mesa].reshape(3, 3))
            eq = d.efc_type[: d.nefc] == mujoco.mjtConstraint.mjCNSTR_EQUALITY
            viol = np.abs(d.efc_pos[: d.nefc][eq]).max() if eq.any() else 0.0  # apertura de los lazos [m]
            log.append(
                [
                    t,
                    alpha,
                    theta,
                    rm,
                    pm,
                    *x,
                    *x_ref,
                    *u,
                    *d.actuator_force[[act[f"valvula{i}"] for i in (1, 2, 3)]],
                    viol,
                    d.xpos[base_id][2],
                    eta,
                    V_sum,
                    d.xpos[base_id][0],
                    d.xpos[base_id][1],
                ]
            )
        if rastro is not None:
            rastro.registrar(d)

        if grab is not None and k % n_cuadro == 0 and d.time >= a.desde and log:
            r = log[-1]
            grab.cuadro(d, {"t": d.time, "eta": r[19], "base": r[1:3], "mesa": r[3:5], "x": r[5:8], "u": r[11:14], "F": r[14:17]})
        if k == k_foto:
            guardar_vista(m, d, AQUI / f"vista_marlup_{a.modelo}.png", sup, fija, rastro, a.distancia)
        mujoco.mj_step(m, d)

        if visor is not None:
            if not visor.is_running():
                break
            if k % 16 == 0:
                if sup is not None:
                    sup.actualizar(d)
                    sup.subir_visor(visor)
                if rastro is not None:
                    if sup is None or sup.curvas != "lineas":  # si no, subir_visor ya vació user_scn
                        visor.user_scn.ngeom = 0
                    rastro.dibujar(visor.user_scn)
                visor.sync()
                atraso = d.time - (time.perf_counter() - t_real)
                if atraso > 0:
                    time.sleep(atraso)

    if visor is not None:
        visor.close()
    if grab is not None:
        n = grab.cerrar()
        print(f"  video: {a.video} ({n} cuadros, {n / fps:.1f} s a {fps:.1f} fps)")
    return np.array(log), hid


def guardar_vista(m, d, ruta, sup=None, fija=None, rastro=None, distancia=5.0):
    """Captura offscreen de la escena actual (1280 x 720): cámara fija en `fija` o siguiendo a la base."""
    from PIL import Image

    cam = mujoco.MjvCamera()
    cam.lookat[:] = fija if fija is not None else d.xpos[m.body("base").id] + (0, 0, 0.5)
    cam.distance, cam.azimuth, cam.elevation = distancia, 135, -12
    if sup is not None:
        sup.actualizar(d)
    with mujoco.Renderer(m, 720, 1280) as r:
        if sup is not None:
            sup.subir(r._mjr_context)
        r.update_scene(d, cam)
        if sup is not None:
            sup.dibujar_lineas(r.scene)
        if rastro is not None:
            rastro.dibujar(r.scene)
        Image.fromarray(r.render()).save(ruta)
    print(f"  vista 3D (t = {d.time:.2f} s): {ruta}")
    if hasattr(os, "startfile"):
        os.startfile(ruta)


def reporte(L, a):
    t = L[:, 0]
    flotante = a.base == "flotante"
    est = t > (10.0 if flotante else 5.0)
    if not est.any():  # corrida corta: usar todo
        est = t >= 0
    deg = np.degrees
    usar_rl = getattr(a, "control", "ik") == "rl"
    nom_ctrl = "control = RL" if usar_rl else f"IK = {a.ik}"
    if flotante:
        print(f"modelo = {a.modelo}, {nom_ctrl}, base flotante, oleaje Hs {a.hs} m, Tp {a.tp} s, dirección {a.dir}°, {a.t:g} s")
        print(
            f"  base  heave {L[est, 18].min():+.3f} .. {L[est, 18].max():+.3f} m | η {L[est, 19].min():+.2f} .. "
            f"{L[est, 19].max():+.2f} m | V sumergido {L[est, 20].min():.3f} .. {L[est, 20].max():.3f} m³"
        )
        print(
            f"  base  x {L[:, 21].min():+.2f} .. {L[:, 21].max():+.2f} m, y {L[:, 22].min():+.2f} .. "
            f"{L[:, 22].max():+.2f} m (desplazamiento horizontal desde el punto de partida)"
        )
    else:
        print(f"modelo = {a.modelo}, {nom_ctrl}, base impuesta: roll {a.roll}°, pitch {a.pitch}°, heave {a.heave} m, {a.t:g} s")
    print(f"  base  max |roll| = {deg(abs(L[est, 1])).max():6.2f}°   max |pitch| = {deg(abs(L[est, 2])).max():6.2f}°")
    print(
        f"  mesa  max |roll| = {deg(abs(L[est, 3])).max():6.2f}°   max |pitch| = {deg(abs(L[est, 4])).max():6.2f}°"
        f"   (requisito: 1°)"
    )
    print(
        f"  error de pistón máx = {1e3 * abs(L[est, 5:8] - L[est, 8:11]).max():.1f} mm, "
        f"|u| máx = {abs(L[est, 11:14]).max():.2f}, |F| máx = {abs(L[est, 14:17]).max() / 1e3:.1f} kN, "
        f"apertura de lazos máx = {1e3 * L[:, 17].max():.2f} mm"
    )
    if L[:, 17].max() > 0.01:
        print(
            "  AVISO: los lazos se abrieron más de 10 mm: el mecanismo no puede seguir esa consigna "
            "(la simulación ya no es física)"
        )

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(4 if flotante else 3, 1, figsize=(10, 12 if flotante else 9), sharex=True)
    for j, (nom, cb, cm) in enumerate((("roll", 1, 3), ("pitch", 2, 4))):
        ax[j].plot(t, deg(L[:, cb]), color="0.6", label=f"base {nom}")
        ax[j].plot(t, deg(L[:, cm]), color="C0", label=f"mesa {nom}")
        ax[j].axhspan(-1, 1, color="C2", alpha=0.12, label="±1°")
        ax[j].set_ylabel("ángulo [°]")
        ax[j].legend(loc="upper right", ncol=3)
        ax[j].grid(alpha=0.3)
    for i in range(3):
        ax[2].plot(t, 1e3 * L[:, 5 + i], color=f"C{i}", label=f"x{i + 1}")
        ax[2].plot(t, 1e3 * L[:, 8 + i], color=f"C{i}", ls="--", lw=0.8)
    ax[2].set_ylabel("vástago [mm] (-- ref)")
    ax[2].legend(loc="upper right", ncol=3)
    ax[2].grid(alpha=0.3)
    if flotante:
        ax[3].plot(t, L[:, 19], color="C9", label="η (ola)")
        ax[3].plot(t, L[:, 18] - L[0, 18], color="C1", label="heave base")
        ax3b = ax[3].twinx()
        ax3b.plot(t, L[:, 20], color="0.5", lw=0.8, label="V sumergido")
        ax3b.set_ylabel("V [m³]")
        ax[3].set_ylabel("[m]")
        ax[3].legend(loc="upper left", ncol=2)
        ax3b.legend(loc="upper right")
        ax[3].grid(alpha=0.3)
    ax[-1].set_xlabel("t [s]")
    fig.suptitle(f"MARLUP en MuJoCo ({a.modelo}, {'RL' if usar_rl else f'IK {a.ik}'}, base {a.base})")
    fig.tight_layout()
    suf_rl = "_rl" if usar_rl else ""
    png = AQUI / f"sim_marlup_{a.modelo}{suf_rl}{'' if flotante else '_impuesta'}.png"
    fig.savefig(png, dpi=110)
    print(f"  gráfico: {png}")
    return png


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--modelo", choices=("rps", "cad", "upu"), default="rps")
    ap.add_argument("--cad", type=Path, help="carpeta con los STL (por defecto RENDER/cad)")
    ap.add_argument("--sin-mallas", action="store_true", help="primitivas y geometría de marlup_ik")
    ap.add_argument("--ik", choices=("rps", "marlup"), default="rps")
    ap.add_argument(
        "--control",
        choices=("ik", "rl"),
        default="ik",
        help="ley de mando de los 3 pistones: cinemática inversa (ik) o agente RL Stable-Baselines3 (rl)",
    )
    ap.add_argument("--modelo-rl", type=Path, help="ruta al .zip de Stable-Baselines3 (por defecto marlup_rl_ppo.zip)")
    ap.add_argument("--t", type=float, default=40.0, help="duración [s]")
    ap.add_argument("--base", choices=("flotante", "impuesta"), default="flotante")
    ap.add_argument("--plato-macizo", action="store_true", help="plato de aluminio macizo de 176 kg (vuelca)")
    ap.add_argument(
        "--estilo-mar",
        choices=tuple(agua_marlup.ESTILOS),
        default="deep",
        help="color del mar: deep (altura, celeste-blanco), bandas (altura, carta), pendiente (magma, 0-6°) o liso",
    )
    ap.add_argument("--cielo", choices=("atardecer", "dia"), default="atardecer", help="cielo de la escena")
    ap.add_argument(
        "--curvas",
        choices=agua_marlup.CURVAS,
        default="auto",
        help=f"curvas de nivel cada {agua_marlup.PASO_CURVAS:g} m: en la textura, como líneas 3D nítidas, "
        "o auto (líneas si hay GPU dedicada)",
    )
    ap.add_argument(
        "--exagerar-olas",
        type=float,
        default=1.0,
        metavar="K",
        help="exagera la altura de la ola dibujada (solo visual; el flotador sigue la ola real)",
    )
    ap.add_argument("--hs", type=float, default=2.0, help="altura significativa de ola [m] (base flotante)")
    ap.add_argument("--tp", type=float, default=8.0, help="periodo de pico [s] (base flotante)")
    ap.add_argument("--dir", type=float, default=45.0, help="dirección media de la ola [°] (base flotante)")
    ap.add_argument("--roll", type=float, default=5.0, help="amplitud de roll de la base [°] (base impuesta)")
    ap.add_argument("--pitch", type=float, default=5.0, help="amplitud de pitch de la base [°]")
    ap.add_argument("--heave", type=float, default=0.3, help="amplitud de heave [m]")
    ap.add_argument(
        "--camara",
        choices=("fija", "sigue"),
        default="fija",
        help="video y captura: cámara fija en el punto de partida (se ve el desplazamiento) o que sigue a la base",
    )
    ap.add_argument("--distancia", type=float, default=7.0, help="distancia de la cámara del video y la captura [m]")
    ap.add_argument(
        "--sin-rastro", dest="rastro", action="store_false", help="no dibujar el rastro rojo de la trayectoria de la base"
    )
    ap.add_argument("--ver", action="store_true", help="visor 3D en tiempo real")
    ap.add_argument(
        "--video", nargs="?", const="", metavar="MP4", help="graba la simulación en MP4 (por defecto video_marlup_<modelo>.mp4)"
    )
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--desde", type=float, default=0.0, help="empieza a grabar en t [s]")
    ap.add_argument("--captura", type=float, metavar="T", help="guarda una vista 3D en el instante T [s]")
    ap.add_argument("--no-abrir", action="store_true", help="no abrir el PNG al terminar")
    a = ap.parse_args()
    if a.video == "":
        suf_v = "_rl" if a.control == "rl" else ""
        a.video = str(AQUI / f"video_marlup_{a.modelo}{suf_v}{'' if a.base == 'flotante' else '_impuesta'}.mp4")
    L, _ = simular(a)
    png = reporte(L, a)
    if not a.no_abrir and hasattr(os, "startfile"):
        os.startfile(png)
        if a.video:
            os.startfile(a.video)


if __name__ == "__main__":
    main()
