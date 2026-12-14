"""
Módulo Blender 5.2 para la construcción procedural de la plataforma de nivelación MARLUP.
Pose nominal basada en ensamble CAD.

Unidades: metros, eje Z hacia arriba, centrada en el origen mundial (X=0, Y=0).
Genera la geometría paramétrica utilizando únicamente bpy, bmesh y mathutils.
"""

import math

import bmesh
import bpy
from mathutils import Matrix, Quaternion, Vector

# ==============================================================================
# CONSTANTES GEOMÉTRICAS Y DE ENSAMBLE CAD (MARLUP)
# ==============================================================================

# Ángulos azimutales de los tres actuadores/patas alrededor del eje Z (grados)
PHI_DEG = [-30.0, 90.0, 210.0]

# Radios de anclaje de rótulas (m)
R_BASE = 0.7608                          # Radio de anclajes inferiores en el bastidor base
R_TOP = 0.143                            # Radio de anclajes superiores bajo la mesa móvil
Z0 = 1.377                               # Altura vertical nominal entre centros de anclajes (m)
L0 = math.sqrt((R_BASE - R_TOP)**2 + Z0**2)  # Longitud nominal entre centros de rótula (1.509 m)

# Bastidor base
BASE_TUBE_WIDTH = 0.10                   # Ancho de tubos rectangulares de acero (m)
BASE_TUBE_HEIGHT = 0.10                  # Altura de tubos rectangulares de acero (m)
BASE_CLEVIS_HEIGHT = 0.06                # Altura del bloque de anclaje/horquilla base (m)
BASE_HUB_RADIUS = 0.12                   # Radio del buje central cilíndrico de acero (m)
BASE_HUB_HEIGHT = 0.10                   # Altura del buje central (m)

# Actuadores hidráulicos (Bosch Rexroth CDH1 a media carrera)
CYL_BORE_D = 0.040                       # Diámetro de pistón / camisa interior (m)
CYL_BARREL_OD = 0.065                    # Diámetro exterior de la camisa principal (m)
CYL_BARREL_LEN = 0.80                    # Longitud total del cuerpo del cilindro con tapas (m)
CYL_CAP_OD = 0.075                       # Diámetro exterior de las tapas de culata y guía (m)
CYL_CAP_LEN = 0.05                       # Longitud axial de cada tapa extrema (m)
CYL_ROD_D = 0.028                        # Diámetro del vástago cromado (m)
CYL_STROKE = 0.45                        # Carrera total del actuador (m)
LOWER_JOINT_SIZE = 0.07                  # Dimensión del bloque de junta universal inferior (m)
SENSOR_D = 0.02                          # Diámetro de cabeza sensora magnetostrictiva (m)
SENSOR_LEN = 0.06                        # Longitud de cabeza sensora magnetostrictiva (m)
HOSE_D = 0.012                           # Diámetro de mangueras hidráulicas (m)

# Mesa móvil superior
MESA_RADIUS = 0.30                       # Radio circunscrito de placa triangular superior (m)
MESA_THICKNESS = 0.03                    # Espesor de la placa de mesa (m)
MESA_OFFSET_Z = 0.04                     # Elevación cara inferior de mesa sobre anclaje p_i (m)
MESA_CORNER_RADIUS = 0.035               # Radio de redondeo de las esquinas de la mesa (m)


# ==============================================================================
# GESTIÓN DE MATERIALES
# ==============================================================================

def obtener_o_crear_material(nombre: str, base_color: tuple, metallic: float, roughness: float) -> bpy.types.Material:
    """
    Obtiene un material existente por nombre o crea uno nuevo configurando el nodo Principled BSDF.
    """
    mat = bpy.data.materials.get(nombre)
    if mat is None:
        mat = bpy.data.materials.new(name=nombre)

    mat.use_nodes = True
    nodes = mat.node_tree.nodes

    # Localizar el nodo Principled BSDF
    bsdf = None
    for n in nodes:
        if n.type == 'BSDF_PRINCIPLED':
            bsdf = n
            break
    if bsdf is None:
        bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')

    # Asignar propiedades Principled BSDF
    if 'Base Color' in bsdf.inputs:
        bsdf.inputs['Base Color'].default_value = base_color
    if 'Metallic' in bsdf.inputs:
        bsdf.inputs['Metallic'].default_value = metallic
    if 'Roughness' in bsdf.inputs:
        bsdf.inputs['Roughness'].default_value = roughness

    return mat


