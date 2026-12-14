"""
Entrenamiento y evaluación de un controlador por Aprendizaje por Refuerzo (Stable-Baselines3) para MARLUP.

Arquitectura eficiente para CPU ligera (AMD Ryzen 5 5500U, ~7.4 GB RAM):
  - Actor-Crítico Asimétrico (SAC / TD3):
      * El Actor π(s) observa únicamente el vector de estados de los 6 GDL de la base (`6dof` 6D o
        `6dof_dinamico` 12D) y comanda las 3 distancias lineales de los pistones en metros. Al no cerrar
        lazo de alta ganancia sobre `-x_actual`, queda libre por construcción de oscilaciones de Nyquist.
      * El Crítico Q(s_priv, a) observa durante el entrenamiento el estado físico Markoviano completo (22D:
        6 GDL base + posiciones/velocidades de los 3 pistones + inclinación/velocidad angular de la mesa),
        eliminando el sesgo POMDP en el bootstrapping de Bellman a 1 paso.
  - Al finalizar, el Actor se exporta a un modelo `MlpPolicy` estándar de Stable-Baselines3 cuyo
    `observation_space` es exactamente el de `MarlupEnv(modo_obs=...)` (6D, 12D o 15D) en unidades SI.

Uso:
    python entrenar_rl_marlup.py                          # entrena SAC (6dof_dinamico 12D -> 3 distancias [m])
    python entrenar_rl_marlup.py --obs 6dof               # entrena usando únicamente las 6 coordenadas de pose
    python entrenar_rl_marlup.py --algo td3 --pasos 100000
    python entrenar_rl_marlup.py --evaluar marlup_rl_sac.zip
"""

import argparse
import json
import os
import time
from pathlib import Path

import gymnasium as gym
import mujoco
import numpy as np
import torch
from PIL import Image
from stable_baselines3 import PPO, SAC, TD3
from stable_baselines3.common.callbacks import BaseCallback
from stable_baselines3.common.noise import NormalActionNoise
from stable_baselines3.common.torch_layers import BaseFeaturesExtractor
from stable_baselines3.common.vec_env import DummyVecEnv
from stable_baselines3.sac.policies import SACPolicy
from stable_baselines3.td3.policies import TD3Policy
from torch import nn

import agua_marlup
import entorno_marlup as em
import generar_marlup as g
import rastro_marlup
import simular_marlup as sim

AQUI = Path(__file__).resolve().parent
MODOS_PUBLICOS = ("6dof", "6dof_dinamico", "6dof_completo")


class NormalizadorFisico(BaseFeaturesExtractor):
    """Escala las observaciones físicas SI a ~O(1) dentro de PyTorch e impone invarianza SE(2) en (x, y, yaw).

    Si `observation_space` es mayor que `modo_obs` (durante entrenamiento asimétrico con estado privilegiado),
    recorta automáticamente las primeras `dim` componentes correspondientes al Actor o al Crítico.
    """

    def __init__(self, observation_space: gym.spaces.Box, modo_obs: str = "6dof_dinamico"):
        escala = em.ESCALAS_OBS[modo_obs].copy()
        dim = len(escala)
        super().__init__(observation_space, features_dim=dim)
        offset = np.zeros(dim, dtype=np.float32)
        mascara = np.ones(dim, dtype=np.float32)
        # Coordenadas cíclicas horizontales en el océano: x, y, yaw
        mascara[0], mascara[1], mascara[5] = 0.0, 0.0, 0.0
        if dim >= 12:
            mascara[6], mascara[7], mascara[11] = 0.0, 0.0, 0.0
        if dim >= 15:
            offset[12:15] = g.X0
        self.dim = dim
        self.register_buffer("offset", torch.tensor(offset, dtype=torch.float32))
        self.register_buffer("escala", torch.tensor(escala, dtype=torch.float32))
        self.register_buffer("mascara", torch.tensor(mascara, dtype=torch.float32))

    def forward(self, observations: torch.Tensor) -> torch.Tensor:
        z = (observations[..., : self.dim] - self.offset) / self.escala
        return torch.clamp(z * self.mascara, -8.0, 8.0)


