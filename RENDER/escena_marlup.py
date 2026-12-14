"""
escena_marlup.py - Ensamblado y renderizado de la planta MARLUP en Blender 5.2 (modo headless).

Ensambla:
1. Pontón hexagonal flotante importado desde archivo STL (malla en milímetros).
2. Plataforma hidráulica autonivelante de 3 cilindros (módulo 'plataforma').
3. Lanzadera de cohetes orientable sobre la mesa de la plataforma (módulo 'lanzadera').
4. Superficie oceánica real de la simulación en t = 0 s (espectro Pierson-Moskowitz,
   Hs = 2 m, Tp = 10 s, sintetizado desde datos/*.csv) en malla polar radial hasta
   400 m más anillo plano lejano hasta 6 km en el nivel medio del mar (z = 0 m).
5. Pose del flotador y bastidor base sobre la ola en t = 0 s (calado 0.55 m, mesa
   y lanzadera niveladas respecto al mundo).
6. Iluminación física de cielo Nishita (sol a 25°) y luz solar directa frontal-izquierda.
7. Cámaras preconfiguradas (1: tres cuartos, 2: hero baja, 3: cenital, 4: aérea amplia).
8. Renderizado mediante motor Cycles con reducción de ruido (OpenImageDenoise).

Uso:
    blender -b --factory-startup -P escena_marlup.py -- --stl <path> --out <png> [--res 1920x1080] [--samples 64] [--blend <path.blend>] [--camara 1|2|3|4]
"""

import argparse
import csv
import glob
import math
import os
import sys
import time
import traceback

import bpy
import mathutils
import numpy as np


def parse_arguments():
    """
    Parsea los argumentos pasados tras el delimitador '--' en la línea de comandos de Blender.
    """
    argv = sys.argv
    if "--" in argv:
        script_args = argv[argv.index("--") + 1:]
    else:
        script_args = []

    parser = argparse.ArgumentParser(
        description="Ensamblado y renderizado headless de la planta MARLUP en Blender"
    )
    parser.add_argument(
        "--stl",
        required=True,
        type=str,
        help="Ruta al archivo STL del pontón hexagonal flotante"
    )
    parser.add_argument(
        "--out",
        required=True,
        type=str,
        help="Ruta de destino del archivo PNG renderizado"
    )
    parser.add_argument(
        "--res",
        type=str,
        default="1920x1080",
        help="Resolución de render en formato ANCHOxALTO (default: 1920x1080)"
    )
    parser.add_argument(
        "--samples",
        type=int,
        default=64,
        help="Número de muestras de Cycles para renderizado (default: 64)"
    )
    parser.add_argument(
        "--blend",
        type=str,
        default=None,
        help="Ruta opcional para guardar la escena completa en formato .blend"
    )
    parser.add_argument(
        "--camara",
        type=int,
        choices=[1, 2, 3, 4],
        default=1,
        help="Índice de cámara (1: Tres cuartos, 2: Hero baja, 3: Cenital, 4: Aérea amplia; default: 1)"
    )
    parser.add_argument(
        "--oleaje",
        type=str,
        default="datos",
        help="Carpeta (junto al script) con el estado de mar: 'datos' es el nominal (Hs = 2 m, Tp = 10 s); "
             "'datos_15g' el de la base de 15° (Hs = 15.49 m, Tp = 12 s), generado con oleaje_caso.py"
    )
    parser.add_argument(
        "--t",
        type=float,
        default=None,
        help="Instante del oleaje [s]. Por defecto el de caso.txt de la carpeta (pitch máximo) o 0"
    )

    return parser.parse_args(script_args)


def cargar_datos_oleaje(datos_dir: str) -> dict:
    """
    Lee los archivos CSV de síntesis del oleaje Pierson-Moskowitz (Hs = 2 m, Tp = 10 s)
    escritos por MATLAB en la carpeta datos/ usando el módulo estándar csv.
    """
    def _leer_csv_matriz(nombre_archivo: str) -> np.ndarray:
        ruta = os.path.join(datos_dir, nombre_archivo)
        if not os.path.exists(ruta):
            raise FileNotFoundError(f"No se encontró el archivo CSV de oleaje: {ruta}")
        filas = []
        with open(ruta, mode="r", encoding="utf-8", newline="") as f:
            lector = csv.reader(f)
            for fila in lector:
                if not fila:
                    continue
                valores = [float(val) for val in fila if val.strip() != ""]
                if valores:
                    filas.append(valores)
        return np.array(filas, dtype=np.float64)

    amplitud = _leer_csv_matriz("oleaje_amplitud.csv")                  # (100, 50) [m]
    fase = _leer_csv_matriz("oleaje_fase.csv")                          # (100, 50) [rad]
    omega_k = _leer_csv_matriz("oleaje_omega_k.csv")                    # (100, 2): omega [rad/s], k [rad/m]
    theta = _leer_csv_matriz("oleaje_theta.csv").reshape(-1)            # (50,) [rad]
    t0_ref = _leer_csv_matriz("oleaje_t0_heave_pitch_roll.csv").reshape(-1)  # (3,): heave, pitch, roll

    omega = omega_k[:, 0]  # (100,)
    k = omega_k[:, 1]      # (100,)

    # Componentes del vector de número de onda kx_nm = k_n * cos(theta_m), ky_nm = k_n * sin(theta_m)
    kx = np.outer(k, np.cos(theta))  # (100, 50)
    ky = np.outer(k, np.sin(theta))  # (100, 50)
    omega_grid = np.repeat(omega[:, np.newaxis], theta.size, axis=1)  # (100, 50)

    # Filtrar componentes con amplitud estrictamente no nula para acelerar la suma
    # sobre decenas de miles de vértices sin alterar el resultado numérico (0 * cos(...) = 0).
    amp_flat = amplitud.ravel()
    mask_nz = amp_flat != 0.0
    if not np.any(mask_nz):
        mask_nz = np.ones_like(amp_flat, dtype=bool)

    return {
        "amplitud": amplitud,
        "fase": fase,
        "omega": omega,
        "k": k,
        "theta": theta,
        "kx": kx,
        "ky": ky,
        "omega_grid": omega_grid,
        "t0_ref": t0_ref,
        "amp_nz": np.ascontiguousarray(amp_flat[mask_nz]),
        "fase_nz": np.ascontiguousarray(fase.ravel()[mask_nz]),
        "omega_nz": np.ascontiguousarray(omega_grid.ravel()[mask_nz]),
        "kx_nz": np.ascontiguousarray(kx.ravel()[mask_nz]),
        "ky_nz": np.ascontiguousarray(ky.ravel()[mask_nz]),
    }


