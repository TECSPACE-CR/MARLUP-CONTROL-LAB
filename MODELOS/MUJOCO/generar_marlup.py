"""
Genera el modelo MJCF de la plataforma de nivelación MARLUP para MuJoCo (>= 3.0).

Con las mallas reales (por defecto): las 54 piezas de RENDER/cad/*.stl (ably.SLDASM). La geometría del
mecanismo se mide en ellas (cad_marlup.py): pivotes inferiores a r = 0.760 m, superiores a r = 0.155 m,
L_min = 0.995 m entre crucetas con x = 0. Las masas e inercias las calcula MuJoCo desde las mallas
(acero 7850 kg/m³). Pose nominal: mesa horizontal y centrada con x = 0.23 m en las tres patas.
Sin mallas (--sin-mallas, o si no está RENDER/cad): primitivas y la geometría de marlup_ik
(R_B = 0.7608, R_T = 0.143, Z0 = 1.377 m).

Cadena de cada pata (--junta):
    rps: base --revoluta tangencial--> camisa --prismático x--> vástago --rótula--> mesa   (3-RPS)
    cad: base --cardán (t, n)--> camisa --x--> vástago --pasador tangencial--> mesa       (Simscape)
    upu: base --cardán (t, n)--> camisa --x--> vástago --cardán (n, t)--> mesa            (crucetas del CAD)
El pasador superior se cierra con dos `connect` separados a lo largo de t (= una bisagra).

Base (--base):
    flotante (por defecto): bastidor + flotador real (CAD/Flotador MARLUP.STL) como cuerpo libre de 6 GDL.
        El empuje por volumen desplazado bajo la ola lo calcula simular_marlup.py (hidro_marlup.py).
    impuesta: juntas heave z, pitch y, roll x (R_b = Ry(θ)·Rx(α), como la `Unión 4DOF` del Simscape)
        movidas por servos muy rígidos que imponen el movimiento.

Uso:
    python generar_marlup.py                    # marlup_rps.xml con las mallas de RENDER/cad
    python generar_marlup.py --junta upu        # marlup_upu.xml
    python generar_marlup.py --cad <carpeta>    # otra carpeta de STL
    python generar_marlup.py --sin-mallas       # primitivas (marlup_<junta>_simple.xml)
"""

import argparse
import math
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np

import cad_marlup

AQUI = Path(__file__).resolve().parent

# --- Geometría paramétrica (marlup_ik); solo para el modelo sin mallas -----------------------------
PHI_DEG = (-30.0, 90.0, 210.0)
R_BASE, R_TOP, Z0 = 0.7608, 0.143, 1.377
L0 = math.hypot(R_BASE - R_TOP, Z0)
H_BASE = 0.16                              # anclajes inferiores sobre la cara inferior del bastidor

# --- Cilindro (MARLUP_hydr_params.m) ---------------------------------------------------------------
D_PISTON, D_ROD, STROKE, X0 = 0.040, 0.028, 0.45, 0.23
A_PISTON = math.pi * D_PISTON**2 / 4
A_ANULAR = A_PISTON - math.pi * D_ROD**2 / 4
P_SUPPLY = 160e5
F_EXT, F_RET = A_PISTON * P_SUPPLY, A_ANULAR * P_SUPPLY   # 20.1 kN / 10.3 kN

