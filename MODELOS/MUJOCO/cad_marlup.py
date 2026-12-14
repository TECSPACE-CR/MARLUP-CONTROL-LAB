"""
Lee las mallas reales de MARLUP (RENDER/cad/*.stl, exportadas de ably.SLDASM, un STL por cuerpo) y mide
el mecanismo: pivotes, carrera y la transformación de cada pieza a la pose nominal.

Mismas convenciones que RENDER/plataforma_cad.py: STL en mm con Y vertical -> metros con Z vertical, y el
origen en el centro de simetría de la base (centroide de las 3 horquillas inferiores) con z = 0 en la cara
inferior del bastidor. Las piezas se agrupan igual (base, inferior, superior, mesa) por pata.

Medido en el CAD (las patas se exportaron casi extendidas y con el ápice corrido +26/+132 mm):
  - pivotes inferiores (centro de las crucetas joint_block): r = 0.760 m en -30/90/210°, z = 0.28 m
  - pivotes superiores: r = 0.155 m alrededor de su centroide
  - camisa entre s = 0.17 y 0.74 m desde el pivote inferior; pistón en s = 0.17 + x
    -> largo entre pivotes L = L_min + x, con L_min = 0.995 m en las tres patas
Pose nominal: mesa centrada sobre la base, horizontal, a la altura que deja las patas en x = 0.23 m.
"""

import glob
import math
import os
import re
from dataclasses import dataclass, field

import numpy as np

S_CAMISA_INF = 0.17      # [m] fondo de la camisa medido desde el pivote inferior (= pistón con x = 0)
X0 = 0.23                # [m] media carrera


def leer_stl(ruta):
    """Vértices (3·n, 3) de un STL binario, en metros y con Z vertical."""
    with open(ruta, "rb") as fh:
        datos = fh.read()
    n = int(np.frombuffer(datos, "<u4", 1, 80)[0])
    if len(datos) != 84 + 50 * n:
        raise ValueError(f"{ruta}: no es un STL binario válido")
    tri = np.frombuffer(datos, np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), n, 84)
    v = tri["v"].reshape(-1, 3).astype(float) * 1e-3
    return v @ R_STL.T


# mm Y-arriba -> m Z-arriba: rotación de +90° alrededor de X  (x, y, z) -> (x, -z, y)
R_STL = np.array([[1.0, 0, 0], [0, 0, -1.0], [0, 1.0, 0]])


def tipo(nombre):
    """'marlup_ably_connecting_pipe_2_Cuerpo3.stl' -> 'connecting_pipe'."""
    return re.sub(r"_\d+_Cuerpo\d+$", "", os.path.basename(nombre)[len("marlup_ably_"):-4])


def rot_entre(a, b):
    """Rotación mínima que lleva el vector unitario a sobre b."""
    v, c = np.cross(a, b), float(a @ b)
    if np.linalg.norm(v) < 1e-12:
        return np.eye(3)
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k / (1 + c)


@dataclass
class Pieza:
    archivo: str
    tipo: str
    grupo: str           # base | inferior | superior | mesa
    pata: int            # 0..2, o -1 para base y mesa
    R: np.ndarray        # transformación STL (m, Z arriba, sin centrar) -> mundo en pose nominal: x' = R x + t
    t: np.ndarray


@dataclass
class GeometriaCAD:
    carpeta: str
    b: np.ndarray                 # (3, 3) pivotes inferiores, marco de la base
    p_mesa: np.ndarray            # (3, 3) pivotes superiores, marco de la mesa (origen en su centroide)
    z_mesa: float                 # altura nominal del marco de la mesa en el marco de la base
    l_min: np.ndarray             # (3,) largo entre pivotes con x = 0
    x_cad: np.ndarray             # (3,) carrera de cada pata en la pose exportada
    z_tope_apex: float            # cara superior del ápice (Triangular), marco de la mesa
    piezas: list = field(default_factory=list)

    @property
    def l_nom(self):
        return np.linalg.norm(self.p_mesa + [0, 0, self.z_mesa] - self.b, axis=1)


def _centro(v):
    return (v.min(0) + v.max(0)) / 2


