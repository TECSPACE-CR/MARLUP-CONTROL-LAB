"""
Genera el modelo MJCF de la plataforma de nivelación MARLUP para MuJoCo (>= 3.0).

Geometría medida en el ensamble CAD (la misma de marlup_ik, RENDER/plataforma.py y el informe):
    R_B = 0.7608 m, R_T = 0.143 m, Z0 = 1.377 m, phi = -30°, 90°, 210°, L0 = 1.509 m.
Cilindros Rexroth CDH1 40/28 x 450 (MARLUP_hydr_params.m), x0 = 0.23 m (media carrera).

Cadena de cada pata (igual que el Simscape Model_aaron.slx):
    base --cardán (2 revolutas: tangencial t y normal n)--> camisa --prismático x--> vástago
    --pasador tangencial--> mesa
El pasador se cierra con dos restricciones `connect` separadas a lo largo de t (= una bisagra).
Variante "rps": revoluta tangencial en la base y rótula en la mesa (mecanismo 3-RPS clásico).

La base es el flotador: tres juntas (heave z, pitch y, roll x, en ese orden, así R_b = Ry(θ)·Rx(α),
igual que la `Unión 4DOF` del Simscape) movidas por servos de posición muy rígidos que imponen el oleaje.

Uso:
    python generar_marlup.py                # escribe marlup_cad.xml (topología del CAD)
    python generar_marlup.py --junta rps    # escribe marlup_rps.xml
"""

import argparse
import math
from pathlib import Path

import numpy as np

# --- Geometría (CAD) -----------------------------------------------------------------------------
PHI_DEG = (-30.0, 90.0, 210.0)
R_BASE = 0.7608
R_TOP = 0.143
Z0 = 1.377
L0 = math.hypot(R_BASE - R_TOP, Z0)       # 1.509 m entre centros de anclaje en la pose nominal
H_BASE = 0.16                             # cota de los anclajes inferiores sobre el fondo del bastidor

# --- Cilindro (MARLUP_hydr_params.m) -------------------------------------------------------------
D_PISTON, D_ROD, STROKE, X0 = 0.040, 0.028, 0.45, 0.23
A_PISTON = math.pi * D_PISTON**2 / 4
A_ANULAR = A_PISTON - math.pi * D_ROD**2 / 4
P_SUPPLY = 160e5
F_EXT, F_RET = A_PISTON * P_SUPPLY, A_ANULAR * P_SUPPLY   # 20.1 kN / 10.3 kN
BARREL_LEN, BARREL_OD = 0.80, 0.065

# --- Masas (supuestos; m_load = 20 kg por actuador en MARLUP_hydr_params.m) -----------------------
M_MESA = 3 * 20.0          # mesa + lanzadera: 3 x m_load
M_CAMISA, M_VASTAGO = 8.0, 2.0
M_BASE = 2000.0            # flotador; con gravcomp, solo importa que sea mucho mayor que el resto

# --- Servo de la válvula (modelo simplificado: u en [-1, 1] -> velocidad u * V_MAX) ---------------
V_MAX = 0.29               # m/s, velocidad máxima de vástago usada en los experimentos (exp10)
TAU_VALV = 0.005           # s, retardo de primer orden de válvula + fluido
KV_HIDR = 5e4              # N/(m/s), rigidez "de velocidad" del aceite (grande = cilindro casi ideal)

PIN_HALF = 0.03            # semiancho del pasador superior: separación de los dos `connect`


def marco_pata(i):
    """Anclajes b_i, p_i y rotación de la pata i: z = eje de la pata, x = tangencial, y = z × x."""
    phi = math.radians(PHI_DEG[i])
    c, s = math.cos(phi), math.sin(phi)
    b = np.array([R_BASE * c, R_BASE * s, 0.0])
    p = np.array([R_TOP * c, R_TOP * s, Z0])
    z = (p - b) / np.linalg.norm(p - b)
    x = np.array([-s, c, 0.0])
    y = np.cross(z, x)
    return b, p, np.column_stack([x, y, z])


def quat(R):
    """Cuaternión (w, x, y, z) de una matriz de rotación."""
    w = math.sqrt(max(0.0, 1.0 + np.trace(R))) / 2
    x = math.copysign(math.sqrt(max(0.0, 1 + R[0, 0] - R[1, 1] - R[2, 2])) / 2, R[2, 1] - R[1, 2])
    y = math.copysign(math.sqrt(max(0.0, 1 - R[0, 0] + R[1, 1] - R[2, 2])) / 2, R[0, 2] - R[2, 0])
    z = math.copysign(math.sqrt(max(0.0, 1 - R[0, 0] - R[1, 1] + R[2, 2])) / 2, R[1, 0] - R[0, 1])
    return (w, x, y, z)


def f(*v):
    return " ".join(f"{a:.6g}" for a in v)