class PoliticaAsimetricaSAC(SACPolicy):
    """SAC donde el Actor solo lee `modo_actor` (6D/12D/15D) y el Crítico lee el estado Markoviano (22D)."""

    def __init__(self, *args, modo_actor: str = "6dof_dinamico", **kwargs):
        self.modo_actor = modo_actor
        super().__init__(*args, **kwargs)

    def make_actor(self, features_extractor=None):
        ext = NormalizadorFisico(self.observation_space, modo_obs=self.modo_actor)
        return super().make_actor(features_extractor=ext)

    def make_critic(self, features_extractor=None):
        ext = NormalizadorFisico(self.observation_space, modo_obs="privilegiado")
        return super().make_critic(features_extractor=ext)


class PoliticaAsimetricaTD3(TD3Policy):
    """TD3 donde el Actor solo lee `modo_actor` (6D/12D/15D) y el Crítico lee el estado Markoviano (22D)."""

    def __init__(self, *args, modo_actor: str = "6dof_dinamico", **kwargs):
        self.modo_actor = modo_actor
        super().__init__(*args, **kwargs)

    def make_actor(self, features_extractor=None):
        ext = NormalizadorFisico(self.observation_space, modo_obs=self.modo_actor)
        return super().make_actor(features_extractor=ext)

    def make_critic(self, features_extractor=None):
        ext = NormalizadorFisico(self.observation_space, modo_obs="privilegiado")
        return super().make_critic(features_extractor=ext)


def exportar_modelo_despliegue(modelo_asim, algo: str, modo_obs: str, modo_accion: str, net_arch, kp: float):
    """Copia el Actor entrenado a un modelo SB3 estándar con `observation_space` limpio de `modo_obs`."""
    env_limpio = DummyVecEnv(
        [lambda: em.MarlupEnv(modo_obs=modo_obs, modo_accion=modo_accion, aleatorizar_mar=False, kp=kp, modo_hidro="lut")]
    )
    act_fn = modelo_asim.policy.actor_kwargs.get("activation_fn", nn.SiLU)
    pkw = {
        "features_extractor_class": NormalizadorFisico,
        "features_extractor_kwargs": {"modo_obs": modo_obs},
        "net_arch": net_arch,
        "activation_fn": act_fn,
    }
    cls = SAC if algo == "sac" else TD3
    limpio = cls("MlpPolicy", env_limpio, buffer_size=100, policy_kwargs=pkw, device="cpu")
    limpio.actor.load_state_dict(modelo_asim.actor.state_dict())
    if hasattr(limpio, "actor_target") and hasattr(modelo_asim, "actor_target"):
        limpio.actor_target.load_state_dict(modelo_asim.actor_target.state_dict())
    env_limpio.close()
    return limpio


def lr_coseno(lr_ini: float, lr_fin: float):
    """Decaimiento suave de learning rate (progress_remaining va de 1.0 a 0.0 en SB3)."""

    def _fn(progress_remaining: float) -> float:
        t = 1.0 - max(0.0, min(1.0, progress_remaining))
        return lr_fin + 0.5 * (lr_ini - lr_fin) * (1.0 + np.cos(np.pi * t))

    return _fn


