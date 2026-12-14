"""
Simula MARLUP en MuJoCo: oleaje en la base, prealimentación por cinemática inversa y 3 PI de posición.

Arquitectura (la del README, prealimentación pura): IMU de la base -> cinemática inversa (mesa horizontal
en el mundo) -> x_ref de cada cilindro -> PI discreto a 10 ms (Kp = 20, Ki = 1, saturación ±1 con
anti-windup por clamping) -> válvula -> cilindro.

Uso:
    python simular_marlup.py                     # 3-RPS, 40 s, gráfico PNG
    python simular_marlup.py --ver               # además abre el visor 3D de MuJoCo en tiempo real
    python simular_marlup.py --modelo cad        # topología del CAD (cardán + pasador): no inclina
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

import generar_marlup as g

AQUI = Path(__file__).resolve().parent
TS = 0.01            # periodo del PI [s]
KP, KI = 20.0, 1.0   # controlador único del proyecto (BITACORA, 13 nov 2026)


def rx(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def ry(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


PATAS = [g.marco_pata(i) for i in range(3)]
B = [p[0] for p in PATAS]                                    # anclajes inferiores (marco base)
P_LOC = [p[1] - np.array([0, 0, g.Z0]) for p in PATAS]      # anclajes superiores (marco mesa)
T = [p[2][:, 0] for p in PATAS]                              # eje tangencial de cada pata


def ik_marlup(alpha, theta):
    """marlup_ik del proyecto: la mesa gira R_b^T alrededor del centro de la base, a altura Z0."""
    R = (ry(theta) @ rx(alpha)).T
    return np.array([np.linalg.norm(R @ (P_LOC[i] + [0, 0, g.Z0]) - B[i]) for i in range(3)]) - g.L0 + g.X0


def ik_rps(alpha, theta, z=g.Z0):
    """IK exacta del 3-RPS con la mesa horizontal en el mundo (R_mesa = Rz(psi)).

    En el marco de la base, R_rel = R_b^T Rz(psi) y el centro c = (cx, cy, z). Cada rótula p_i debe quedar
    en el plano de su revoluta (perpendicular a t_i, que pasa por el origen): t_i · (c + R_rel p_i) = 0.
    Se resuelven (cx, cy, psi) por Newton y se devuelven las elongaciones x_i.
    """
    Rb_t = (ry(theta) @ rx(alpha)).T
    q = np.zeros(3)

    def res(q):
        R = Rb_t @ rz(q[2])
        c = np.array([q[0], q[1], z])
        return np.array([T[i] @ (c + R @ P_LOC[i]) for i in range(3)])

    for _ in range(20):
        r = res(q)
        if np.abs(r).max() < 1e-12:
            break
        J = np.column_stack([(res(q + h) - r) / 1e-7 for h in np.eye(3) * 1e-7])
        q -= np.linalg.solve(J, r)
    R = Rb_t @ rz(q[2])
    c = np.array([q[0], q[1], z])
    return np.array([np.linalg.norm(c + R @ P_LOC[i] - B[i]) for i in range(3)]) - g.L0 + g.X0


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


def simular(a):
    xml = AQUI / f"marlup_{a.modelo}.xml"
    xml.write_text(g.generar(a.modelo), encoding="utf-8")       # siempre en sincronía con el generador
    m = mujoco.MjModel.from_xml_path(str(xml))
    d = mujoco.MjData(m)
    ik = ik_marlup if a.ik == "marlup" else ik_rps

    act = {n: mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_ACTUATOR, n)
           for n in ("ola_heave", "ola_pitch", "ola_roll", "valvula1", "valvula2", "valvula3")}
    qadr = {n: m.jnt_qposadr[mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, n)]
            for n in ("heave", "pitch", "roll", "x1", "x2", "x3")}
    mesa = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_BODY, "mesa")

    n_pi = round(TS / m.opt.timestep)
    integ, e_ant = np.zeros(3), np.zeros(3)
    u = np.zeros(3)
    log = []

    visor = None
    if a.ver:
        visor = mujoco.viewer.launch_passive(m, d)
    t_real = time.perf_counter()

    for k in range(round(a.t / m.opt.timestep)):
        t = d.time
        r_b, p_b, h_b = ola(t, a)
        d.ctrl[act["ola_roll"]], d.ctrl[act["ola_pitch"]], d.ctrl[act["ola_heave"]] = r_b, p_b, h_b

        if k % n_pi == 0:                                          # PI muestreado a 10 ms
            alpha, theta = d.qpos[qadr["roll"]], d.qpos[qadr["pitch"]]   # IMU de la base
            x_ref = ik(alpha, theta)
            x = np.array([d.qpos[qadr[f"x{i}"]] for i in (1, 2, 3)])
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
            eq = d.efc_type[:d.nefc] == mujoco.mjtConstraint.mjCNSTR_EQUALITY
            viol = np.abs(d.efc_pos[:d.nefc][eq]).max() if eq.any() else 0.0     # apertura de los lazos [m]
            log.append([t, alpha, theta, rm, pm, *x, *x_ref, *u,
                        *d.actuator_force[[act[f"valvula{i}"] for i in (1, 2, 3)]], viol])

        mujoco.mj_step(m, d)

        if visor is not None:
            if not visor.is_running():
                break
            if k % 16 == 0:
                visor.sync()
                atraso = d.time - (time.perf_counter() - t_real)
                if atraso > 0:
                    time.sleep(atraso)

    if visor is not None:
        visor.close()
    return np.array(log), m


def reporte(L, a):
    t = L[:, 0]
    est = t > 5.0
    deg = np.degrees
    print(f"modelo = {a.modelo}, IK = {a.ik}, ola: roll {a.roll}°, pitch {a.pitch}°, heave {a.heave} m, {a.t:g} s")
    print(f"  base  max |roll| = {deg(abs(L[est, 1])).max():6.2f}°   max |pitch| = {deg(abs(L[est, 2])).max():6.2f}°")
    print(f"  mesa  max |roll| = {deg(abs(L[est, 3])).max():6.2f}°   max |pitch| = {deg(abs(L[est, 4])).max():6.2f}°"
          f"   (requisito: 1°)")
    print(f"  error de pistón máx = {1e3 * abs(L[est, 5:8] - L[est, 8:11]).max():.1f} mm, "
          f"|u| máx = {abs(L[est, 11:14]).max():.2f}, |F| máx = {abs(L[est, 14:17]).max() / 1e3:.1f} kN, "
          f"apertura de lazos máx = {1e3 * L[:, 17].max():.2f} mm")
    if L[:, 17].max() > 0.01:
        print("  AVISO: los lazos se abrieron más de 10 mm: el mecanismo no puede seguir esa consigna "
              "(la simulación ya no es física)")

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(3, 1, figsize=(10, 9), sharex=True)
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
    ax[2].set_xlabel("t [s]")
    ax[2].legend(loc="upper right", ncol=3)
    ax[2].grid(alpha=0.3)
    fig.suptitle(f"MARLUP en MuJoCo ({a.modelo}, IK {a.ik})")
    fig.tight_layout()
    png = AQUI / f"sim_marlup_{a.modelo}.png"
    fig.savefig(png, dpi=110)
    print(f"  gráfico: {png}")
    return png


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--modelo", choices=("rps", "cad"), default="rps")
    ap.add_argument("--ik", choices=("rps", "marlup"), default="rps")
    ap.add_argument("--t", type=float, default=40.0, help="duración [s]")
    ap.add_argument("--roll", type=float, default=5.0, help="amplitud de roll de la base [°]")
    ap.add_argument("--pitch", type=float, default=5.0, help="amplitud de pitch de la base [°]")
    ap.add_argument("--heave", type=float, default=0.3, help="amplitud de heave [m]")
    ap.add_argument("--ver", action="store_true", help="visor 3D en tiempo real")
    ap.add_argument("--no-abrir", action="store_true", help="no abrir el PNG al terminar")
    a = ap.parse_args()
    L, _ = simular(a)
    png = reporte(L, a)
    if not a.no_abrir and hasattr(os, "startfile"):
        os.startfile(png)


if __name__ == "__main__":
    main()