def malla_mesa(r=0.30, rc=0.035, z0=0.04, esp=0.03, n=12):
    """Vértices de la placa triangular de esquinas redondeadas (convexa, como en plataforma.py)."""
    pts = []
    for phi_deg in PHI_DEG:
        phi = math.radians(phi_deg)
        cx, cy = (r - 2 * rc) * math.cos(phi), (r - 2 * rc) * math.sin(phi)
        for k in range(n + 1):
            a = phi - math.pi / 3 + 2 * math.pi / 3 * k / n
            pts.append((cx + rc * math.cos(a), cy + rc * math.sin(a)))
    return " ".join(f(x, y, z) for z in (z0, z0 + esp) for x, y in pts)


def generar(junta="cad"):
    patas, igualdades, actuadores, sensores = [], [], [], []
    for i in range(3):
        b, _, R = marco_pata(i)
        n = i + 1
        if junta == "cad":
            juntas_base = (f'<joint name="u{n}_t" type="hinge" axis="1 0 0" range="-40 40"/>\n'
                           f'          <joint name="u{n}_n" type="hinge" axis="0 1 0" range="-40 40"/>')
        else:
            juntas_base = f'<joint name="u{n}_t" type="hinge" axis="1 0 0" range="-40 40"/>'
        patas.append(f"""
      <!-- Pata {n} (phi = {PHI_DEG[i]:g}°) -->
      <body name="camisa{n}" pos="{f(*b)}" quat="{f(*quat(R))}">
        <inertial pos="0 0 {BARREL_LEN / 2:g}" mass="{M_CAMISA:g}" diaginertia="0.43 0.43 0.005"/>
        {juntas_base}
        <geom class="junta" type="box" size="0.035 0.035 0.035"/>
        <geom class="junta" type="cylinder" fromto="-0.04 0 0 0.04 0 0" size="0.008"/>
        <geom class="acero" type="cylinder" fromto="0 0 0 0 0 0.05" size="0.0375"/>
        <geom class="camisa" type="cylinder" fromto="0 0 0.05 0 0 {BARREL_LEN - 0.05:g}" size="{BARREL_OD / 2:g}"/>
        <geom class="acero" type="cylinder" fromto="0 0 {BARREL_LEN - 0.05:g} 0 0 {BARREL_LEN:g}" size="0.0375"/>
        <geom class="acero" type="cylinder" fromto="0.0425 0 0.06 0.0425 0 0.12" size="0.01"/>
        <body name="vastago{n}">
          <inertial pos="0 0 {L0 - 0.35:g}" mass="{M_VASTAGO:g}" diaginertia="0.05 0.05 0.0002"/>
          <joint name="x{n}" type="slide" axis="0 0 1" ref="{X0:g}" range="0 {STROKE:g}" damping="50" armature="2"/>
          <geom class="cromo" type="cylinder" fromto="0 0 {L0 - 0.73:g} 0 0 {L0 - 0.025:g}" size="{D_ROD / 2:g}"/>
          <geom class="junta" type="cylinder" fromto="0 0 {L0 - 0.05:g} 0 0 {L0:g}" size="0.02"/>
          <geom class="junta" type="cylinder" fromto="-{PIN_HALF:g} 0 {L0:g} {PIN_HALF:g} 0 {L0:g}" size="0.009"/>
          <site name="p{n}" pos="0 0 {L0:g}" size="0.012"/>
        </body>
      </body>""")
        if junta == "cad":
            for s in (-1, 1):
                igualdades.append(f'<connect name="pasador{n}{"ab"[s > 0]}" body1="vastago{n}" body2="mesa" '
                                  f'anchor="{f(s * PIN_HALF, 0, L0)}"/>')
        else:
            igualdades.append(f'<connect name="rotula{n}" body1="vastago{n}" body2="mesa" anchor="0 0 {L0:g}"/>')
        actuadores.append(
            f'<general name="valvula{n}" joint="x{n}" ctrlrange="-1 1" forcerange="{-F_RET:.0f} {F_EXT:.0f}" '
            f'dyntype="filter" dynprm="{TAU_VALV:g}" gainprm="{KV_HIDR * V_MAX:g}" biastype="affine" biasprm="0 0 {-KV_HIDR:g}"/>')
        sensores.append(f'<jointpos name="pos_x{n}" joint="x{n}"/>')

    # bastidor: buje, 3 brazos radiales y 3 tubos perimetrales a la altura de plataforma.py
    zt = -H_BASE + 0.05
    bastidor = [f'<geom class="acero" type="cylinder" pos="0 0 {zt:g}" size="0.12 0.05"/>']
    bs = [marco_pata(i)[0] for i in range(3)]
    for i in range(3):
        j = (i + 1) % 3
        for a, c in ((np.zeros(3), bs[i]), (bs[i], bs[j])):     # brazo radial y tubo perimetral
            bastidor.append(f'<geom class="acero" type="capsule" fromto="{f(a[0], a[1], zt, c[0], c[1], zt)}" size="0.05"/>')
        bastidor.append(f'<geom class="acero" type="box" pos="{f(bs[i][0], bs[i][1], -0.03)}" size="0.05 0.05 0.03"/>')
    bastidor = "\n      ".join(bastidor)

    oreja = "\n      ".join(
        f'<geom class="acero" type="box" pos="{f(R_TOP * math.cos(math.radians(a)), R_TOP * math.sin(math.radians(a)), 0.02)}" '
        f'size="0.0175 0.0175 0.02"/>' for a in PHI_DEG)

    nl = "\n    "
    return f"""<!-- MARLUP: plataforma de nivelación de 3 cilindros hidráulicos. Generado por generar_marlup.py
     (junta = {junta}). No editar a mano: cambiar el generador y volver a correrlo. -->
<mujoco model="marlup_{junta}">
  <compiler angle="degree" autolimits="true"/>
  <option timestep="0.001" integrator="implicitfast" gravity="0 0 -9.81"/>
  <size memory="10M"/>

  <visual>
    <global offwidth="1280" offheight="720" azimuth="135" elevation="-15"/>
    <headlight ambient="0.35 0.35 0.35" diffuse="0.6 0.6 0.6"/>
  </visual>

  <asset>
    <texture name="cielo" type="skybox" builtin="gradient" rgb1="0.55 0.7 0.9" rgb2="0.1 0.15 0.25" width="256" height="256"/>
    <texture name="agua" type="2d" builtin="checker" rgb1="0.05 0.25 0.4" rgb2="0.06 0.3 0.45" width="512" height="512"/>
    <material name="agua" texture="agua" texrepeat="20 20" reflectance="0.15"/>
    <material name="acero" rgba="0.7 0.72 0.75 1" specular="0.6"/>
    <material name="camisa" rgba="0.05 0.15 0.45 1" specular="0.4"/>
    <material name="cromo" rgba="0.92 0.92 0.92 1" specular="1" shininess="1"/>
    <material name="junta" rgba="0.08 0.08 0.08 1"/>
    <material name="mesa" rgba="0.9 0.9 0.92 1"/>
    <material name="flotador" rgba="0.95 0.55 0.1 1"/>
    <mesh name="placa_mesa" vertex="{malla_mesa()}"/>
  </asset>

  <default>
    <geom contype="0" conaffinity="0" density="0"/>
    <joint damping="5" armature="0.01"/>
    <default class="acero"><geom material="acero"/></default>
    <default class="camisa"><geom material="camisa"/></default>
    <default class="cromo"><geom material="cromo"/></default>
    <default class="junta"><geom material="junta"/></default>
    <equality solref="0.004 1"/>
  </default>

  <worldbody>
    <light pos="2 -2 5" dir="-0.4 0.4 -1" directional="true"/>
    <geom name="mar" type="plane" size="0 0 0.05" pos="0 0 -0.35" material="agua"/>

    <!-- Flotador / bastidor: origen en el plano de los anclajes inferiores b_i -->
    <body name="base" pos="0 0 {H_BASE:g}" gravcomp="1">
      <inertial pos="0 0 -0.2" mass="{M_BASE:g}" diaginertia="600 600 1000"/>
      <joint name="heave" type="slide" axis="0 0 1" damping="0" armature="0"/>
      <joint name="pitch" type="hinge" axis="0 1 0" damping="0" armature="0"/>
      <joint name="roll" type="hinge" axis="1 0 0" damping="0" armature="0"/>
      <geom type="cylinder" pos="0 0 {-H_BASE - 0.15:g}" size="1.0 0.15" material="flotador"/>
      {bastidor}
      <site name="imu" pos="0 0 0" size="0.02" rgba="1 0 0 1"/>
      {"".join(patas)}
    </body>

    <!-- Mesa móvil: origen en el plano de los anclajes superiores p_i -->
    <body name="mesa" pos="0 0 {H_BASE + Z0:g}">
      <freejoint name="mesa"/>
      <inertial pos="0 0 0.15" mass="{M_MESA:g}" diaginertia="2.0 2.0 2.5"/>
      <geom type="mesh" mesh="placa_mesa" material="mesa"/>
      {oreja}
      <site name="mesa_imu" pos="0 0 0.07" size="0.02" rgba="0 1 0 1"/>
    </body>
  </worldbody>

  <equality>
    {nl.join(igualdades)}
  </equality>

  <actuator>
    <!-- Oleaje: servos muy rígidos sobre las juntas de la base (ctrl = consigna) -->
    <position name="ola_heave" joint="heave" kp="5e6" kv="2e5" ctrlrange="-2 2"/>
    <position name="ola_pitch" joint="pitch" kp="5e6" kv="2e5" ctrlrange="-0.6 0.6"/>
    <position name="ola_roll" joint="roll" kp="5e6" kv="2e5" ctrlrange="-0.6 0.6"/>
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


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--junta", choices=("cad", "rps"), default="cad")
    ap.add_argument("-o", "--salida", type=Path)
    a = ap.parse_args()
    salida = a.salida or Path(__file__).with_name(f"marlup_{a.junta}.xml")
    salida.write_text(generar(a.junta), encoding="utf-8")
    print(f"escrito {salida}")


if __name__ == "__main__":
    main()