def simular_episodio(
    politica_fn,
    modo_obs="6dof_dinamico",
    modo_accion="elongacion",
    base="flotante",
    hs=2.0,
    tp=8.0,
    direccion=45.0,
    duracion=40.0,
    modo_hidro="malla",
    kp=em.KP_DEF,
    env=None,
):
    """Corre un episodio determinista completo y devuelve la matriz de registro temporal y métricas."""
    cerrar = env is None
    if env is None:
        env = em.MarlupEnv(
            modo_obs=modo_obs,
            modo_accion=modo_accion,
            base=base,
            duracion=duracion,
            hs=hs,
            tp=tp,
            direccion=direccion,
            aleatorizar_mar=False,
            kp=kp,
            modo_hidro=modo_hidro,
        )
    else:
        env.max_pasos = round(duracion / env.dt_ctrl)
    obs, info = env.reset(options={"aleatorizar": False, "hs": hs, "tp": tp, "direccion": direccion, "rampa": 10.0})
    filas = []
    while True:
        accion = politica_fn(obs, env)
        obs, rew, term, trunc, info = env.step(accion)
        filas.append(
            [
                info["t"],
                info["base_roll_deg"],
                info["base_pitch_deg"],
                info["mesa_roll_deg"],
                info["mesa_pitch_deg"],
                *info["x"],
                *info["x_ref"],
                *info["u"],
                info["viol_m"],
                info["eta"],
                rew,
            ]
        )
        if term or trunc:
            break
    if cerrar:
        env.close()
    L = np.asarray(filas, dtype=np.float64)
    t_corte = 10.0 if base == "flotante" else 5.0
    est = L[:, 0] > t_corte
    if not est.any():
        est = L[:, 0] >= 0.0
    metricas = {
        "t_fin": float(L[-1, 0]),
        "completado": bool(L[-1, 0] >= duracion - 0.1),
        "base_max_roll": float(np.abs(L[est, 1]).max()),
        "base_max_pitch": float(np.abs(L[est, 2]).max()),
        "mesa_max_roll": float(np.abs(L[est, 3]).max()),
        "mesa_max_pitch": float(np.abs(L[est, 4]).max()),
        "mesa_rms_roll": float(np.sqrt(np.mean(L[est, 3] ** 2))),
        "mesa_rms_pitch": float(np.sqrt(np.mean(L[est, 4] ** 2))),
        "mesa_max": float(max(np.abs(L[est, 3]).max(), np.abs(L[est, 4]).max())),
        "mesa_rms": float(np.sqrt(np.mean(0.5 * (L[est, 3] ** 2 + L[est, 4] ** 2)))),
        "u_max": float(np.abs(L[est, 11:14]).max()),
        "viol_max_mm": float(1e3 * L[:, 14].max()),
        "retorno": float(L[:, 16].sum()),
    }
    return L, metricas


class CallbackEvaluacionMarlup(BaseCallback):
    """Evalúa periódicamente el Actor en los 3 escenarios canónicos y exporta el mejor modelo estándar."""

    def __init__(
        self, algo, modo_actor, modo_obs_env, modo_accion, net_arch, eval_freq, ruta_mejor, usar_norm_acc=False, kp=em.KP_DEF
    ):
        super().__init__(verbose=0)
        self.algo = algo
        self.modo_actor = modo_actor
        self.modo_obs_env = modo_obs_env
        self.modo_accion = modo_accion
        self.net_arch = net_arch
        self.eval_freq = eval_freq
        self.ruta_mejor = Path(ruta_mejor)
        self.usar_norm_acc = usar_norm_acc
        self.kp = kp
        self.mejor_puntaje = np.inf
        self.historial = []
        self.t0 = time.perf_counter()
        self.env_imp = em.MarlupEnv(
            modo_obs=modo_obs_env,
            modo_accion=modo_accion,
            base="impuesta",
            duracion=20.0,
            aleatorizar_mar=False,
            kp=kp,
            modo_hidro="lut",
        )
        self.env_flt = em.MarlupEnv(
            modo_obs=modo_obs_env,
            modo_accion=modo_accion,
            base="flotante",
            duracion=40.0,
            aleatorizar_mar=False,
            kp=kp,
            modo_hidro="lut",
        )

    def cerrar(self):
        self.env_imp.close()
        self.env_flt.close()

    def _predecir(self, obs, env):
        act, _ = self.model.predict(obs, deterministic=True)
        if self.usar_norm_acc:
            low, high = env.action_space.low, env.action_space.high
            act = low + 0.5 * (np.clip(act, -1.0, 1.0) + 1.0) * (high - low)
        return act

    def _on_step(self) -> bool:
        if self.num_timesteps % self.eval_freq != 0:
            return True

        _, m_imp = simular_episodio(
            self._predecir, self.modo_obs_env, self.modo_accion, base="impuesta", duracion=20.0, env=self.env_imp
        )
        _, m_hs1 = simular_episodio(
            self._predecir, self.modo_obs_env, self.modo_accion, base="flotante", hs=1.0, tp=8.0, duracion=30.0, env=self.env_flt
        )
        _, m_hs2 = simular_episodio(
            self._predecir, self.modo_obs_env, self.modo_accion, base="flotante", hs=2.0, tp=8.0, duracion=40.0, env=self.env_flt
        )

        penal = 0.0 if (m_imp["completado"] and m_hs1["completado"] and m_hs2["completado"]) else 50.0
        puntaje = penal + 0.6 * m_hs2["mesa_max"] + 1.5 * m_hs2["mesa_rms"] + 0.6 * m_hs1["mesa_max"] + m_imp["mesa_max"]
        dt = time.perf_counter() - self.t0
        fps = self.num_timesteps / max(dt, 1e-6)
        marca = ""
        if puntaje < self.mejor_puntaje:
            self.mejor_puntaje = puntaje
            if self.algo in ("sac", "td3"):
                exp = exportar_modelo_despliegue(self.model, self.algo, self.modo_actor, self.modo_accion, self.net_arch, self.kp)
                exp.save(str(self.ruta_mejor))
            else:
                self.model.save(str(self.ruta_mejor))
            marca = " *MEJOR*"

        reg = {
            "pasos": int(self.num_timesteps),
            "tiempo_s": round(dt, 1),
            "imp_max_deg": round(m_imp["mesa_max"], 3),
            "hs1_max_deg": round(m_hs1["mesa_max"], 3),
            "hs2_max_deg": round(m_hs2["mesa_max"], 3),
            "hs2_rms_deg": round(m_hs2["mesa_rms"], 3),
            "puntaje": round(puntaje, 4),
        }
        self.historial.append(reg)
        print(
            f"  [{self.num_timesteps:7d} pasos | {dt:5.1f}s | {fps:4.0f} st/s] "
            f"imp ±5°: {m_imp['mesa_max']:5.2f}° | Hs 1m: {m_hs1['mesa_max']:5.2f}° | "
            f"Hs 2m: máx {m_hs2['mesa_max']:5.2f}° (RMS {m_hs2['mesa_rms']:4.2f}°){marca}",
            flush=True,
        )
        return True


