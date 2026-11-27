"""
===============================================================================
Módulo: lanzadera.py
Descripción: Generador paramétrico en Blender 5.2 (bpy + bmesh + mathutils)
             para la lanzadera de cohetes experimental basada fielmente en el
             plano de ingeniería 'Lanzadera de Cohetes' (Universidad de Costa
             Rica, estudiante Mauricio Alfaro Benavides, carné B40156, fecha
             29/09/2015, láminas 1 a 4).
Unidades: Metros (convertidas desde centímetros del plano: 1 cm = 0.01 m).
Ejes: Z hacia arriba, X hacia adelante (dirección de inclinación de la guía).
===============================================================================
"""

import math

import bpy
from mathutils import Vector

# =============================================================================
# GESTIÓN DE MATERIALES
# =============================================================================

def _obtener_o_crear_material(nombre, color_base, metalico=0.0, rugosidad=0.5):
    """
    Obtiene un material existente por su nombre o crea uno nuevo con nodos
    Principled BSDF según los estándares de Blender 4.x / 5.2.
    """
    mat = bpy.data.materials.get(nombre)
    if mat is None:
        mat = bpy.data.materials.new(name=nombre)
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if bsdf is not None:
            if "Base Color" in bsdf.inputs:
                bsdf.inputs["Base Color"].default_value = color_base
            if "Metallic" in bsdf.inputs:
                bsdf.inputs["Metallic"].default_value = metalico
            if "Roughness" in bsdf.inputs:
                bsdf.inputs["Roughness"].default_value = rugosidad
    return mat


def _preparar_materiales():
    """
    Inicializa los 4 materiales requeridos por el contrato:
    - 'MAT_inox': Acero inoxidable para guías y uniones (metálico 1.0, rugosidad 0.25).
    - 'MAT_acero': Acero estructural gris para bastidor, patas y mástil (metálico 1.0, rugosidad 0.35).
    - 'MAT_cohete': Acabado blanco brillante para el cuerpo del cohete.
    - 'MAT_rojo': Acabado rojo vibrante para ojiva y aletas del cohete.
    """
    mats = {
        'MAT_inox': _obtener_o_crear_material('MAT_inox', (0.85, 0.85, 0.88, 1.0), metalico=1.0, rugosidad=0.25),
        'MAT_acero': _obtener_o_crear_material('MAT_acero', (0.38, 0.40, 0.43, 1.0), metalico=1.0, rugosidad=0.35),
        'MAT_cohete': _obtener_o_crear_material('MAT_cohete', (0.95, 0.95, 0.95, 1.0), metalico=0.0, rugosidad=0.20),
        'MAT_rojo': _obtener_o_crear_material('MAT_rojo', (0.85, 0.05, 0.05, 1.0), metalico=0.0, rugosidad=0.30)
    }
    return mats


# =============================================================================
# UTILIDADES DE CONSTRUCCIÓN DE MALLAS (BPY DATA API)
# =============================================================================

def _crear_objeto_malla(nombre, vertices, caras, material=None, coleccion=None):
    """
    Crea un nuevo objeto de tipo malla usando from_pydata, asigna material
    y lo vincula a la colección indicada sin depender de operadores de contexto.
    """
    mesh = bpy.data.meshes.new(nombre)
    mesh.from_pydata(vertices, [], caras)
    mesh.update()
    obj = bpy.data.objects.new(nombre, mesh)
    if material is not None:
        if len(obj.data.materials) == 0:
            obj.data.materials.append(material)
        else:
            obj.data.materials[0] = material
    if coleccion is not None:
        coleccion.objects.link(obj)
    return obj


