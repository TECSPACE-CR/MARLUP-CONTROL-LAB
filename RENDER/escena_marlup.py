"""
escena_marlup.py - Ensamblado y renderizado de la planta MARLUP en Blender 5.2 (modo headless).

Ensambla:
1. Pontón hexagonal flotante importado desde archivo STL (malla en milímetros).
2. Plataforma hidráulica autonivelante de 3 cilindros (módulo 'plataforma').
3. Lanzadera de cohetes orientable sobre la mesa de la plataforma (módulo 'lanzadera').
4. Entorno marino (plano oceánico con oleaje suave a z = -0.55 m).
5. Iluminación física de cielo Nishita (sol a 25°) y luz solar directa frontal-izquierda.
6. Cámaras preconfiguradas (tres cuartos, hero baja, cenital).
7. Renderizado mediante motor Cycles con reducción de ruido (OpenImageDenoise).

Uso:
    blender -b --factory-startup -P escena_marlup.py -- --stl <path> --out <png> [--res 1920x1080] [--samples 64] [--blend <path.blend>] [--camara 1|2|3]
"""

import argparse
import math
import os
import sys
import time
import traceback

import bpy
import mathutils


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
        choices=[1, 2, 3],
        default=1,
        help="Índice de cámara (1: Tres cuartos, 2: Hero baja, 3: Cenital; default: 1)"
    )

    return parser.parse_args(script_args)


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
    plataforma_res = None
    try:
        print("[INFO] Construyendo subensamblaje: plataforma.build(z_base=0.0)...")
        import plataforma
        plataforma_res = plataforma.build(z_base=0.0)
        if isinstance(plataforma_res, dict) and "z_mesa_top" in plataforma_res and plataforma_res["z_mesa_top"] is not None:
            z_mesa_top = float(plataforma_res["z_mesa_top"])
        print(f"[INFO] Plataforma construida con éxito. z_mesa_top = {z_mesa_top:.4f} m")
    except Exception as e:  # noqa: BLE001 (a propósito: si un módulo falla, se renderiza el resto)
        print(f"[ERROR] Error al importar o ejecutar plataforma.build: {e}")
        traceback.print_exc()

    altura_lanzadera = 0.0
    lanzadera_res = None
    try:
        print(f"[INFO] Construyendo subensamblaje: lanzadera.build(z0={z_mesa_top:.4f}, elevacion_deg=80.0, escala=1.0)...")
        import lanzadera
        lanzadera_res = lanzadera.build(z0=z_mesa_top, elevacion_deg=80.0, escala=1.0)
        if isinstance(lanzadera_res, dict) and "altura_total" in lanzadera_res and lanzadera_res["altura_total"] is not None:
            altura_lanzadera = float(lanzadera_res["altura_total"])
        print(f"[INFO] Lanzadera construida con éxito. Altura total = {altura_lanzadera:.4f} m")
    except Exception as e:  # noqa: BLE001 (a propósito: si un módulo falla, se renderiza el resto)
        print(f"[ERROR] Error al importar o ejecutar lanzadera.build: {e}")
        traceback.print_exc()

    # =========================================================================
    # PASO 4: Mar (plano de 200 m a z = -0.55 m con deformación suave de olas)
    # =========================================================================
    bpy.ops.mesh.primitive_plane_add(size=200.0, location=(0.0, 0.0, -0.55))
    sea_obj = bpy.context.active_object
    sea_obj.name = "Mar"

    # Subdivisión de superficie para detalle de oleaje
    subdiv_mod = sea_obj.modifiers.new(name="Subdivision_Mar", type='SUBSURF')
    subdiv_mod.subdivision_type = 'SIMPLE'
    subdiv_mod.levels = 5
    subdiv_mod.render_levels = 6

    # Textura procedural de oleaje
    wave_tex = bpy.data.textures.new(name="Tex_Olas_Mar", type='CLOUDS')
    wave_tex.noise_scale = 8.0
    wave_tex.noise_depth = 2

    # Modificador Displace con amplitud 0.08 m
    # Con mid_level=0.5, el oleaje oscila entre z = -0.59 m y z = -0.51 m,
    # manteniendo la mitad superior del pontón (hasta z = 0) siempre visible.
    disp_mod = sea_obj.modifiers.new(name="Olas_Displace", type='DISPLACE')
    disp_mod.texture = wave_tex
    disp_mod.strength = 0.08
    disp_mod.mid_level = 0.5

    # Suavizado de caras del plano marino
    for poly in sea_obj.data.polygons:
        poly.use_smooth = True
    bpy.context.view_layer.objects.active = sea_obj
    sea_obj.select_set(True)
    bpy.ops.object.shade_smooth()

    # Material 'MAT_mar': Azul verdoso oscuro, rugosidad 0.05, ligera transmisión
    mat_mar = bpy.data.materials.new(name="MAT_mar")
    mat_mar.use_nodes = True
    s_nodes = mat_mar.node_tree.nodes
    bsdf_mar = s_nodes.get("Principled BSDF")
    if bsdf_mar:
        # Azul verdoso marino profundo
        bsdf_mar.inputs["Base Color"].default_value = (0.012, 0.070, 0.105, 1.0)
        if "Roughness" in bsdf_mar.inputs:
            bsdf_mar.inputs["Roughness"].default_value = 0.05
        if "IOR" in bsdf_mar.inputs:
            bsdf_mar.inputs["IOR"].default_value = 1.333
        # Compatibilidad de socket de transmisión Blender 4.0+/5.x y anteriores
        if "Transmission Weight" in bsdf_mar.inputs:
            bsdf_mar.inputs["Transmission Weight"].default_value = 0.4
        elif "Transmission" in bsdf_mar.inputs:
            bsdf_mar.inputs["Transmission"].default_value = 0.4

    if sea_obj.data.materials:
        sea_obj.data.materials[0] = mat_mar
    else:
        sea_obj.data.materials.append(mat_mar)

    # Mar lejano: un plano plano de 6 km, apenas debajo del de olas, para que el horizonte no muestre
    # el borde del plano de 200 m (agrandar ese plano estiraría la textura de las olas)
    bpy.ops.mesh.primitive_plane_add(size=6000.0, location=(0.0, 0.0, -0.60))
    mar_lejano = bpy.context.active_object
    mar_lejano.name = "Mar_Lejano"
    mar_lejano.data.materials.append(mat_mar)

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
    # PASO 6: Cámaras (focal 35 mm). La planta completa mide ~4.5 m de alto (flotador + plataforma +
    # lanzadera a escala real), así que cada cámara apunta a su propio punto, a media altura.
    # =========================================================================
    cam_configs = {
        1: {"name": "Camara_3Cuartos", "pos": (9.0, -9.0, 4.5), "obj": (0.0, 0.0, 2.1)},
        2: {"name": "Camara_HeroBaja", "pos": (9.5, -6.0, 0.9), "obj": (0.0, 0.0, 1.9)},
        3: {"name": "Camara_Cenital", "pos": (0.0, -0.01, 14.0), "obj": (0.0, 0.0, 0.0)},
    }

    created_cams = {}

    for cam_id, cfg in cam_configs.items():
        c_data = bpy.data.cameras.new(name=cfg["name"])
        c_data.lens = 35.0  # distancia focal 35 mm
        c_data.clip_start = 0.1
        c_data.clip_end = 500.0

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
        f"Tiempo_render={render_time:.2f}s"
    )
    print(summary_line)


if __name__ == "__main__":
    main()