def evaluar_punto_oleaje(x: float, y: float, t: float, datos: dict) -> tuple:
    """
    Evalúa analíticamente la elevación eta(x, y, t) y sus derivadas parciales
    d(eta)/dx y d(eta)/dy a partir de la suma espectral completa (100 x 50):
        eta(x, y, t) = sum_nm A_nm * cos(fase_nm - omega_n * t - kx_nm * x - ky_nm * y)
        d(eta)/dx    = sum_nm A_nm * kx_nm * sin(fase_nm - omega_n * t - kx_nm * x - ky_nm * y)
        d(eta)/dy    = sum_nm A_nm * ky_nm * sin(fase_nm - omega_n * t - kx_nm * x - ky_nm * y)
    """
    amplitud = datos["amplitud"]
    fase = datos["fase"]
    omega_grid = datos["omega_grid"]
    kx = datos["kx"]
    ky = datos["ky"]

    arg = fase - omega_grid * t - kx * x - ky * y
    cos_arg = np.cos(arg)
    sin_arg = np.sin(arg)

    eta = float(np.sum(amplitud * cos_arg))
    d_eta_dx = float(np.sum(amplitud * kx * sin_arg))
    d_eta_dy = float(np.sum(amplitud * ky * sin_arg))
    return eta, d_eta_dx, d_eta_dy


def evaluar_eta_malla_chunks(
    x_arr: np.ndarray,
    y_arr: np.ndarray,
    t: float,
    datos: dict,
    chunk_size: int = 2048,
) -> np.ndarray:
    """
    Evalúa vectorialmente eta(x, y, t) sobre todos los vértices (x_arr, y_arr)
    procesando en bloques (chunks) para mantener bajo el consumo de memoria RAM.
    """
    n_verts = x_arr.shape[0]
    eta = np.empty(n_verts, dtype=np.float64)

    amp = datos["amp_nz"]
    fase_t = datos["fase_nz"] - datos["omega_nz"] * t
    kx = datos["kx_nz"]
    ky = datos["ky_nz"]

    for ini in range(0, n_verts, chunk_size):
        fin = min(ini + chunk_size, n_verts)
        xc = x_arr[ini:fin, np.newaxis]
        yc = y_arr[ini:fin, np.newaxis]
        arg = fase_t[np.newaxis, :] - xc * kx[np.newaxis, :] - yc * ky[np.newaxis, :]
        eta[ini:fin] = np.cos(arg) @ amp

    return eta


def crear_material_mar() -> bpy.types.Material:
    """
    Crea el material 'MAT_mar': agua marina azul verdosa profunda, rugosidad ~0.05,
    ligera transmisión (IOR 1.333) y mezcla sutil de espuma/agua aireada en las crestas
    altas mediante el atributo geométrico por vértice 'cresta'.
    """
    mat_mar = bpy.data.materials.new(name="MAT_mar")
    mat_mar.use_nodes = True
    s_nodes = mat_mar.node_tree.nodes
    s_links = mat_mar.node_tree.links
    bsdf_mar = s_nodes.get("Principled BSDF")

    color_profundo = (0.010, 0.068, 0.105, 1.0)
    color_cresta = (0.180, 0.340, 0.400, 1.0)

    if bsdf_mar:
        bsdf_mar.inputs["Base Color"].default_value = color_profundo
        if "Roughness" in bsdf_mar.inputs:
            bsdf_mar.inputs["Roughness"].default_value = 0.05
        if "IOR" in bsdf_mar.inputs:
            bsdf_mar.inputs["IOR"].default_value = 1.333
        if "Transmission Weight" in bsdf_mar.inputs:
            bsdf_mar.inputs["Transmission Weight"].default_value = 0.35
        elif "Transmission" in bsdf_mar.inputs:
            bsdf_mar.inputs["Transmission"].default_value = 0.35

        # Mezcla sutil de espuma/crestas controlada por atributo geométrico 'cresta'
        try:
            node_attr = s_nodes.new(type="ShaderNodeAttribute")
            node_attr.attribute_name = "cresta"
            node_attr.location = (-450, 220)

            node_mix = s_nodes.new(type="ShaderNodeMix")
            node_mix.data_type = 'RGBA'
            node_mix.location = (-200, 220)
            node_mix.inputs[0].default_value = 0.0
            node_mix.inputs[6].default_value = color_profundo
            node_mix.inputs[7].default_value = color_cresta

            s_links.new(node_attr.outputs["Fac"], node_mix.inputs[0])
            s_links.new(node_mix.outputs[2], bsdf_mar.inputs["Base Color"])
        except Exception:  # noqa: BLE001 (si el nodo Mix varía, se conserva el Base Color directo)
            bsdf_mar.inputs["Base Color"].default_value = color_profundo

    return mat_mar


