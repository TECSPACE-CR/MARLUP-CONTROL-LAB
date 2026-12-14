"""
Superficie del mar para visualizar el oleaje: malla de N x N con sombreado suave (normales interpoladas).

Elegida en la comparación de opciones (hoja_opciones_olas.png): a 64 x 64 se ve casi igual que un hfield de
256 x 256 y cuesta ~20 ms por cuadro (frente a ~250 ms), porque MuJoCo interpola la iluminación entre
vértices y el hfield se dibuja facetado.

La malla se inyecta en el XML solo al simular (los marlup_*.xml del repo conservan la lámina plana) y se
mueve con la base: el cuerpo mocap `agua` va al (x, y) de la base y los vértices se recalculan con η(x, y, t)
antes de cada cuadro. Es solo visual: el empuje sigue saliendo de la malla del flotador (mar_marlup.py).
"""

import mujoco
import numpy as np

N_DEF = 64          # vértices por lado
L_DEF = 80.0        # medio lado de la ventana [m] (160 m: entra una ola completa de Tp = 8 s)

LAMINA = '<geom name="agua" type="box" size="25 25 0.002" material="agua"/>'


def insertar(xml, n=N_DEF, lado=L_DEF):
    """Cambia la lámina del XML por una malla plana de n x n vértices (se deforma luego en cada cuadro)."""
    if LAMINA not in xml:
        raise ValueError("el XML no tiene la lámina de agua esperada")
    x = np.linspace(-lado, lado, n)
    X, Y = np.meshgrid(x, x)
    # leve ondulación inicial para que la inercia de la malla (que MuJoCo usa para su marco) no sea degenerada
    Z = 1e-3 * np.sin(X / 7.0) * np.cos(Y / 5.0)
    vert = " ".join(f"{a:.3f} {b:.3f} {c:.4f}" for a, b, c in zip(X.ravel(), Y.ravel(), Z.ravel()))
    i = np.arange(n * n).reshape(n, n)
    a, b, c, d = i[:-1, :-1], i[:-1, 1:], i[1:, :-1], i[1:, 1:]
    caras = np.concatenate([np.stack([a, b, d], -1).reshape(-1, 3), np.stack([a, d, c], -1).reshape(-1, 3)])
    malla = (f'    <mesh name="mar" vertex="{vert}" face="{" ".join(map(str, caras.ravel()))}" '
             f'smoothnormal="true" inertia="shell"/>\n  </asset>')
    xml = xml.replace("  </asset>", malla, 1)
    return xml.replace(LAMINA, '<geom name="agua" type="mesh" mesh="mar" material="agua"/>')


class Superficie:
    def __init__(self, m, ola, n=N_DEF, lado=L_DEF, exagerar=1.0):
        self.m, self.ola, self.n, self.lado, self.exag = m, ola, n, lado, exagerar
        self.mid = m.mesh("mar").id
        self.va, self.nv = m.mesh_vertadr[self.mid], m.mesh_vertnum[self.mid]
        self.na = m.mesh_normaladr[self.mid]
        if self.nv != n * n or m.mesh_normalnum[self.mid] != n * n:
            raise RuntimeError("MuJoCo reordenó la malla del agua: no se puede actualizar en su lugar")
        R = np.zeros(9)
        mujoco.mju_quat2Mat(R, m.mesh_quat[self.mid])
        self.R, self.p = R.reshape(3, 3), m.mesh_pos[self.mid].copy()   # marco interno de la malla compilada
        self.x = np.linspace(-lado, lado, n)
        self.X, self.Y = np.meshgrid(self.x, self.x)
        self.mocap = m.body_mocapid[m.body("agua").id]
        o = ola
        self._k = (o.k[:, None, None], o.cx[:, None, None], o.cy[:, None, None], o.w[:, None, None], o.fase[:, None, None])

    def actualizar(self, d):
        """Recalcula la superficie alrededor de la base en d.time y la escribe en el modelo (sin subirla)."""
        o = d.xpos[self.m.body("base").id]
        dx = self.x[1] - self.x[0]                # la ventana salta de a una celda: los vértices no se deslizan
        cx, cy = round(float(o[0]) / dx) * dx, round(float(o[1]) / dx) * dx
        ola, t = self.ola, d.time
        g = min(1.0, t / ola.rampa) if ola.rampa > 0 else 1.0
        k, ux, uy, w, fase = self._k
        arg = k * ((self.X + cx) * ux + (self.Y + cy) * uy) - w * t + fase
        eta = self.exag * g * np.einsum("k,kij->ij", ola.a, np.cos(arg))
        P = np.column_stack([self.X.ravel(), self.Y.ravel(), eta.ravel()])
        self.m.mesh_vert[self.va:self.va + self.nv] = (P - self.p) @ self.R
        gy, gx = np.gradient(eta, self.x, self.x)
        nrm = np.column_stack([-gx.ravel(), -gy.ravel(), np.ones(self.nv)])
        nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
        self.m.mesh_normal[self.na:self.na + self.nv] = nrm @ self.R
        d.mocap_pos[self.mocap] = (cx, cy, 0.0)
        d.mocap_quat[self.mocap] = (1.0, 0.0, 0.0, 0.0)
        mujoco.mj_kinematics(self.m, d)          # para que el render use la posición nueva de la malla

    def subir(self, ctx):
        """Sube la malla a un contexto de render (mujoco.Renderer._mjr_context)."""
        mujoco.mjr_uploadMesh(self.m, ctx, self.mid)
