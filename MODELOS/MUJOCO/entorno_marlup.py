"""
Wrapper Gymnasium de MARLUP en MuJoCo para Aprendizaje por Refuerzo con Stable-Baselines3.

El agente de RL reemplaza al bloque de cinemática inversa: observa el estado de los 6 GDL de la
base flotante y comanda las 3 distancias lineales de los pistones hidráulicos (en metros), seguidas
por los 3 controladores PI discretos de 10 ms del proyecto sobre las válvulas de MuJoCo.

Modos de acción (`modo_accion`, shape = (3,), en metros):
  - "elongacion" (por defecto): carrera de cada pistón x_ref en [0.0, 0.45] m (nominal = 0.23 m).
  - "largo_total": distancia pivote a pivote L_ref en [L_min, L_min + 0.45] m (~[0.995, 1.445] m).

Modos de observación (`modo_obs`, unidades SI):
  - "6dof": los 6 GDL geométricos de la base [x, y, z - z_eq, roll, pitch, yaw] (shape = (6,)).
  - "6dof_dinamico" (por defecto): estado mecánico completo de los 6 GDL de la base (pose + velocidades
      lineales y angulares medidas por IMU/INS): [x, y, z - z_eq, roll, pitch, yaw, vx, vy, vz, wx, wy, wz]
      (shape = (12,)). Permite aprender tanto la cinemática 3-RPS como la anticipación al atraso hidráulico.
  - "6dof_completo": "6dof_dinamico" + las 3 elongaciones medidas en los encoders [x1, x2, x3] (shape = (15,)).

Optimización para hardware ligero (CPU sin GPU dedicada, ~7.4 GB RAM):
  - `FlotadorLUT` precalcula y cachea en disco una tabla trilineal 3D de (V, V * centro_de_carena)
    en el marco del flotador, acelerando la hidrostática ~250x (< 0.04 ms/paso, error medio ~3 mm).
"""

import math
from pathlib import Path
from typing import ClassVar

import gymnasium as gym
import mujoco
import numpy as np
from gymnasium import spaces

import agua_marlup
import generar_marlup as g
import hidro_marlup
import mar_marlup
import rastro_marlup

AQUI = Path(__file__).resolve().parent
CACHE_LUT = AQUI / ".cache_flotador_lut.npz"

TS_PI = 0.01  # [s] periodo fijo del controlador PI interno de cada cilindro (Arduino, 100 Hz)
KP_DEF = 20.0  # ganancia proporcional de la planta MuJoCo de referencia (configurable a 27.5)
KI_DEF = 1.0  # ganancia integral del controlador único del proyecto


def euler_zyx(R):
    """Extrae (roll, pitch, yaw) [rad] de una matriz de rotación R = Rz(yaw) @ Ry(pitch) @ Rx(roll)."""
    roll = math.atan2(R[2, 1], R[2, 2])
    pitch = math.asin(max(-1.0, min(1.0, -R[2, 0])))
    yaw = math.atan2(R[1, 0], R[0, 0])
    return roll, pitch, yaw


