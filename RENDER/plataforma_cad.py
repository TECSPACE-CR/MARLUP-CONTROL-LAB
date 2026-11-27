"""Plataforma MARLUP con las piezas reales del CAD (ably.SLDASM exportado desde Fusion, un STL por cuerpo).

Mismo contrato que plataforma.build: build(z_base) -> {'z_mesa_top', 'radio_mesa', 'objetos'}.
Los STL vienen en mm, con Y vertical (convención de SolidWorks) y las piezas ya en su posición del
ensamble. Se pasan a metros y Z arriba, se centra la base (base.stl) en el origen y su cara inferior
queda en z_base.
"""

import glob
import math
import os

import bpy
from mathutils import Matrix, Vector

CARPETA_POR_DEFECTO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cad")

# Mesa: el plato que sostiene la carga. No está en ably.SLDASM; sale del bloque
# 'PLATO SUPERIOR DEL ROBOT/Cylindrical Solid' de Model_aaron.slx, montado sobre el apex (Triangular.SLDPRT)
# con 'Rigid Transform2' (solo una rotación de 90° en X que deja su eje vertical).
MESA_RADIO = 0.65       # [m] CylinderRadius
MESA_ESPESOR = 0.049    # [m] CylinderLength

# Material por tipo de pieza (prefijo del nombre del STL exportado por Fusion)
MATERIALES = {
    "base": ("MAT_acero", (0.70, 0.72, 0.75, 1.0), 1.0, 0.35),
    "Triangular": ("MAT_acero", (0.70, 0.72, 0.75, 1.0), 1.0, 0.35),   # apex: donde se sujeta la mesa
    "pipe1": ("MAT_cilindro", (0.02, 0.08, 0.25, 1.0), 0.3, 0.40),
    "connecting_pipe": ("MAT_cromo", (0.95, 0.95, 0.95, 1.0), 1.0, 0.08),
    "connector": ("MAT_acero", (0.70, 0.72, 0.75, 1.0), 1.0, 0.35),
    "rotate": ("MAT_junta", (0.04, 0.04, 0.045, 1.0), 0.6, 0.45),
    "joint_block": ("MAT_junta", (0.04, 0.04, 0.045, 1.0), 0.6, 0.45),
    "bolt": ("MAT_acero", (0.70, 0.72, 0.75, 1.0), 1.0, 0.35),
    "BOLT": ("MAT_acero", (0.70, 0.72, 0.75, 1.0), 1.0, 0.35),
}


def _material(nombre, color, metalico, rugosidad):
    mat = bpy.data.materials.get(nombre)
    if mat is None:
        mat = bpy.data.materials.new(nombre)
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs["Base Color"].default_value = color
            bsdf.inputs["Metallic"].default_value = metalico
            bsdf.inputs["Roughness"].default_value = rugosidad
    return mat


def _tipo(nombre_archivo):
    """'marlup_ably_connecting_pipe_2_Cuerpo3.stl' -> 'connecting_pipe'."""
    base = os.path.basename(nombre_archivo)
    base = base.replace("marlup_ably_", "").rsplit("_Cuerpo", 1)[0]
    return base.rstrip("0123456789").rstrip("_")