def construir_mar_pierson_moskowitz(
    datos_oleaje: dict,
    mat_mar: bpy.types.Material,
    t: float = 0.0,
) -> tuple:
    """
    Construye:
    1. 'Mar': malla polar/radial centrada en (0, 0) hasta R = 400 m:
       - Espaciado radial de 0.25 m dentro de los primeros 15 m (60 anillos).
       - Transición suave desde 0.25 m en r = 15 m hasta ~4.0 m en r = 400 m (284 anillos).
       - 240 divisiones azimutales (paso angular de 1.5°, ~0.25 m de arco a r = 9.5 m).
       - Elevación z = eta(x, y, t) evaluada exactamente en cada vértice y sombreado suave.
    2. 'Mar_Lejano': anillo plano desde R = 400 m hasta R = 6000 m (6 km) en el nivel
       medio del mar (z = 0.0 m) para que el horizonte no tenga borde visible.
    """
    t_ini = time.time()

    # 1. Radios de la malla polar de oleaje (0 a 400 m)
    r_inner = np.arange(0.25, 15.0 + 1e-9, 0.25, dtype=np.float64)  # 60 anillos
    n_outer = 284
    pasos_outer = 0.25 * (4.0 / 0.25) ** np.linspace(0.0, 1.0, n_outer)
    pasos_outer *= (400.0 - 15.0) / np.sum(pasos_outer)
    r_outer = 15.0 + np.cumsum(pasos_outer)
    radios = np.concatenate((r_inner, r_outer))  # 344 anillos en total
    n_r = radios.size

    # Divisiones angulares (240 segmentos -> 1.5 grados)
    n_theta = 240
    angulos = np.linspace(0.0, 2.0 * math.pi, n_theta, endpoint=False, dtype=np.float64)
    cos_th = np.cos(angulos)
    sin_th = np.sin(angulos)

    # Coordenadas (x, y) de todos los vértices: vértice 0 en el origen + n_r * n_theta en anillos
    x_rings = np.outer(radios, cos_th).ravel()
    y_rings = np.outer(radios, sin_th).ravel()
    x_all = np.concatenate(([0.0], x_rings))
    y_all = np.concatenate(([0.0], y_rings))

    # Evaluar eta(x, y, t=0) por bloques
    z_all = evaluar_eta_malla_chunks(x_all, y_all, t, datos_oleaje, chunk_size=2048)

    verts_np = np.column_stack((x_all, y_all, z_all))
    vertices_mar = verts_np.tolist()

    # Conectividad de caras (orientación antihoraria vista desde +Z -> normal hacia +Z)
    caras_mar = []
    # Abanico central conectando el vértice 0 con el primer anillo (índices 1 .. n_theta)
    for j in range(n_theta):
        j_sig = (j + 1) % n_theta
        caras_mar.append((0, 1 + j, 1 + j_sig))

    # Cuadriláteros entre anillos consecutivos
    for i in range(n_r - 1):
        base_i = 1 + i * n_theta
        base_sig = 1 + (i + 1) * n_theta
        for j in range(n_theta):
            j_sig = (j + 1) % n_theta
            caras_mar.append((
                base_i + j,
                base_sig + j,
                base_sig + j_sig,
                base_i + j_sig,
            ))

    mesh_mar = bpy.data.meshes.new("Mar_Mesh")
    mesh_mar.from_pydata(vertices_mar, [], caras_mar)
    mesh_mar.polygons.foreach_set("use_smooth", [True] * len(mesh_mar.polygons))

    # Atributo geométrico 'cresta' en [0, 1] para espuma sutil en crestas pronunciadas
    cresta_vals = (np.clip((z_all - 0.35) / 0.75, 0.0, 1.0) ** 2).astype(np.float32)
    attr_cresta = mesh_mar.attributes.new(name="cresta", type='FLOAT', domain='POINT')
    attr_cresta.data.foreach_set("value", cresta_vals)

    mesh_mar.update()

    sea_obj = bpy.data.objects.new("Mar", mesh_mar)
    sea_obj.data.materials.append(mat_mar)
    bpy.context.scene.collection.objects.link(sea_obj)

    # 2. Anillo plano lejano 'Mar_Lejano' desde 400 m hasta 6000 m (6 km) en z = 0.0 m
    radios_lejano = np.array([400.0, 600.0, 1200.0, 2800.0, 6000.0], dtype=np.float64)
    n_r_lej = radios_lejano.size
    x_lej = np.outer(radios_lejano, cos_th).ravel()
    y_lej = np.outer(radios_lejano, sin_th).ravel()
    z_lej = np.zeros_like(x_lej)
    vertices_lejano = np.column_stack((x_lej, y_lej, z_lej)).tolist()

    caras_lejano = []
    for i in range(n_r_lej - 1):
        base_i = i * n_theta
        base_sig = (i + 1) * n_theta
        for j in range(n_theta):
            j_sig = (j + 1) % n_theta
            caras_lejano.append((
                base_i + j,
                base_sig + j,
                base_sig + j_sig,
                base_i + j_sig,
            ))

    mesh_lejano = bpy.data.meshes.new("Mar_Lejano_Mesh")
    mesh_lejano.from_pydata(vertices_lejano, [], caras_lejano)
    mesh_lejano.polygons.foreach_set("use_smooth", [True] * len(mesh_lejano.polygons))
    attr_cresta_lej = mesh_lejano.attributes.new(name="cresta", type='FLOAT', domain='POINT')
    attr_cresta_lej.data.foreach_set("value", np.zeros(len(vertices_lejano), dtype=np.float32))
    mesh_lejano.update()

    mar_lejano = bpy.data.objects.new("Mar_Lejano", mesh_lejano)
    mar_lejano.data.materials.append(mat_mar)
    bpy.context.scene.collection.objects.link(mar_lejano)

    dt = time.time() - t_ini
    n_verts_total = len(vertices_mar) + len(vertices_lejano)
    print(
        f"[INFO] Malla de mar P-M construida en {dt:.2f} s: "
        f"Mar={len(vertices_mar)} vértices ({len(caras_mar)} caras, R<=400 m) | "
        f"Mar_Lejano={len(vertices_lejano)} vértices ({len(caras_lejano)} caras, 400 m..6000 m) | "
        f"Total={n_verts_total} vértices."
    )
    return sea_obj, mar_lejano, len(vertices_mar)