class FlotadorLUT:
    """Tabla trilineal 3D en el marco del flotador para acelerar `Flotador.sumergido` ~250x en RL.

    En el marco del cuerpo `base`, el plano del agua queda definido exactamente por 3 escalares:
    la distancia con signo al origen `db = (p0 - o) · n` y las componentes `(nb_x, nb_y)` de la
    normal unitaria `nb = R^T n` (con `nb_z > 0`). Se interpolan `(V, V * cb_local)` para evitar
    singularidades cerca de `V = 0`, y fuera del dominio de la grilla se usa el recorte exacto.
    """

    def __init__(self, ruta_stl, ruta_cache=CACHE_LUT, paso_malla=0.01):
        self.respaldo = hidro_marlup.Flotador(str(ruta_stl), paso=paso_malla)
        self.tri = self.respaldo.tri
        self.volumen_total = self.respaldo.volumen_total
        self.volumen_exacto = self.respaldo.volumen_exacto

        ruta_cache = Path(ruta_cache)
        mtime_stl = Path(ruta_stl).stat().st_mtime
        if ruta_cache.exists():
            datos = np.load(ruta_cache)
            if abs(float(datos["mtime"]) - mtime_stl) < 1.0:
                self.db_g = datos["db_g"]
                self.nx_g = datos["nx_g"]
                self.ny_g = datos["ny_g"]
                self.lut = datos["lut"]
                self._preparar_pasos()
                return

        self.db_g = np.linspace(-0.92, 0.08, 31)
        self.nx_g = np.linspace(-0.56, 0.56, 15)
        self.ny_g = np.linspace(-0.56, 0.56, 15)
        self.lut = np.zeros((len(self.db_g), len(self.nx_g), len(self.ny_g), 4), dtype=np.float64)
        for j, nx in enumerate(self.nx_g):
            for k, ny in enumerate(self.ny_g):
                nz = math.sqrt(max(1e-6, 1.0 - nx * nx - ny * ny))
                nb = np.array([nx, ny, nz], dtype=np.float64)
                nb /= np.linalg.norm(nb)
                for i, db in enumerate(self.db_g):
                    V, cb = hidro_marlup.recortar(self.tri, db * nb, nb)
                    self.lut[i, j, k, 0] = V
                    self.lut[i, j, k, 1:] = V * cb
        np.savez_compressed(ruta_cache, mtime=mtime_stl, db_g=self.db_g, nx_g=self.nx_g, ny_g=self.ny_g, lut=self.lut)
        self._preparar_pasos()

    def _preparar_pasos(self):
        self.db0, self.ddb, self.ndb = float(self.db_g[0]), float(self.db_g[1] - self.db_g[0]), len(self.db_g)
        self.nx0, self.dnx, self.nnx = float(self.nx_g[0]), float(self.nx_g[1] - self.nx_g[0]), len(self.nx_g)
        self.ny0, self.dny, self.nny = float(self.ny_g[0]), float(self.ny_g[1] - self.ny_g[0]), len(self.ny_g)

    def sumergido(self, R, o, p0, n):
        nb = R.T @ n
        if nb[2] <= 0.55 or abs(nb[0]) > 0.55 or abs(nb[1]) > 0.55:
            return self.respaldo.sumergido(R, o, p0, n)
        db = float((p0 - o) @ n)
        if db <= self.db0:
            return 0.0, np.asarray(p0, dtype=np.float64).copy()
        if db >= self.db_g[-1]:
            return self.respaldo.sumergido(R, o, p0, n)

        fi = (db - self.db0) / self.ddb
        fj = (float(nb[0]) - self.nx0) / self.dnx
        fk = (float(nb[1]) - self.ny0) / self.dny
        i0 = min(int(fi), self.ndb - 2)
        j0 = min(max(int(fj), 0), self.nnx - 2)
        k0 = min(max(int(fk), 0), self.nny - 2)
        wi, wj, wk = fi - i0, fj - j0, fk - k0

        lut = self.lut
        c00 = lut[i0, j0, k0] * (1.0 - wi) + lut[i0 + 1, j0, k0] * wi
        c01 = lut[i0, j0, k0 + 1] * (1.0 - wi) + lut[i0 + 1, j0, k0 + 1] * wi
        c10 = lut[i0, j0 + 1, k0] * (1.0 - wi) + lut[i0 + 1, j0 + 1, k0] * wi
        c11 = lut[i0, j0 + 1, k0 + 1] * (1.0 - wi) + lut[i0 + 1, j0 + 1, k0 + 1] * wi
        vm = (c00 * (1.0 - wj) + c10 * wj) * (1.0 - wk) + (c01 * (1.0 - wj) + c11 * wj) * wk
        V = float(vm[0])
        if V <= 1e-9:
            return 0.0, np.asarray(p0, dtype=np.float64).copy()
        cb_local = vm[1:] / V
        return V, R @ cb_local + o