def _generar_caja_ejes(x0, x1, y0, y1, z0, z1):
    """Genera vértices y caras para un prisma ortogonal alineado a ejes."""
    v = [
        (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
        (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)
    ]
    f = [
        (0, 3, 2, 1),  # Inferior (-Z)
        (4, 5, 6, 7),  # Superior (+Z)
        (0, 1, 5, 4),  # Frontal (-Y)
        (2, 3, 7, 6),  # Posterior (+Y)
        (0, 4, 7, 3),  # Lateral (-X)
        (1, 2, 6, 5)   # Lateral (+X)
    ]
    return v, f


def _generar_cilindro(p1, p2, radio, segmentos=16):
    """
    Genera un cilindro sólido cerrado entre p1 y p2 con el radio y segmentos dados.
    """
    p1 = Vector(p1)
    p2 = Vector(p2)
    eje = p2 - p1
    longitud = eje.length
    if longitud < 1e-7:
        return [], []
    eje_dir = eje.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(eje_dir.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    u = eje_dir.cross(ref).normalized()
    v = eje_dir.cross(u).normalized()

    verts = []
    # Anillo inferior (0 .. segmentos-1)
    for i in range(segmentos):
        ang = 2.0 * math.pi * i / segmentos
        pt = p1 + (u * math.cos(ang) + v * math.sin(ang)) * radio
        verts.append((pt.x, pt.y, pt.z))
    # Anillo superior (segmentos .. 2*segmentos-1)
    for i in range(segmentos):
        ang = 2.0 * math.pi * i / segmentos
        pt = p2 + (u * math.cos(ang) + v * math.sin(ang)) * radio
        verts.append((pt.x, pt.y, pt.z))

    caras = []
    # Paredes laterales
    for i in range(segmentos):
        ni = (i + 1) % segmentos
        caras.append((i, ni, segmentos + ni, segmentos + i))
    # Tapa inferior (normal hacia afuera)
    caras.append([i for i in reversed(range(segmentos))])
    # Tapa superior (normal hacia afuera)
    caras.append([segmentos + i for i in range(segmentos)])

    return verts, caras


def _generar_perfil_t_slot_2d(ancho_ext=0.0254):
    """
    Genera el polígono 2D del perfil de extrusión de aluminio ranurado en T
    de 1" x 1" (25.4 x 25.4 mm) correspondiente al Detalle A y B de la lámina 3.
    Incluye 4 ranuras normalizadas para tuercas T, escaladas proporcionalmente
    a ancho_ext para preservar la geometría a cualquier escala.
    """
    escala_perfil = ancho_ext / 0.0254
    h = ancho_ext / 2.0
    w_apertura = (0.0064 / 2.0) * escala_perfil  # Semiancho apertura (1/4" = 6.4 mm)
    prof_cuello = 0.0018 * escala_perfil         # Profundidad del labio exterior
    w_interior = (0.0110 / 2.0) * escala_perfil  # Semiancho cavidad interior
    prof_fondo = 0.0055 * escala_perfil          # Profundidad total de la ranura
    tol = 1e-5 * max(escala_perfil, 1e-4)

    # Generamos la cara superior (+Y) centrada y rotamos en 4 cuadrantes
    def ranura_cara():
        # Secuencia en X de izquierda a derecha en cara Y = +h
        return [
            (-h, h),
            (-w_apertura, h),
            (-w_apertura, h - prof_cuello),
            (-w_interior, h - prof_cuello),
            (-w_interior, h - prof_fondo),
            (w_interior, h - prof_fondo),
            (w_interior, h - prof_cuello),
            (w_apertura, h - prof_cuello),
            (w_apertura, h)
        ]

    # Tomamos las 4 caras rotadas 0, 90, 180, 270 grados
    puntos_2d = []
    puntos_base = ranura_cara()
    for rot_idx in range(4):
        ang = -math.pi / 2.0 * rot_idx
        cos_a = math.cos(ang)
        sin_a = math.sin(ang)
        for px, py in puntos_base:
            rx = px * cos_a - py * sin_a
            ry = px * sin_a + py * cos_a
            puntos_2d.append((rx, ry))

    # Eliminar vértices duplicados en las esquinas consecutivas
    puntos_unicos = []
    for pt in puntos_2d:
        if not puntos_unicos:
            puntos_unicos.append(pt)
        else:
            dx = pt[0] - puntos_unicos[-1][0]
            dy = pt[1] - puntos_unicos[-1][1]
            if math.hypot(dx, dy) > tol:
                puntos_unicos.append(pt)
    # Verificar distancia entre último y primero
    if math.hypot(puntos_unicos[0][0] - puntos_unicos[-1][0], puntos_unicos[0][1] - puntos_unicos[-1][1]) < tol:
        puntos_unicos.pop()

    return puntos_unicos


def _extruir_riel_t_slot(p_inicio, eje_dir, u_lateral, v_normal, longitud, ancho_ext=0.0254):
    """
    Extruye el perfil ranurado en T a lo largo del vector eje_dir desde p_inicio.
    """
    perfil_2d = _generar_perfil_t_slot_2d(ancho_ext)
    n_pts = len(perfil_2d)

    verts = []
    # Anillo inicial
    for px, py in perfil_2d:
        pt = p_inicio + u_lateral * px + v_normal * py
        verts.append((pt.x, pt.y, pt.z))
    # Anillo final
    p_fin = p_inicio + eje_dir * longitud
    for px, py in perfil_2d:
        pt = p_fin + u_lateral * px + v_normal * py
        verts.append((pt.x, pt.y, pt.z))

    caras = []
    # Caras laterales a lo largo del riel
    for i in range(n_pts):
        ni = (i + 1) % n_pts
        caras.append((i, ni, n_pts + ni, n_pts + i))

    # Tapas en los extremos
    caras.append([i for i in reversed(range(n_pts))])
    caras.append([n_pts + i for i in range(n_pts)])

    return verts, caras


# =============================================================================
# CONSTRUCTOR PRINCIPAL
# =============================================================================

def build(
    z0=0.0,
    coleccion='MARLUP_lanzadera',
    elevacion_deg=80.0,
    escala=1.0,
    diametro_objetivo=None
) -> dict:
    """
    Construye la lanzadera de cohetes experimental y un cohete en su riel guía
    conforme al plano de ingeniería IM 0203 (4 láminas).

    Primero construye la geometría a escala real 1:1 centrada en (0, 0, z0),
    mide el radio real de la huella desde los vértices creados en espacio mundo,
    y luego escala uniformemente toda la colección respecto al pivote (0, 0, z0)
    aplicando la transformación a las mallas de los objetos.

    Parámetros:
        z0 (float): Altura del mundo Z para la cara inferior de la base (m).
        coleccion (str): Nombre de la colección de Blender a crear o reutilizar.
        elevacion_deg (float): Ángulo de elevación del riel guía respecto a la
                               horizontal hacia +X (grados sexagesimales).
        escala (float): Factor de escala dimensional multiplicativo (usado si
                        diametro_objetivo es None).
        diametro_objetivo (float | None): Diámetro objetivo (m) de la huella
                        de la base (2 * huella_radio) para ajustar la lanzadera
                        a la mesa de la plataforma niveladora. Si se especifica,
                        prevalece sobre 'escala'.

    Retorna:
        dict: {
            'altura_total': float (m, tras escalar),
            'huella_radio': float (m, tras escalar),
            'escala_aplicada': float,
            'objetos': [str]
        }
    """
    # 1. Preparar o vincular colección en la escena activa
    if coleccion in bpy.data.collections:
        col = bpy.data.collections[coleccion]
        if col.name not in bpy.context.scene.collection.children:
            bpy.context.scene.collection.children.link(col)
    else:
        col = bpy.data.collections.new(coleccion)
        bpy.context.scene.collection.children.link(col)

    # 2. Inicializar materiales
    mats = _preparar_materiales()
    mat_inox = mats['MAT_inox']
    mat_acero = mats['MAT_acero']
    mat_cohete = mats['MAT_cohete']
    mat_rojo = mats['MAT_rojo']

    # Construimos inicialmente a escala real 1:1 (s = 1.0) para medir con
    # exactitud el radio de huella real a partir de los vértices en espacio mundo
    s = 1.0

    # =========================================================================
    # A. DIMENSIONES NOMINALES DEL PLANO (Convertidas de cm a metros * escala)
    # =========================================================================
    # Lámina 2: Parte 1 - Armazón de ensamblaje (viga central de base)
    L_base_viga = 1.2035 * s       # 120.35 cm
    W_base_perfil = 0.0524 * s     # 5.24 cm (tubo cuadrado estructural)
    H_base_perfil = 0.0524 * s     # 5.24 cm
    # Espesor asumido para pared de tubo de acero estructural: 3.0 mm (no acotado en plano)
    x_pivote_local = 0.1365 * s    # 13.65 cm desde extremo trasero de la viga
    h_pivote_eje = 0.4100 * s      # 41.0 cm altura al centro del agujero del perno pivote
    h_torre_total = 0.4300 * s     # 43.0 cm altura total de las placas de horquilla
    ancho_torre_x = 0.0780 * s     # 7.8 cm ancho en X de la placa de horquilla
    esp_torre = 0.0064 * s         # 1/4" ~ 6.4 mm espesor placa soporte
    radio_perno_pivote = 0.0070 * s  # R0.7 cm -> perno d 1.4 cm (1/2")

    # Lámina 2: Parte 4 - Soportes (Patas traseras estabilizadoras, 2 unidades)
    L_pata = 1.1600 * s            # 116.0 cm
    W_pata = 0.0524 * s            # 5.24 cm
    H_pata = 0.0524 * s            # 5.24 cm
    # Ángulo de patas en plano XY: 45° hacia atrás simétricas respecto a -X (135° de +X)
    ang_pata = math.radians(45.0)

    # Lámina 2: Placa base de unión trasera (en Parte 1)
    W_placa_base = 0.3000 * s      # 30.0 cm ancho total
    0.2200 * s      # ~22.0 cm largo (desde x = -0.05 m hasta 0.17 m)
    esp_placa_base = 0.0064 * s    # 6.4 mm espesor

    # Lámina 2: Poste de descanso / tope (en Parte 1)
    # Ubicado a ~50.65 cm de la horquilla (x = 13.65 + 50.65 = 64.3 cm nominal, ~0.70 m)
    x_poste_apoyo = (0.1365 + 0.5065) * s
    h_poste_apoyo = 0.3376 * s     # 33.76 cm altura
    radio_poste_apoyo = 0.0250 * s # Diámetro ~5.0 cm con tope semiesférico superior

    # Lámina 3: Pies niveladores (Parte 8 grande frontal, Parte 9 pequeños en patas)
    L_pie_pad = 0.1000 * s         # 10.0 x 10.0 cm placa de apoyo
    esp_pie_pad = 0.0064 * s       # 6.4 mm espesor
    h_vastago_p8 = 0.0980 * s      # 9.8 cm vástago Parte 8
    h_vastago_p9 = 0.0640 * s      # 6.4 cm vástago Parte 9
    r_vastago = 0.00635 * s        # Vástago roscado 1/2" (radio 6.35 mm)

    # Cota Z de elevación de la viga base sobre el piso mediante los pies
    # La placa del pie descansa en z_min = 0.0 (espesor 6.4 mm)
    z_suelo_ref = 0.0
    z_base_viga_bot = 0.0650 * s   # Viga base suspendida a 6.5 cm del suelo por los pies

    # Lámina 2: Parte 2 - Brazo de Guía (Mástil central pivotante)
    L_brazo_guia = 2.5005 * s      # 250.05 cm
    W_brazo_guia = 0.0522 * s      # 5.22 cm perfil cuadrado
    H_brazo_guia = 0.0522 * s      # 5.22 cm
    dist_pivote_brazo = 0.0550 * s # Agujero a 5.5 cm del extremo inferior del brazo

    # Lámina 3: Rieles de guía (Parte 5 Guía inferior, Parte 7 Guía superior)
    L_riel_inf = 1.2220 * s        # 122.2 cm
    L_riel_sup = 1.2220 * s        # 122.2 cm
    L_riel_inf + L_riel_sup  # 244.4 cm = 2.444 m
    ancho_t_slot = 0.0254 * s      # Extrusión 1" x 1" (2.54 cm)

    # Lámina 3: Parte 6 - Unión de guías (2 platinas laterales de empalme)
    L_union_guias = 0.5000 * s     # 50.0 cm
    W_union_guias = 0.0254 * s     # 2.54 cm
    esp_union_guias = 0.0040 * s   # 4.0 mm

    # Lámina 2: Parte 3 - Protector / Deflector de llama (escudo en V invertida)
    W_deflector = 0.5800 * s       # 58.0 cm ancho
    L_deflector = 0.5000 * s       # 50.0 cm largo
    # Altura de cresta asumida en 6.0 cm (inclinación en V para desvío simétrico de escape)
    h_cresta_deflector = 0.0600 * s

    # Cohete (dimensiones del contrato)
    d_cohete = 0.0500 * s          # Diámetro 0.05 m (radio 0.025 m)
    r_cohete = d_cohete / 2.0
    L_cohete_cuerpo = 0.7000 * s   # 0.70 m longitud cuerpo cilíndrico
    L_cohete_ojiva = 0.1200 * s    # 0.12 m longitud ojiva
    # Aletas en cruz / X: envergadura semi-span 0.045 m, cuerda raíz 0.13 m, punta 0.05 m
    semi_span_aleta = 0.0450 * s
    cuerda_raiz_aleta = 0.1300 * s
    cuerda_punta_aleta = 0.0500 * s
    esp_aleta = 0.0025 * s

    # Listas para rastreo de objetos creados y vértices para cálculo de huella/altura
    objetos_creados = []
    vertices_base = []
    vertices_todos = []

    # =========================================================================
    # B. CONSTRUCCIÓN DE LA BASE (Armazón, Placa, Patas, Pies, Deflector)
    # =========================================================================

    # 1. Viga central longitudinal (Parte 1)
    # Corre desde x = 0.0 hasta x = L_base_viga
    v_viga, f_viga = _generar_caja_ejes(
        0.0, L_base_viga,
        -W_base_perfil / 2.0, W_base_perfil / 2.0,
        z_base_viga_bot, z_base_viga_bot + H_base_perfil
    )
    obj_viga = _crear_objeto_malla("Lanzadera_Armazon_Base", v_viga, f_viga, mat_acero, col)
    objetos_creados.append(obj_viga)
    vertices_base.extend(v_viga)

    # 2. Placa base trasera de ensamblaje (soldada a la viga en zona trasera y pivote)
    x_pb_min = -0.0500 * s
    x_pb_max = x_pivote_local + 0.0800 * s
    v_placa, f_placa = _generar_caja_ejes(
        x_pb_min, x_pb_max,
        -W_placa_base / 2.0, W_placa_base / 2.0,
        z_base_viga_bot - esp_placa_base, z_base_viga_bot
    )
    obj_placa = _crear_objeto_malla("Lanzadera_Placa_Base", v_placa, f_placa, mat_acero, col)
    objetos_creados.append(obj_placa)
    vertices_base.extend(v_placa)

    # 3. Torres de soporte del pivote (Horquilla doble en Parte 1)
    # Dos placas verticales a los lados del mástil (separación 5.3 cm)
    y_gap_mitad = (W_brazo_guia + 0.0020 * s) / 2.0
    v_torres = []
    f_torres = []
    for lado in (-1, 1):
        y_int = lado * y_gap_mitad
        y_ext = y_int + lado * esp_torre
        y0_t = min(y_int, y_ext)
        y1_t = max(y_int, y_ext)
        v_t, f_t = _generar_caja_ejes(
            x_pivote_local - ancho_torre_x / 2.0, x_pivote_local + ancho_torre_x / 2.0,
            y0_t, y1_t,
            z_base_viga_bot, z_base_viga_bot + h_torre_total
        )
        offset_idx = len(v_torres)
        v_torres.extend(v_t)
        for face in f_t:
            f_torres.append([idx + offset_idx for idx in face])
    obj_torres = _crear_objeto_malla("Lanzadera_Torres_Pivote", v_torres, f_torres, mat_acero, col)
    objetos_creados.append(obj_torres)
    vertices_base.extend(v_torres)

    # 4. Perno pasador del pivote (Parte 10)
    p_perno_1 = (x_pivote_local, -y_gap_mitad - esp_torre - 0.0150 * s, z_base_viga_bot + h_pivote_eje)
    p_perno_2 = (x_pivote_local, y_gap_mitad + esp_torre + 0.0150 * s, z_base_viga_bot + h_pivote_eje)
    v_perno, f_perno = _generar_cilindro(p_perno_1, p_perno_2, radio_perno_pivote, segmentos=16)
    obj_perno = _crear_objeto_malla("Lanzadera_Perno_Pivote", v_perno, f_perno, mat_inox, col)
    objetos_creados.append(obj_perno)
    vertices_base.extend(v_perno)

    # 5. Poste de apoyo y tope de descanso (en Parte 1)
    p_poste_bot = (x_poste_apoyo, 0.0, z_base_viga_bot + H_base_perfil)
    p_poste_top = (x_poste_apoyo, 0.0, z_base_viga_bot + h_poste_apoyo - radio_poste_apoyo)
    v_poste, f_poste = _generar_cilindro(p_poste_bot, p_poste_top, radio_poste_apoyo, segmentos=16)
    # Añadir domo semiesférico superior (cushion / tope amortiguador)
    n_anillo = 16
    n_elev = 6
    offset_cushion = len(v_poste)
    top_center = Vector(p_poste_top)
    for ei in range(1, n_elev):
        theta_e = (math.pi / 2.0) * (ei / n_elev)
        r_ring = radio_poste_apoyo * math.cos(theta_e)
        z_ring = radio_poste_apoyo * math.sin(theta_e)
        for si in range(n_anillo):
            phi = 2.0 * math.pi * si / n_anillo
            v_poste.append((
                top_center.x + r_ring * math.cos(phi),
                top_center.y + r_ring * math.sin(phi),
                top_center.z + z_ring
            ))
    # Vértice de la cúspide
    v_poste.append((top_center.x, top_center.y, top_center.z + radio_poste_apoyo))
    cuspide_idx = len(v_poste) - 1

    # Caras del domo conectadas al anillo superior del cilindro (índices n_anillo .. 2*n_anillo - 1)
    for si in range(n_anillo):
        nsi = (si + 1) % n_anillo
        f_poste.append((n_anillo + si, n_anillo + nsi, offset_cushion + nsi, offset_cushion + si))
    for ei in range(n_elev - 2):
        r1_idx = offset_cushion + ei * n_anillo
        r2_idx = offset_cushion + (ei + 1) * n_anillo
        for si in range(n_anillo):
            nsi = (si + 1) % n_anillo
            f_poste.append((r1_idx + si, r1_idx + nsi, r2_idx + nsi, r2_idx + si))
    # Triángulos finales a la cúspide
    r_ult_idx = offset_cushion + (n_elev - 2) * n_anillo
    for si in range(n_anillo):
        nsi = (si + 1) % n_anillo
        f_poste.append((r_ult_idx + si, r_ult_idx + nsi, cuspide_idx))

    obj_poste = _crear_objeto_malla("Lanzadera_Poste_Apoyo", v_poste, f_poste, mat_acero, col)
    objetos_creados.append(obj_poste)
    vertices_base.extend(v_poste)

    # 6. Patas estabilizadoras (Parte 4, 2 unidades: izquierda y derecha)
    # Salen desde la placa base trasera hacia atrás con ángulo de 45°
    def generar_pata(signo_y, nombre):
        dir_x = -math.cos(ang_pata)
        dir_y = signo_y * math.sin(ang_pata)
        p_inicio = Vector((0.0, signo_y * (W_base_perfil / 2.0 + 0.0200 * s), z_base_viga_bot))
        v_pata_loc = []
        # Marco ortogonal local de la sección transversal de la pata
        u_pata = Vector((dir_x, dir_y, 0.0)).normalized()
        w_pata = Vector((0.0, 0.0, 1.0))
        v_pata = u_pata.cross(w_pata).normalized()

        hw = W_pata / 2.0
        hz = H_pata / 2.0
        # 4 vértices sección
        esquinas = [(-hw, -hz), (hw, -hz), (hw, hz), (-hw, hz)]
        # Sección inicio
        for ex, ez in esquinas:
            pt = p_inicio + v_pata * ex + w_pata * (ez + hz)
            v_pata_loc.append((pt.x, pt.y, pt.z))
        # Sección fin
        p_fin = p_inicio + u_pata * L_pata
        for ex, ez in esquinas:
            pt = p_fin + v_pata * ex + w_pata * (ez + hz)
            v_pata_loc.append((pt.x, pt.y, pt.z))

        f_pata_loc = [
            (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),  # Caras laterales
            (0, 3, 2, 1),  # Tapa inicio
            (4, 5, 6, 7)   # Tapa fin
        ]
        return v_pata_loc, f_pata_loc, p_fin

    v_pi, f_pi, p_fin_izq = generar_pata(1.0, "Lanzadera_Pata_Izquierda")
    obj_pi = _crear_objeto_malla("Lanzadera_Pata_Izquierda", v_pi, f_pi, mat_acero, col)
    objetos_creados.append(obj_pi)
    vertices_base.extend(v_pi)

    v_pd, f_pd, p_fin_der = generar_pata(-1.0, "Lanzadera_Pata_Derecha")
    obj_pd = _crear_objeto_malla("Lanzadera_Pata_Derecha", v_pd, f_pd, mat_acero, col)
    objetos_creados.append(obj_pd)
    vertices_base.extend(v_pd)

    # 7. Pies de apoyo y nivelación (Parte 8 grande y Parte 9 pequeños)
    def generar_pie_nivelador(centro_xy, h_vastago, nombre):
        cx, cy = centro_xy
        # Placa cuadrada en z = [z_suelo_ref, z_suelo_ref + esp_pie_pad]
        v_pad, f_pad = _generar_caja_ejes(
            cx - L_pie_pad / 2.0, cx + L_pie_pad / 2.0,
            cy - L_pie_pad / 2.0, cy + L_pie_pad / 2.0,
            z_suelo_ref, z_suelo_ref + esp_pie_pad
        )
        # Vástago roscado vertical
        p_vas_bot = (cx, cy, z_suelo_ref + esp_pie_pad)
        p_vas_top = (cx, cy, z_suelo_ref + h_vastago)
        v_vas, f_vas = _generar_cilindro(p_vas_bot, p_vas_top, r_vastago, segmentos=12)

        offset_vas = len(v_pad)
        v_pad.extend(v_vas)
        for face in f_vas:
            f_pad.append([idx + offset_vas for idx in face])
        return v_pad, f_pad

    # Pie Parte 8 (frontal viga)
    v_pie8, f_pie8 = generar_pie_nivelador((L_base_viga - 0.0800 * s, 0.0), h_vastago_p8, "Lanzadera_Pie_Frontal")
    obj_pie8 = _crear_objeto_malla("Lanzadera_Pie_Frontal", v_pie8, f_pie8, mat_acero, col)
    objetos_creados.append(obj_pie8)
    vertices_base.extend(v_pie8)

    # Pies Parte 9 (pata izquierda y pata derecha)
    v_pie9_i, f_pie9_i = generar_pie_nivelador((p_fin_izq.x, p_fin_izq.y), h_vastago_p9, "Lanzadera_Pie_Pata_Izq")
    obj_pie9_i = _crear_objeto_malla("Lanzadera_Pie_Pata_Izq", v_pie9_i, f_pie9_i, mat_acero, col)
    objetos_creados.append(obj_pie9_i)
    vertices_base.extend(v_pie9_i)

    v_pie9_d, f_pie9_d = generar_pie_nivelador((p_fin_der.x, p_fin_der.y), h_vastago_p9, "Lanzadera_Pie_Pata_Der")
    obj_pie9_d = _crear_objeto_malla("Lanzadera_Pie_Pata_Der", v_pie9_d, f_pie9_d, mat_acero, col)
    objetos_creados.append(obj_pie9_d)
    vertices_base.extend(v_pie9_d)

    # 8. Protector / Deflector de llama (Parte 3)
    # Lámina en V invertida con muescas, centrada en zona de escape
    x_def_centro = x_pivote_local
    x_def_min = x_def_centro - L_deflector / 2.0
    x_def_max = x_def_centro + L_deflector / 2.0
    y_def_mitad = W_deflector / 2.0
    z_cresta = z_base_viga_bot + H_base_perfil + 0.0400 * s
    z_alero = z_cresta - h_cresta_deflector
    esp_def = 0.0030 * s

    # Malla de placa inclinada en V (dos alas: izquierda y derecha)
    v_def = [
        # Ala izquierda (cara superior e inferior)
        (x_def_min, 0.0, z_cresta), (x_def_max, 0.0, z_cresta),
        (x_def_max, y_def_mitad, z_alero), (x_def_min, y_def_mitad, z_alero),
        (x_def_min, 0.0, z_cresta - esp_def), (x_def_max, 0.0, z_cresta - esp_def),
        (x_def_max, y_def_mitad, z_alero - esp_def), (x_def_min, y_def_mitad, z_alero - esp_def),
        # Ala derecha (cara superior e inferior)
        (x_def_max, -y_def_mitad, z_alero), (x_def_min, -y_def_mitad, z_alero),
        (x_def_max, -y_def_mitad, z_alero - esp_def), (x_def_min, -y_def_mitad, z_alero - esp_def)
    ]
    f_def = [
        # Ala izquierda
        (0, 1, 2, 3), (7, 6, 5, 4), (0, 3, 7, 4), (1, 5, 6, 2), (2, 6, 7, 3),
        # Ala derecha
        (1, 0, 9, 8), (4, 5, 10, 11), (0, 1, 5, 4), (0, 4, 11, 9), (1, 8, 10, 5), (8, 9, 11, 10)
    ]
    obj_def = _crear_objeto_malla("Lanzadera_Deflector", v_def, f_def, mat_acero, col)
    objetos_creados.append(obj_def)
    vertices_base.extend(v_def)

    # =========================================================================
    # C. CINEMÁTICA Y CONSTRUCCIÓN DEL MÁSTIL, RIELES Y COHETE
    # =========================================================================

    # Vector unitario del riel y mástil según elevacion_deg hacia +X
    theta = math.radians(elevacion_deg)
    u_riel = Vector((math.cos(theta), 0.0, math.sin(theta))).normalized()
    v_lat = Vector((0.0, 1.0, 0.0))  # Lateral horizontal Y
    w_norm = Vector((-math.sin(theta), 0.0, math.cos(theta))).normalized()  # Normal superior/frontal

    # Centro del perno pivote en el mundo
    p_pivote = Vector((x_pivote_local, 0.0, z_base_viga_bot + h_pivote_eje))

    # 1. Brazo de Guía / Mástil (Parte 2)
    # Extendido a lo largo de u_riel desde el pivote
    s_arm_min = -dist_pivote_brazo
    s_arm_max = L_brazo_guia - dist_pivote_brazo
    hw_arm = W_brazo_guia / 2.0
    hz_arm = H_brazo_guia / 2.0

    v_brazo = []
    # 8 vértices del prisma del mástil
    esquinas_arm = [
        (-hw_arm, -hz_arm), (hw_arm, -hz_arm),
        (hw_arm, hz_arm), (-hw_arm, hz_arm)
    ]
    # Sección inferior s_arm_min
    p_base_arm = p_pivote + u_riel * s_arm_min
    for ey, ew in esquinas_arm:
        pt = p_base_arm + v_lat * ey + w_norm * ew
        v_brazo.append((pt.x, pt.y, pt.z))
    # Sección superior s_arm_max
    p_top_arm = p_pivote + u_riel * s_arm_max
    for ey, ew in esquinas_arm:
        pt = p_top_arm + v_lat * ey + w_norm * ew
        v_brazo.append((pt.x, pt.y, pt.z))

    f_brazo = [
        (0, 3, 2, 1), (4, 5, 6, 7),  # Tapas inf y sup
        (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)  # Caras laterales
    ]
    obj_brazo = _crear_objeto_malla("Lanzadera_Brazo_Guia", v_brazo, f_brazo, mat_acero, col)
    objetos_creados.append(obj_brazo)
    vertices_todos.extend(v_brazo)

    # 2. Soportes separadores del riel (Cartelas de fijación del riel al mástil)
    # Espaciadas a lo largo del mástil para fijar la extrusión T-slot
    dist_standoff = 0.0254 * s  # Standoff de 1" entre mástil y riel
    w_standoff_bot = hz_arm
    w_standoff_top = hz_arm + dist_standoff
    v_soportes = []
    f_soportes = []
    estaciones_soporte = [0.20 * s, 0.70 * s, 1.30 * s, 1.90 * s, 2.35 * s]
    for s_pos in estaciones_soporte:
        p_sop = p_pivote + u_riel * s_pos
        l_sop = 0.0400 * s
        w_sop = 0.0350 * s
        offset_s = len(v_soportes)
        pts_sop = [
            p_sop - u_riel * (l_sop / 2.0) - v_lat * (w_sop / 2.0) + w_norm * w_standoff_bot,
            p_sop + u_riel * (l_sop / 2.0) - v_lat * (w_sop / 2.0) + w_norm * w_standoff_bot,
            p_sop + u_riel * (l_sop / 2.0) + v_lat * (w_sop / 2.0) + w_norm * w_standoff_bot,
            p_sop - u_riel * (l_sop / 2.0) + v_lat * (w_sop / 2.0) + w_norm * w_standoff_bot,
            p_sop - u_riel * (l_sop / 2.0) - v_lat * (w_sop / 2.0) + w_norm * w_standoff_top,
            p_sop + u_riel * (l_sop / 2.0) - v_lat * (w_sop / 2.0) + w_norm * w_standoff_top,
            p_sop + u_riel * (l_sop / 2.0) + v_lat * (w_sop / 2.0) + w_norm * w_standoff_top,
            p_sop - u_riel * (l_sop / 2.0) + v_lat * (w_sop / 2.0) + w_norm * w_standoff_top
        ]
        for pt in pts_sop:
            v_soportes.append((pt.x, pt.y, pt.z))
        for fc in [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]:
            f_soportes.append([offset_s + idx for idx in fc])

    obj_soportes = _crear_objeto_malla("Lanzadera_Soportes_Guia", v_soportes, f_soportes, mat_acero, col)
    objetos_creados.append(obj_soportes)
    vertices_todos.extend(v_soportes)

    # 3. Rieles T-slot (Parte 5 Guía inferior y Parte 7 Guía superior)
    # Centrados lateralmente sobre la cara frontal del mástil
    # Cota w del centro del perfil T-slot
    w_centro_riel = w_standoff_top + ancho_t_slot / 2.0
    s_riel_inf_ini = 0.0200 * s
    s_riel_inf_fin = s_riel_inf_ini + L_riel_inf
    s_riel_sup_ini = s_riel_inf_fin
    s_riel_sup_ini + L_riel_sup

    p_ini_inf = p_pivote + u_riel * s_riel_inf_ini + w_norm * w_centro_riel
    v_r_inf, f_r_inf = _extruir_riel_t_slot(p_ini_inf, u_riel, v_lat, w_norm, L_riel_inf, ancho_t_slot)
    obj_r_inf = _crear_objeto_malla("Lanzadera_Guia_Inferior", v_r_inf, f_r_inf, mat_inox, col)
    objetos_creados.append(obj_r_inf)
    vertices_todos.extend(v_r_inf)

    p_ini_sup = p_pivote + u_riel * s_riel_sup_ini + w_norm * w_centro_riel
    v_r_sup, f_r_sup = _extruir_riel_t_slot(p_ini_sup, u_riel, v_lat, w_norm, L_riel_sup, ancho_t_slot)
    obj_r_sup = _crear_objeto_malla("Lanzadera_Guia_Superior", v_r_sup, f_r_sup, mat_inox, col)
    objetos_creados.append(obj_r_sup)
    vertices_todos.extend(v_r_sup)

    # 4. Platinas de Unión de Guías (Parte 6, 2 platinas laterales en la junta s_riel_inf_fin)
    s_union_ini = s_riel_inf_fin - L_union_guias / 2.0
    s_union_fin = s_riel_inf_fin + L_union_guias / 2.0
    v_uniones = []
    f_uniones = []
    for lado_u in (-1, 1):
        y_u_int = lado_u * (ancho_t_slot / 2.0)
        y_u_ext = y_u_int + lado_u * esp_union_guias
        offset_u = len(v_uniones)
        p_u_ini = p_pivote + u_riel * s_union_ini + w_norm * w_centro_riel
        p_u_fin = p_pivote + u_riel * s_union_fin + w_norm * w_centro_riel
        hw_u = W_union_guias / 2.0
        pts_u = [
            p_u_ini + v_lat * y_u_int - w_norm * hw_u, p_u_fin + v_lat * y_u_int - w_norm * hw_u,
            p_u_fin + v_lat * y_u_int + w_norm * hw_u, p_u_ini + v_lat * y_u_int + w_norm * hw_u,
            p_u_ini + v_lat * y_u_ext - w_norm * hw_u, p_u_fin + v_lat * y_u_ext - w_norm * hw_u,
            p_u_fin + v_lat * y_u_ext + w_norm * hw_u, p_u_ini + v_lat * y_u_ext + w_norm * hw_u
        ]
        for pt in pts_u:
            v_uniones.append((pt.x, pt.y, pt.z))
        for fc in [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]:
            f_uniones.append([offset_u + idx for idx in fc])

    obj_uniones = _crear_objeto_malla("Lanzadera_Uniones_Guia", v_uniones, f_uniones, mat_inox, col)
    objetos_creados.append(obj_uniones)
    vertices_todos.extend(v_uniones)

    # 5. Cohete (Cuerpo, Ojiva, 4 Aletas y Botones de Guía)
    # Requisitos del contrato:
    #   - Tubo de cuerpo blanco d = 0.05 m, L = 0.70 m.
    #   - Ojiva roja d = 0.05 m, L = 0.12 m.
    #   - Cuatro aletas rojas.
    #   - Fondo alineado con el extremo inferior del riel guía (s = s_riel_inf_ini).
    s_cohete_bot = s_riel_inf_ini
    s_cohete_cuerpo_top = s_cohete_bot + L_cohete_cuerpo
    s_cohete_cuerpo_top + L_cohete_ojiva

    # Posición radial del centro del cohete: sobre la cara frontal del riel
    # Cara frontal del riel: w = w_centro_riel + ancho_t_slot / 2.0
    # Despeje de botón de guía: ~5 mm
    despeje_riel_cohete = 0.0050 * s
    w_eje_cohete = w_centro_riel + (ancho_t_slot / 2.0) + despeje_riel_cohete + r_cohete

    # a) Cuerpo del cohete
    p_cohete_bot = p_pivote + u_riel * s_cohete_bot + w_norm * w_eje_cohete
    p_cohete_cuerpo_top = p_pivote + u_riel * s_cohete_cuerpo_top + w_norm * w_eje_cohete
    v_cuerpo_c, f_cuerpo_c = _generar_cilindro(p_cohete_bot, p_cohete_cuerpo_top, r_cohete, segmentos=24)
    obj_cuerpo_cohete = _crear_objeto_malla("Cohete_Cuerpo", v_cuerpo_c, f_cuerpo_c, mat_cohete, col)
    objetos_creados.append(obj_cuerpo_cohete)
    vertices_todos.extend(v_cuerpo_c)

    # b) Ojiva tangente aerodinámica
    # Radio de curvatura de ojiva tangente: rho = (L^2 + R^2) / (2 * R)
    rho_ojiva = (L_cohete_ojiva**2 + r_cohete**2) / (2.0 * r_cohete)
    n_anillos_oj = 12
    n_radial_oj = 24
    v_ojiva = []
    f_ojiva = []
    # Generar anillos a lo largo de s desde base (0) hasta punta (L_cohete_ojiva)
    for k in range(n_anillos_oj):
        s_rel = (k / n_anillos_oj) * L_cohete_ojiva
        # Perfil de ojiva tangente con derivada continua en la base: y(x) = sqrt(rho^2 - x^2) + R - rho
        val_rad = math.sqrt(max(0.0, rho_ojiva**2 - s_rel**2)) + r_cohete - rho_ojiva
        p_est = p_cohete_cuerpo_top + u_riel * s_rel
        for ri in range(n_radial_oj):
            phi = 2.0 * math.pi * ri / n_radial_oj
            pt = p_est + v_lat * (val_rad * math.cos(phi)) + w_norm * (val_rad * math.sin(phi))
            v_ojiva.append((pt.x, pt.y, pt.z))

    # Vértice de la punta
    p_punta = p_cohete_cuerpo_top + u_riel * L_cohete_ojiva
    v_ojiva.append((p_punta.x, p_punta.y, p_punta.z))
    idx_punta = len(v_ojiva) - 1

    # Caras laterales de la ojiva
    for k in range(n_anillos_oj - 1):
        idx_k = k * n_radial_oj
        idx_next = (k + 1) * n_radial_oj
        for ri in range(n_radial_oj):
            nri = (ri + 1) % n_radial_oj
            f_ojiva.append((idx_k + ri, idx_k + nri, idx_next + nri, idx_next + ri))

    # Tapa de triángulos que convergen en la punta
    idx_ult_anillo = (n_anillos_oj - 1) * n_radial_oj
    for ri in range(n_radial_oj):
        nri = (ri + 1) % n_radial_oj
        f_ojiva.append((idx_ult_anillo + ri, idx_ult_anillo + nri, idx_punta))

    # Base de la ojiva
    f_ojiva.append([ri for ri in reversed(range(n_radial_oj))])

    obj_ojiva = _crear_objeto_malla("Cohete_Ojiva", v_ojiva, f_ojiva, mat_rojo, col)
    objetos_creados.append(obj_ojiva)
    vertices_todos.extend(v_ojiva)

    # c) Cuatro aletas rojas
    # Configuradas en 'X' (rotadas 45°, 135°, 225°, 315° respecto al plano del riel)
    # Esto asegura que ninguna aleta choque mecánicamente con el riel guía.
    v_aletas = []
    f_aletas = []
    s_aleta_base = s_cohete_bot + 0.0200 * s
    angulos_aletas = [math.radians(45.0 + 90.0 * i) for i in range(4)]
    for ang_a in angulos_aletas:
        dir_rad = (v_lat * math.cos(ang_a) + w_norm * math.sin(ang_a)).normalized()
        dir_esp = (dir_rad.cross(u_riel)).normalized()
        offset_al = len(v_aletas)

        # 4 vértices del perfil de aleta trapezoidal (clipped delta)
        # 1: Raíz delantera, 2: Punta delantera, 3: Punta trasera, 4: Raíz trasera
        p1 = p_pivote + u_riel * (s_aleta_base + cuerda_raiz_aleta) + w_norm * w_eje_cohete + dir_rad * r_cohete
        p2 = p_pivote + u_riel * (s_aleta_base + cuerda_punta_aleta) + w_norm * w_eje_cohete + dir_rad * (r_cohete + semi_span_aleta)
        p3 = p_pivote + u_riel * s_aleta_base + w_norm * w_eje_cohete + dir_rad * (r_cohete + semi_span_aleta)
        p4 = p_pivote + u_riel * s_aleta_base + w_norm * w_eje_cohete + dir_rad * r_cohete

        pts_plano = [p1, p2, p3, p4]
        for pt in pts_plano:
            pt_a = pt - dir_esp * (esp_aleta / 2.0)
            v_aletas.append((pt_a.x, pt_a.y, pt_a.z))
        for pt in pts_plano:
            pt_b = pt + dir_esp * (esp_aleta / 2.0)
            v_aletas.append((pt_b.x, pt_b.y, pt_b.z))

        # Caras de la aleta extruida (8 vértices)
        f_aletas.append((offset_al + 0, offset_al + 1, offset_al + 2, offset_al + 3))
        f_aletas.append((offset_al + 7, offset_al + 6, offset_al + 5, offset_al + 4))
        for i_e in range(4):
            ni_e = (i_e + 1) % 4
            f_aletas.append((offset_al + i_e, offset_al + 4 + i_e, offset_al + 4 + ni_e, offset_al + ni_e))

    obj_aletas = _crear_objeto_malla("Cohete_Aletas", v_aletas, f_aletas, mat_rojo, col)
    objetos_creados.append(obj_aletas)
    vertices_todos.extend(v_aletas)

    # d) Botones / Patines guía del cohete (Rail buttons)
    # Dos cilindros que engarzan en la ranura T-slot del riel
    v_botones = []
    f_botones = []
    s_botones = [s_cohete_bot + 0.0500 * s, s_cohete_bot + 0.6500 * s]
    for sb in s_botones:
        p_cuerpo_b = p_pivote + u_riel * sb + w_norm * (w_eje_cohete - r_cohete)
        p_riel_slot = p_pivote + u_riel * sb + w_norm * (w_centro_riel + ancho_t_slot / 2.0 - 0.0030 * s)
        v_b, f_b = _generar_cilindro(p_cuerpo_b, p_riel_slot, 0.0040 * s, segmentos=12)
        offset_b = len(v_botones)
        v_botones.extend(v_b)
        for fc in f_b:
            f_botones.append([offset_b + idx for idx in fc])

    obj_botones = _crear_objeto_malla("Cohete_Botones_Guia", v_botones, f_botones, mat_acero, col)
    objetos_creados.append(obj_botones)
    vertices_todos.extend(v_botones)

    # =========================================================================
    # D. CENTRADO EN (X=0, Y=0), ASENTAMIENTO EN Z=Z0 Y CÁLCULO DE HUELLA
    # =========================================================================
    # Todo objeto creado pertenece a la base o al conjunto general
    todos_los_objetos = objetos_creados

    # 1. Encontrar caja delimitadora de la BASE (piezas en contacto y bastidor inferior)
    min_x_b = min(v[0] for v in vertices_base)
    max_x_b = max(v[0] for v in vertices_base)
    min_y_b = min(v[1] for v in vertices_base)
    max_y_b = max(v[1] for v in vertices_base)
    min_z_b = min(v[2] for v in vertices_base)

    # Centro XY de la huella del bastidor de la base
    centro_base_x = (min_x_b + max_x_b) / 2.0
    centro_base_y = (min_y_b + max_y_b) / 2.0

    # Desplazamiento requerido para cumplir el contrato:
    # "The launcher base frame sits with its bottom face at world z = z0, centered on x = 0, y = 0"
    delta_x = -centro_base_x
    delta_y = -centro_base_y
    delta_z = z0 - min_z_b
    vector_traslacion = Vector((delta_x, delta_y, delta_z))

    # Aplicar la traslación directamente a las mallas de todos los objetos creados
    for obj in todos_los_objetos:
        mesh = obj.data
        for v in mesh.vertices:
            v.co += vector_traslacion
        mesh.update()

    # 2. Calcular huella máxima y altura total exacta tras la traslación
    # Huella de la base: distancia euclidiana máxima en el plano XY desde (0, 0)
    huella_radio = 0.0
    for v_orig in vertices_base:
        x_nuevo = v_orig[0] + delta_x
        y_nuevo = v_orig[1] + delta_y
        dist_xy = math.hypot(x_nuevo, y_nuevo)
        huella_radio = max(huella_radio, dist_xy)

    # Altura total: coordenada z máxima de toda la estructura menos z0
    z_max_total = -1e9
    for v_orig in (vertices_base + vertices_todos):
        z_nuevo = v_orig[2] + delta_z
        z_max_total = max(z_max_total, z_nuevo)
    altura_total = z_max_total - z0

    # 3. Escala uniforme respecto de (0, 0, z0). La huella se midió arriba a escala real 1:1, así que
    #    con diametro_objetivo el factor sale de la geometría construida, no de una constante.
    if diametro_objetivo is not None and huella_radio > 0.0:
        escala_aplicada = float(diametro_objetivo) / (2.0 * huella_radio)
        if escala != 1.0:
            print(f"[lanzadera] diametro_objetivo = {diametro_objetivo} m prevalece sobre escala = {escala}")
    else:
        escala_aplicada = float(escala)
    if abs(escala_aplicada - 1.0) > 1e-9:
        for obj in todos_los_objetos:
            mesh = obj.data
            for v in mesh.vertices:
                v.co = Vector((v.co.x * escala_aplicada, v.co.y * escala_aplicada,
                               z0 + (v.co.z - z0) * escala_aplicada))
            mesh.update()
    print(f"[lanzadera] huella real 1:1 = {huella_radio:.3f} m de radio; escala aplicada = {escala_aplicada:.4f}")
    huella_radio *= escala_aplicada
    altura_total *= escala_aplicada

    nombres_objetos = [obj.name for obj in todos_los_objetos]

    return {
        'altura_total': round(float(altura_total), 4),
        'huella_radio': round(float(huella_radio), 4),
        'escala_aplicada': round(float(escala_aplicada), 5),
        'objetos': nombres_objetos
    }


# =============================================================================
# BLOQUE DE EJECUCIÓN DIRECTA
# =============================================================================

if __name__ == '__main__':
    resultado = build()
    print("=================================================================")
    print("CONSTRUCCIÓN DE LANZADERA DE COHETES COMPLETADA CON ÉXITO")
    print(f"Altura total  : {resultado['altura_total']} m")
    print(f"Radio huella  : {resultado['huella_radio']} m")
    print(f"Objetos ({len(resultado['objetos'])}): {resultado['objetos']}")
    print("=================================================================")
