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

# Material por tipo de pieza (prefijo del nombre del STL exportado por Fusion)
MATERIALES = {
    "base": ("MAT_acero", (0.70, 0.72, 0.75, 1.0), 1.0, 0.35),
    "Triangular": ("MAT_mesa", (0.92, 0.92, 0.90, 1.0), 0.2, 0.40),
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

    mmin, mmax = caja(mesa or objetos)
    cx, cy = (mmin.x + mmax.x) / 2, (mmin.y + mmax.y) / 2
    radio_mesa = max(math.hypot(v.co.x - cx, v.co.y - cy) for o in (mesa or objetos) for v in o.data.vertices)
    tmin, tmax = caja(objetos)
    print(f"[plataforma_cad] {len(objetos)} cuerpos | base centrada en el origen | "
          f"caja total {1000 * (tmax.x - tmin.x):.0f} x {1000 * (tmax.y - tmin.y):.0f} x "
          f"{1000 * (tmax.z - tmin.z):.0f} mm | mesa: tope z = {mmax.z:.3f} m, radio {radio_mesa:.3f} m, "
          f"centro ({cx:.3f}, {cy:.3f})")
    return {"z_mesa_top": mmax.z, "radio_mesa": radio_mesa, "centro_mesa": (cx, cy),
            "objetos": [o.name for o in objetos]}


if __name__ == "__main__":
    build()