_FLOTADOR_COMPARTIDO = None
_GEOM_COMPARTIDA = {}


def _obtener_geometria(sin_mallas=False):
    clave = bool(sin_mallas)
    if clave not in _GEOM_COMPARTIDA:
        if sin_mallas:
            _GEOM_COMPARTIDA[clave] = g.geometria_parametrica()
        else:
            carpeta = g.carpeta_cad_por_defecto()
            _GEOM_COMPARTIDA[clave] = g.geometria_cad(str(carpeta)) if carpeta else g.geometria_parametrica()
    return _GEOM_COMPARTIDA[clave]


def _obtener_flotador(modo_hidro="lut"):
    global _FLOTADOR_COMPARTIDO
    ruta = g.archivo_flotador_por_defecto()
    if ruta is None:
        raise FileNotFoundError("No se encontró CAD/Flotador MARLUP.STL")
    if modo_hidro == "malla":
        return hidro_marlup.Flotador(str(ruta), paso=0.01)
    if _FLOTADOR_COMPARTIDO is None:
        _FLOTADOR_COMPARTIDO = FlotadorLUT(ruta)
    return _FLOTADOR_COMPARTIDO


ESCALAS_OBS = {
    "6dof": np.array([1.5, 1.5, 0.5, 0.25, 0.25, 0.25], dtype=np.float32),
    "6dof_dinamico": np.array([1.5, 1.5, 0.5, 0.25, 0.25, 0.25, 0.8, 0.8, 0.8, 0.4, 0.4, 0.25], dtype=np.float32),
    "6dof_completo": np.array(
        [1.5, 1.5, 0.5, 0.25, 0.25, 0.25, 0.8, 0.8, 0.8, 0.4, 0.4, 0.25, 0.06, 0.06, 0.06], dtype=np.float32
    ),
    "privilegiado": np.array(
        [
            1.5,
            1.5,
            0.5,
            0.25,
            0.25,
            0.25,
            0.8,
            0.8,
            0.8,
            0.4,
            0.4,
            0.25,
            0.06,
            0.06,
            0.06,
            0.20,
            0.20,
            0.20,
            0.15,
            0.15,
            0.5,
            0.5,
        ],
        dtype=np.float32,
    ),
}