def inicializar_materiales() -> dict:
    """
    Crea o recupera la paleta de materiales canónica para el render MARLUP.
    """
    return {
        'acero': obtener_o_crear_material('MAT_acero', (0.70, 0.72, 0.75, 1.0), 1.0, 0.35),
        'cilindro': obtener_o_crear_material('MAT_cilindro', (0.02, 0.08, 0.25, 1.0), 0.3, 0.40),
        'cromo': obtener_o_crear_material('MAT_cromo', (0.95, 0.95, 0.95, 1.0), 1.0, 0.08),
        'mesa': obtener_o_crear_material('MAT_mesa', (0.88, 0.88, 0.90, 1.0), 0.2, 0.25),
        'junta': obtener_o_crear_material('MAT_junta', (0.05, 0.05, 0.05, 1.0), 0.1, 0.60),
    }


# ==============================================================================
# GENERADORES PROCEDURALES CON BMESH
# ==============================================================================

def calcular_rotacion_eje(axis_dir: Vector) -> Quaternion:
    """
    Calcula el cuaternión que rota el eje local +Z hacia axis_dir.
    """
    axis_dir = axis_dir.normalized()
    if abs(axis_dir.x) < 1e-6 and abs(axis_dir.y) < 1e-6:
        if axis_dir.z < 0.0:
            return Quaternion((0.0, 1.0, 0.0, 0.0))
        return Quaternion((1.0, 0.0, 0.0, 0.0))
    return axis_dir.to_track_quat('Z', 'Y')


def crear_cilindro(
    name: str,
    radius: float,
    length: float,
    pos: Vector,
    axis_dir: Vector,
    material: bpy.types.Material,
    collection: bpy.types.Collection,
    segments: int = 48
) -> bpy.types.Object:
    """
    Crea un objeto cilíndrico centrado en pos, alineado a axis_dir.
    Caras laterales con sombreado suave (smooth shading) y tapas planas con sombreado plano.
    """
    bm = bmesh.new()
    rot = calcular_rotacion_eje(axis_dir)
    half_len = length * 0.5

    v_bot = []
    v_top = []

    for i in range(segments):
        th = 2.0 * math.pi * i / segments
        x = radius * math.cos(th)
        y = radius * math.sin(th)
        v_bot.append(bm.verts.new((x, y, -half_len)))
        v_top.append(bm.verts.new((x, y, half_len)))

    # Caras laterales cuadrangulares con suavizado
    for i in range(segments):
        next_i = (i + 1) % segments
        face = bm.faces.new([v_bot[i], v_bot[next_i], v_top[next_i], v_top[i]])
        face.smooth = True

    # Tapas extremas planas con orientación de normales hacia afuera
    face_bot = bm.faces.new([v_bot[(segments - 1 - i) % segments] for i in range(segments)])
    face_bot.smooth = False
    face_top = bm.faces.new(v_top)
    face_top.smooth = False

    # Aplicar transformación de orientación y posición
    mat_rot = rot.to_matrix().to_4x4()
    mat_trans = Matrix.Translation(pos)
    bm.transform(mat_trans @ mat_rot)

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    if material:
        obj.data.materials.append(material)
    collection.objects.link(obj)
    return obj


