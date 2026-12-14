"""
Hidrostática del flotador de MARLUP: volumen desplazado y centro de carena con la malla real.

El flotador (CAD/Flotador MARLUP.STL: hexágono de r = 1.5 m y 0.89 m de alto, cara superior en y = 0, en mm)
cuelga del marco de la base con su cara superior en el fondo de las vigas (MARLUP_hydr_params.m).

Volumen sumergido bajo un plano de agua (punto p0, normal n hacia arriba): cada triángulo de la malla
cerrada se recorta contra el semiespacio bajo el plano y se suma el volumen con signo del tetraedro
(r, a, b, c), con r = p0. Por el teorema de la divergencia la tapa de la línea de flotación (plana y que
contiene a r) no aporta, así que basta con la parte sumergida de la superficie. El centro de carena es
la suma de los centroides de los tetraedros, pesados por su volumen.
"""

import numpy as np

import cad_marlup

RHO_AGUA = 1025.0
G = 9.81


def simplificar(tri, paso):
    """Agrupa vértices en una grilla de `paso` m y elimina triángulos degenerados.

    La malla sigue cerrada (cada arista conserva su pareja), así que el volumen por divergencia es válido.
    """
    v = tri.reshape(-1, 3)
    clave = np.round(v / paso).astype(np.int64)
    _, inv = np.unique(clave, axis=0, return_inverse=True)
    inv = inv.ravel()
    suma = np.zeros((inv.max() + 1, 3))
    np.add.at(suma, inv, v)
    rep = suma / np.bincount(inv)[:, None]
    idx = inv.reshape(-1, 3)
    ok = (idx[:, 0] != idx[:, 1]) & (idx[:, 1] != idx[:, 2]) & (idx[:, 2] != idx[:, 0])
    return rep[idx[ok]]


class Flotador:
    def __init__(self, ruta_stl, paso=0.02):
        """Triángulos (n, 3, 3) en el marco de la base: metros, Z arriba, cara superior en z = 0."""
        tri = cad_marlup.leer_stl(ruta_stl).reshape(-1, 3, 3)
        self.n_original = len(tri)
        self.volumen_exacto = volumen(tri)
        self.tri = simplificar(tri, paso) if paso else tri
        self.volumen_total = volumen(self.tri)

    def sumergido(self, R, o, p0, n):
        """(V, centro de carena) del flotador en la pose (R, o) bajo el plano (p0, n). Todo en el mundo."""
        t = self.tri @ R.T + o
        return recortar(t, p0, n)


def volumen(tri):
    return float(np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum() / 6)


def _tetra(r, a, b, c):
    """Volumen con signo y momento (V * centroide) de los tetraedros (r, a, b, c)."""
    vol = np.einsum("ij,ij->i", a - r, np.cross(b - r, c - r)) / 6
    return vol.sum(), (vol[:, None] * (r + a + b + c) / 4).sum(0)


def recortar(t, p0, n):
    s = (t - p0) @ n                       # distancia con signo de cada vértice (negativa = sumergido)
    bajo = s < 0
    nb = bajo.sum(1)
    r = np.asarray(p0, float)
    V, M = 0.0, np.zeros(3)

    todos = t[nb == 3]
    if len(todos):
        v, m = _tetra(r, todos[:, 0], todos[:, 1], todos[:, 2])
        V, M = V + v, M + m

    for caso in (1, 2):
        sel = nb == caso
        if not sel.any():
            continue
        tt, ss, bb = t[sel], s[sel], bajo[sel]
        # vértice "distinto": el único sumergido (caso 1) o el único emergido (caso 2); rotación cíclica
        # para dejarlo primero sin cambiar la orientación del triángulo
        k = np.argmax(bb if caso == 1 else ~bb, axis=1)
        orden = (k[:, None] + np.arange(3)) % 3
        fila = np.arange(len(tt))[:, None]
        tt, ss = tt[fila, orden], ss[fila, orden]
        a, b, c = tt[:, 0], tt[:, 1], tt[:, 2]
        sa, sb, sc = ss[:, 0:1], ss[:, 1:2], ss[:, 2:3]
        ab = a + (b - a) * (sa / (sa - sb))   # cortes de las aristas que cruzan el plano
        ac = a + (c - a) * (sa / (sa - sc))
        if caso == 1:                         # a sumergido: triángulo (a, ab, ac)
            v, m = _tetra(r, a, ab, ac)
        else:                                 # a emergido: cuadrilátero (ab, b, c, ac)
            v1, m1 = _tetra(r, ab, b, c)
            v2, m2 = _tetra(r, ab, c, ac)
            v, m = v1 + v2, m1 + m2
        V, M = V + v, M + m
    return V, (M / V if V > 1e-12 else r.copy())


def curva(fl, calados):
    """Volumen sumergido con el flotador horizontal para varios calados (profundidad de la quilla)."""
    zq = fl.tri[..., 2].min()
    return [fl.sumergido(np.eye(3), np.array([0, 0, -zq - d]), np.zeros(3), np.array([0, 0, 1.0]))[0]
            for d in calados]


if __name__ == "__main__":
    import sys
    import time

    ruta = sys.argv[1]
    for paso in (0, 0.01, 0.02, 0.04):
        fl = Flotador(ruta, paso)
        t0 = time.perf_counter()
        for _ in range(20):
            V, cb = fl.sumergido(np.eye(3), np.array([0, 0, 0.5]), np.zeros(3), np.array([0, 0.05, 1.0]) / np.hypot(0.05, 1))
        dt = (time.perf_counter() - t0) / 20
        print(f"paso {paso * 100:3.0f} cm: {len(fl.tri):6d} triángulos, V total = {fl.volumen_total:.4f} m³ "
              f"(exacto {fl.volumen_exacto:.4f}), V(calado 0.5 m, 2.9°) = {V:.4f} m³, cb = {cb.round(3)}, {dt * 1e3:.1f} ms")
    fl = Flotador(ruta, 0.02)
    cal = np.linspace(0, 0.889, 13)
    for d, v in zip(cal, curva(fl, cal)):
        print(f"  calado {d:.3f} m: V = {v:.4f} m³  -> masa que flota = {RHO_AGUA * v:7.1f} kg")
