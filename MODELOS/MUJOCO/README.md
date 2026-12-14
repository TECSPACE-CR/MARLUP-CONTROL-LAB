# MARLUP en MuJoCo

Modelo multicuerpo de la plataforma de nivelación (3 cilindros, base con oleaje) para MuJoCo ≥ 3.0
(`pip install mujoco matplotlib`; probado con 3.3.3).

| Archivo | Qué es |
|---|---|
| `generar_marlup.py` | Genera los MJCF desde la geometría del CAD (R_B = 0.7608, R_T = 0.143, Z0 = 1.377 m, φ = −30/90/210°) y los parámetros de `MARLUP_hydr_params.m`. **Fuente de verdad:** los XML no se editan a mano. |
| `marlup_rps.xml` | Mecanismo **3-RPS**: revoluta tangencial en la base, prismático y rótula bajo la mesa. Tiene roll, pitch y heave. Es el que se usa por defecto. |
| `marlup_cad.xml` | Topología del ensamble CAD y del Simscape: cardán en la base y pasador tangencial bajo la mesa (dos `connect`). |
| `simular_marlup.py` | Oleaje en la base → IK → PI discreto de 10 ms (Kp = 20, Ki = 1, ±1, anti-windup) → válvula → cilindro. Imprime métricas y guarda `sim_marlup_<modelo>.png`. |

```
python simular_marlup.py                 # 3-RPS, IK exacta, 40 s
python simular_marlup.py --ver           # con el visor 3D en tiempo real
python simular_marlup.py --modelo cad    # topología del CAD
python simular_marlup.py --ik marlup     # la marlup_ik del proyecto
python simular_marlup.py --roll 8 --pitch 6 --heave 0.5 --t 60
```

## Modelado

- **Base (flotador):** juntas heave z → pitch y → roll x (R_b = Ry·Rx, igual que la `Unión 4DOF`). Servos de
  posición muy rígidos le imponen el oleaje: suma de senos con periodos de 8/3.7 s en roll y 10.3/4.4 s en pitch.
- **Cilindro + válvula (simplificado):** `u ∈ [−1, 1]` fija una velocidad objetivo `u·0.29 m/s`. Entre la válvula y el aceite
  hay un filtro de 5 ms y una "rigidez de velocidad" kv = 5·10⁴ N/(m/s). La fuerza se limita a A·160 bar
  (+20.1 kN al extender, −10.3 kN al retraer). No es el modelo hidráulico de Simscape: no tiene volúmenes ni presiones.
- **Masas (supuestas):** mesa + lanzadera 60 kg (3 × `m_load`), camisa 8 kg, vástago 2 kg.
- **IK exacta del 3-RPS (`ik_rps`):** pide la mesa horizontal en el mundo y resuelve los movimientos parásitos
  (cx, cy, yaw) para que cada rótula quede en el plano de su revoluta.

## Resultados (ola de ±5° en roll y pitch, heave de 0.3 m, 40 s)

| Modelo | IK | Mesa máx (roll / pitch) | Comentario |
|---|---|---|---|
| 3-RPS | exacta | **0.84° / 0.66°** | Cumple 1°, con errores de pistón ≤ 2.3 mm y \|u\| ≤ 0.06 |
| 3-RPS | `marlup_ik` | diverge | Sobrecompensa ~3× desde el primer segundo: gira la mesa alrededor del centro de la base |
| CAD (cardán + pasador) | exacta | 4.1° / 4.0° | No nivela |

**Hallazgo:** con la topología del CAD, el jacobiano de los lazos tiene rango 14 de 18 y deja **un solo GDL, heave**,
aunque los tres pistones estén libres. Con un cardán abajo y un pasador tangencial arriba la mesa no puede inclinarse
respecto de la base, y los cilindros solo la inclinan forzando las juntas. Esto concuerda con g = R_T/R_B ≈ 0.19 de la
BITÁCORA. Una rótula (o un cardán) bajo la mesa en lugar del pasador lo convierte en un 3-RPS nivelable.
