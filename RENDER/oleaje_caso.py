"""Genera el estado de mar del bloque P-M SPECTRUM para otro Hs y Tp, con las mismas fases (rng(42)).

Las fases de MATLAB (rand(100, 50) con rng(42)) no dependen de Hs ni de Tp, así que se reusan las de
datos/oleaje_fase.csv; amplitudes, frecuencias y números de onda se recalculan con las fórmulas del bloque.
Busca además el instante de pitch máximo de la base en [0, Tsim] y escribe los CSV en otra carpeta.

Uso: python oleaje_caso.py --hs 15.49 --tp 12 --tsim 30 --salida datos_15g
"""
import argparse
import os

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
N, M, G, S = 100, 50, 9.81, 10


def sintetizar(hs, tp):
    fp = 1.0 / tp
    df = 4 * fp / N
    f = np.arange(1, N + 1) * df
    omega = 2 * np.pi * f
    d_theta = 2 * np.pi / M
    theta = np.arange(1, M + 1) * d_theta
    k = omega ** 2 / G
    a_pm = (5 / 16) * hs ** 2 * fp ** 4
    s_f = (a_pm / f ** 5) * np.exp(-1.25 * (fp ** 4 / f ** 4))
    d = (2 / np.pi) * np.cos(theta / 2) ** (2 * S)
    d[(theta < -np.pi / 2) | (theta > np.pi / 2)] = 0          # el recorte direccional del bloque
    amp = np.sqrt(2 * np.outer(s_f, d) * df * d_theta)
    return amp, omega, k, theta


def pose(amp, fase, omega, kx, ky, t):
    arg = fase - omega[:, None] * t
    heave = np.sum(amp * np.cos(arg))
    pitch = np.arctan(np.sum(amp * kx * np.sin(arg)))
    roll = np.arctan(np.sum(amp * ky * np.sin(arg)))
    return heave, pitch, roll


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hs", type=float, required=True)
    ap.add_argument("--tp", type=float, required=True)
    ap.add_argument("--tsim", type=float, default=30.0)
    ap.add_argument("--salida", required=True)
    a = ap.parse_args()

    fase = np.loadtxt(os.path.join(AQUI, "datos", "oleaje_fase.csv"), delimiter=",")
    amp, omega, k, theta = sintetizar(a.hs, a.tp)
    kx, ky = np.outer(k, np.cos(theta)), np.outer(k, np.sin(theta))

    # Comprobación: con Hs = 2, Tp = 10 debe reproducir las amplitudes exportadas por MATLAB
    ref = np.loadtxt(os.path.join(AQUI, "datos", "oleaje_amplitud.csv"), delimiter=",")
    amp_ref, *_ = sintetizar(2.0, 10.0)
    print(f"Fórmulas contra MATLAB (Hs = 2, Tp = 10): error máx de amplitud {np.abs(amp_ref - ref).max():.2e} m")

    ts = np.arange(0.0, a.tsim + 1e-9, 0.05)
    poses = np.array([pose(amp, fase, omega, kx, ky, t) for t in ts])
    i = int(np.argmax(np.abs(poses[:, 1])))
    t_max = ts[i]
    h, p, r = poses[i]
    hs_real = 4 * np.sqrt(np.sum(amp ** 2) / 2)
    print(f"Hs de entrada {a.hs} m, Tp {a.tp} s -> Hs real de la superficie {hs_real:.2f} m, "
          f"longitud de onda pico {2 * np.pi * G / (2 * np.pi / a.tp) ** 2:.0f} m")
    print(f"Pitch máx de la base en [0, {a.tsim}] s: {np.degrees(p):.2f}° en t = {t_max:.2f} s "
          f"(roll {np.degrees(r):.2f}°, heave {h:.2f} m)")

    dst = os.path.join(AQUI, a.salida)
    os.makedirs(dst, exist_ok=True)
    np.savetxt(os.path.join(dst, "oleaje_amplitud.csv"), amp, delimiter=",")
    np.savetxt(os.path.join(dst, "oleaje_fase.csv"), fase, delimiter=",")
    np.savetxt(os.path.join(dst, "oleaje_omega_k.csv"), np.column_stack([omega, k]), delimiter=",")
    np.savetxt(os.path.join(dst, "oleaje_theta.csv"), theta, delimiter=",")
    np.savetxt(os.path.join(dst, "oleaje_t0_heave_pitch_roll.csv"), [[h, p, r]], delimiter=",")
    with open(os.path.join(dst, "caso.txt"), "w", encoding="utf-8") as fh:
        fh.write(f"Hs_entrada={a.hs}\nTp={a.tp}\nt={t_max:.2f}\nHs_real={hs_real:.3f}\n"
                 f"pitch_deg={np.degrees(p):.3f}\nroll_deg={np.degrees(r):.3f}\nheave_m={h:.3f}\n")
    print(f"Escrito en {dst} (oleaje_t0_heave_pitch_roll.csv guarda la pose en t = {t_max:.2f} s)")


if __name__ == "__main__":
    main()