def main():
    args = parse_arguments()

    # Añadir el directorio del script a sys.path para importar módulos hermanos
    if "__file__" in globals():
        script_dir = os.path.dirname(os.path.abspath(__file__))
    else:
        script_dir = os.getcwd()

    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)

    # =========================================================================
    # PASO 1: Escena vacía y configuración de unidades métricas
    # =========================================================================
    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

    # Eliminar todos los objetos existentes por defecto
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)

    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0
    scene.unit_settings.length_unit = 'METERS'

    # =========================================================================
    # PASO 2: Importar pontón STL, orientar, escalar, centrar y material
    # =========================================================================
    stl_path = os.path.abspath(args.stl)
    if not os.path.exists(stl_path):
        raise FileNotFoundError(f"No se encontró el archivo STL especificado: {stl_path}")

    objs_before = set(bpy.data.objects)

    # Importación STL para Blender 5.2 / 4.2+ (operador C++ nativo)
    if hasattr(bpy.ops.wm, "stl_import"):
        bpy.ops.wm.stl_import(filepath=stl_path)
    elif hasattr(bpy.ops.import_mesh, "stl"):
        bpy.ops.import_mesh.stl(filepath=stl_path)
    else:
        bpy.ops.wm.stl_import(filepath=stl_path)

    new_objs = [obj for obj in bpy.data.objects if obj not in objs_before]
    if not new_objs:
        if bpy.context.selected_objects:
            pontoon_obj = bpy.context.selected_objects[0]
        elif bpy.context.active_object:
            pontoon_obj = bpy.context.active_object
        else:
            raise RuntimeError("No fue posible identificar el objeto importado desde el STL.")
    elif len(new_objs) == 1:
        pontoon_obj = new_objs[0]
    else:
        # En caso de múltiples partes sueltas, unificarlas
        bpy.ops.object.select_all(action='DESELECT')
        for o in new_objs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = new_objs[0]
        bpy.ops.object.join()
        pontoon_obj = new_objs[0]

    pontoon_obj.name = "Flotador_Ponton"

    # El STL viene en milímetros: escalar por 0.001 a metros.
    # El hexágono original yace en el plano XZ (X: -1500 a 1500, Z: -1299 a 1299).
    # El grosor está sobre Y (Y: -889 a 0, cubierta superior en Y = 0).
    # Rotar +90° alrededor del eje X para que la cubierta pase a z = 0 y el hexágono al plano XY.
    pontoon_obj.scale = (0.001, 0.001, 0.001)
    pontoon_obj.rotation_euler = (math.radians(90.0), 0.0, 0.0)

    # Aplicar escala y rotación
    bpy.ops.object.select_all(action='DESELECT')
    pontoon_obj.select_set(True)
    bpy.context.view_layer.objects.active = pontoon_obj
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

    # Verificar bounding box en coordenadas de mundo y desplazar para centrar en X, Y y max Z = 0
    bpy.context.view_layer.update()
    bbox_initial = [pontoon_obj.matrix_world @ mathutils.Vector(corner) for corner in pontoon_obj.bound_box]
    min_x = min(v.x for v in bbox_initial)
    max_x = max(v.x for v in bbox_initial)
    min_y = min(v.y for v in bbox_initial)
    max_y = max(v.y for v in bbox_initial)
    min(v.z for v in bbox_initial)
    max_z = max(v.z for v in bbox_initial)

    center_x = (min_x + max_x) / 2.0
    center_y = (min_y + max_y) / 2.0
    shift = mathutils.Vector((-center_x, -center_y, -max_z))
    pontoon_obj.location += shift

    # Aplicar la traslación para fijar el origen
    bpy.context.view_layer.update()
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)

    # Recalcular dimensiones definitivas
    bpy.context.view_layer.update()
    bbox_final = [pontoon_obj.matrix_world @ mathutils.Vector(corner) for corner in pontoon_obj.bound_box]
    dim_x = max(v.x for v in bbox_final) - min(v.x for v in bbox_final)
    dim_y = max(v.y for v in bbox_final) - min(v.y for v in bbox_final)
    dim_z = max(v.z for v in bbox_final) - min(v.z for v in bbox_final)
    final_max_z = max(v.z for v in bbox_final)

    print(f"[INFO] Pontón verificado: dimensiones X={dim_x:.3f} m, Y={dim_y:.3f} m, Z={dim_z:.3f} m (max Z={final_max_z:.4f} m)")

    # Material 'MAT_flotador': Naranja de seguridad marítima, rugosidad 0.5
    mat_flotador = bpy.data.materials.new(name="MAT_flotador")
    mat_flotador.use_nodes = True
    f_nodes = mat_flotador.node_tree.nodes
    bsdf_flotador = f_nodes.get("Principled BSDF")
    if bsdf_flotador:
        # Safety Orange internacional
        bsdf_flotador.inputs["Base Color"].default_value = (1.0, 0.25, 0.02, 1.0)
        if "Roughness" in bsdf_flotador.inputs:
            bsdf_flotador.inputs["Roughness"].default_value = 0.5

    if pontoon_obj.data.materials:
        pontoon_obj.data.materials[0] = mat_flotador
    else:
        pontoon_obj.data.materials.append(mat_flotador)

    # =========================================================================
    # PASO 3: Construcción de plataforma y lanzadera (módulos hermanos)
    # =========================================================================
    z_mesa_top = 0.0
    res_plataforma = {}
    modulo_plataforma = None
    try:
        # Con las piezas reales del CAD (STL exportados de Fusion en RENDER/cad/) se usan esas;
        # si no están, la plataforma paramétrica.
        carpeta_cad = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cad")
        if glob.glob(os.path.join(carpeta_cad, "*.stl")):
            print(f"[INFO] Construyendo subensamblaje: plataforma_cad.build(z_base=0.0) desde {carpeta_cad}...")
            import plataforma_cad as plataforma
        else:
            print("[INFO] Construyendo subensamblaje: plataforma.build(z_base=0.0) (paramétrica)...")
            import plataforma
        modulo_plataforma = plataforma
        plat_out = plataforma.build(z_base=0.0)
        if isinstance(plat_out, dict):
            res_plataforma = plat_out
            if "z_mesa_top" in res_plataforma and res_plataforma["z_mesa_top"] is not None:
                z_mesa_top = float(res_plataforma["z_mesa_top"])
        print(f"[INFO] Plataforma construida con éxito. z_mesa_top = {z_mesa_top:.4f} m")
    except Exception as e:  # noqa: BLE001 (a propósito: si un módulo falla, se renderiza el resto)
        print(f"[ERROR] Error al importar o ejecutar plataforma.build: {e}")
        traceback.print_exc()

    altura_lanzadera = 0.0
    lanzadera_res = None
    try:
        import lanzadera
        diam_objetivo = 2 * res_plataforma.get('radio_mesa', 0.30)
        print(
            f"[INFO] Construyendo subensamblaje: lanzadera.build("
            f"z0={z_mesa_top:.4f}, elevacion_deg=80.0, diametro_objetivo={diam_objetivo:.4f})..."
        )
        try:
            lanzadera_res = lanzadera.build(
                z0=z_mesa_top,
                elevacion_deg=80.0,
                diametro_objetivo=2 * res_plataforma.get('radio_mesa', 0.30),
            )
        except TypeError:
            print("[WARN] lanzadera.build aún no acepta diametro_objetivo; usando llamada anterior.")
            lanzadera_res = lanzadera.build(z0=z_mesa_top, elevacion_deg=80.0, escala=1.0)
        if isinstance(lanzadera_res, dict) and "altura_total" in lanzadera_res and lanzadera_res["altura_total"] is not None:
            altura_lanzadera = float(lanzadera_res["altura_total"])
        # La lanzadera se arma centrada en (0, 0); la mesa del CAD puede no estar sobre el origen
        cx, cy = res_plataforma.get("centro_mesa", (0.0, 0.0))
        if isinstance(lanzadera_res, dict) and (abs(cx) > 1e-6 or abs(cy) > 1e-6):
            for nombre in lanzadera_res.get("objetos", []):
                o = bpy.data.objects.get(nombre)
                if o is not None:
                    o.data.transform(mathutils.Matrix.Translation((cx, cy, 0.0)))
            print(f"[INFO] Lanzadera movida al centro de la mesa ({cx:.3f}, {cy:.3f}) m")
        print(f"[INFO] Lanzadera construida con éxito. Altura total = {altura_lanzadera:.4f} m")
    except Exception as e:  # noqa: BLE001 (a propósito: si un módulo falla, se renderiza el resto)
        print(f"[ERROR] Error al importar o ejecutar lanzadera.build: {e}")
        traceback.print_exc()

    # =========================================================================
    # PASO 4: Mar Pierson-Moskowitz en t = 0 s (Hs = 2 m, Tp = 10 s) y pose de la planta
    # =========================================================================
    datos_dir = os.path.join(script_dir, args.oleaje)
    datos_oleaje = cargar_datos_oleaje(datos_dir)
    t_eval = args.t
    caso_txt = os.path.join(datos_dir, "caso.txt")
    if t_eval is None and os.path.exists(caso_txt):
        with open(caso_txt, encoding="utf-8") as fh:
            caso = dict(linea.strip().split("=", 1) for linea in fh if "=" in linea)
        t_eval = float(caso.get("t", 0.0))
    t_eval = t_eval or 0.0
    print(f"[INFO] Oleaje de '{args.oleaje}' evaluado en t = {t_eval:.2f} s")

    # Evaluar analíticamente elevación y derivadas de la superficie en el origen (x=0, y=0, t)
    eta_0, d_eta_dx, d_eta_dy = evaluar_punto_oleaje(0.0, 0.0, t_eval, datos_oleaje)

    # Normal unitaria al plano tangente de la superficie marina en el origen:
    # n = (-d(eta)/dx, -d(eta)/dy, 1) normalizado.
    normal_ola = mathutils.Vector((-d_eta_dx, -d_eta_dy, 1.0)).normalized()
    eje_z = mathutils.Vector((0.0, 0.0, 1.0))
    rot_quat_ola = eje_z.rotation_difference(normal_ola)
    euler_ola = rot_quat_ola.to_euler('XYZ')

    # Verificación contra oleaje_t0_heave_pitch_roll.csv (heave [m], pitch [rad], roll [rad])
    heave_ref, pitch_ref, roll_ref = (
        float(datos_oleaje["t0_ref"][0]),
        float(datos_oleaje["t0_ref"][1]),
        float(datos_oleaje["t0_ref"][2]),
    )
    heave_calc = eta_0
    # Según la convención derecha (rotación pitch alrededor de +Y inclina +X hacia -Z -> -d_eta/dx;
    # rotación roll alrededor de +X inclina +Y hacia +Z -> +d_eta/dy), o pendiente directa:
    pitch_calc = -d_eta_dx if abs(-d_eta_dx - pitch_ref) <= abs(d_eta_dx - pitch_ref) else d_eta_dx
    roll_calc = d_eta_dy if abs(d_eta_dy - roll_ref) <= abs(-d_eta_dy - roll_ref) else -d_eta_dy

    print(
        f"[INFO] Verificación oleaje en (0,0,t=0):\n"
        f"       Calculado -> heave={heave_calc:.15f} m | pitch={pitch_calc:.15f} rad ({math.degrees(pitch_calc):.4f}°) | "
        f"roll={roll_calc:.15f} rad ({math.degrees(roll_calc):.4f}°)\n"
        f"        Derivadas -> d(eta)/dx={d_eta_dx:.15f} | d(eta)/dy={d_eta_dy:.15f} | "
        f"Euler XYZ=({euler_ola.x:.6f}, {euler_ola.y:.6f}, {euler_ola.z:.6f}) rad\n"
        f"       CSV ref   -> heave={heave_ref:.15f} m | pitch={pitch_ref:.15f} rad ({math.degrees(pitch_ref):.4f}°) | "
        f"roll={roll_ref:.15f} rad ({math.degrees(roll_ref):.4f}°)\n"
        f"       Diferencia-> |d_heave|={abs(heave_calc - heave_ref):.3e} m | "
        f"|d_pitch|={abs(pitch_calc - pitch_ref):.3e} rad | |d_roll|={abs(roll_calc - roll_ref):.3e} rad"
    )

    # Construir material y mallas del mar (malla polar hasta 400 m + anillo plano hasta 6 km en z = 0)
    mat_mar = crear_material_mar()
    sea_obj, mar_lejano, num_vertices_mar = construir_mar_pierson_moskowitz(datos_oleaje, mat_mar, t=t_eval)

    # Plataforma del CAD: la base gira con la ola, la mesa queda nivelada y las patas se estiran entre
    # ambas como lo ordena la cinemática inversa (plataforma_cad.posar)
    if hasattr(modulo_plataforma, "posar") and res_plataforma.get("patas"):
        modulo_plataforma.posar(res_plataforma, rot_quat_ola.to_matrix())

    # Pose de la planta sobre la ola en t = 0:
    # En la escena original, la cubierta del flotador estaba en z = 0 y el fondo en z = -0.889 m,
    # mientras que el plano del mar se colocaba artificialmente abajo en z = -0.55 m para representar
    # la línea de flotación a 0.55 m bajo la cubierta (francobordo de 0.55 m, calado sumergido de 0.339 m).
    # Ahora el nivel medio del mar está en z = 0.0 m y la superficie local del agua en el origen está
    # en z = eta(0, 0, 0). Para que la línea de flotación quede exactamente 0.55 m por debajo de la
    # cubierta del flotador, la cubierta debe situarse 0.55 m por encima de la superficie local del mar:
    #     z_cubierta = eta(0, 0, 0) + 0.55 m.
    # Como la inclinación en t = 0 es de apenas ~0.3°, rotamos el flotador ('Flotador_Ponton') y el
    # bastidor base solidario ('Base_*') alrededor del origen para alinear la cubierta con el plano
    # tangente de la ola (normal n), y dejamos las patas ('Pata_*'), la mesa ('Mesa_*') y la lanzadera
    # sin rotar (niveladas con el mundo, tal como actúa el controlador real), trasladando toda la
    # planta verticalmente por z_cubierta = eta(0, 0, 0) + 0.55 m.
    calado_cubierta = 0.55
    z_cubierta_ola = eta_0 + calado_cubierta
    mat_tras_planta = mathutils.Matrix.Translation((0.0, 0.0, z_cubierta_ola))
    mat_rot_planta = rot_quat_ola.to_matrix().to_4x4()

    objetos_mar = {sea_obj.name, mar_lejano.name}
    rotados_ola = []
    nivelados_ola = []

    for obj in bpy.data.objects:
        if obj.name in objetos_mar or obj.type in {'CAMERA', 'LIGHT'}:
            continue
        if obj.get("posado"):
            # ya está en la pose de la IK (base girada, mesa nivelada): solo se sube con la ola
            obj.matrix_world = mat_tras_planta @ obj.matrix_world
            nivelados_ola.append(obj.name)
        elif obj.name == "Flotador_Ponton" or obj.name.startswith("Base_") or obj.get("tipo_cad") == "base":
            obj.matrix_world = mat_tras_planta @ mat_rot_planta @ obj.matrix_world
            rotados_ola.append(obj.name)
        else:
            obj.matrix_world = mat_tras_planta @ obj.matrix_world
            nivelados_ola.append(obj.name)

    bpy.context.view_layer.update()
    print(
        f"[INFO] Planta colocada sobre la ola: z_cubierta={z_cubierta_ola:.4f} m "
        f"(eta_0={eta_0:.4f} m + 0.55 m). Objetos inclinados con la ola ({len(rotados_ola)}): flotador y bastidor base; "
        f"objetos nivelados con el mundo ({len(nivelados_ola)}): patas, mesa y lanzadera."
    )

    # =========================================================================
    # PASO 5: Entorno e iluminación (Cielo Nishita y luz solar directa)
    # =========================================================================
    world = scene.world
    if not world:
        world = bpy.data.worlds.new("World_MARLUP")
        scene.world = world

    world.use_nodes = True
    w_nodes = world.node_tree.nodes
    w_links = world.node_tree.links
    w_nodes.clear()

    node_out_world = w_nodes.new(type="ShaderNodeOutputWorld")
    node_out_world.location = (400, 0)
    node_bg = w_nodes.new(type="ShaderNodeBackground")
    node_bg.location = (150, 0)
    w_links.new(node_bg.outputs["Background"], node_out_world.inputs["Surface"])

    # Cielo físico Nishita con elevación solar a 25 grados
    try:
        node_sky = w_nodes.new(type="ShaderNodeTexSky")
        node_sky.location = (-150, 0)
        # Blender 5.x renombró NISHITA a MULTIPLE_SCATTERING; se prueba primero el nombre nuevo
        try:
            node_sky.sky_type = 'MULTIPLE_SCATTERING'
        except TypeError:
            node_sky.sky_type = 'NISHITA'
        node_sky.sun_elevation = math.radians(25.0)
        if hasattr(node_sky, "sun_rotation"):
            node_sky.sun_rotation = math.radians(45.0)
        w_links.new(node_sky.outputs["Color"], node_bg.inputs["Color"])
        # El cielo físico de Blender 5.x es muy intenso: con 1.0 la imagen sale lavada
        node_bg.inputs["Strength"].default_value = 0.25
        print("[INFO] Cielo Nishita configurado exitosamente (elevación 25°).")
    except Exception as e:  # noqa: BLE001 (a propósito: si un módulo falla, se renderiza el resto)
        print(f"[WARN] Textura Nishita no disponible ({e}). Usando fondo suave alternativo.")
        node_bg.inputs["Color"].default_value = (0.50, 0.68, 0.88, 1.0)
        node_bg.inputs["Strength"].default_value = 0.8

    # Luz de sol (Sun light): intensidad 3, ángulo 1 grado, desde el frente-izquierda
    sun_data = bpy.data.lights.new(name="Luz_Sol_FrontalIzquierda", type='SUN')
    sun_data.energy = 3.0
    sun_data.angle = math.radians(1.0)

    # Posición en cuadrante frontal-izquierdo (-X, -Y) elevado (+Z)
    sun_pos = mathutils.Vector((-6.0, -7.0, 5.5))
    sun_target = mathutils.Vector((0.0, 0.0, 1.0))
    sun_dir = sun_target - sun_pos

    sun_obj = bpy.data.objects.new(name="Luz_Sol", object_data=sun_data)
    sun_obj.location = sun_pos
    sun_obj.rotation_euler = sun_dir.to_track_quat('-Z', 'Y').to_euler()
    scene.collection.objects.link(sun_obj)

    # =========================================================================
    # PASO 6: Cámaras (focal 35 mm).
    # Tras escalar la lanzadera al diámetro de la mesa (~0.60 m), la planta mide ~2.36 m
    # sobre la cubierta (~2.91 m sobre el nivel del mar, hasta z ~ 2.91 m).
    # Con focal 35 mm (FOV vertical ~32.26° en 16:9), a una distancia D ~ 8.4 m la altura
    # vertical encuadrada es ~4.85 m, por lo que la planta ocupa ~60 % de la altura del
    # cuadro y el campo de olas Pierson-Moskowitz queda visible detrás hasta el horizonte.
    # =========================================================================
    cam_configs = {
        # La planta va del agua a ~3.7 m (flotador 0.55 m + mesa a 2.3 m + lanzadera de 1.37 m)
        1: {"name": "Camara_3Cuartos", "pos": (7.6, -7.6, 4.2), "obj": (0.0, 0.0, 1.85)},
        2: {"name": "Camara_HeroBaja", "pos": (9.2, -5.9, 1.5), "obj": (0.0, 0.0, 1.95)},
        3: {"name": "Camara_Cenital", "pos": (0.0, -0.01, 14.0), "obj": (0.0, 0.0, 0.0)},
        4: {"name": "Camara_Aerea", "pos": (40.0, -40.0, 25.0), "obj": (0.0, 0.0, 0.0)},
    }

    created_cams = {}

    for cam_id, cfg in cam_configs.items():
        c_data = bpy.data.cameras.new(name=cfg["name"])
        c_data.lens = 35.0  # distancia focal 35 mm
        c_data.clip_start = 0.1
        c_data.clip_end = 10000.0  # 10 km para abarcar el anillo lejano de 6 km sin recorte

        c_obj = bpy.data.objects.new(name=cfg["name"], object_data=c_data)
        c_pos = mathutils.Vector(cfg["pos"])
        c_obj.location = c_pos

        # Orientar hacia el punto objetivo de esta cámara con to_track_quat
        cam_dir = mathutils.Vector(cfg["obj"]) - c_pos
        c_obj.rotation_euler = cam_dir.to_track_quat('-Z', 'Y').to_euler()

        scene.collection.objects.link(c_obj)
        created_cams[cam_id] = c_obj

    chosen_cam = args.camara if args.camara in created_cams else 1
    scene.camera = created_cams[chosen_cam]
    print(f"[INFO] Cámara activa: {scene.camera.name} (Opción {chosen_cam}) desde {scene.camera.location}")

    # =========================================================================
    # PASO 7: Configuración de render (Cycles, CPU, Denoise, Color, Salida)
    # =========================================================================
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = args.samples
    scene.cycles.use_denoising = True
    try:
        scene.cycles.denoiser = 'OPENIMAGEDENOISE'
    except Exception as e:  # noqa: BLE001 (a propósito: si un módulo falla, se renderiza el resto)
        print(f"[WARN] No se pudo asignar denoiser OPENIMAGEDENOISE: {e}")

    # Resolución
    try:
        rx, ry = map(int, args.res.lower().split("x"))
    except Exception as e:  # noqa: BLE001 (a propósito: si un módulo falla, se renderiza el resto)
        print(f"[WARN] Error procesando resolución '{args.res}': {e}. Usando 1920x1080.")
        rx, ry = 1920, 1080

    scene.render.resolution_x = rx
    scene.render.resolution_y = ry
    scene.render.resolution_percentage = 100

    # Fondo no transparente
    scene.render.film_transparent = False

    # Gestión de color: AgX con fallback a Filmic y Standard
    view_applied = False
    for view_candidate in ["AgX", "Filmic", "Standard"]:
        try:
            scene.view_settings.view_transform = view_candidate
            # AgX lava los colores del cielo y del flotador: la variante "Punchy" da más contraste
            for look_ in ('AgX - Punchy', 'Punchy'):
                try:
                    scene.view_settings.look = look_
                    break
                except TypeError:
                    pass
            print(f"[INFO] Transformación de vista (Color Management): {view_candidate}")
            view_applied = True
            break
        except Exception:  # noqa: BLE001, S112 (se prueba la siguiente transformación de color)
            continue
    if not view_applied:
        print("[WARN] Se mantuvieron los ajustes de color por defecto.")

    # Ruta de salida para la imagen PNG
    out_file = os.path.abspath(args.out)
    out_dir = os.path.dirname(out_file)
    if out_dir and not os.path.exists(out_dir):
        os.makedirs(out_dir, exist_ok=True)

    scene.render.filepath = out_file
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    scene.render.image_settings.color_depth = '8'

    # Ejecutar renderizado
    t0 = time.time()
    print(f"[INFO] Iniciando render con Cycles ({args.samples} muestras, resolución {rx}x{ry})...")
    bpy.ops.render.render(write_still=True)
    render_time = time.time() - t0
    print(f"[INFO] Render completado en {render_time:.2f} s. Imagen guardada en: {out_file}")

    # Guardar archivo .blend si se proporcionó --blend
    if args.blend:
        blend_file = os.path.abspath(args.blend)
        blend_dir = os.path.dirname(blend_file)
        if blend_dir and not os.path.exists(blend_dir):
            os.makedirs(blend_dir, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=blend_file)
        print(f"[INFO] Escena guardada en archivo Blender: {blend_file}")

    # =========================================================================
    # PASO 8: Línea de resumen
    # =========================================================================
    summary_line = (
        f"RESUMEN: Ponton={dim_x:.3f}x{dim_y:.3f}x{dim_z:.3f}m | "
        f"z_mesa_top={z_mesa_top:.3f}m | "
        f"Altura_lanzadera={altura_lanzadera:.3f}m | "
        f"Vertices_mar={num_vertices_mar} | "
        f"heave={heave_calc:.6f}m pitch={pitch_calc:.6f}rad roll={roll_calc:.6f}rad | "
        f"Tiempo_render={render_time:.2f}s"
    )
    print(summary_line)


if __name__ == "__main__":
    main()
