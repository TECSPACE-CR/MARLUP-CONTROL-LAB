"""
Superficie del mar para visualizar el oleaje: malla de N x N con sombreado suave (normales interpoladas).

Elegida en la comparación de opciones (hoja_opciones_olas.png): a 64 x 64 se ve casi igual que un hfield de
256 x 256 y cuesta ~20 ms por cuadro (frente a ~250 ms), porque MuJoCo interpola la iluminación entre
vértices y el hfield se dibuja facetado.

La malla se inyecta en el XML solo al simular (los marlup_*.xml del repo conservan la lámina plana) y se
mueve con la base: el cuerpo mocap `agua` va al (x, y) de la base y los vértices se recalculan con η(x, y, t)
antes de cada cuadro. Es solo visual: el empuje sigue saliendo de la malla del flotador (mar_marlup.py).

Estilos (hoja_estilos_mar.png): "pendiente" (colormap magma de la pendiente local de la ola real, 0 a PEND_MAX
grados) o "liso" (azul uniforme). Encima van curvas de nivel cada PASO_CURVAS m de la ola real, de dos formas
(diagnostico_curvas_nivel.png):
  - "textura": pintadas en la textura del mar. Baratas, pero tienen ancho fijo en metros: de cerca se ven
    gruesas y borrosas y de lejos se cortan (variante A del diagnóstico).
  - "lineas": líneas 3D que traza la GPU (marching squares sobre η), de 2 px nítidos a cualquier distancia
    (variante D). Cuestan más, sobre todo por armar los segmentos en Python.
  - "auto" elige "lineas" si OpenGL reporta una GPU dedicada y "textura" si es integrada.
"""

import mujoco
import numpy as np
from scipy.ndimage import zoom

N_DEF = 64          # vértices por lado
L_DEF = 80.0        # medio lado de la ventana [m] (160 m: entra una ola completa de Tp = 8 s)

PEND_MAX = 6.0      # pendiente [°] que satura el colormap
PASO_CURVAS = 0.25  # separación de las curvas de nivel [m]
ETA_MAX = 1.0       # |η| [m] que satura los colormaps de altura
AZUL = (0.08, 0.32, 0.5)
# estilo -> (qué colorea, color de las curvas, opacidad de las curvas); números de hoja_estilos_mar.png
ESTILOS = {
    "deep": ("altura", (0.05, 0.08, 0.15), 0.7),        # 6: azul profundo -> celeste -> blanco
    "bandas": ("altura", (0.10, 0.10, 0.20), 0.6),      # 7: bandas de PASO_CURVAS m en celestes, estilo carta
    "pendiente": ("pendiente", (0.35, 0.92, 1.0), 0.85),  # 9: magma de la pendiente local
    "liso": (None, (1.0, 1.0, 1.0), 0.85),              # 5: azul uniforme
}
CURVAS = ("auto", "textura", "lineas", "no")

N_ETA_CURVAS = 128  # grilla en la que se evalúa η para las curvas
TEX_CURVAS = 512    # textura cuando las curvas van pintadas en ella (31 cm/px)
TEX_SOLO_COLOR = 128
BORDE = 15.0        # en los últimos BORDE m de la malla la ola se atenúa a 0 y se une al mar exterior
R_LEJOS = 3000.0    # radio del mar exterior plano [m]: llega hasta el horizonte
DEDICADAS = ("NVIDIA", "GEFORCE", "QUADRO", "RTX", "RADEON RX", "RADEON PRO", "INTEL(R) ARC", "INTEL ARC")


def lut(estilo):
    """Tabla de 256 colores (uint8) del estilo, o None si es liso."""
    from matplotlib import colormaps
    from matplotlib.colors import LinearSegmentedColormap
    v = np.linspace(0, 1, 256)
    if estilo == "pendiente":
        c = colormaps["magma"](v)
    elif estilo == "deep":
        c = LinearSegmentedColormap.from_list("deep", ["#0b1d3a", "#123f6e", "#1d6fa3", "#3fa7c8", "#a9e3e8", "#f4fbfb"])(v)
    elif estilo == "bandas":
        n = round(2 * ETA_MAX / PASO_CURVAS)               # una banda por intervalo entre curvas
        c = colormaps["Blues_r"](np.minimum(np.floor(v * n), n - 1) / (n - 1) * 0.8 + 0.1)
    else:
        return None
    return (c[:, :3] * 255).astype(np.uint8)