class MarlupEnv(gym.Env):
    """Entorno Gymnasium para nivelar la plataforma MARLUP 3-RPS en MuJoCo."""

    metadata: ClassVar[dict] = {"render_modes": ["human", "rgb_array"], "render_fps": 50}

    def __init__(
        self,
        modo_obs="6dof_dinamico",
        modo_accion="elongacion",
        base="flotante",
        dt_ctrl=0.02,
        duracion=20.0,
        hs=2.0,
        tp=8.0,
        direccion=45.0,
        aleatorizar_mar=True,
        rango_hs=(0.4, 2.3),
        rango_tp=(5.5, 11.0),
        rampa_ola=2.0,
        kp=KP_DEF,
        ki=KI_DEF,
        semicarrera=0.11,
        modo_hidro="lut",
        sin_mallas=False,
        render_mode=None,
    ):
        super().__init__()
        if modo_obs not in ESCALAS_OBS:
            raise ValueError(f"modo_obs debe ser uno de {tuple(ESCALAS_OBS)}, recibido: {modo_obs}")
        if modo_accion not in ("elongacion", "largo_total"):
            raise ValueError(f"modo_accion desconocido: {modo_accion}")
        if base not in ("flotante", "impuesta"):
            raise ValueError(f"base desconocida: {base}")

        self.modo_obs = modo_obs
        self.modo_accion = modo_accion
        self.base_tipo = base
        self.flotante = base == "flotante"
        self.dt_ctrl = float(dt_ctrl)
        self.duracion = float(duracion)
        self.hs_nom, self.tp_nom, self.dir_nom = float(hs), float(tp), float(direccion)
        self.aleatorizar_mar = bool(aleatorizar_mar)
        self.rango_hs = tuple(float(v) for v in rango_hs)
        self.rango_tp = tuple(float(v) for v in rango_tp)
        self.rampa_ola = float(rampa_ola)
        self.kp, self.ki = float(kp), float(ki)
        self.modo_hidro = modo_hidro
        self.render_mode = render_mode

        self.G = _obtener_geometria(sin_mallas=sin_mallas)
        xml = g.generar("rps", self.G, base=base)
        self._sup = None
        if render_mode is not None and self.flotante:
            xml = agua_marlup.insertar(xml, estilo="deep", curvas="textura")
            xml = agua_marlup.poner_cielo(xml)
        self.model = mujoco.MjModel.from_xml_string(xml)
        self.data = mujoco.MjData(self.model)
        mujoco.mj_forward(self.model, self.data)

        self.n_pi_por_paso = max(1, round(self.dt_ctrl / TS_PI))
        self.n_mj_por_pi = max(1, round(TS_PI / self.model.opt.timestep))
        self.dt_ctrl = self.n_pi_por_paso * self.n_mj_por_pi * self.model.opt.timestep
        self.max_pasos = round(self.duracion / self.dt_ctrl)

        self.base_id = self.model.body("base").id
        self.mesa_id = self.model.body("mesa").id
        self.act_valv = np.array([self.model.actuator(f"valvula{i}").id for i in (1, 2, 3)], dtype=np.int32)
        self.qadr_x = np.array([self.model.jnt_qposadr[self.model.joint(f"x{i}").id] for i in (1, 2, 3)], dtype=np.int32)
        self.vadr_x = np.array([self.model.jnt_dofadr[self.model.joint(f"x{i}").id] for i in (1, 2, 3)], dtype=np.int32)

        if self.flotante:
            self.qb_adr = int(self.model.jnt_qposadr[self.model.joint("base").id])
            self.vb_adr = int(self.model.jnt_dofadr[self.model.joint("base").id])
            self.flotador = _obtener_flotador(modo_hidro=modo_hidro)
            self.ola = mar_marlup.Oleaje(self.hs_nom, self.tp_nom, self.dir_nom, semilla=1, rampa=self.rampa_ola)
            self.hid = mar_marlup.Hidrodinamica(self.model, self.data, self.flotador, self.ola)
            self.hid.mover_agua = render_mode is None
            self.z_eq = float(self.hid.z_eq)
        else:
            self.act_ola = {n: self.model.actuator(f"ola_{n}").id for n in ("roll", "pitch", "heave")}
            self.qadr_ola = {n: int(self.model.jnt_qposadr[self.model.joint(n).id]) for n in ("roll", "pitch", "heave")}
            self.vadr_ola = {n: int(self.model.jnt_dofadr[self.model.joint(n).id]) for n in ("roll", "pitch", "heave")}
            self.flotador = None
            self.ola = None
            self.hid = None
            self.z_eq = 0.0

        # Guardamos el estado inicial equilibrado para resets exactos y rápidos
        self._qpos_eq = self.data.qpos.copy()
        self._qvel_eq = np.zeros_like(self.data.qvel)

        # Espacio de acciones: 3 distancias lineales de cada pistón [m], centradas en X0 = 0.23 m
        if semicarrera is None:
            x_low, x_high = 0.0, float(g.STROKE)
        else:
            sc = float(np.clip(semicarrera, 0.05, 0.22))
            x_low = max(0.0, g.X0 - sc)
            x_high = min(float(g.STROKE), g.X0 + sc)
        self.x_min_acc, self.x_max_acc = x_low, x_high
        self.l_min = self.G.l_min.astype(np.float32)
        if modo_accion == "elongacion":
            low = np.full(3, x_low, dtype=np.float32)
            high = np.full(3, x_high, dtype=np.float32)
        else:
            low = (self.l_min + x_low).astype(np.float32)
            high = (self.l_min + x_high).astype(np.float32)
        self.action_space = spaces.Box(low=low, high=high, shape=(3,), dtype=np.float32)

        n_obs = len(ESCALAS_OBS[modo_obs])
        self.observation_space = spaces.Box(
            low=np.full(n_obs, -np.inf, dtype=np.float32),
            high=np.full(n_obs, np.inf, dtype=np.float32),
            shape=(n_obs,),
            dtype=np.float32,
        )

        self.integ = np.zeros(3, dtype=np.float64)
        self.e_ant = np.zeros(3, dtype=np.float64)
        self.x_ref_ant = np.full(3, g.X0, dtype=np.float64)
        self.paso_actual = 0
        self._roll_imp, self._pitch_imp, self._heave_imp = 5.0, 5.0, 0.3
        self._fases_imp = np.zeros(3, dtype=np.float64)

        self._renderer = None
        self._visor = None
        self._rastro = None
        self._buf_vel = np.zeros(6, dtype=np.float64)

    def _accion_a_elongacion(self, action):
        a = np.asarray(action, dtype=np.float64).ravel()
        if a.shape != (3,):
            raise ValueError(f"Se esperaban 3 distancias lineales de pistón, recibido shape={a.shape}")
        x_ref = a - self.G.l_min if self.modo_accion == "largo_total" else a
        return np.clip(x_ref, self.x_min_acc, self.x_max_acc)

    def elongacion_a_accion(self, x_ref):
        """Convierte elongaciones [m] al espacio de acción configurado (útil para comparar con IK)."""
        x_c = np.clip(np.asarray(x_ref, dtype=np.float32), self.x_min_acc, self.x_max_acc)
        return (x_c + self.l_min).astype(np.float32) if self.modo_accion == "largo_total" else x_c

    def _estado_base_6dof(self):
        R_b = self.data.xmat[self.base_id].reshape(3, 3)
        roll_b, pitch_b, yaw_b = euler_zyx(R_b)
        if self.flotante:
            pos = self.data.xpos[self.base_id]
            # Velocidades en el marco local de la IMU de la base (alineadas con las 3 patas, invariantes a yaw)
            vel = R_b.T @ self.data.qvel[self.vb_adr : self.vb_adr + 3]
            omega = self.data.qvel[self.vb_adr + 3 : self.vb_adr + 6]
            pose6 = (float(pos[0]), float(pos[1]), float(pos[2] - self.z_eq), roll_b, pitch_b, yaw_b)
            vel6 = (float(vel[0]), float(vel[1]), float(vel[2]), float(omega[0]), float(omega[1]), float(omega[2]))
        else:
            z_h = float(self.data.qpos[self.qadr_ola["heave"]])
            vz = float(self.data.qvel[self.vadr_ola["heave"]])
            # En base impuesta R_b = Ry(pitch) @ Rx(roll): proyectamos velocidades angulares al marco de la base
            wx_w = float(self.data.qvel[self.vadr_ola["roll"]])
            wy_w = float(self.data.qvel[self.vadr_ola["pitch"]])
            omega = R_b.T @ np.array([wx_w, wy_w, 0.0])
            vel = R_b.T @ np.array([0.0, 0.0, vz])
            pose6 = (0.0, 0.0, z_h, roll_b, pitch_b, yaw_b)
            vel6 = (float(vel[0]), float(vel[1]), float(vel[2]), float(omega[0]), float(omega[1]), float(omega[2]))
        return pose6, vel6

    def _obtener_obs(self):
        pose6, vel6 = self._estado_base_6dof()
        if self.modo_obs == "6dof":
            return np.array(pose6, dtype=np.float32)
        if self.modo_obs == "6dof_dinamico":
            return np.array((*pose6, *vel6), dtype=np.float32)
        x_pist = self.data.qpos[self.qadr_x]
        if self.modo_obs == "6dof_completo":
            return np.array((*pose6, *vel6, float(x_pist[0]), float(x_pist[1]), float(x_pist[2])), dtype=np.float32)
        vx_pist = self.data.qvel[self.vadr_x]
        R_m = self.data.xmat[self.mesa_id].reshape(3, 3)
        rm, pm, _ = euler_zyx(R_m)
        mujoco.mj_objectVelocity(self.model, self.data, mujoco.mjtObj.mjOBJ_BODY, self.mesa_id, self._buf_vel, 0)
        return np.array(
            (
                *pose6,
                *vel6,
                float(x_pist[0]),
                float(x_pist[1]),
                float(x_pist[2]),
                float(vx_pist[0]),
                float(vx_pist[1]),
                float(vx_pist[2]),
                rm,
                pm,
                float(self._buf_vel[0]),
                float(self._buf_vel[1]),
            ),
            dtype=np.float32,
        )

    def _ola_impuesta(self, t):
        k = min(1.0, t / max(0.5, self.rampa_ola))
        f0, f1, f2 = self._fases_imp
        roll = math.radians(self._roll_imp) * (
            0.8 * math.sin(2 * math.pi * t / 8.0 + f0) + 0.2 * math.sin(2 * math.pi * t / 3.7 + 1.0 + f0)
        )
        pitch = math.radians(self._pitch_imp) * (
            0.8 * math.sin(2 * math.pi * t / 10.3 + 0.5 + f1) + 0.2 * math.sin(2 * math.pi * t / 4.4 + f1)
        )
        heave = self._heave_imp * math.sin(2 * math.pi * t / 9.0 + 2.0 + f2)
        return k * roll, k * pitch, k * heave

    def _violacion_lazos(self):
        nefc = self.data.nefc
        if nefc == 0:
            return 0.0
        eq = self.data.efc_type[:nefc] == mujoco.mjtConstraint.mjCNSTR_EQUALITY
        return float(np.abs(self.data.efc_pos[:nefc][eq]).max()) if eq.any() else 0.0

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        opts = options or {}

        self.data.qpos[:] = self._qpos_eq
        self.data.qvel[:] = self._qvel_eq
        self.data.act[:] = 0.0
        self.data.ctrl[:] = 0.0
        self.data.xfrc_applied[:] = 0.0
        self.data.time = 0.0

        aleatorizar = opts.get("aleatorizar", self.aleatorizar_mar)
        if self.flotante:
            if aleatorizar:
                hs = float(opts.get("hs", self.np_random.uniform(*self.rango_hs)))
                tp = float(opts.get("tp", self.np_random.uniform(*self.rango_tp)))
                direc = float(opts.get("direccion", self.np_random.uniform(0.0, 360.0)))
                sem_ola = int(opts.get("semilla_ola", self.np_random.integers(1, 1_000_000)))
                rampa = float(opts.get("rampa", self.rampa_ola))
            else:
                hs = float(opts.get("hs", self.hs_nom))
                tp = float(opts.get("tp", self.tp_nom))
                direc = float(opts.get("direccion", self.dir_nom))
                sem_ola = int(opts.get("semilla_ola", 1))
                rampa = float(opts.get("rampa", 10.0))
            self.ola = mar_marlup.Oleaje(hs=hs, tp=tp, direccion=direc, semilla=sem_ola, rampa=rampa)
            self.hid.ola = self.ola
        else:
            if aleatorizar:
                self._roll_imp = float(opts.get("roll", self.np_random.uniform(2.0, 9.0)))
                self._pitch_imp = float(opts.get("pitch", self.np_random.uniform(2.0, 9.0)))
                self._heave_imp = float(opts.get("heave", self.np_random.uniform(0.1, 0.45)))
                self._fases_imp = self.np_random.uniform(0.0, 2 * math.pi, size=3)
            else:
                self._roll_imp = float(opts.get("roll", 5.0))
                self._pitch_imp = float(opts.get("pitch", 5.0))
                self._heave_imp = float(opts.get("heave", 0.3))
                self._fases_imp = np.zeros(3, dtype=np.float64)

        mujoco.mj_forward(self.model, self.data)
        if self.flotante:
            self.hid.aplicar(self.data)

        # Pre-cargamos el integrador con el peso estático de la mesa (~0.083 de válvula) para arranque limpio
        self.integ[:] = 0.082
        self.e_ant[:] = 0.0
        self.x_ref_ant[:] = g.X0
        self.paso_actual = 0

        if self.render_mode is not None and self.flotante:
            self._sup = agua_marlup.Superficie(self.model, self.ola, estilo="deep", curvas="textura")
            self._rastro = rastro_marlup.Rastro(self.model)

        return self._obtener_obs(), self._armar_info(g.X0 * np.ones(3), np.zeros(3), 0.0)

    def step(self, action):
        x_ref = self._accion_a_elongacion(action)
        u = np.zeros(3, dtype=np.float64)
        V_sum, eta = 0.0, 0.0

        for _ in range(self.n_pi_por_paso):
            if self.flotante:
                V_sum, eta = self.hid.aplicar(self.data)
            x = self.data.qpos[self.qadr_x]
            e = x_ref - x
            nuevo = self.integ + self.ki * TS_PI * 0.5 * (e + self.e_ant)
            un = self.kp * e + nuevo
            u = np.clip(un, -1.0, 1.0)
            libre = (u == un) | (np.sign(e) != np.sign(un))
            self.integ[libre] = nuevo[libre]
            self.e_ant = e
            self.data.ctrl[self.act_valv] = u

            for _ in range(self.n_mj_por_pi):
                if not self.flotante:
                    rb, pb, hb = self._ola_impuesta(self.data.time)
                    self.data.ctrl[self.act_ola["roll"]] = rb
                    self.data.ctrl[self.act_ola["pitch"]] = pb
                    self.data.ctrl[self.act_ola["heave"]] = hb
                mujoco.mj_step(self.model, self.data)

        if self._rastro is not None:
            self._rastro.registrar(self.data)

        self.paso_actual += 1
        R_m = self.data.xmat[self.mesa_id].reshape(3, 3)
        R_b = self.data.xmat[self.base_id].reshape(3, 3)
        roll_m, pitch_m, _ = euler_zyx(R_m)
        viol = self._violacion_lazos()

        # Velocidad angular de la mesa en el mundo (cvel[:3] es rotacional en MuJoCo)
        mujoco.mj_objectVelocity(self.model, self.data, mujoco.mjtObj.mjOBJ_BODY, self.mesa_id, self._buf_vel, 0)
        wx_m, wy_m = float(self._buf_vel[0]), float(self._buf_vel[1])

        # Función de recompensa estrictamente positiva en (0, 5] con gradiente multi-escala y amortiguamiento anti-Nyquist
        e_deg = math.degrees(math.hypot(roll_m, pitch_m))
        r_ancho = 1.0 / (1.0 + (e_deg / 5.0) ** 2)
        r_medio = math.exp(-((e_deg / 2.2) ** 2))
        r_1deg = 1.5 * math.exp(-((e_deg / 0.9) ** 2))
        r_sub = 1.2 * math.exp(-((e_deg / 0.35) ** 2))
        x_med = float(x_ref.mean())
        f_heave = 0.2 + 0.8 * math.exp(-(((x_med - g.X0) / 0.02) ** 2))
        f_omega = 1.0 / (1.0 + 0.12 * (wx_m * wx_m + wy_m * wy_m))
        f_valv = 1.0 / (1.0 + 0.03 * float(u @ u))

        reward = float((r_ancho + r_medio + r_1deg + r_sub) * f_heave * f_omega * f_valv)
        self.x_ref_ant = x_ref.copy()

        # Condiciones de terminación por fallo físico (inversión 3-RPS, vuelco o apertura de rótulas)
        invalido = not np.isfinite(self.data.qpos).all() or not np.isfinite(self.data.qvel).all()
        mesa_invertida = R_m[2, 2] < 0.55
        base_volcada = R_b[2, 2] < 0.35
        lazos_rotos = viol > 0.015
        terminated = bool(invalido or mesa_invertida or base_volcada or lazos_rotos)
        if terminated:
            reward = 0.0

        truncated = bool(self.paso_actual >= self.max_pasos)
        obs = self._obtener_obs()
        if invalido:
            obs = np.nan_to_num(obs, nan=0.0, posinf=0.0, neginf=0.0)
        info = self._armar_info(x_ref, u, viol, V_sum=V_sum, eta=eta)
        if self.render_mode == "human":
            self.render()
        return obs, reward, terminated, truncated, info

    def _armar_info(self, x_ref, u, viol, V_sum=0.0, eta=0.0):
        R_b = self.data.xmat[self.base_id].reshape(3, 3)
        R_m = self.data.xmat[self.mesa_id].reshape(3, 3)
        rb, pb, yb = euler_zyx(R_b)
        rm, pm, ym = euler_zyx(R_m)
        x_act = self.data.qpos[self.qadr_x].copy()
        return {
            "t": float(self.data.time),
            "base_roll_deg": math.degrees(rb),
            "base_pitch_deg": math.degrees(pb),
            "base_yaw_deg": math.degrees(yb),
            "mesa_roll_deg": math.degrees(rm),
            "mesa_pitch_deg": math.degrees(pm),
            "mesa_yaw_deg": math.degrees(ym),
            "mesa_max_deg": max(abs(math.degrees(rm)), abs(math.degrees(pm))),
            "x": x_act,
            "x_ref": np.asarray(x_ref, dtype=np.float64).copy(),
            "u": np.asarray(u, dtype=np.float64).copy(),
            "viol_m": float(viol),
            "eta": float(eta),
            "V_sum": float(V_sum),
        }

    def render(self):
        if self.render_mode == "rgb_array":
            if self._renderer is None:
                self._renderer = mujoco.Renderer(self.model, 720, 1280)
            cam = mujoco.MjvCamera()
            cam.lookat[:] = self.data.xpos[self.base_id] + (0.0, 0.0, 0.25)
            cam.distance, cam.azimuth, cam.elevation = 6.2, 135, -12
            if self._sup is not None:
                self._sup.actualizar(self.data)
                self._sup.subir(self._renderer._mjr_context)
            self._renderer.update_scene(self.data, cam)
            if self._rastro is not None:
                self._rastro.dibujar(self._renderer.scene)
            return self._renderer.render()

        if self.render_mode == "human":
            from mujoco import viewer as mj_viewer

            if self._visor is None:
                self._visor = mj_viewer.launch_passive(self.model, self.data)
            if self._visor.is_running():
                if self._sup is not None:
                    self._sup.actualizar(self.data)
                    self._sup.subir_visor(self._visor)
                if self._rastro is not None:
                    self._visor.user_scn.ngeom = 0
                    self._rastro.dibujar(self._visor.user_scn)
                self._visor.sync()
        return None

    def close(self):
        if self._renderer is not None:
            self._renderer.close()
            self._renderer = None
        if self._visor is not None:
            self._visor.close()
            self._visor = None


class AccionNormalizada(gym.ActionWrapper):
    """Wrapper opcional [-1, 1]^3 -> distancias lineales [low, high] [m] (útil para algoritmos on-policy como PPO)."""

    def __init__(self, env):
        super().__init__(env)
        self._low = env.action_space.low.astype(np.float32)
        self._high = env.action_space.high.astype(np.float32)
        self.action_space = spaces.Box(low=-1.0, high=1.0, shape=(3,), dtype=np.float32)

    def action(self, action):
        a = np.clip(np.asarray(action, dtype=np.float32), -1.0, 1.0)
        return self._low + 0.5 * (a + 1.0) * (self._high - self._low)


gym.register(
    id="Marlup-v0",
    entry_point="entorno_marlup:MarlupEnv",
)