# --- Masas ------------------------------------------------------------------------------------------
RHO_ACERO, RHO_ALUMINIO = 7850.0, 2700.0
M_CARGA = 60.0             # lanzadera sobre la mesa (3 x m_load de MARLUP_hydr_params.m), supuesto
PLATO_R, PLATO_E = 0.65, 0.049   # plato superior del Simscape ('PLATO SUPERIOR DEL ROBOT'), aluminio
# Macizo pesaría 176 kg a 1.5 m sobre la cubierta y deja la plataforma flotante con GM < 0 (vuelca).
# Supuesto: plato aligerado con la masa de una chapa de aluminio de 10 mm (36 kg). None = macizo.
M_PLATO = round(math.pi * PLATO_R**2 * 0.010 * RHO_ALUMINIO, 1)
M_SIMPLE = {"mesa": 60.0, "camisa": 8.0, "vastago": 2.0}  # modelo sin mallas
M_BASE = 2000.0            # base impuesta: con gravcomp solo importa que sea mucho mayor que el resto
M_FLOTADOR = 200.0         # [kg] casco del flotador (supuesto: no hay dato); deja el calado en ~0.6 m
M_BASTIDOR_SIMPLE = 200.0  # [kg] bastidor del modelo sin mallas (con mallas sale del acero: 206 kg)
TAPA_R, TAPA_E = 1.5, 0.049  # tapa superior del flotador: hexágono de r = 1.5 m y 49 mm (medido en la malla)
Z_BASE_INI = 0.3           # [m] francobordo inicial; simular_marlup.py lo corrige al equilibrio

# --- Servo de la válvula (simplificado: u en [-1, 1] -> velocidad u * V_MAX) -----------------------
V_MAX = 0.29               # m/s
TAU_VALV = 0.005           # s, retardo de primer orden de válvula + fluido
KV_HIDR = 5e4              # N/(m/s), "rigidez de velocidad" del aceite

PIN_HALF = 0.03            # semiancho del pasador superior: separación de los dos `connect`


@dataclass
class Geometria:
    """Mecanismo en el marco de la base (origen en la cara inferior del bastidor, centro de simetría)."""
    b: np.ndarray          # (3, 3) pivotes inferiores
    p_mesa: np.ndarray     # (3, 3) pivotes superiores en el marco de la mesa
    z_mesa: float          # altura nominal del marco de la mesa
    l_min: np.ndarray      # (3,) largo entre pivotes con x = 0
    cad: object = None     # cad_marlup.GeometriaCAD, o None para el modelo sin mallas

    @property
    def p_nom(self):
        return self.p_mesa + [0, 0, self.z_mesa]

    def marco(self, i):
        """Rotación de la pata i en la pose nominal: z = eje de la pata, x = tangencial, y = z × x."""
        z = self.p_nom[i] - self.b[i]
        z /= np.linalg.norm(z)
        phi = math.atan2(self.b[i][1], self.b[i][0])
        x = np.array([-math.sin(phi), math.cos(phi), 0.0])
        x -= (x @ z) * z
        x /= np.linalg.norm(x)
        return np.column_stack([x, np.cross(z, x), z])


def geometria_parametrica():
    ang = np.radians(PHI_DEG)
    b = np.column_stack([R_BASE * np.cos(ang), R_BASE * np.sin(ang), np.full(3, H_BASE)])
    p = np.column_stack([R_TOP * np.cos(ang), R_TOP * np.sin(ang), np.zeros(3)])
    return Geometria(b, p, H_BASE + Z0, np.full(3, L0 - X0))


def geometria_cad(carpeta):
    c = cad_marlup.cargar(carpeta)
    return Geometria(c.b, c.p_mesa, c.z_mesa, c.l_min, c)


def carpeta_cad_por_defecto():
    """RENDER/cad del repositorio; desde un worktree, la del checkout principal (está en .gitignore)."""
    cands = [AQUI.parents[1] / "RENDER" / "cad"]
    try:
        comun = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=AQUI,
                               capture_output=True, text=True, check=True).stdout.strip()
        cands.append(Path(comun).parent / "RENDER" / "cad")
    except (OSError, subprocess.CalledProcessError):
        pass
    return next((c for c in cands if any(c.glob("*.stl"))), None)


def archivo_flotador_por_defecto():
    """CAD/Flotador MARLUP.STL del repositorio (o del checkout principal, desde un worktree)."""
    cands = [AQUI.parents[1] / "CAD"]
    try:
        comun = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=AQUI,
                               capture_output=True, text=True, check=True).stdout.strip()
        cands.append(Path(comun).parent / "CAD")
    except (OSError, subprocess.CalledProcessError):
        pass
    return next((c / "Flotador MARLUP.STL" for c in cands if (c / "Flotador MARLUP.STL").exists()), None)