def crear_bloque(
    name: str,
    size_x: float,
    size_y: float,
    size_z: float,
    pos: Vector,
    rot: Quaternion,
    material: bpy.types.Material,
    collection: bpy.types.Collection
) -> bpy.types.Object:
    """
    Crea un prisma rectangular centrado en pos con rotación rot y sombreado plano.
    """
    bm = bmesh.new()
    hx, hy, hz = size_x * 0.5, size_y * 0.5, size_z * 0.5

    v = [
        bm.verts.new((-hx, -hy, -hz)),  # 0
        bm.verts.new(( hx, -hy, -hz)),  # 1
        bm.verts.new(( hx,  hy, -hz)),  # 2
        bm.verts.new((-hx,  hy, -hz)),  # 3
        bm.verts.new((-hx, -hy,  hz)),  # 4
        bm.verts.new(( hx, -hy,  hz)),  # 5
        bm.verts.new(( hx,  hy,  hz)),  # 6
        bm.verts.new((-hx,  hy,  hz)),  # 7
    ]

    caras = [
        (0, 3, 2, 1),  # Abajo (-Z)
        (4, 5, 6, 7),  # Arriba (+Z)
        (0, 1, 5, 4),  # Frontal (-Y)
        (2, 3, 7, 6),  # Trasera (+Y)
        (0, 4, 7, 3),  # Izquierda (-X)
        (1, 2, 6, 5),  # Derecha (+X)
    ]
    for idx in caras:
        f = bm.faces.new([v[i] for i in idx])
        f.smooth = False

    mat_rot = rot.to_matrix().to_4x4()
    mat_trans = Matrix.Translation(pos)
    bm.transform(mat_trans @ mat_rot)

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    if material:
        obj.data.materials.append(material)
    collection.objects.link(obj)
    return obj


def crear_viga_rectangular(
    name: str,
    p1: Vector,
    p2: Vector,
    width: float,
    height: float,
    material: bpy.types.Material,
    collection: bpy.types.Collection
) -> bpy.types.Object:
    """
    Crea una viga de sección rectangular de ancho 'width' y alto 'height' uniendo p1 con p2.
    """
    delta = p2 - p1
    length = delta.length
    if length < 1e-6:
        return None

    direction = delta / length
    n_horiz = Vector((-direction.y, direction.x, 0.0)).normalized()
    z_up = Vector((0.0, 0.0, 1.0))

    hw = width * 0.5
    hh = height * 0.5

    bm = bmesh.new()

    v0 = bm.verts.new(p1 - n_horiz * hw - z_up * hh)
    v1 = bm.verts.new(p1 + n_horiz * hw - z_up * hh)
    v2 = bm.verts.new(p1 + n_horiz * hw + z_up * hh)
    v3 = bm.verts.new(p1 - n_horiz * hw + z_up * hh)

    v4 = bm.verts.new(p2 - n_horiz * hw - z_up * hh)
    v5 = bm.verts.new(p2 + n_horiz * hw - z_up * hh)
    v6 = bm.verts.new(p2 + n_horiz * hw + z_up * hh)
    v7 = bm.verts.new(p2 - n_horiz * hw + z_up * hh)

    caras = [
        [v0, v3, v2, v1],  # Extremo 1 (-direction)
        [v4, v5, v6, v7],  # Extremo 2 (+direction)
        [v0, v1, v5, v4],  # Cara inferior (-Z)
        [v3, v7, v6, v2],  # Cara superior (+Z)
        [v0, v4, v7, v3],  # Lateral exterior (-n_horiz)
        [v1, v2, v6, v5],  # Lateral interior (+n_horiz)
    ]
    for cara in caras:
        f = bm.faces.new(cara)
        f.smooth = False

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    if material:
        obj.data.materials.append(material)
    collection.objects.link(obj)
    return obj