def gpu():
    """(nombre de la GPU según OpenGL, True si es dedicada). Crea un contexto de render mínimo para preguntar."""
    try:
        from OpenGL import GL
        m = mujoco.MjModel.from_xml_string('<mujoco><worldbody><geom size="1"/></worldbody></mujoco>')
        with mujoco.Renderer(m, 16, 16) as r:
            r.render()
            nombre = GL.glGetString(GL.GL_RENDERER).decode()
    except (ImportError, OSError, RuntimeError, AttributeError):   # sin PyOpenGL o sin contexto: se asume integrada
        return "desconocida", False
    return nombre, any(k in nombre.upper() for k in DEDICADAS)


def resolver_curvas(modo):
    """Convierte "auto" en "lineas" o "textura" según la GPU."""
    if modo != "auto":
        return modo, None
    nombre, dedicada = gpu()
    return ("lineas" if dedicada else "textura"), nombre


LAMINA = '<geom name="agua" type="box" size="25 25 0.002" material="agua"/>'

# --- Cielo de atardecer -------------------------------------------------------------------------------
# dirección del sol [°]: 55° a un lado del eje de las cámaras (azimut 135°, fovy 45° en 16:9 = ±36° en
# horizontal), así el disco queda fuera de plano y solo entra su resplandor por el borde derecho
SOL_AZ, SOL_EL = 190.0, 3.0
# elevación [°] -> color: noche arriba, violeta, rosa y naranja hacia el horizonte
PARADAS = ((-90, "#0b1d3a"), (-2, "#1a2f55"), (0, "#ffb36b"), (3, "#ff9256"), (9, "#ec6f6a"),
           (18, "#b4588a"), (32, "#6a4a92"), (55, "#2b3570"), (90, "#121a3c"))
CIELO_ORIG = ('<texture name="cielo" type="skybox" builtin="gradient" rgb1="0.55 0.7 0.9" rgb2="0.1 0.15 0.25" '
              'width="256" height="256"/>')


def _hex(c):
    return np.array([int(c[i:i + 2], 16) for i in (1, 3, 5)], float) / 255


def cielo_atardecer(ruta, n=256):
    """Escribe un skybox en cruz (gridlayout .U..LFRB.D..) con el degradado de atardecer y el sol."""
    from PIL import Image
    el_p = np.array([e for e, _ in PARADAS], float)
    col_p = np.array([_hex(c) for _, c in PARADAS])
    s = (np.arange(n) + 0.5) / n * 2 - 1
    u, v = np.meshgrid(s, s)                       # u: izquierda -> derecha, v: arriba -> abajo
    o = np.ones_like(u)
    caras = {                                       # dirección (x, y, z) de cada píxel; z arriba
        "F": (o, -u, -v), "R": (-u, -o, -v), "B": (-o, u, -v), "L": (u, o, -v),
        "U": (v, -u, o), "D": (-v, -u, -o),
    }
    sol = np.array([np.cos(np.radians(SOL_EL)) * np.cos(np.radians(SOL_AZ)),
                    np.cos(np.radians(SOL_EL)) * np.sin(np.radians(SOL_AZ)), np.sin(np.radians(SOL_EL))])
    img = np.zeros((3 * n, 4 * n, 3))
    pos = {"U": (0, 1), "L": (1, 0), "F": (1, 1), "R": (1, 2), "B": (1, 3), "D": (2, 1)}
    for k, (x, y, z) in caras.items():
        d = np.stack([x, y, z], -1)
        d /= np.linalg.norm(d, axis=-1, keepdims=True)
        el = np.degrees(np.arcsin(d[..., 2]))
        c = np.stack([np.interp(el, el_p, col_p[:, i]) for i in range(3)], -1)
        ang = np.degrees(np.arccos(np.clip(d @ sol, -1, 1)))
        arriba = np.clip(el / 40 + 1, 0, 1)[..., None]        # el resplandor no baja al mar
        c += arriba * (np.exp(-(ang / 22) ** 2)[..., None] * np.array([0.45, 0.25, 0.05])
                       + np.exp(-(ang / 4) ** 2)[..., None] * np.array([0.5, 0.4, 0.2]))
        c = np.where((ang < 1.6)[..., None], np.array([1.0, 0.93, 0.75]), c)   # disco del sol
        f, cc = pos[k]
        img[f * n:(f + 1) * n, cc * n:(cc + 1) * n] = c
    Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).save(ruta)
    return ruta