def quat(R):
    """Cuaternión (w, x, y, z) de una matriz de rotación (método de Shepperd)."""
    t = np.trace(R)
    if t > 0:
        s = 2 * math.sqrt(t + 1)
        q = (s / 4, (R[2, 1] - R[1, 2]) / s, (R[0, 2] - R[2, 0]) / s, (R[1, 0] - R[0, 1]) / s)
    else:
        k = int(np.argmax(np.diag(R)))
        i, j = (k + 1) % 3, (k + 2) % 3
        s = 2 * math.sqrt(1 + R[k, k] - R[i, i] - R[j, j])
        q = [0.0] * 4
        q[0] = (R[j, i] - R[i, j]) / s
        q[1 + k] = s / 4
        q[1 + i] = (R[i, k] + R[k, i]) / s
        q[1 + j] = (R[j, k] + R[k, j]) / s
    q = np.array(q)
    return q / np.linalg.norm(q)


def f(*v):
    return " ".join(f"{a:.6g}" for a in np.ravel(v))


# Material por tipo de pieza (los mismos colores que RENDER/plataforma_cad.py)
MATERIAL_CAD = {"base": "acero", "Triangular": "acero", "pipe1": "camisa", "connecting_pipe": "cromo",
                "connector1": "acero", "connector2": "acero", "rotate": "junta", "rotate2": "junta",
                "joint_block": "junta", "bolt_M14_60": "acero", "BOLT_M27x2": "acero"}


def geoms_cad(G, grupo, pata, o, Rb):
    """Geoms de malla de un grupo de piezas, en el marco de un cuerpo (origen o, rotación Rb) nominal."""
    out = []
    for pz in G.cad.piezas:
        if pz.grupo != grupo or (grupo in ("inferior", "superior") and pz.pata != pata):
            continue          # las horquillas fijas de base y mesa también llevan número de pata
        # vértice STL v [mm, Y arriba] -> mundo nominal: R (R_STL v / 1000) + t -> cuerpo: Rb^T (· - o)
        Rg = Rb.T @ pz.R @ cad_marlup.R_STL
        pg = Rb.T @ (pz.t - o)
        nombre = Path(pz.archivo).stem[len("marlup_ably_"):]
        out.append(f'<geom class="cad" mesh="{nombre}" material="{MATERIAL_CAD.get(pz.tipo, "acero")}" '
                   f'pos="{f(pg)}" quat="{f(quat(Rg))}"/>')
    return "\n        ".join(out)


