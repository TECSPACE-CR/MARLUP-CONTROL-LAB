"""
Mar para la base flotante de MARLUP: oleaje irregular y fuerzas hidrodinámicas sobre el flotador.

Oleaje: espectro de Pierson-Moskowitz (Hs, Tp) en N componentes con dispersión direccional, fase
aleatoria y agua profunda (k = ω²/g). Con Tp = 8 s la longitud de onda es de ~100 m, mucho mayor que el
flotador (3 m), así que bajo él la superficie se toma como un plano local: altura η y pendiente ∇η en el
centro de la base.

Fuerzas sobre el cuerpo `base` (xfrc_applied, en su centro de masa):
  - empuje: ρ g V n, aplicado en el centro de carena; V es el volumen de la malla real bajo el plano
    local de la ola (hidro_marlup.py). Con la normal n del plano aparece también la componente
    horizontal de Froude-Krylov de onda larga.
  - amortiguamiento lineal (radiación + viscoso, supuesto): heave, roll y pitch con ζ = 0.15 respecto a la
    velocidad relativa al agua; los coeficientes salen de la rigidez hidrostática calculada con la malla.
  - amarre: resorte y amortiguador horizontales y en yaw con periodo de 30 s (sin él la base deriva).
No se modelan masa añadida, radiación dependiente de la frecuencia ni corrientes.
"""

import math

import mujoco
import numpy as np

from hidro_marlup import RHO_AGUA
from hidro_marlup import G as GRAV

ZETA = 0.15            # amortiguamiento relativo en heave, roll y pitch (supuesto)
T_AMARRE = 30.0        # [s] periodo horizontal y de yaw del amarre
EZ = np.array([0.0, 0.0, 1.0])


class Oleaje:
    def __init__(self, hs=2.0, tp=8.0, direccion=45.0, dispersion=30.0, n=24, semilla=1, rampa=10.0):
        rng = np.random.default_rng(semilla)
        wp = 2 * math.pi / tp
        w = np.linspace(0.6 * wp, 2.5 * wp, n)
        dw = w[1] - w[0]
        S = 5 / 16 * hs**2 * wp**4 / w**5 * np.exp(-1.25 * (wp / w) ** 4)
        self.a = np.sqrt(2 * S * dw)
        self.w, self.k = w, w**2 / GRAV
        beta = np.radians(direccion + rng.uniform(-dispersion, dispersion, n))
        self.cx, self.cy = np.cos(beta), np.sin(beta)
        self.fase = rng.uniform(0, 2 * math.pi, n)
        self.rampa = rampa
        self.hs, self.tp, self.direccion = hs, tp, direccion

    def plano(self, x, y, t):
        """η, ∂η/∂x, ∂η/∂y, ∂η/∂t, ∂²η/∂x∂t, ∂²η/∂y∂t en (x, y, t)."""
        g = min(1.0, t / self.rampa) if self.rampa > 0 else 1.0
        arg = self.k * (x * self.cx + y * self.cy) - self.w * t + self.fase
        c, s = np.cos(arg), np.sin(arg)
        a, k, w = g * self.a, self.k, self.w
        return ((a * c).sum(), -(a * k * self.cx * s).sum(), -(a * k * self.cy * s).sum(), (a * w * s).sum(),
                (a * k * w * self.cx * c).sum(), (a * k * w * self.cy * c).sum())


def rot_z_a(n):
    """Cuaternión que lleva e_z a la normal n."""
    v = np.cross(EZ, n)
    s, c = np.linalg.norm(v), float(EZ @ n)
    if s < 1e-12:
        return np.array([1.0, 0, 0, 0])
    ang = math.atan2(s, c)
    return np.concatenate([[math.cos(ang / 2)], math.sin(ang / 2) * v / s])