def poner_cielo(xml):
    """Cambia el cielo gris azulado del XML por el atardecer (y tiñe la bruma del horizonte)."""
    import tempfile
    from pathlib import Path
    if CIELO_ORIG not in xml:
        raise ValueError("el XML no tiene el cielo esperado")
    ruta = cielo_atardecer(Path(tempfile.gettempdir()) / "marlup_cielo_atardecer.png")
    xml = xml.replace(CIELO_ORIG, f'<texture name="cielo" type="skybox" file="{ruta.as_posix()}" '
                                  'gridsize="3 4" gridlayout=".U..LFRB.D.."/>')
    return xml.replace("  </visual>", '    <rgba haze="1 0.7 0.45 1"/>\n  </visual>', 1)


def insertar(xml, n=N_DEF, lado=L_DEF, estilo="pendiente", curvas="textura"):
    """Cambia la lámina del XML por una malla plana de n x n vértices (se deforma luego en cada cuadro).
    `curvas` ya resuelto: "textura", "lineas" o "no"."""
    if estilo not in ESTILOS:
        raise ValueError(f"estilo de mar desconocido: {estilo}")
    if curvas not in CURVAS[1:]:
        raise ValueError(f"modo de curvas sin resolver o desconocido: {curvas}")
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
    tex = ""
    nt = TEX_CURVAS if curvas == "textura" else TEX_SOLO_COLOR if estilo != "liso" else 0
    if nt:
        # el vértice j cae en el centro del téxel j * (nt - 1) / (n - 1): así lo deja zoom() al ampliar
        u = (np.arange(n) * (nt - 1) / (n - 1) + 0.5) / nt
        U, V = np.meshgrid(u, u)
        tc = " ".join(f"{a:.5f} {b:.5f}" for a, b in zip(U.ravel(), V.ravel()))
        tex = f'texcoord="{tc}" '
        viejo = '<material name="agua" rgba="0.08 0.32 0.5 0.92" specular="0.7" shininess="0.85"/>'
        if viejo not in xml:
            raise ValueError("el XML no tiene el material de agua esperado")
        xml = xml.replace(viejo, f'<texture name="mar" type="2d" builtin="flat" rgb1="0 0 0" width="{nt}" height="{nt}"/>\n'
                                 '    <material name="agua" texture="mar" rgba="1 1 1 1" specular="0.15" shininess="0.3"/>')
    malla = (f'    <mesh name="mar" vertex="{vert}" face="{" ".join(map(str, caras.ravel()))}" '
             f'{tex}smoothnormal="true" inertia="shell"/>\n  </asset>')
    xml = xml.replace("  </asset>", malla, 1)
    # mar exterior: cuatro losas planas alrededor de la malla, del color del mar en reposo (Superficie lo fija)
    h, R = lado, R_LEJOS
    losas = "".join(
        f'\n      <geom name="agua_lejos{k}" type="box" pos="{px} {py} -0.01" size="{sx} {sy} 0.01" mass="1" material="lejos"/>'
        for k, (px, py, sx, sy) in enumerate((((h + R) / 2, 0, (R - h) / 2, h), (-(h + R) / 2, 0, (R - h) / 2, h),
                                              (0, (h + R) / 2, R, (R - h) / 2), (0, -(h + R) / 2, R, (R - h) / 2))))
    xml = xml.replace("  </asset>", '    <material name="lejos" rgba="0.08 0.32 0.5 1" specular="0.15" shininess="0.3"/>\n'
                                    "  </asset>", 1)
    # el mar exterior agranda la escena: se fija la escala para que los planos de recorte no corten de cerca
    xml = xml.replace("  <visual>", '  <statistic extent="12" center="0 0 1"/>\n  <visual>', 1)
    xml = xml.replace("  </visual>", '    <map znear="0.004" zfar="300"/>\n  </visual>', 1)
    return xml.replace(LAMINA, '<geom name="agua" type="mesh" mesh="mar" material="agua"/>' + losas)