def generar(junta="rps", G=None, meshdir=None, base="flotante", flotador=None, m_plato=M_PLATO):
    """Devuelve el MJCF como texto.

    G: Geometria (None = mallas de RENDER/cad o, si no hay, paramétrica).
    base: "flotante" (cuerpo libre; el empuje lo aplica simular_marlup.py con hidro_marlup.py) o
          "impuesta" (juntas heave/pitch/roll con servos que imponen el movimiento).
    flotador: ruta del STL del flotador (None = CAD/Flotador MARLUP.STL).
    m_plato: masa del plato superior [kg]; None = macizo de aluminio (176 kg).
    """
    if G is None:
        carpeta = carpeta_cad_por_defecto()
        G = geometria_cad(carpeta) if carpeta else geometria_parametrica()
    con_mallas = G.cad is not None
    meshdir_abs = G.cad.carpeta if con_mallas else str(AQUI)
    meshdir = meshdir or meshdir_abs
    flotador = flotador or archivo_flotador_por_defecto()
    if base == "flotante" and flotador is None:
        raise FileNotFoundError("la base flotante necesita CAD/Flotador MARLUP.STL")

    patas, igualdades, actuadores, sensores = [], [], [], []
    for i in range(3):
        n = i + 1
        b, R = G.b[i], G.marco(i)
        L = float(np.linalg.norm(G.p_nom[i] - b))
        juntas_base = f'<joint name="u{n}_t" type="hinge" axis="1 0 0" range="-40 40"/>'
        if junta in ("cad", "upu"):
            juntas_base += f'\n        <joint name="u{n}_n" type="hinge" axis="0 1 0" range="-40 40"/>'
        if con_mallas:
            vis_camisa = geoms_cad(G, "inferior", i, b, R)
            vis_vastago = geoms_cad(G, "superior", i, b, R)
            in_camisa = in_vastago = ""
        else:
            vis_camisa = """<geom class="junta" type="box" size="0.035 0.035 0.035"/>
        <geom class="acero" type="cylinder" fromto="0 0 0 0 0 0.05" size="0.0375"/>
        <geom class="camisa" type="cylinder" fromto="0 0 0.05 0 0 0.75" size="0.0325"/>
        <geom class="acero" type="cylinder" fromto="0 0 0.75 0 0 0.8" size="0.0375"/>"""
            vis_vastago = f"""<geom class="cromo" type="cylinder" fromto="0 0 {L - 0.73:g} 0 0 {L - 0.025:g}" size="{D_ROD / 2:g}"/>
          <geom class="junta" type="cylinder" fromto="-{PIN_HALF:g} 0 {L:g} {PIN_HALF:g} 0 {L:g}" size="0.009"/>"""
            in_camisa = f'<inertial pos="0 0 0.4" mass="{M_SIMPLE["camisa"]:g}" diaginertia="0.43 0.43 0.005"/>'
            in_vastago = f'<inertial pos="0 0 {L - 0.35:g}" mass="{M_SIMPLE["vastago"]:g}" diaginertia="0.05 0.05 0.0002"/>'

        if junta == "upu":       # cruceta superior: revoluta n en el vástago, pasador t contra la mesa
            cierre = f"""<body name="cruz_sup{n}" pos="0 0 {L:g}">
            <inertial pos="0 0 0" mass="0.5" diaginertia="1e-4 1e-4 1e-4"/>
            <joint name="w{n}_n" type="hinge" axis="0 1 0" range="-40 40"/>
          </body>"""
            cuerpo_cierre, z_anc = f"cruz_sup{n}", 0.0
        else:
            cierre, cuerpo_cierre, z_anc = "", f"vastago{n}", L

        patas.append(f"""
      <!-- Pata {n} -->
      <body name="camisa{n}" pos="{f(b)}" quat="{f(quat(R))}">
        {in_camisa}
        {juntas_base}
        {vis_camisa}
        <body name="vastago{n}">
          {in_vastago}
          <joint name="x{n}" type="slide" axis="0 0 1" ref="{X0:g}" range="0 {STROKE:g}" damping="50" armature="2"/>
          {vis_vastago}
          <site name="p{n}" pos="0 0 {L:g}" size="0.012"/>
          {cierre}
        </body>
      </body>""")
        if junta == "rps":
            igualdades.append(f'<connect name="rotula{n}" body1="vastago{n}" body2="mesa" anchor="0 0 {L:g}"/>')
        else:
            for s in (-1, 1):
                igualdades.append(f'<connect name="pasador{n}{"ab"[s > 0]}" body1="{cuerpo_cierre}" body2="mesa" '
                                  f'anchor="{f(s * PIN_HALF, 0, z_anc)}"/>')
        actuadores.append(
            f'<general name="valvula{n}" joint="x{n}" ctrlrange="-1 1" forcerange="{-F_RET:.0f} {F_EXT:.0f}" '
            f'dyntype="filter" dynprm="{TAU_VALV:g}" gainprm="{KV_HIDR * V_MAX:g}" biastype="affine" '
            f'biasprm="0 0 {-KV_HIDR:g}"/>')
        sensores.append(f'<jointpos name="pos_x{n}" joint="x{n}"/>')

    I3 = np.eye(3)
    if con_mallas:
        vis_base = geoms_cad(G, "base", -1, np.zeros(3), I3)
        z_plato = G.cad.z_tope_apex
        vis_mesa = (geoms_cad(G, "mesa", -1, np.array([0, 0, G.z_mesa]), I3) +
                    f'\n      <geom name="plato" type="cylinder" pos="0 0 {z_plato + PLATO_E / 2:g}" '
                    f'size="{PLATO_R:g} {PLATO_E / 2:g}" material="plato" '
                    + (f'density="{RHO_ALUMINIO:g}"/>' if m_plato is None else f'mass="{m_plato:g}"/>'))
        in_mesa = ""
        z_carga = z_plato + PLATO_E + 0.15
    else:
        zt = H_BASE - 0.11
        vis = [f'<geom class="acero" type="cylinder" pos="0 0 {zt:g}" size="0.12 0.05"/>']
        for i in range(3):
            j = (i + 1) % 3
            for a, c in ((np.zeros(3), G.b[i]), (G.b[i], G.b[j])):
                vis.append(f'<geom class="acero" type="capsule" fromto="{f(a[0], a[1], zt, c[0], c[1], zt)}" size="0.05"/>')
            vis.append(f'<geom class="acero" type="box" pos="{f(G.b[i][0], G.b[i][1], H_BASE - 0.03)}" size="0.05 0.05 0.03"/>')
        vis_base = "\n      ".join(vis)
        vis_mesa = '<geom type="mesh" mesh="placa_mesa" material="mesa"/>'
        in_mesa = f'<inertial pos="0 0 0.15" mass="{M_SIMPLE["mesa"]:g}" diaginertia="2.0 2.0 2.5"/>'
        z_carga = None

    carga = (f'<geom name="lanzadera" type="box" pos="0 0 {z_carga:g}" size="0.5 0.25 0.15" '
             f'mass="{M_CARGA:g}" material="carga" group="3"/>' if z_carga is not None else "")

    if con_mallas:
        mallas = "\n    ".join(
            f'<mesh name="{Path(pz.archivo).stem[len("marlup_ably_"):]}" file="{Path(pz.archivo).name}" '
            f'scale="0.001 0.001 0.001" inertia="exact"/>' for pz in G.cad.piezas)
    else:
        mallas = f'<mesh name="placa_mesa" vertex="{malla_mesa()}"/>'
    if flotador is not None:
        rel = Path(os.path.relpath(flotador, meshdir_abs)).as_posix()
        mallas += f'\n    <mesh name="flotador" file="{rel}" scale="0.001 0.001 0.001" inertia="shell"/>'
        # tapa superior en acero (solo visual): prisma hexagonal ~6 mm más grande que la malla para cubrirla
        hexa = [(1.004 * TAPA_R * math.cos(math.radians(60 * k)), 1.004 * TAPA_R * math.sin(math.radians(60 * k)))
                for k in range(6)]
        mallas += ('\n    <mesh name="tapa_flotador" vertex="'
                   + " ".join(f(x, y, z) for z in (-TAPA_E - 0.0015, 0.0015) for x, y in hexa) + '"/>')
        # STL con Y arriba y la cara superior en y = 0: cuelga del fondo de las vigas (z = 0 de la base)
        geom_flot = (f'<geom name="flotador" type="mesh" mesh="flotador" material="flotador" '
                     f'quat="{f(quat(cad_marlup.R_STL))}" '
                     + (f'mass="{M_FLOTADOR:g}"/>' if base == "flotante" else 'density="0"/>')
                     + '\n      <geom name="tapa_flotador" type="mesh" mesh="tapa_flotador" material="tapa"/>')
    else:
        geom_flot = '<geom type="cylinder" pos="0 0 -0.15" size="1.0 0.15" material="flotador"/>'
    if not con_mallas and base == "flotante":
        geom_flot += f'\n      <geom type="sphere" size="0.05" pos="0 0 0.05" mass="{M_BASTIDOR_SIMPLE:g}" group="3"/>'

    if base == "flotante":
        z0 = Z_BASE_INI
        cuerpo_base = f"""<!-- Flotador / bastidor (cuerpo libre): origen en la cara inferior del bastidor = cara superior del
         flotador. Masa e inercia desde las mallas. El empuje (volumen desplazado bajo la ola) lo aplica
         simular_marlup.py; este XML solo, sin ese script, se hunde. -->
    <body name="base" pos="0 0 {z0:g}">
      <freejoint name="base"/>"""
        ola = ""
    else:
        z0 = 0.0
        cuerpo_base = f"""<!-- Flotador / bastidor con movimiento impuesto: origen en la cara inferior del bastidor -->
    <body name="base" gravcomp="1">
      <inertial pos="0 0 -0.2" mass="{M_BASE:g}" diaginertia="600 600 1000"/>
      <joint name="heave" type="slide" axis="0 0 1" damping="0" armature="0"/>
      <joint name="pitch" type="hinge" axis="0 1 0" damping="0" armature="0"/>
      <joint name="roll" type="hinge" axis="1 0 0" damping="0" armature="0"/>"""
        ola = """<!-- Oleaje: servos muy rígidos sobre las juntas de la base (ctrl = consigna) -->
    <position name="ola_heave" joint="heave" kp="5e6" kv="2e5" ctrlrange="-2 2"/>
    <position name="ola_pitch" joint="pitch" kp="5e6" kv="2e5" ctrlrange="-0.6 0.6"/>
    <position name="ola_roll" joint="roll" kp="5e6" kv="2e5" ctrlrange="-0.6 0.6"/>"""

    nl = "\n    "
    return f"""<!-- MARLUP: plataforma de nivelación de 3 cilindros hidráulicos. Generado por generar_marlup.py
     (junta = {junta}, base {base}, {"mallas del CAD" if con_mallas else "primitivas"}). No editar a mano. -->
<mujoco model="marlup_{junta}">
  <compiler angle="degree" autolimits="true" meshdir="{Path(meshdir).as_posix()}"/>
  <option timestep="0.001" integrator="implicitfast" gravity="0 0 -9.81"/>
  <size memory="20M"/>

  <visual>
    <global offwidth="1280" offheight="720" azimuth="135" elevation="-15"/>
    <headlight ambient="0.35 0.35 0.35" diffuse="0.6 0.6 0.6"/>
  </visual>

  <asset>
    <texture name="cielo" type="skybox" builtin="gradient" rgb1="0.55 0.7 0.9" rgb2="0.1 0.15 0.25" width="256" height="256"/>
    <material name="agua" rgba="0.08 0.32 0.5 0.92" specular="0.7" shininess="0.85"/>
    <material name="acero" rgba="0.7 0.72 0.75 1" specular="0.6"/>
    <material name="camisa" rgba="0.05 0.15 0.45 1" specular="0.4"/>
    <material name="cromo" rgba="0.92 0.92 0.92 1" specular="1" shininess="1"/>
    <material name="junta" rgba="0.08 0.08 0.09 1"/>
    <material name="mesa" rgba="0.9 0.9 0.92 1"/>
    <material name="plato" rgba="0.16 0.18 0.2 1" specular="0.5"/>
    <material name="carga" rgba="0.8 0.2 0.2 0.3"/>
    <material name="flotador" rgba="0.95 0.55 0.1 1"/>
    <material name="tapa" rgba="0.58 0.6 0.63 1" specular="0.9" shininess="0.7" reflectance="0.25"/>
    {mallas}
  </asset>

  <default>
    <geom contype="0" conaffinity="0" density="0"/>
    <joint damping="5" armature="0.01"/>
    <default class="cad"><geom type="mesh" density="{RHO_ACERO:g}"/></default>
    <default class="acero"><geom material="acero"/></default>
    <default class="camisa"><geom material="camisa"/></default>
    <default class="cromo"><geom material="cromo"/></default>
    <default class="junta"><geom material="junta"/></default>
    <equality solref="0.004 1"/>
  </default>

  <worldbody>
    <light pos="2 -2 5" dir="-0.4 0.4 -1" directional="true"/>
    <!-- Agua profunda: fondo oscuro para que bajo la superficie no se vea el cielo -->
    <geom name="fondo" type="plane" size="0 0 1" pos="0 0 -6" rgba="0.03 0.12 0.2 1"/>
    <!-- Superficie del agua: lámina que simular_marlup.py mueve con el plano local de la ola -->
    <body name="agua" mocap="true">
      <geom name="agua" type="box" size="25 25 0.002" material="agua"/>
    </body>

    {cuerpo_base}
      {geom_flot}
      {vis_base}
      <site name="imu" pos="0 0 0" size="0.02" rgba="1 0 0 1"/>
      {"".join(patas)}
    </body>

    <!-- Mesa móvil: origen en el centroide de los pivotes superiores -->
    <body name="mesa" pos="0 0 {z0 + G.z_mesa:.6g}">
      <freejoint name="mesa"/>
      {in_mesa}
      {vis_mesa}
      {carga}
      <site name="mesa_imu" pos="0 0 0.07" size="0.02" rgba="0 1 0 1"/>
    </body>
  </worldbody>

  <equality>
    {nl.join(igualdades)}
  </equality>

  <actuator>
    {ola}
    <!-- Válvulas 4WREE: u en [-1, 1] -> el cilindro busca la velocidad u*{V_MAX:g} m/s,
         con fuerza limitada por la presión de suministro (A_piston y A_anular x 160 bar) -->
    {nl.join(actuadores)}
  </actuator>

  <sensor>
    {nl.join(sensores)}
    <framequat name="quat_mesa" objtype="site" objname="mesa_imu"/>
    <framequat name="quat_base" objtype="site" objname="imu"/>
  </sensor>
</mujoco>
"""