def cargar(carpeta):
    archivos = sorted(glob.glob(os.path.join(carpeta, "*.stl")))
    if not archivos:
        raise FileNotFoundError(f"No hay STL del CAD en {carpeta}")
    V = {a: leer_stl(a) for a in archivos}
    T = {a: tipo(a) for a in archivos}

    # origen: centro de las 3 horquillas inferiores, z = 0 en la cara inferior de la base
    base = next(V[a] for a in archivos if T[a] == "base")
    zmin = base.min(0)[2]
    bajos = [_centro(V[a]) for a in archivos if T[a] == "rotate" and _centro(V[a])[2] - zmin < 0.30]
    if len(bajos) != 3:
        raise ValueError("no se encontraron las 3 horquillas inferiores")
    origen = np.mean(bajos, axis=0)
    origen[2] = zmin
    V = {a: v - origen for a, v in V.items()}
    C = {a: _centro(v) for a, v in V.items()}

    # ejes de las camisas (pipe1): dirección principal de sus vértices
    ejes = []
    for a in archivos:
        if T[a] == "pipe1":
            v = V[a]
            u = np.linalg.svd(v - v.mean(0), full_matrices=False)[2][0]
            ejes.append((v.mean(0), u if u[2] > 0 else -u))
    ejes.sort(key=lambda e: (math.degrees(math.atan2(e[0][1], e[0][0])) + 30) % 360)   # -30°, 90°, 210°

    # grupos (mismas reglas que RENDER/plataforma_cad._clasificar)
    grupo, pata = {}, {}
    for a in archivos:
        if T[a] == "base":
            grupo[a], pata[a] = "base", -1
            continue
        if T[a] == "Triangular":
            grupo[a], pata[a] = "mesa", -1
            continue
        dist = []
        for cen, u in ejes:
            d = C[a] - cen
            s = float(d @ u)
            dist.append((float(np.linalg.norm(d - s * u)), s))
        i = int(np.argmin([d for d, _ in dist]))
        s = dist[i][1]
        if T[a].startswith("bolt_M14") or (T[a] == "rotate" and s < -0.45):
            g = "base"
        elif T[a] == "rotate" and s > 0.5:
            g = "mesa"
        elif T[a] in ("connecting_pipe", "rotate2") or s > 0.5:
            g = "superior"
        else:
            g = "inferior"
        grupo[a], pata[a] = g, i

    # pivotes: centros de las crucetas (joint_block) de cada pata
    b_cad, p_cad = np.zeros((3, 3)), np.zeros((3, 3))
    for i in range(3):
        jb = sorted((a for a in archivos if T[a] == "joint_block" and pata[a] == i), key=lambda a: C[a][2])
        b_cad[i], p_cad[i] = C[jb[0]], C[jb[-1]]

    # carrera en la pose exportada: posición del pistón (connecting_pipe Cuerpo6) sobre el eje de la pata
    x_cad, l_min = np.zeros(3), np.zeros(3)
    for i in range(3):
        u = (p_cad[i] - b_cad[i]) / np.linalg.norm(p_cad[i] - b_cad[i])
        piston = next(a for a in archivos if T[a] == "connecting_pipe" and pata[a] == i and a.endswith("Cuerpo6.stl"))
        x_cad[i] = float(((V[piston] - b_cad[i]) @ u).min()) - S_CAMISA_INF
        l_min[i] = np.linalg.norm(p_cad[i] - b_cad[i]) - x_cad[i]

    # pose nominal: mesa horizontal centrada en (0, 0); altura tal que la carrera media sea X0
    c_sup = p_cad.mean(0)
    p_mesa = p_cad - c_sup
    lo, hi = 0.3, 3.0
    for _ in range(60):
        z = (lo + hi) / 2
        x = np.linalg.norm(p_mesa + [0, 0, z] - b_cad, axis=1) - l_min
        lo, hi = (z, hi) if x.mean() < X0 else (lo, z)
    z_mesa = (lo + hi) / 2
    desplaz_mesa = np.array([-c_sup[0], -c_sup[1], z_mesa - c_sup[2]])

    piezas = []
    for a in archivos:
        g, i = grupo[a], pata[a]
        R, t = np.eye(3), np.zeros(3)
        if g == "mesa":
            t = desplaz_mesa
        elif g in ("inferior", "superior"):
            b, p0 = b_cad[i], p_cad[i]
            p1 = p0 + desplaz_mesa
            q = rot_entre((p0 - b) / np.linalg.norm(p0 - b), (p1 - b) / np.linalg.norm(p1 - b))
            R = q
            t = (b - q @ b) if g == "inferior" else (p1 - q @ p0)
        # incluir el centrado del origen: x_nom = R (x_stl - origen) + t
        piezas.append(Pieza(a, T[a], g, i, R, t - R @ origen))

    apex = next(V[a] for a in archivos if T[a] == "Triangular")
    return GeometriaCAD(carpeta, b_cad, p_mesa, z_mesa, l_min, x_cad,
                        float(apex.max(0)[2] - c_sup[2]), piezas)


if __name__ == "__main__":
    import sys

    carpeta = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "..", "RENDER", "cad")
    G = cargar(carpeta)
    np.set_printoptions(precision=4, suppress=True)
    print(f"{len(G.piezas)} piezas | grupos:", {g: sum(p.grupo == g for p in G.piezas)
                                                for g in ("base", "inferior", "superior", "mesa")})
    print("b =", G.b, "\np (marco mesa) =", G.p_mesa)
    print("r_b =", np.hypot(*G.b[:, :2].T), " r_p =", np.hypot(*G.p_mesa[:, :2].T))
    print("L_min =", G.l_min, " x en la pose exportada =", G.x_cad)
    print(f"z_mesa nominal = {G.z_mesa:.4f} m (sobre la cara inferior de la base) | L_nom =", G.l_nom,
          "| x_nom =", G.l_nom - G.l_min)