def crear_fabrica_env(modo_obs_env, modo_accion, semilla, usar_norm_acc=False, kp=em.KP_DEF, mix_impuesta=False, idx=0):
    def _init():
        base = "impuesta" if (mix_impuesta and idx == 3) else "flotante"
        env = em.MarlupEnv(
            modo_obs=modo_obs_env,
            modo_accion=modo_accion,
            base=base,
            duracion=24.0,
            aleatorizar_mar=True,
            rango_hs=(0.5, 2.7),
            rango_tp=(5.0, 11.0),
            rampa_ola=1.5,
            kp=kp,
            modo_hidro="lut",
        )
        if usar_norm_acc:
            env = em.AccionNormalizada(env)
        env.reset(seed=semilla + 1000 * idx)
        return env

    return _init


def cargar_modelo(ruta, algo="auto"):
    ruta = Path(ruta)
    if algo == "auto":
        nombre = ruta.stem.lower()
        if "td3" in nombre:
            algo = "td3"
        elif "ppo" in nombre:
            algo = "ppo"
        else:
            algo = "sac"
    cls = {"td3": TD3, "sac": SAC, "ppo": PPO}[algo]
    return cls.load(str(ruta), device="cpu"), algo


def entrenar(a):
    torch.set_num_threads(min(4, os.cpu_count() or 4))
    usar_norm_acc = False
    asimetrico = a.algo in ("sac", "td3")
    modo_obs_env = "privilegiado" if asimetrico else a.obs
    net_arch = [128, 128]

    _ = em._obtener_flotador("lut")

    venv = DummyVecEnv(
        [
            crear_fabrica_env(modo_obs_env, a.accion, a.semilla, usar_norm_acc=usar_norm_acc, kp=a.kp, mix_impuesta=True, idx=i)
            for i in range(a.n_envs)
        ]
    )

    if a.algo == "td3":
        ruido = NormalActionNoise(mean=np.zeros(3), sigma=0.05 * np.ones(3))
        modelo = TD3(
            PoliticaAsimetricaTD3,
            venv,
            learning_rate=lr_coseno(1e-3, 5e-5),
            buffer_size=150_000,
            learning_starts=1_500,
            batch_size=128,
            tau=0.008,
            gamma=0.94,
            train_freq=(2, "step"),
            gradient_steps=2,
            action_noise=ruido,
            policy_delay=2,
            target_policy_noise=0.01,
            target_noise_clip=0.025,
            policy_kwargs={"modo_actor": a.obs, "net_arch": net_arch, "activation_fn": nn.SiLU},
            seed=a.semilla,
            device="cpu",
        )
        with torch.no_grad():
            for capa in (modelo.actor.mu[-2], modelo.actor_target.mu[-2]):
                if isinstance(capa, nn.Linear):
                    capa.weight.mul_(0.05)
                    capa.bias.zero_()
    elif a.algo == "sac":
        modelo = SAC(
            PoliticaAsimetricaSAC,
            venv,
            learning_rate=lr_coseno(1e-3, 5e-5),
            buffer_size=150_000,
            learning_starts=1_500,
            batch_size=128,
            tau=0.008,
            gamma=0.94,
            train_freq=(2, "step"),
            gradient_steps=2,
            ent_coef="auto_0.003",
            target_entropy=-8.0,
            policy_kwargs={"modo_actor": a.obs, "net_arch": net_arch, "activation_fn": nn.SiLU},
            seed=a.semilla,
            device="cpu",
        )
        with torch.no_grad():
            modelo.actor.mu.weight.mul_(0.05)
            modelo.actor.mu.bias.zero_()
    else:
        modelo = PPO(
            "MlpPolicy",
            venv,
            learning_rate=lr_coseno(4e-4, 3e-5),
            n_steps=512,
            batch_size=256,
            n_epochs=10,
            gamma=0.95,
            gae_lambda=0.92,
            clip_range=0.2,
            policy_kwargs={
                "features_extractor_class": NormalizadorFisico,
                "features_extractor_kwargs": {"modo_obs": a.obs},
                "net_arch": {"pi": net_arch, "vf": net_arch},
                "activation_fn": nn.SiLU,
                "log_std_init": float(np.log(0.022)),
            },
            seed=a.semilla,
            device="cpu",
        )
        centro_acc = 0.5 * (venv.action_space.low + venv.action_space.high)
        with torch.no_grad():
            modelo.policy.action_net.weight.mul_(0.01)
            modelo.policy.action_net.bias.copy_(torch.tensor(centro_acc, dtype=torch.float32))

    sufijo = f"{a.algo}_{a.obs}" if a.obs != "6dof_dinamico" else a.algo
    ruta_salida = a.salida or (AQUI / f"marlup_rl_{sufijo}.zip")
    ruta_mejor = AQUI / f"marlup_rl_{sufijo}_mejor.zip"
    n_params_actor = (
        sum(p.numel() for p in modelo.actor.parameters()) if asimetrico else sum(p.numel() for p in modelo.policy.parameters())
    )
    dim_actor = len(em.ESCALAS_OBS[a.obs])
    print(
        f"Entrenando {a.algo.upper()} {'asimétrico' if asimetrico else ''} | Actor obs={a.obs} ({dim_actor},) -> "
        f"accion={a.accion} (3,) [{n_params_actor:,} params en Actor] | Crítico ({venv.observation_space.shape[0]},) | "
        f"{a.n_envs} envs CPU | {a.pasos:,} pasos",
        flush=True,
    )

    cb = CallbackEvaluacionMarlup(
        algo=a.algo,
        modo_actor=a.obs,
        modo_obs_env=modo_obs_env,
        modo_accion=a.accion,
        net_arch=net_arch,
        eval_freq=max(1, a.eval_cada // a.n_envs) * a.n_envs,
        ruta_mejor=ruta_mejor,
        usar_norm_acc=usar_norm_acc,
        kp=a.kp,
    )
    t0 = time.perf_counter()
    modelo.learn(total_timesteps=a.pasos, callback=cb, progress_bar=False)
    dt = time.perf_counter() - t0
    cb.cerrar()
    venv.close()

    if ruta_mejor.exists():
        if ruta_salida.exists():
            ruta_salida.unlink()
        ruta_mejor.rename(ruta_salida)
    elif asimetrico:
        exp = exportar_modelo_despliegue(modelo, a.algo, a.obs, a.accion, net_arch, a.kp)
        exp.save(str(ruta_salida))
    else:
        modelo.save(str(ruta_salida))
    print(f"Modelo exportado ({a.obs} -> 3 pistones [m]) en {ruta_salida} ({dt:.1f} s, {a.pasos / dt:.0f} st/s)", flush=True)

    ruta_hist = ruta_salida.with_suffix(".historial.json")
    ruta_hist.write_text(json.dumps(cb.historial, indent=2, ensure_ascii=False), encoding="utf-8")
    return ruta_salida, cb.historial


def guardar_captura_rl(modelo, modo_obs, modo_accion, usar_norm_acc, ruta_png, instante=17.5, kp=em.KP_DEF):
    """Renderiza una vista 3D offscreen de MARLUP controlado por el agente RL en pleno oleaje Hs = 2 m."""
    env = em.MarlupEnv(
        modo_obs=modo_obs,
        modo_accion=modo_accion,
        base="flotante",
        duracion=instante + 0.5,
        hs=2.0,
        tp=8.0,
        direccion=45.0,
        aleatorizar_mar=False,
        kp=kp,
        modo_hidro="malla",
    )
    xml = g.generar("rps", env.G, base="flotante")
    curvas, _ = agua_marlup.resolver_curvas("auto")
    xml = agua_marlup.insertar(xml, estilo="deep", curvas=curvas)
    xml = agua_marlup.poner_cielo(xml)
    m_vis = mujoco.MjModel.from_xml_string(xml)
    d_vis = mujoco.MjData(m_vis)
    mujoco.mj_forward(m_vis, d_vis)

    obs, _ = env.reset(options={"aleatorizar": False, "hs": 2.0, "tp": 8.0, "direccion": 45.0, "rampa": 10.0})
    sup = agua_marlup.Superficie(m_vis, env.ola, estilo="deep", curvas=curvas)
    rastro = rastro_marlup.Rastro(m_vis)
    fija = env.data.xpos[env.base_id].copy() + (0.0, 0.0, 0.15)

    n_pasos = round(instante / env.dt_ctrl)
    for _ in range(n_pasos):
        act, _ = modelo.predict(obs, deterministic=True)
        if usar_norm_acc:
            low, high = env.action_space.low, env.action_space.high
            act = low + 0.5 * (np.clip(act, -1.0, 1.0) + 1.0) * (high - low)
        obs, _, term, trunc, _ = env.step(act)
        d_vis.qpos[:] = env.data.qpos
        d_vis.time = env.data.time
        mujoco.mj_forward(m_vis, d_vis)
        rastro.registrar(d_vis)
        if term or trunc:
            break
    env.close()

    cam = mujoco.MjvCamera()
    cam.lookat[:] = fija
    cam.distance, cam.azimuth, cam.elevation = 6.5, 135, -12
    sup.actualizar(d_vis)
    with mujoco.Renderer(m_vis, 720, 1280) as r:
        sup.subir(r._mjr_context)
        r.update_scene(d_vis, cam)
        sup.dibujar_lineas(r.scene)
        rastro.dibujar(r.scene)
        Image.fromarray(r.render()).save(ruta_png)
    print(f"  vista 3D RL (t = {d_vis.time:.2f} s): {ruta_png}", flush=True)


def evaluar_y_graficar(ruta_modelo, algo, modo_obs, modo_accion, historial=None, kp=em.KP_DEF, abrir=True):
    modelo, algo_det = cargar_modelo(ruta_modelo, algo)
    usar_norm_acc = False

    def pol_rl(obs, env):
        act, _ = modelo.predict(obs, deterministic=True)
        if usar_norm_acc:
            low, high = env.action_space.low, env.action_space.high
            act = low + 0.5 * (np.clip(act, -1.0, 1.0) + 1.0) * (high - low)
        return act

    def pol_ik(obs, env):
        x_ref = sim.ik_rps(env.G, float(obs[3]), float(obs[4]))
        return env.elongacion_a_accion(x_ref)

    def pol_fija(_obs, env):
        return env.elongacion_a_accion(np.full(3, g.X0))

    escenarios = [
        ("Base impuesta ±5°", {"base": "impuesta", "hs": 0.0, "tp": 8.0, "duracion": 40.0, "modo_hidro": "lut"}),
        ("Flotante · Hs 1 m, Tp 8 s", {"base": "flotante", "hs": 1.0, "tp": 8.0, "duracion": 40.0, "modo_hidro": "malla"}),
        ("Flotante · Hs 2 m, Tp 8 s", {"base": "flotante", "hs": 2.0, "tp": 8.0, "duracion": 40.0, "modo_hidro": "malla"}),
    ]

    print("\n=== EVALUACIÓN COMPARATIVA (MALLA EXACTA DEL FLOTADOR, 40 s) ===", flush=True)
    resultados = {}
    series_hs2 = {}
    for nombre, kw in escenarios:
        L_fija, m_fija = simular_episodio(pol_fija, modo_obs, modo_accion, kp=kp, **kw)
        L_ik, m_ik = simular_episodio(pol_ik, modo_obs, modo_accion, kp=kp, **kw)
        L_rl, m_rl = simular_episodio(pol_rl, modo_obs, modo_accion, kp=kp, **kw)
        resultados[nombre] = {"sin_control": m_fija, "ik_pi": m_ik, "rl": m_rl}
        if "Hs 2 m" in nombre:
            series_hs2 = {"sin_control": L_fija, "ik_pi": L_ik, "rl": L_rl}
        print(f"\n[{nombre}] (base máx roll/pitch = {m_rl['base_max_roll']:.2f}° / {m_rl['base_max_pitch']:.2f}°)")
        print(
            f"  Sin compensar : máx {m_fija['mesa_max']:5.2f}° (roll {m_fija['mesa_max_roll']:5.2f}°, pitch {m_fija['mesa_max_pitch']:5.2f}°) | RMS {m_fija['mesa_rms']:.2f}°"
        )
        print(
            f"  IK + PI       : máx {m_ik['mesa_max']:5.2f}° (roll {m_ik['mesa_max_roll']:5.2f}°, pitch {m_ik['mesa_max_pitch']:5.2f}°) | RMS {m_ik['mesa_rms']:.2f}°"
        )
        print(
            f"  RL ({algo_det.upper():3s})      : máx {m_rl['mesa_max']:5.2f}° (roll {m_rl['mesa_max_roll']:5.2f}°, pitch {m_rl['mesa_max_pitch']:5.2f}°) | RMS {m_rl['mesa_rms']:.2f}° | |u|≤{m_rl['u_max']:.2f}",
            flush=True,
        )

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    L_ik = series_hs2["ik_pi"]
    L_rl = series_hs2["rl"]
    t_ik, t_rl = L_ik[:, 0], L_rl[:, 0]

    suf = f"_{modo_obs}" if modo_obs != "6dof_dinamico" else ""
    png_comp = AQUI / f"sim_marlup_rl{suf}.png"
    fig, ax = plt.subplots(4, 1, figsize=(11, 12), sharex=True)
    for j, (nom, cb, cm) in enumerate((("roll", 1, 3), ("pitch", 2, 4))):
        ax[j].plot(t_rl, L_rl[:, cb], color="0.65", lw=1.1, label=f"base {nom}")
        ax[j].plot(t_ik, L_ik[:, cm], color="C1", lw=1.2, ls="--", label=f"mesa IK+PI ({nom})")
        ax[j].plot(t_rl, L_rl[:, cm], color="C0", lw=1.5, label=f"mesa RL {algo_det.upper()} ({nom})")
        ax[j].axhspan(-1, 1, color="C2", alpha=0.14, label="requisito ±1°")
        ax[j].set_ylabel(f"{nom} [°]")
        ax[j].legend(loc="upper right", ncol=4, fontsize=9)
        ax[j].grid(alpha=0.3)

    for i in range(3):
        ax[2].plot(t_rl, 1e3 * L_rl[:, 5 + i], color=f"C{i}", lw=1.3, label=f"x{i + 1} real")
        ax[2].plot(t_rl, 1e3 * L_rl[:, 8 + i], color=f"C{i}", ls=":", lw=1.0, label=f"x{i + 1} ref RL")
    ax[2].set_ylabel("pistón [mm]")
    ax[2].legend(loc="upper right", ncol=3, fontsize=9)
    ax[2].grid(alpha=0.3)

    if historial:
        ax[2].tick_params(labelbottom=True)
        ax[2].set_xlabel("t [s]")
        ax[3].remove()
        ax3 = fig.add_subplot(4, 1, 4)
        pasos_h = [r["pasos"] / 1e3 for r in historial]
        ax3.plot(pasos_h, [r["imp_max_deg"] for r in historial], "o-", lw=1.4, label="Base impuesta ±5° (máx)")
        ax3.plot(pasos_h, [r["hs1_max_deg"] for r in historial], "s-", lw=1.4, label="Flotante Hs=1 m (máx)")
        ax3.plot(pasos_h, [r["hs2_max_deg"] for r in historial], "^-", lw=1.5, label="Flotante Hs=2 m (máx)")
        ax3.plot(pasos_h, [r["hs2_rms_deg"] for r in historial], "d--", lw=1.3, label="Flotante Hs=2 m (RMS)")
        ax3.axhline(1.0, color="C2", ls="--", lw=1.1, label="requisito 1°")
        ax3.set_xlabel("pasos de entrenamiento [miles]")
        ax3.set_ylabel("error mesa [°]")
        ax3.legend(loc="upper right", ncol=3, fontsize=9)
        ax3.grid(alpha=0.3)
    else:
        for i in range(3):
            ax[3].plot(t_rl, L_rl[:, 11 + i], color=f"C{i}", lw=1.1, label=f"u{i + 1} válvula")
        ax[3].set_ylabel("mando u [-1, 1]")
        ax[3].set_xlabel("t [s]")
        ax[3].legend(loc="upper right", ncol=3, fontsize=9)
        ax[3].grid(alpha=0.3)

    fig.suptitle(
        f"MARLUP en MuJoCo: Controlador RL ({algo_det.upper()}, obs={modo_obs}) vs Cinemática Inversa Exacta (Hs=2 m, Tp=8 s)"
    )
    fig.tight_layout()
    fig.savefig(png_comp, dpi=120)
    plt.close(fig)
    print(f"\n  gráfico comparativo: {png_comp}", flush=True)

    png_vista = AQUI / f"vista_marlup_rl{suf}.png"
    guardar_captura_rl(modelo, modo_obs, modo_accion, usar_norm_acc, png_vista, instante=17.5, kp=kp)

    ruta_res = Path(ruta_modelo).with_suffix(".resultados.json")
    ruta_res.write_text(json.dumps(resultados, indent=2, ensure_ascii=False), encoding="utf-8")

    if abrir and hasattr(os, "startfile"):
        os.startfile(png_comp)
        os.startfile(png_vista)
    return resultados, png_comp, png_vista


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--algo", choices=("ppo", "sac", "td3"), default="ppo", help="algoritmo de Stable-Baselines3")
    ap.add_argument(
        "--obs",
        choices=MODOS_PUBLICOS,
        default="6dof_dinamico",
        help="vector de estados del Actor: 6dof (pose 6D), 6dof_dinamico (pose+vel 12D) o 6dof_completo (15D)",
    )
    ap.add_argument(
        "--accion",
        choices=("elongacion", "largo_total"),
        default="elongacion",
        help="3 distancias lineales [m]: elongación [0.12, 0.34] o largo pivote-pivote",
    )
    ap.add_argument("--pasos", type=int, default=240_000, help="pasos totales de entrenamiento")
    ap.add_argument("--n-envs", type=int, default=4, help="entornos vectorizados en DummyVecEnv")
    ap.add_argument("--eval-cada", type=int, default=24_000, help="frecuencia de evaluación [pasos]")
    ap.add_argument("--kp", type=float, default=em.KP_DEF, help="Kp del lazo PI interno de los cilindros")
    ap.add_argument("--semilla", type=int, default=42)
    ap.add_argument("-o", "--salida", type=Path, help="ruta del modelo .zip de salida")
    ap.add_argument("--evaluar", type=Path, metavar="ZIP", help="solo evalúa un modelo .zip ya entrenado")
    ap.add_argument("--no-abrir", action="store_true", help="no abrir imágenes al finalizar")
    a = ap.parse_args()

    if a.evaluar:
        hist_p = a.evaluar.with_suffix(".historial.json")
        hist = json.loads(hist_p.read_text(encoding="utf-8")) if hist_p.exists() else None
        evaluar_y_graficar(a.evaluar, a.algo, a.obs, a.accion, historial=hist, kp=a.kp, abrir=not a.no_abrir)
    else:
        ruta_mod, hist = entrenar(a)
        evaluar_y_graficar(ruta_mod, a.algo, a.obs, a.accion, historial=hist, kp=a.kp, abrir=not a.no_abrir)


if __name__ == "__main__":
    main()