def crear_placa_triangular_redondeada(
    name: str,
    r_circumscribed: float,
    r_corner: float,
    thickness: float,
    z_bottom: float,
    angles_deg: list,
    material: bpy.types.Material,
    collection: bpy.types.Collection,
    arc_segments: int = 16
) -> bpy.types.Object:
    """
    Crea la placa triangular con esquinas redondeadas para la mesa móvil superior.
    Los lados cilíndricos tienen sombreado suave; caras planas superior e inferior tienen sombreado plano.
    """
    bm = bmesh.new()
    z_top = z_bottom + thickness

    # Distancia del origen al centro de curvatura de cada esquina
    d_center = r_circumscribed - 2.0 * r_corner

    contour_2d = []
    for phi_deg in angles_deg:
        phi = math.radians(phi_deg)
        cx = d_center * math.cos(phi)
        cy = d_center * math.sin(phi)

        # Cada arco redondeado barre 120 grados tangentes a los lados rectos contiguos
        for s in range(arc_segments):
            alpha = (phi - math.pi / 3.0) + (2.0 * math.pi / 3.0) * (s / arc_segments)
            px = cx + r_corner * math.cos(alpha)
            py = cy + r_corner * math.sin(alpha)
            contour_2d.append((px, py))

    m_pts = len(contour_2d)

    v_bot = [bm.verts.new((px, py, z_bottom)) for px, py in contour_2d]
    v_top = [bm.verts.new((px, py, z_top)) for px, py in contour_2d]

    c_bot = bm.verts.new((0.0, 0.0, z_bottom))
    c_top = bm.verts.new((0.0, 0.0, z_top))

    # Caras laterales cuadriláteras con sombreado suave
    for i in range(m_pts):
        next_i = (i + 1) % m_pts
        f = bm.faces.new([v_bot[i], v_bot[next_i], v_top[next_i], v_top[i]])
        f.smooth = True

    # Cara inferior plana (-Z)
    for i in range(m_pts):
        next_i = (i + 1) % m_pts
        f = bm.faces.new([c_bot, v_bot[next_i], v_bot[i]])
        f.smooth = False

    # Cara superior plana (+Z)
    for i in range(m_pts):
        next_i = (i + 1) % m_pts
        f = bm.faces.new([c_top, v_top[i], v_top[next_i]])
        f.smooth = False

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    if material:
        obj.data.materials.append(material)
    collection.objects.link(obj)
    return obj


# ==============================================================================
# FUNCIÓN PRINCIPAL DE CONSTRUCCIÓN
# ==============================================================================