def rx(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


class Hidrodinamica:
    def __init__(self, m, d, flotador, ola):
        self.m, self.fl, self.ola = m, flotador, ola
        self.b = m.body("base").id
        self.agua = m.body_mocapid[m.body("agua").id]
        self.qb = m.jnt_qposadr[m.joint("base").id]
        self.vb = m.jnt_dofadr[m.joint("base").id]
        self.masa = float(m.body_subtreemass[0])
        self.V, self.cb, self.eta = 0.0, np.zeros(3), 0.0
        self.mover_agua = True        # inclina la lámina con el plano local; False si se usa agua_marlup.Superficie
        self.equilibrio(d)
        self.rigideces(d)

    def _V(self, R, o):
        return self.fl.sumergido(R, o, np.zeros(3), EZ)

    def equilibrio(self, d):
        """Sube o baja base y mesa juntas hasta que el empuje en agua quieta iguale el peso total."""
        z0 = d.qpos[self.qb + 2]
        lo, hi = z0 - 1.5, z0 + 1.5
        for _ in range(50):
            z = (lo + hi) / 2
            V, _ = self._V(np.eye(3), np.array([0, 0, z]))
            lo, hi = (z, hi) if RHO_AGUA * V > self.masa else (lo, z)   # empuje > peso: subir
        dz = (lo + hi) / 2 - z0
        for j in range(self.m.njnt):
            if self.m.jnt_type[j] == mujoco.mjtJoint.mjJNT_FREE:
                d.qpos[self.m.jnt_qposadr[j] + 2] += dz
        mujoco.mj_forward(self.m, d)
        self.z_eq = d.qpos[self.qb + 2]
        self.calado = -(self.fl.tri[..., 2].min() + self.z_eq)
        self.V_eq = self._V(np.eye(3), np.array([0, 0, self.z_eq]))[0]

    def rigideces(self, d):
        """Rigidez hidrostática en heave y roll con la malla; GM; coeficientes de amortiguamiento y amarre."""
        m, o = self.m, d.xpos[self.b].copy()
        Gc = d.subtree_com[0].copy()
        h = 0.005
        Vp = self._V(np.eye(3), o + h * EZ)[0]
        Vm = self._V(np.eye(3), o - h * EZ)[0]
        self.k_z = RHO_AGUA * GRAV * (Vm - Vp) / (2 * h)
        self.A_wp = self.k_z / (RHO_AGUA * GRAV)
        dl = math.radians(1.0)
        Mx = []
        for s in (1, -1):        # escora de ±1° alrededor del centro de gravedad del conjunto
            R = rx(s * dl)
            V, cb = self._V(R, Gc + R @ (o - Gc))
            Mx.append(np.cross(cb - Gc, RHO_AGUA * GRAV * V * EZ)[0])
        self.k_r = -(Mx[0] - Mx[1]) / (2 * dl)
        self.GM = self.k_r / (RHO_AGUA * GRAV * self.V_eq)
        # inercias del conjunto alrededor de su centro de gravedad (pistones como si estuvieran trabados)
        I = np.zeros((3, 3))
        for i in range(1, m.nbody):
            if m.body_mocapid[i] >= 0:
                continue
            Ri = d.ximat[i].reshape(3, 3)
            r = d.xipos[i] - Gc
            I += Ri @ np.diag(m.body_inertia[i]) @ Ri.T + m.body_mass[i] * (r @ r * np.eye(3) - np.outer(r, r))
        self.I = I
        self.c_z = 2 * ZETA * math.sqrt(self.k_z * self.masa)
        self.c_r = 2 * ZETA * math.sqrt(max(self.k_r, 1.0) * I[0, 0])
        self.c_p = 2 * ZETA * math.sqrt(max(self.k_r, 1.0) * I[1, 1])
        wa = 2 * math.pi / T_AMARRE
        self.k_h, self.c_h = self.masa * wa**2, self.masa * wa
        self.k_yaw, self.c_yaw = I[2, 2] * wa**2, I[2, 2] * wa

    def aplicar(self, d):
        """Calcula y aplica las fuerzas del mar sobre la base; mueve la lámina de agua."""
        b = self.b
        o, R = d.xpos[b].copy(), d.xmat[b].reshape(3, 3)
        eta, ex, ey, et, ext, eyt = self.ola.plano(o[0], o[1], d.time)
        n = np.array([-ex, -ey, 1.0])
        n /= np.linalg.norm(n)
        p0 = np.array([o[0], o[1], eta])
        V, cb = self.fl.sumergido(R, o, p0, n)
        Fb = RHO_AGUA * GRAV * V * n

        v = d.qvel[self.vb:self.vb + 3]
        w = R @ d.qvel[self.vb + 3:self.vb + 6]
        psi = math.atan2(R[1, 0], R[0, 0])
        F = Fb + np.array([-self.c_h * v[0] - self.k_h * o[0],
                           -self.c_h * v[1] - self.k_h * o[1],
                           -self.c_z * (v[2] - et)])
        tau = np.cross(cb - d.xipos[b], Fb) + np.array([-self.c_r * (w[0] - eyt), -self.c_p * (w[1] + ext),
                                                         -self.c_yaw * w[2] - self.k_yaw * psi])
        d.xfrc_applied[b, :3], d.xfrc_applied[b, 3:] = F, tau
        if self.mover_agua:
            d.mocap_pos[self.agua] = p0
            d.mocap_quat[self.agua] = rot_z_a(n)
        self.V, self.cb, self.eta = V, cb, eta
        return V, eta

    def resumen(self):
        return (f"masa total {self.masa:.0f} kg | calado {self.calado:.3f} m (francobordo {self.z_eq:.3f} m) | "
                f"V = {self.V_eq:.3f} m³ de {self.fl.volumen_total:.3f} | A_flotación {self.A_wp:.2f} m² | "
                f"GM = {self.GM:+.3f} m | T_heave = {2 * math.pi * math.sqrt(self.masa / self.k_z):.2f} s, "
                + (f"T_roll = {2 * math.pi * math.sqrt(self.I[0, 0] / self.k_r):.2f} s" if self.k_r > 0
                   else "INESTABLE en roll (GM < 0): la plataforma vuelca"))