def build(z_base=0.0, coleccion="MARLUP_plataforma", carpeta=None):
    carpeta = carpeta or CARPETA_POR_DEFECTO
    archivos = sorted(glob.glob(os.path.join(carpeta, "*.stl")))
    if not archivos:
        raise FileNotFoundError(f"No hay STL del CAD en {carpeta}")

    col = bpy.data.collections.get(coleccion) or bpy.data.collections.new(coleccion)
    if col.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(col)

    # mm -> m y Y arriba -> Z arriba (rotación de +90° alrededor de X)
    conv = Matrix.Rotation(math.radians(90.0), 4, "X") @ Matrix.Scale(0.001, 4)

    objetos = []
    for ruta in archivos:
        antes = set(bpy.data.objects)
        bpy.ops.wm.stl_import(filepath=ruta)
        nuevos = [o for o in bpy.data.objects if o not in antes]
        tipo = _tipo(ruta)
        nom_mat, color, met, rug = MATERIALES.get(tipo, MATERIALES["connector"])
        mat = _material(nom_mat, color, met, rug)
        for o in nuevos:
            o.data.transform(conv)
            o.data.materials.clear()
            o.data.materials.append(mat)
            for p in o.data.polygons:
                p.use_smooth = True
            o["tipo_cad"] = tipo
            for c in list(o.users_collection):
                c.objects.unlink(o)
            col.objects.link(o)
            objetos.append(o)

    # Autosuavizado por ángulo para que las piezas mecanizadas no se vean facetadas ni blandas
    for o in objetos:
        try:
            o.modifiers.new("Suavizado", "SMOOTH_BY_ANGLE")
        except (TypeError, RuntimeError):
            pass

    def caja(objs):
        vs = [v.co for o in objs for v in o.data.vertices]
        return (Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs))),
                Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs))))

    base = [o for o in objetos if o["tipo_cad"] == "base"]
    mesa = [o for o in objetos if o["tipo_cad"] == "Triangular"]
    bmin, bmax = caja(base or objetos)
    centro = Vector(((bmin.x + bmax.x) / 2, (bmin.y + bmax.y) / 2, bmin.z))
    desplazar = Matrix.Translation(Vector((0.0, 0.0, z_base)) - centro)
    for o in objetos:
        o.data.transform(desplazar)
        o.data.update()

    patas = _clasificar(objetos)

    # Apex (Triangular): la mesa se apoya en su cara superior, centrada sobre él
    amin, amax = caja(mesa or objetos)
    cx, cy = (amin.x + amax.x) / 2, (amin.y + amax.y) / 2
    radio_apex = max(math.hypot(v.co.x - cx, v.co.y - cy) for o in (mesa or objetos) for v in o.data.vertices)

    bpy.ops.mesh.primitive_cylinder_add(vertices=128, radius=MESA_RADIO, depth=MESA_ESPESOR,
                                        location=(cx, cy, amax.z + MESA_ESPESOR / 2))
    plato = bpy.context.active_object
    plato.name = "Mesa_Plato"
    plato["tipo_cad"] = "mesa"
    plato["grupo"] = "mesa"
    plato.data.materials.append(_material("MAT_mesa", (0.92, 0.92, 0.90, 1.0), 0.2, 0.40))
    bisel = plato.modifiers.new("Bisel", "BEVEL")
    bisel.width = 0.004
    bisel.segments = 3
    try:
        plato.modifiers.new("Suavizado", "SMOOTH_BY_ANGLE")
    except (TypeError, RuntimeError):
        pass
    for c in list(plato.users_collection):
        c.objects.unlink(plato)
    col.objects.link(plato)
    objetos.append(plato)
    z_mesa_top = amax.z + MESA_ESPESOR

    tmin, tmax = caja([o for o in objetos if o is not plato])
    print(f"[plataforma_cad] {len(objetos) - 1} cuerpos del CAD + mesa | base centrada en el origen | "
          f"caja {1000 * (tmax.x - tmin.x):.0f} x {1000 * (tmax.y - tmin.y):.0f} x {1000 * (tmax.z - tmin.z):.0f} mm | "
          f"apex: tope z = {amax.z:.3f} m, radio {radio_apex:.3f} m | mesa: Ø {2 * MESA_RADIO:.2f} m x "
          f"{1000 * MESA_ESPESOR:.0f} mm, tope z = {z_mesa_top:.3f} m, centro ({cx:.3f}, {cy:.3f})")
    return {"z_mesa_top": z_mesa_top, "radio_mesa": MESA_RADIO, "centro_mesa": (cx, cy),
            "patas": patas, "objetos": [o.name for o in objetos]}


def _centroide(o):
    vs = o.data.vertices
    return sum((v.co for v in vs), Vector()) / len(vs)