def build(z_base: float = 0.0, coleccion: str = 'MARLUP_plataforma') -> dict:
    """
    Construye la plataforma de nivelación MARLUP en su pose nominal.

    Parámetros:
        z_base (float): Cota Z mundial de la cara inferior del bastidor base (m). Por defecto 0.0.
        coleccion (str): Nombre de la colección de Blender donde se vincularán todos los objetos.

    Retorna:
        dict: {'z_mesa_top': float, 'objetos': list[str]}
    """
    scene = bpy.context.scene

    # Obtener o crear colección y vincular a la escena activa
    if coleccion in bpy.data.collections:
        col = bpy.data.collections[coleccion]
    else:
        col = bpy.data.collections.new(coleccion)

    if col.name not in scene.collection.children:
        scene.collection.children.link(col)

    # Inicializar materiales
    mats = inicializar_materiales()
    objetos_creados = []

    # --------------------------------------------------------------------------
    # 1. CÁLCULO DE COTAS Y PUNTOS DE ANCLAJE
    # --------------------------------------------------------------------------
    # Altura del centro de anclajes inferiores b_i:
    # Cara inferior en z_base + tubo rectangular (0.10 m) + bloque de anclaje (0.06 m)
    z_anchor_base = z_base + BASE_TUBE_HEIGHT + BASE_CLEVIS_HEIGHT

    # Altura de anclajes superiores p_i
    z_anchor_top = z_anchor_base + Z0

    # Altura de la cara superior de la mesa móvil
    z_mesa_bottom = z_anchor_top + MESA_OFFSET_Z
    z_mesa_top = z_mesa_bottom + MESA_THICKNESS

    # Vectores de anclaje inferior b_i y superior p_i
    b_pts = []
    p_pts = []
    for phi_deg in PHI_DEG:
        phi = math.radians(phi_deg)
        cos_phi = math.cos(phi)
        sin_phi = math.sin(phi)
        b_pts.append(Vector((R_BASE * cos_phi, R_BASE * sin_phi, z_anchor_base)))
        p_pts.append(Vector((R_TOP * cos_phi, R_TOP * sin_phi, z_anchor_top)))

    # --------------------------------------------------------------------------
    # 2. BASTIDOR BASE DE ACERO (MAT_acero)
    # --------------------------------------------------------------------------
    z_tube_mid = z_base + BASE_TUBE_HEIGHT * 0.5

    # Buje central cilíndrico de acero
    hub = crear_cilindro(
        name='Base_Buje_Central',
        radius=BASE_HUB_RADIUS,
        length=BASE_HUB_HEIGHT,
        pos=Vector((0.0, 0.0, z_tube_mid)),
        axis_dir=Vector((0.0, 0.0, 1.0)),
        material=mats['acero'],
        collection=col,
        segments=48
    )
    objetos_creados.append(hub.name)

    # Tres brazos radiales desde el centro hacia cada punto de anclaje
    for i in range(3):
        pt_centro = Vector((0.0, 0.0, z_tube_mid))
        pt_anclaje = Vector((b_pts[i].x, b_pts[i].y, z_tube_mid))
        brazo = crear_viga_rectangular(
            name=f'Base_Brazo_Radial_{i+1}',
            p1=pt_centro,
            p2=pt_anclaje,
            width=BASE_TUBE_WIDTH,
            height=BASE_TUBE_HEIGHT,
            material=mats['acero'],
            collection=col
        )
        if brazo:
            objetos_creados.append(brazo.name)

    # Tres tubos perimetrales uniendo los anclajes inferiores
    for i in range(3):
        j = (i + 1) % 3
        p1 = Vector((b_pts[i].x, b_pts[i].y, z_tube_mid))
        p2 = Vector((b_pts[j].x, b_pts[j].y, z_tube_mid))
        tubo = crear_viga_rectangular(
            name=f'Base_Tubo_Perimetro_{i+1}_{j+1}',
            p1=p1,
            p2=p2,
            width=BASE_TUBE_WIDTH,
            height=BASE_TUBE_HEIGHT,
            material=mats['acero'],
            collection=col
        )
        if tubo:
            objetos_creados.append(tubo.name)

    # Bloques de horquilla/soporte de anclaje sobre el bastidor en cada b_i
    z_clevis_mid = z_base + BASE_TUBE_HEIGHT + BASE_CLEVIS_HEIGHT * 0.5
    for i in range(3):
        pos_clevis = Vector((b_pts[i].x, b_pts[i].y, z_clevis_mid))
        clevis = crear_bloque(
            name=f'Base_Soporte_Horquilla_{i+1}',
            size_x=BASE_TUBE_WIDTH,
            size_y=BASE_TUBE_WIDTH,
            size_z=BASE_CLEVIS_HEIGHT,
            pos=pos_clevis,
            rot=Quaternion((1.0, 0.0, 0.0, 0.0)),
            material=mats['acero'],
            collection=col
        )
        objetos_creados.append(clevis.name)

    # --------------------------------------------------------------------------
    # 3. ACTUADORES HIDRÁULICOS (Bosch Rexroth CDH1)
    # --------------------------------------------------------------------------
    for i in range(3):
        b_i = b_pts[i]
        p_i = p_pts[i]
        vec_pata = p_i - b_i
        len_pata = vec_pata.length
        u_pata = vec_pata / len_pata
        rot_pata = calcular_rotacion_eje(u_pata)

        # Eje tangencial horizontal en el anclaje
        phi = math.radians(PHI_DEG[i])
        t_horiz = Vector((-math.sin(phi), math.cos(phi), 0.0)).normalized()
        # Eje perpendicular al vástago y al eje tangencial
        n_side = u_pata.cross(t_horiz).normalized()

        # --- Rótula / Junta Universal Inferior en b_i (MAT_junta) ---
        bloque_u = crear_bloque(
            name=f'Pata_{i+1}_Junta_Universal_Bloque',
            size_x=LOWER_JOINT_SIZE,
            size_y=LOWER_JOINT_SIZE,
            size_z=LOWER_JOINT_SIZE,
            pos=b_i,
            rot=rot_pata,
            material=mats['junta'],
            collection=col
        )
        objetos_creados.append(bloque_u.name)

        perno1 = crear_cilindro(
            name=f'Pata_{i+1}_Perno_Cardan_1',
            radius=0.008,
            length=0.08,
            pos=b_i,
            axis_dir=t_horiz,
            material=mats['junta'],
            collection=col,
            segments=32
        )
        objetos_creados.append(perno1.name)

        perno2 = crear_cilindro(
            name=f'Pata_{i+1}_Perno_Cardan_2',
            radius=0.008,
            length=0.08,
            pos=b_i,
            axis_dir=n_side,
            material=mats['junta'],
            collection=col,
            segments=32
        )
        objetos_creados.append(perno2.name)

        # --- Camisa y Tapas del Cilindro (0.80 m de longitud desde b_i) ---
        # Tapa inferior (culata) de acero
        pos_tapa_inf = b_i + u_pata * (CYL_CAP_LEN * 0.5)
        tapa_inf = crear_cilindro(
            name=f'Pata_{i+1}_Tapa_Inferior',
            radius=CYL_CAP_OD * 0.5,
            length=CYL_CAP_LEN,
            pos=pos_tapa_inf,
            axis_dir=u_pata,
            material=mats['acero'],
            collection=col,
            segments=48
        )
        objetos_creados.append(tapa_inf.name)

        # Camisa principal (azul Rexroth, MAT_cilindro)
        len_camisa_tubo = CYL_BARREL_LEN - 2.0 * CYL_CAP_LEN  # 0.70 m
        pos_camisa = b_i + u_pata * (CYL_CAP_LEN + len_camisa_tubo * 0.5)
        camisa = crear_cilindro(
            name=f'Pata_{i+1}_Camisa',
            radius=CYL_BARREL_OD * 0.5,
            length=len_camisa_tubo,
            pos=pos_camisa,
            axis_dir=u_pata,
            material=mats['cilindro'],
            collection=col,
            segments=48
        )
        objetos_creados.append(camisa.name)

        # Tapa superior (guía de vástago) de acero
        pos_tapa_sup = b_i + u_pata * (CYL_BARREL_LEN - CYL_CAP_LEN * 0.5)
        tapa_sup = crear_cilindro(
            name=f'Pata_{i+1}_Tapa_Superior',
            radius=CYL_CAP_OD * 0.5,
            length=CYL_CAP_LEN,
            pos=pos_tapa_sup,
            axis_dir=u_pata,
            material=mats['acero'],
            collection=col,
            segments=48
        )
        objetos_creados.append(tapa_sup.name)

        # --- Vástago Cromado (MAT_cromo) ---
        # Desde el extremo de la camisa (0.80 m) hasta 0.05 m antes de p_i
        dist_fin_vastago = len_pata - 0.05
        len_vastago = dist_fin_vastago - CYL_BARREL_LEN
        pos_vastago = b_i + u_pata * (CYL_BARREL_LEN + len_vastago * 0.5)
        vastago = crear_cilindro(
            name=f'Pata_{i+1}_Vastago',
            radius=CYL_ROD_D * 0.5,
            length=len_vastago,
            pos=pos_vastago,
            axis_dir=u_pata,
            material=mats['cromo'],
            collection=col,
            segments=48
        )
        objetos_creados.append(vastago.name)

        # --- Junta / Horquilla Superior en p_i (MAT_junta) ---
        pos_ojo = b_i + u_pata * (len_pata - 0.025)
        ojo_sup = crear_cilindro(
            name=f'Pata_{i+1}_Terminal_Ojo',
            radius=0.020,
            length=0.050,
            pos=pos_ojo,
            axis_dir=u_pata,
            material=mats['junta'],
            collection=col,
            segments=32
        )
        objetos_creados.append(ojo_sup.name)

        perno_sup = crear_cilindro(
            name=f'Pata_{i+1}_Perno_Superior',
            radius=0.009,
            length=0.060,
            pos=p_i,
            axis_dir=t_horiz,
            material=mats['junta'],
            collection=col,
            segments=32
        )
        objetos_creados.append(perno_sup.name)

        # --- Sensor Magnetostrictivo de Posición ---
        # Pequeño cilindro adosado lateralmente a la camisa
        pos_sensor = b_i + u_pata * 0.09 + t_horiz * (CYL_BARREL_OD * 0.5 + SENSOR_D * 0.5)
        sensor = crear_cilindro(
            name=f'Pata_{i+1}_Sensor_Posicion',
            radius=SENSOR_D * 0.5,
            length=SENSOR_LEN,
            pos=pos_sensor,
            axis_dir=u_pata,
            material=mats['acero'],
            collection=col,
            segments=32
        )
        objetos_creados.append(sensor.name)

        # --- Dos Mangueras Hidráulicas Delgadas hacia el Bastidor ---
        # Manguera 1: desde la tapa inferior hacia el bloque de anclaje base
        p_m1_ini = b_i + u_pata * (CYL_CAP_LEN * 0.6) - t_horiz * (CYL_CAP_OD * 0.5)
        p_m1_fin = b_i - Vector((0.0, 0.0, BASE_CLEVIS_HEIGHT * 0.7)) - t_horiz * 0.035
        vec_m1 = p_m1_fin - p_m1_ini
        manguera1 = crear_cilindro(
            name=f'Pata_{i+1}_Manguera_Inferior',
            radius=HOSE_D * 0.5,
            length=vec_m1.length,
            pos=(p_m1_ini + p_m1_fin) * 0.5,
            axis_dir=vec_m1,
            material=mats['junta'],
            collection=col,
            segments=32
        )
        objetos_creados.append(manguera1.name)

        # Manguera 2: desde la tapa superior hacia la zona baja del bastidor
        p_m2_ini = b_i + u_pata * (CYL_BARREL_LEN - CYL_CAP_LEN * 0.5) - t_horiz * (CYL_CAP_OD * 0.5)
        p_m2_fin = b_i + u_pata * 0.20 - t_horiz * (CYL_BARREL_OD * 0.5 + 0.02)
        vec_m2 = p_m2_fin - p_m2_ini
        manguera2 = crear_cilindro(
            name=f'Pata_{i+1}_Manguera_Superior',
            radius=HOSE_D * 0.5,
            length=vec_m2.length,
            pos=(p_m2_ini + p_m2_fin) * 0.5,
            axis_dir=vec_m2,
            material=mats['junta'],
            collection=col,
            segments=32
        )
        objetos_creados.append(manguera2.name)

    # --------------------------------------------------------------------------
    # 4. MESA MÓVIL SUPERIOR (MAT_mesa) Y OREJETAS (MAT_acero)
    # --------------------------------------------------------------------------
    # Orejetas de acero fijadas bajo la mesa y conectadas a cada p_i
    for i in range(3):
        p_i = p_pts[i]
        pos_orejeta = Vector((p_i.x, p_i.y, z_anchor_top + MESA_OFFSET_Z * 0.5))
        orejeta = crear_bloque(
            name=f'Mesa_Orejeta_{i+1}',
            size_x=0.035,
            size_y=0.035,
            size_z=MESA_OFFSET_Z,
            pos=pos_orejeta,
            rot=Quaternion((1.0, 0.0, 0.0, 0.0)),
            material=mats['acero'],
            collection=col
        )
        objetos_creados.append(orejeta.name)

    # Placa triangular blanca con esquinas redondeadas
    placa_mesa = crear_placa_triangular_redondeada(
        name='Mesa_Placa_Superior',
        r_circumscribed=MESA_RADIUS,
        r_corner=MESA_CORNER_RADIUS,
        thickness=MESA_THICKNESS,
        z_bottom=z_mesa_bottom,
        angles_deg=PHI_DEG,
        material=mats['mesa'],
        collection=col,
        arc_segments=16
    )
    objetos_creados.append(placa_mesa.name)

    return {
        'z_mesa_top': z_mesa_top,
        'radio_mesa': MESA_RADIUS,      # radio circunscrito de la mesa: la lanzadera se escala a 2*radio_mesa
        'objetos': objetos_creados
    }


# ==============================================================================
# EJECUCIÓN AUTÓNOMA / PRUEBA
# ==============================================================================

if __name__ == '__main__':
    resultado = build()
    print("=" * 60)
    print("MARLUP - Plataforma de nivelación construida con éxito")
    print(f"Cota Z superior de la mesa (z_mesa_top): {resultado['z_mesa_top']:.4f} m")
    print(f"Total de objetos vinculados: {len(resultado['objetos'])}")
    for obj_nom in resultado['objetos']:
        print(f"  - {obj_nom}")
    print("=" * 60)