def malla_mesa(r=0.30, rc=0.035, z0=0.04, esp=0.03, n=12):
    """Placa triangular de esquinas redondeadas del modelo sin mallas (convexa, como RENDER/plataforma.py)."""
    pts = []
    for phi_deg in PHI_DEG:
        phi = math.radians(phi_deg)
        cx, cy = (r - 2 * rc) * math.cos(phi), (r - 2 * rc) * math.sin(phi)
        for k in range(n + 1):
            a = phi - math.pi / 3 + 2 * math.pi / 3 * k / n
            pts.append((cx + rc * math.cos(a), cy + rc * math.sin(a)))
    return " ".join(f(x, y, z) for z in (z0, z0 + esp) for x, y in pts)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--junta", choices=("rps", "cad", "upu"), default="rps")
    ap.add_argument("--cad", type=Path, help="carpeta con los STL (por defecto RENDER/cad)")
    ap.add_argument("--sin-mallas", action="store_true")
    ap.add_argument("--base", choices=("flotante", "impuesta"), default="flotante")
    ap.add_argument("--plato-macizo", action="store_true", help="plato de aluminio macizo (176 kg)")
    ap.add_argument("--meshdir", help="meshdir que se escribe en el XML (por defecto, relativo al XML)")
    ap.add_argument("-o", "--salida", type=Path)
    a = ap.parse_args()
    if a.sin_mallas:
        G = geometria_parametrica()
    else:
        carpeta = a.cad or carpeta_cad_por_defecto()
        if carpeta is None:
            ap.error("no encontré RENDER/cad/*.stl: pasa --cad <carpeta> o usa --sin-mallas")
        G = geometria_cad(str(carpeta))
    sufijo = ("_simple" if a.sin_mallas else "") + ("_impuesta" if a.base == "impuesta" else "")
    salida = a.salida or AQUI / f"marlup_{a.junta}{sufijo}.xml"
    meshdir = a.meshdir or (os.path.relpath(G.cad.carpeta, salida.parent) if G.cad else ".")
    salida.write_text(generar(a.junta, G, meshdir, a.base, m_plato=None if a.plato_macizo else M_PLATO), encoding="utf-8")
    print(f"escrito {salida} (meshdir = {meshdir})")


if __name__ == "__main__":
    main()