class Superficie:
    def __init__(self, m, ola, n=N_DEF, lado=L_DEF, exagerar=1.0, estilo="pendiente", curvas="textura"):
        self.m, self.ola, self.n, self.lado, self.exag = m, ola, n, lado, exagerar
        self.estilo, self.curvas = estilo, curvas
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
        self.xc = np.linspace(-lado, lado, N_ETA_CURVAS)
        self.Xc, self.Yc = np.meshgrid(self.xc, self.xc)
        self.mocap = m.body_mocapid[m.body("agua").id]
        self.base = m.body("base").id
        o = ola
        self._k = (o.k[:, None, None], o.cx[:, None, None], o.cy[:, None, None], o.w[:, None, None], o.fase[:, None, None])
        self.tid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_TEXTURE, "mar")
        self.lut = lut(estilo)
        self.que, self.color_curvas, self.alfa_curvas = ESTILOS[estilo]
        if self.tid >= 0:
            self.nt = m.tex_width[self.tid]
            self.ta, self.tn = m.tex_adr[self.tid], self.nt * self.nt * m.tex_nchannel[self.tid]
        self.segmentos = np.zeros((0, 2, 3))   # curvas 3D del último cuadro (modo "lineas")
        self.taper = self._atenuacion(self.x)
        self.taper_c = self._atenuacion(self.xc)
        # color del mar exterior = color del estilo con la ola en reposo (η = 0, pendiente 0)
        if self.lut is None:
            c = np.array(AZUL)
        else:
            c = self.lut[0 if self.que == "pendiente" else 128] / 255
        m.mat_rgba[m.material("lejos").id][:3] = c

    def _atenuacion(self, x):
        """Ventana (n, n): 1 en el interior y coseno a 0 en los últimos BORDE m de cada lado."""
        r = np.clip((self.lado - np.abs(x)) / BORDE, 0, 1)
        w = 0.5 - 0.5 * np.cos(np.pi * r)
        return np.outer(w, w)

    def _eta(self, X, Y, cx, cy, t):
        k, ux, uy, w, fase = self._k
        return np.einsum("k,kij->ij", self.ola.a, np.cos(k * ((X + cx) * ux + (Y + cy) * uy) - w * t + fase))

    def actualizar(self, d):
        """Recalcula la superficie alrededor de la base en d.time y la escribe en el modelo (sin subirla)."""
        o = d.xpos[self.base]
        dx = self.x[1] - self.x[0]                # la ventana salta de a una celda: los vértices no se deslizan
        cx, cy = round(float(o[0]) / dx) * dx, round(float(o[1]) / dx) * dx
        ola, t = self.ola, d.time
        g = min(1.0, t / ola.rampa) if ola.rampa > 0 else 1.0
        eta = g * self.taper * self._eta(self.X, self.Y, cx, cy, t)    # ola real, atenuada en el borde
        P = np.column_stack([self.X.ravel(), self.Y.ravel(), self.exag * eta.ravel()])
        self.m.mesh_vert[self.va:self.va + self.nv] = (P - self.p) @ self.R
        gy, gx = np.gradient(eta, self.x, self.x)
        nrm = np.column_stack([-self.exag * gx.ravel(), -self.exag * gy.ravel(), np.ones(self.nv)])
        nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
        self.m.mesh_normal[self.na:self.na + self.nv] = nrm @ self.R

        eta_c = g * self.taper_c * self._eta(self.Xc, self.Yc, cx, cy, t) if self.curvas != "no" else None
        if self.tid >= 0:
            nt = self.nt
            if self.que is not None:
                if self.que == "pendiente":
                    v = zoom(np.degrees(np.arctan(np.hypot(gx, gy))), nt / self.n, order=3) / PEND_MAX
                else:
                    v = (zoom(eta, nt / self.n, order=3) + ETA_MAX) / (2 * ETA_MAX)
                col = self.lut[np.clip(v * 255, 0, 255).astype(np.uint8)].astype(np.float32) / 255
            else:
                col = np.broadcast_to(np.array(AZUL, np.float32), (nt, nt, 3))
            if self.curvas == "textura":
                f = zoom(eta_c, nt / N_ETA_CURVAS, order=3) / PASO_CURVAS
                fy, fx = np.gradient(f)
                lin = np.clip(1 - np.abs(f - np.round(f)) / (np.hypot(fx, fy) + 1e-9) / 1.2, 0, 1)[..., None]
                a = self.alfa_curvas
                col = col * (1 - a * lin) + np.array(self.color_curvas, np.float32) * a * lin
            self.m.tex_data[self.ta:self.ta + self.tn] = (np.clip(col, 0, 1) * 255).astype(np.uint8).ravel()
        if self.curvas == "lineas":
            self.segmentos = self._curvas_3d(eta_c, cx, cy)
        d.mocap_pos[self.mocap] = (cx, cy, 0.0)
        d.mocap_quat[self.mocap] = (1.0, 0.0, 0.0, 0.0)
        mujoco.mj_kinematics(self.m, d)          # para que el render use la posición nueva de la malla

    def _curvas_3d(self, eta_c, cx, cy):
        """Segmentos (k, 2, 3) de las curvas de nivel, un poco sobre la superficie dibujada."""
        import contourpy
        cg = contourpy.contour_generator(self.xc + cx, self.xc + cy, eta_c)
        lv = np.arange(np.ceil(eta_c.min() / PASO_CURVAS), np.floor(eta_c.max() / PASO_CURVAS) + 1) * PASO_CURVAS
        segs = []
        for v in lv:
            for ln in cg.lines(v):
                ln = ln[::2] if len(ln) > 4 else ln              # la mitad de los vértices: ~0.6 m entre puntos
                P = np.column_stack([ln, np.full(len(ln), self.exag * v + 0.05)])
                segs.append(np.stack([P[:-1], P[1:]], 1))
        return np.concatenate(segs) if segs else np.zeros((0, 2, 3))

    def dibujar_lineas(self, scn, ancho=2.0):
        """Agrega las curvas 3D a una escena (después de update_scene). Devuelve cuántos segmentos entraron."""
        if self.curvas != "lineas":
            return 0
        rgba = np.array((*self.color_curvas, 1.0), np.float32)
        n = min(len(self.segmentos), scn.maxgeom - scn.ngeom)
        z3, eye = np.zeros(3), np.eye(3).ravel()
        for a, b in self.segmentos[:n]:
            gg = scn.geoms[scn.ngeom]
            scn.ngeom += 1
            mujoco.mjv_initGeom(gg, mujoco.mjtGeom.mjGEOM_LINE, z3, z3, eye, rgba)
            mujoco.mjv_connector(gg, mujoco.mjtGeom.mjGEOM_LINE, ancho, a, b)
        return n

    def subir(self, ctx):
        """Sube la malla (y la textura) a un contexto de render (mujoco.Renderer._mjr_context)."""
        mujoco.mjr_uploadMesh(self.m, ctx, self.mid)
        if self.tid >= 0:
            mujoco.mjr_uploadTexture(self.m, ctx, self.tid)

    def subir_visor(self, visor):
        """Lo mismo para el visor interactivo (mujoco.viewer); las curvas 3D van en user_scn."""
        visor.update_mesh(self.mid)
        if self.tid >= 0:
            visor.update_texture(self.tid)
        if self.curvas == "lineas":
            visor.user_scn.ngeom = 0
            self.dibujar_lineas(visor.user_scn)