def _clasificar(objetos):
    """Asigna a cada pieza un grupo ('base', 'inferior', 'superior' o 'mesa') y su pata.

    El eje de cada pata sale de su camisa (pipe1): la dirección principal de sus vértices. Cada pieza se
    proyecta sobre el eje de la pata más cercana (s, desde el centro de la camisa):
      base:     rotate con s < -0.45 (horquilla inferior, sujeta a la base), bolt_M14 y la base
      inferior: junta inferior, rotate de la camisa, connector1, pipe1, connector2 (se mueve con la camisa)
      superior: connecting_pipe (pistón y vástago), rotate2 y junta superior (se mueve con el vástago)
      mesa:     rotate con s > 0.5 (horquilla superior, sujeta al apex) y el apex (Triangular)
    Los pivotes de cada pata son los centros de sus dos juntas universales (joint_block).
    """
    import numpy as np

    camisas = [o for o in objetos if o["tipo_cad"] == "pipe1"]
    ejes = []
    for c in camisas:
        v = np.array([tuple(p.co) for p in c.data.vertices])
        cen = v.mean(axis=0)
        u = np.linalg.svd(v - cen, full_matrices=False)[2][0]
        ejes.append((cen, u if u[2] > 0 else -u))

    for o in objetos:
        tipo = o["tipo_cad"]
        if tipo == "base":
            o["grupo"], o["pata"] = "base", -1
            continue
        if tipo == "Triangular":
            o["grupo"], o["pata"] = "mesa", -1
            continue
        c = np.array(tuple(_centroide(o)))
        dist = []
        for cen, u in ejes:
            d = c - cen
            s = float(d @ u)
            dist.append((float(np.linalg.norm(d - s * u)), s))
        i = int(np.argmin([d for d, _ in dist]))
        s = dist[i][1]
        if tipo.startswith("bolt_M14") or (tipo == "rotate" and s < -0.45):
            grupo = "base"
        elif tipo == "rotate" and s > 0.5:
            grupo = "mesa"
        elif tipo in ("connecting_pipe", "rotate2") or s > 0.5:
            grupo = "superior"
        else:
            grupo = "inferior"
        o["grupo"], o["pata"] = grupo, i

    patas = []
    for i in range(len(ejes)):
        juntas = [o for o in objetos if o["tipo_cad"] == "joint_block" and o["pata"] == i]
        juntas.sort(key=lambda o: _centroide(o).z)
        b, p = _centroide(juntas[0]), _centroide(juntas[-1])
        patas.append({"b": tuple(b), "p": tuple(p), "largo": (p - b).length})
    conteo = {}
    for o in objetos:
        conteo[o["grupo"]] = conteo.get(o["grupo"], 0) + 1
    print(f"[plataforma_cad] grupos: {conteo} | largo entre juntas: "
          + ", ".join(f"{1000 * p['largo']:.0f}" for p in patas) + " mm")
    return patas


def posar(res, rot_base):
    """Pone el mecanismo en la pose que ordena la cinemática inversa (arquitectura B).

    rot_base: Matrix 3x3, giro de la base alrededor de su centro (el origen, en la cubierta).
    La base gira rot_base; la mesa (apex, plato y horquillas superiores) queda fija y nivelada, porque la
    IK le ordena R_b^T respecto de la base; cada pata va de su junta inferior b' = R·b a su junta superior p:
    la mitad inferior gira alrededor de b' y la superior alrededor de p, y el vástago sale de la camisa
    lo que cambia la distancia entre juntas. Devuelve la elongación de cada pata [m].
    """
    R = rot_base.to_4x4()
    elong = []
    for i, pata in enumerate(res["patas"]):
        b, p = Vector(pata["b"]), Vector(pata["p"])
        b1 = rot_base @ b
        u0, u1 = (p - b).normalized(), (p - b1).normalized()
        q = u0.rotation_difference(u1).to_matrix().to_4x4()
        m_inf = Matrix.Translation(b1) @ q @ Matrix.Translation(-b)
        m_sup = Matrix.Translation(p) @ q @ Matrix.Translation(-p)
        for nombre in res["objetos"]:
            o = bpy.data.objects[nombre]
            if o.get("pata") != i:
                continue
            if o["grupo"] == "inferior":
                o.data.transform(m_inf)
            elif o["grupo"] == "superior":
                o.data.transform(m_sup)
        elong.append((p - b1).length - pata["largo"])
    for nombre in res["objetos"]:
        o = bpy.data.objects[nombre]
        if o.get("grupo") == "base":
            o.data.transform(R)
        o["posado"] = True
    print("[plataforma_cad] pose de la IK: elongación de las patas "
          + ", ".join(f"{1000 * e:+.0f} mm" for e in elong) + " (carrera libre ±220 mm)")
    return elong


if __name__ == "__main__":
    build()
