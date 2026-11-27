# -*- coding: utf-8 -*-
import sys, os, re
from PIL import Image
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
sys.path.insert(0, os.path.dirname(__file__))
from contenido import DIAPOS

REPO = r"C:\Users\Lenovo Yoga\Desktop\SII 2026\LAB-DE-CONTROL-GR5"
FIG = REPO + r"\DOCS\AVANCES\AVANCE 3\figuras"
REN = REPO + r"\.claude\worktrees\feature+render-marlup\RENDER"
TMP = os.path.dirname(os.path.abspath(__file__))
VIDEO = REPO + r"\DOCS\AVANCES\AVANCE 4\simulacion_marlup.mp4"
OUT = REPO + r"\DOCS\PRESENTACION_FINAL\MARLUP_presentacion_final.pptx"

NAVY = RGBColor(0x0B, 0x2E, 0x3C)
TEAL = RGBColor(0x1C, 0x72, 0x93)
ORANGE = RGBColor(0xD9, 0x6C, 0x2C)
GRAY = RGBColor(0x55, 0x60, 0x68)
LIGHT = RGBColor(0xEE, 0xF4, 0xF7)
TINT = RGBColor(0xFC, 0xEB, 0xDF)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
ICE = RGBColor(0xB9, 0xD9, 0xE6)
HEAD = "Cambria"
BODY = "Calibri"

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]
SW, SH = 13.333, 7.5


def bg(slide, color):
    f = slide.background.fill
    f.solid()
    f.fore_color.rgb = color


def text(slide, x, y, w, h, runs, size=16, color=NAVY, bold=False, font=BODY,
         align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, space_after=4, name=None):
    """runs: str | list de párrafos; cada párrafo str o lista de (texto, dict)."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        tb.name = name
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.02)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    tf.vertical_anchor = anchor
    paras = runs if isinstance(runs, list) else [runs]
    for i, p in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = align
        para.space_after = Pt(space_after)
        segs = p if isinstance(p, list) else [(p, {})]
        for s, o in segs:
            add_rich(para, s, size=o.get("size", size), bold=o.get("bold", bold),
                     italic=o.get("italic", False), font=o.get("font", font), color=o.get("color", color))
    return tb


TOKEN = re.compile(r"(_\{[^}]*\}|\^\{[^}]*\})")


def add_rich(para, s, size, bold, italic, font, color):
    """Escribe s en el párrafo; _{..} es subíndice y ^{..} superíndice (baseline de PowerPoint)."""
    for part in TOKEN.split(s):
        if not part:
            continue
        base = None
        if part.startswith("_{"):
            part, base = part[2:-1], "-25000"
        elif part.startswith("^{"):
            part, base = part[2:-1], "30000"
        r = para.add_run()
        r.text = part
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.italic = italic
        r.font.name = font
        r.font.color.rgb = color
        if base:
            r.font._element.set("baseline", base)


EQD = os.path.join(TMP, "eq")


def eq(slide, name, x, y, scale=1.9, maxw=None, maxh=None, name_obj=None):
    """Ecuación LaTeX (PNG a 600 dpi). scale 1.0 = 10 pt; 1.9 ≈ 19 pt."""
    path = os.path.join(EQD, name + ".png")
    iw, ih = Image.open(path).size
    w, h = iw / 600 * scale, ih / 600 * scale
    k = 1.0
    if maxw and w > maxw:
        k = min(k, maxw / w)
    if maxh and h * k > maxh:
        k = min(k, maxh / h)
    p = slide.shapes.add_picture(path, Inches(x), Inches(y), Inches(w * k), Inches(h * k))
    p.name = name_obj or ("Ecuación " + name)
    return p


def title(slide, t):
    text(slide, 0.6, 0.38, 12.1, 0.8, t, size=32, bold=True, font=HEAD, color=NAVY,
         anchor=MSO_ANCHOR.MIDDLE, name="Título")


def footer(slide, n, dark=False):
    c = ICE if dark else GRAY
    dot = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(0.6), Inches(7.06), Inches(0.13), Inches(0.13))
    dot.fill.solid(); dot.fill.fore_color.rgb = ORANGE; dot.line.fill.background()
    text(slide, 0.82, 6.98, 8, 0.3, "MARLUP · Grupo 6 · EL5409 Laboratorio de Control Automático",
         size=10, color=c)
    text(slide, 11.7, 6.98, 1.03, 0.3, str(n), size=10, color=c, align=PP_ALIGN.RIGHT)


def pic(slide, path, x, y, w=None, h=None, name=None):
    iw, ih = Image.open(path).size
    if w and h:
        # encajar dentro de la caja manteniendo proporción, centrado
        s = min(w / iw, h / ih)
        ww, hh = iw * s, ih * s
        x, y = x + (w - ww) / 2, y + (h - hh) / 2
        w, h = ww, hh
    elif w:
        h = w * ih / iw
    else:
        w = h * iw / ih
    p = slide.shapes.add_picture(path, Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        p.name = name
    return p


def pic_fill(slide, path, x, y, w, h):
    """Imagen que llena la caja recortando (como object-fit: cover)."""
    iw, ih = Image.open(path).size
    p = slide.shapes.add_picture(path, Inches(x), Inches(y), Inches(w), Inches(h))
    r_img, r_box = iw / ih, w / h
    if r_img > r_box:
        c = (1 - r_box / r_img) / 2
        p.crop_left = p.crop_right = c
    else:
        c = (1 - r_img / r_box) / 2
        p.crop_top = p.crop_bottom = c
    return p


def card(slide, x, y, w, h, color=LIGHT):
    s = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    s.adjustments[0] = 0.06
    s.fill.solid(); s.fill.fore_color.rgb = color
    s.line.fill.background()
    s.shadow.inherit = False
    return s


def stat(slide, x, y, w, big, label, size=40, color=TEAL, lsize=13):
    text(slide, x, y, w, 0.75, big, size=size, bold=True, color=color, font=HEAD)
    text(slide, x, y + size / 72 * 1.25, w, 0.6, label, size=lsize, color=GRAY)


def table(slide, x, y, w, rows, colw, size=13, rowh=0.38, head_color=NAVY, bold_first_col=False,
          zebra=True):
    nr, nc = len(rows), len(rows[0])
    gt = slide.shapes.add_table(nr, nc, Inches(x), Inches(y), Inches(w), Inches(rowh * nr))
    t = gt.table
    for j, cw in enumerate(colw):
        t.columns[j].width = Inches(cw)
    for i, row in enumerate(rows):
        t.rows[i].height = Inches(rowh)
        for j, val in enumerate(row):
            c = t.cell(i, j)
            c.margin_left = c.margin_right = Inches(0.08)
            c.margin_top = c.margin_bottom = Inches(0.03)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = c.text_frame
            tf.word_wrap = True
            tf.paragraphs[0].text = ""
            c.fill.solid()
            if i == 0:
                c.fill.fore_color.rgb = head_color
                add_rich(tf.paragraphs[0], val, size, True, False, BODY, WHITE)
            else:
                c.fill.fore_color.rgb = LIGHT if (zebra and i % 2 == 0) else WHITE
                add_rich(tf.paragraphs[0], val, size, bold_first_col and j == 0, False, BODY, NAVY)
            if j >= 1 and i >= 0:
                tf.paragraphs[0].alignment = PP_ALIGN.LEFT
    return t


def notes(slide, i):
    t, quien, seg, guion = DIAPOS[i]
    ini = sum(d[2] for d in DIAPOS[:i])
    fin = ini + seg
    slide.notes_slide.notes_text_frame.text = (
        f"Habla: {quien} · {ini // 60}:{ini % 60:02d} – {fin // 60}:{fin % 60:02d} ({seg} s)\n\n{guion}")


slides = []


def new(dark=False):
    s = prs.slides.add_slide(BLANK)
    bg(s, NAVY if dark else WHITE)
    slides.append(s)
    return s


# 1 · Portada -----------------------------------------------------------------
s = new(dark=True)
pic_fill(s, REN + r"\marlup_15g_cam1.png", 6.2, 0, SW - 6.2, SH)
text(s, 0.7, 1.55, 5.4, 1.0, "MARLUP", size=60, bold=True, color=WHITE, font=HEAD)
text(s, 0.7, 2.65, 5.3, 1.2, "Validación final del sistema de control", size=28, color=ICE, font=HEAD)
text(s, 0.7, 4.05, 5.3, 1.2, ["Aarón Salas Alvarado", "Mónica Solís Murillo", "Eduardo Valle Arriola"],
     size=18, color=WHITE, space_after=2)
text(s, 0.7, 5.35, 5.3, 1.3, ["EL5409 Laboratorio de Control Automático · Grupo 6",
                              "Prof. Adolfo Chaves Jiménez",
                              "Instituto Tecnológico de Costa Rica · 27 de noviembre de 2026"],
     size=13, color=ICE, space_after=2)

# 2 · Problema y objetivo -------------------------------------------------------
s = new()
title(s, "Problema y objetivo")
card(s, 0.6, 1.45, 6.3, 2.35)
stat(s, 0.95, 1.7, 2.6, "2,87°", "pitch máximo de la base\nHs = 2 m, T_{p} = 10 s", size=48, color=ORANGE)
text(s, 3.35, 1.9, 0.7, 0.8, "→", size=44, color=GRAY, bold=True)
stat(s, 4.15, 1.7, 2.6, "≤ 1°", "inclinación de la mesa\nen roll y pitch", size=48, color=TEAL)
text(s, 0.6, 4.15, 6.3, 2.6, [
    [("Mesa horizontal ", {"bold": True}), ("para lanzar cohetes desde un flotador en el mar", {})],
    [("Controlador en un MCU real: ", {"bold": True}), ("tres PI en el ATmega328P (Arduino UNO)", {})],
    [("Prototipo = PiL de 3 pistones: ", {"bold": True}),
     ("aceptado por el profesor, planta hidráulica muy no lineal", {})],
], size=18, space_after=14)
pic_fill(s, REN + r"\marlup_cam2.png", 7.3, 1.45, 5.43, 5.3)

# 3 · La planta -----------------------------------------------------------------
s = new()
title(s, "La planta: flotador, tres cilindros, mesa y lanzadera")
pic_fill(s, REN + r"\marlup_cam1.png", 0.6, 1.4, 7.9, 4.9)
items = [("1", "Flotador hexagonal", "3 m entre vértices; sigue la pendiente de la ola"),
         ("2", "Tres cilindros hidráulicos", "Rexroth CDH1 Ø40/28 mm, válvula proporcional 4/3, 160 bar"),
         ("3", "Mesa Ø 1,30 m", "a Z_{0} = 1,377 m sobre la base; se controla roll y pitch"),
         ("4", "Lanzadera de cohetes", "GIA-UCR, equipo CRATER")]
yy = 1.45
for n, h, d in items:
    c = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(8.85), Inches(yy + 0.05), Inches(0.42), Inches(0.42))
    c.fill.solid(); c.fill.fore_color.rgb = ORANGE; c.line.fill.background()
    c.text_frame.text = n
    p = c.text_frame.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    p.runs[0].font.size = Pt(14); p.runs[0].font.bold = True; p.runs[0].font.color.rgb = WHITE
    c.text_frame.margin_left = c.text_frame.margin_right = 0
    text(s, 9.4, yy, 3.4, 0.4, h, size=17, bold=True)
    text(s, 9.4, yy + 0.4, 3.4, 0.7, d, size=13, color=GRAY)
    yy += 1.2
text(s, 0.6, 6.38, 12.1, 0.5,
     "Render con las piezas del CAD. Lanzadera facilitada por el Grupo de Ingeniería Aeroespacial (GIA), "
     "Escuela de Ingeniería Mecánica, Universidad de Costa Rica (equipo CRATER); planos de M. Alfaro Benavides, 2015.",
     size=10, color=GRAY)

# 4 · Oleaje --------------------------------------------------------------------
s = new()
title(s, "Perturbación: oleaje de Pierson–Moskowitz")
pic(s, FIG + r"\espectro_pm.png", 0.6, 1.35, w=12.1, h=4.3)
eq(s, "pm", 0.6, 5.72, scale=1.75, maxw=4.0)
text(s, 0.6, 6.42, 4.1, 0.45, "H_{s} = 2 m, T_{p} = 10 s, f_{p} = 1/T_{p}; 100 frecuencias × 50 direcciones",
     size=11, color=GRAY)
stat(s, 4.95, 5.65, 3.6, "2,87° / 0,95°", "pitch / roll de la base: pendiente de la ola", size=24)
stat(s, 8.9, 5.65, 3.8, "5° · 10° · 15°", "casos de estrés con T_{p} = 12 s", size=24, color=ORANGE)

# 5 · Arquitectura B ----------------------------------------------------------------
s = new()
title(s, "Arquitectura B: prealimentación pura")
pic(s, TMP + r"\cascada-1.png", 0.9, 1.3, w=11.5, h=4.45)
chips = [("IMU en la base", "la cinemática ordena la rotación inversa R_{b}^{T}"),
         ("3 PI de posición", "uno por cilindro, en el Arduino, T_{s} = 10 ms"),
         ("Sin medir la mesa", "lo que queda es el atraso de los cilindros")]
for k, (h, d) in enumerate(chips):
    x = 0.6 + k * 4.1
    card(s, x, 5.85, 3.85, 0.95)
    text(s, x + 0.2, 5.92, 3.5, 0.4, h, size=16, bold=True, color=TEAL)
    text(s, x + 0.2, 6.3, 3.5, 0.45, d, size=13, color=GRAY)

# 6 · Cinemática inversa ------------------------------------------------------------
s = new()
title(s, "Cinemática inversa")
pic(s, FIG + r"\cinematica.png", 0.5, 1.4, w=8.3, name="Figura 3 Modelo cinemático")
text(s, 0.6, 5.42, 8.2, 0.6, "Modelo cinemático (Fig. 3 del informe): (a) marcos de la base {0} y de la mesa {P} "
     "en la pose nominal; (b) construcción de la pata 1.", size=11, color=GRAY)
card(s, 9.1, 1.45, 3.65, 2.15)
eq(s, "ik", 9.3, 1.62, scale=1.9, maxw=3.3)
eq(s, "xref", 9.3, 2.12, scale=1.9, maxw=3.3)
text(s, 9.3, 2.65, 3.3, 0.9, ["R_{B} = 0,761 m · R_{T} = 0,143 m",
                              "Z_{0} = 1,377 m · ℓ_{0} = 1,509 m · x_{0} = 0,23 m"],
     size=13, color=GRAY, space_after=4)
card(s, 9.1, 3.8, 3.65, 2.95, color=TINT)
text(s, 9.3, 3.9, 3.3, 0.7, "Corrección del 16 nov", size=16, bold=True, color=ORANGE)
text(s, 9.3, 4.3, 3.3, 0.9, "La mesa gira sobre el centro de la base, no sobre el suyo",
     size=13, color=NAVY)
eq(s, "gcorr", 9.3, 4.92, scale=1.85, maxw=3.3)
eq(s, "fix", 9.3, 5.65, scale=1.75, maxw=3.3)
text(s, 9.3, 6.1, 3.3, 0.6, "g medido: 1,007 (roll) y 1,003 (pitch)", size=12, color=GRAY)

# 7 · Actuador ----------------------------------------------------------------------
s = new()
title(s, "Modelo del actuador")
pic(s, FIG + r"\fig1_esquema_hidraulico.png", 0.6, 1.35, w=6.3, h=5.4)
card(s, 7.3, 1.45, 5.45, 1.75)
text(s, 7.5, 1.55, 5.1, 0.4, "Función de transferencia identificada", size=14, color=GRAY)
eq(s, "Gs", 7.55, 2.0, scale=2.4, maxw=5.0, maxh=1.05)
text(s, 7.3, 3.5, 5.45, 3.2, [
    [("Escalones en la válvula ", {"bold": True}), ("(±0,02 … ±0,1) sobre el modelo no lineal en x_{0} = 0,23 m", {})],
    [("0,636 m/s: ", {"bold": True}), ("promedio de extender (0,740) y retraer (0,532)", {})],
    [("Retardo: ", {"bold": True}), ("8,8 ms;  constante de tiempo τ = 8,5 ms", {})],
    [("Simscape: ", {"bold": True}), ("orificio de la válvula, compresibilidad del aceite, 20 kg con fricción viscosa", {})],
], size=16, space_after=12)

# 8 · Diseño del PI ------------------------------------------------------------------
s = new()
title(s, "Diseño del PI de posición")
eq(s, "C", 0.6, 1.45, scale=2.3, maxw=6.1)
stat(s, 0.6, 2.25, 3.0, "7,2 %", "sobreimpulso (10 mm)")
stat(s, 3.7, 2.25, 3.0, "0,20 s", "establecimiento (2 %)")
stat(s, 0.6, 3.5, 3.0, "14,1 dB", "margen de ganancia")
stat(s, 3.7, 3.5, 3.0, "67,9°", "margen de fase")
card(s, 0.6, 4.78, 6.1, 1.97)
text(s, 0.8, 4.86, 5.8, 0.4, [[("Requisitos: ", {"bold": True}),
                              ("M_{p} ≤ 10 %, t_{s} ≤ 2 s, |e_{ss}| < 2,3 mm, MG ≥ 10 dB, MF ≥ 60°", {})]],
     size=14)
eq(s, "tustin", 0.8, 5.4, scale=1.6, maxw=4.2)
text(s, 5.2, 5.38, 1.4, 1.2, ["Tustin", "T_{s} = 10 ms", "clamping", "u ∈ [−1, 1]"], size=12, color=GRAY,
     space_after=1)
pic(s, TMP + r"\pi_a.png", 7.0, 1.35, w=5.75, h=5.45)

# 9 · PiL ---------------------------------------------------------------------------
s = new()
title(s, "Prototipo: Processor-in-the-Loop en el ATmega328P")
pic(s, TMP + r"\p8_1_X7.jpg", 0.6, 1.35, h=5.45)
pic(s, FIG + r"\pil_bloques.png", 4.0, 1.45, w=8.75)
text(s, 4.0, 5.0 - 1.45, 8.7, 0.6,
     "Embedded Coder genera ctrl_pi3 (los 3 PI); un bloque Model en modo PIL intercambia datos en lockstep",
     size=13, color=GRAY)
stat(s, 4.0, 4.35, 2.8, "316 µs", "cálculo promedio de los 3 PI")
stat(s, 7.0, 4.35, 2.8, "332 µs", "máximo: 3,3 % de 10 ms")
stat(s, 10.0, 4.35, 2.8, "36 B", "por paso: 3,1 ms a 115 200 baud", color=ORANGE)
text(s, 4.0, 5.95, 8.7, 0.8, [[("PC → MCU: ", {"bold": True}), ("3 referencias y 3 posiciones medidas;  ", {}),
                               ("MCU → PC: ", {"bold": True}), ("3 comandos de válvula (single)", {})]],
     size=14)

# 10 · Seguimiento de consigna -----------------------------------------------------------
s = new()
title(s, "Seguimiento de consigna")
pic(s, TMP + r"\pi_b.png", 0.6, 1.35, w=6.6, h=5.45)
text(s, 7.7, 1.5, 5.0, 0.9, "Escalón de 0 a 0,40 m, PiL con sensor no ideal", size=18, bold=True)
stat(s, 7.7, 2.45, 2.4, "0,75 %", "sobreimpulso")
stat(s, 10.3, 2.45, 2.4, "0,95 s", "establecimiento (2 %)")
stat(s, 7.7, 3.85, 2.4, "0,03 mm", "error en régimen")
stat(s, 10.3, 3.85, 2.4, "0,51", "esfuerzo u RMS")
card(s, 7.7, 5.3, 5.05, 1.0)
text(s, 7.9, 5.37, 4.7, 0.9, "La válvula satura (u = 1), el vástago avanza a su velocidad máxima "
     "y el anti-windup evita que el integrador se cargue.", size=14)

# 11 · No idealidades -----------------------------------------------------------------
s = new()
title(s, "No idealidades del encoder")
table(s, 0.6, 1.6, 7.2, [["No idealidad", "Modelo", "Valor"],
                         ["Linealidad", "sesgo, peor caso", "0,09 mm"],
                         ["Histéresis", "backlash", "0,004 mm"],
                         ["Cuantización", "ADC de 10 bits", "0,44 mm"],
                         ["Ruido", "gaussiano, por cilindro (10 LSB)", "σ = 4,4 mm"]],
      [2.0, 3.5, 1.7], size=16, rowh=0.6, bold_first_col=True)
text(s, 0.6, 4.85, 7.2, 1.0, "Linealidad e histéresis: hoja de datos del CDH1. Ruido: cableado largo junto a "
     "las electroválvulas (la hoja del ATmega328P da 2 LSB típicos).", size=13, color=GRAY)
text(s, 8.4, 1.6, 4.3, 0.5, "Efecto del ruido (H_{s} = 2 m)", size=18, bold=True)
stat(s, 8.4, 2.25, 4.3, "0,35° → 0,58°", "pico de pitch de la mesa", size=36)
stat(s, 8.4, 3.75, 4.3, "0,044 → 0,135", "comando de las válvulas, RMS", size=36, color=ORANGE)
text(s, 8.4, 5.2, 4.3, 0.9, "Sin saturar; el sesgo, igual en los tres cilindros, solo sube la mesa.",
     size=13, color=GRAY)

# 12 · Rechazo de perturbación: video -----------------------------------------------------
s = new()
title(s, "Rechazo de perturbación: oleaje nominal")
vw = 7.4; vh = vw * 514 / 908
mov = s.shapes.add_movie(VIDEO, Inches(0.6), Inches(1.45), Inches(vw), Inches(vh),
                         poster_frame_image=TMP + r"\poster.png", mime_type="video/mp4")
mov.name = "Video simulación MARLUP"
text(s, 0.6, 1.45 + vh + 0.1, vw, 0.5, "Simulación en Simscape Multibody, H_{s} = 2 m, T_{p} = 10 s "
     "(video de 15 s: clic para reproducir)", size=11, color=GRAY)
text(s, 8.4, 1.45, 4.3, 0.4, "Pico de la mesa (30 s)", size=18, bold=True)
stat(s, 8.4, 1.95, 4.3, "2,87° → 0,35°", "pitch: base → mesa (MiL = PiL ideal)", size=34)
stat(s, 8.4, 3.25, 4.3, "1,50° → 0,16°", "roll: base → mesa", size=34)
stat(s, 8.4, 4.55, 4.3, "0,58° / 0,38°", "PiL con encoder ruidoso (pitch / roll)", size=34, color=ORANGE)
card(s, 8.4, 5.85, 4.35, 0.85, color=TINT)
text(s, 8.6, 5.92, 4.0, 0.7, "Requisito ≤ 1°: se cumple; ninguna válvula satura", size=15, bold=True,
     anchor=MSO_ANCHOR.MIDDLE)

# 13 · 15 grados -------------------------------------------------------------------------
s = new()
title(s, "Caso exigente: base inclinada 15°")
pic_fill(s, REN + r"\marlup_15g_cam1.png", 0.6, 1.4, 4.9, 2.76)
text(s, 0.6, 4.2, 4.9, 0.6, "Render en el pico: base a −15° en pitch y −8° en roll; mesa nivelada",
     size=11, color=GRAY)
stat(s, 0.6, 4.75, 4.9, "15° → 1,88°", "pitch de la mesa, PiL no ideal", size=32, color=ORANGE)
stat(s, 0.6, 5.85, 4.9, "8,0° → 1,18°", "roll de la mesa, PiL no ideal", size=32)
pic(s, FIG + r"\pil_nivelacion.png", 5.8, 1.4, w=6.95)
text(s, 5.8, 4.5, 6.9, 0.4, "H_{s} = 15,49 m, T_{p} = 12 s, 30 s; gris: base, azul: mesa", size=11, color=GRAY)
card(s, 5.8, 5.0, 6.95, 1.75)
text(s, 6.0, 5.1, 6.6, 1.6, [
    [("RMS de la inclinación: −19,7 dB ", {"bold": True}), ("(más de 8 veces menor)", {})],
    [("Sin saturar; ", {"bold": True}), ("vástagos a 15 mm del tope", {})],
    [("Fuera del requisito de 1°: ", {"bold": True}), ("el residuo es el atraso de los cilindros", {})],
], size=15, space_after=6)

# 14 · Comparación ------------------------------------------------------------------------
s = new()
title(s, "Comparación MiL · PiL ideal · PiL no ideal")
rows = [["Prueba", "Métrica", "MiL", "PiL ideal", "PiL no ideal"],
        ["Escalón 0 → 0,40 m", "M_{p}", "0,75 %", "0,75 %", "0,75 %"],
        ["(un cilindro)", "t_{s} (2 %)", "0,95 s", "0,95 s", "0,95 s"],
        ["", "e_{ss}", "0,10 mm", "0,10 mm", "0,03 mm"],
        ["", "u RMS", "0,51", "0,51", "0,51"],
        ["Oleaje H_{s} = 2 m", "pico pitch / roll", "0,35° / 0,16°", "0,35° / 0,16°", "0,58° / 0,38°"],
        ["(30 s)", "u RMS", "0,044", "0,044", "0,135"],
        ["Base de 15°", "pico pitch / roll", "1,79° / 0,87°", "—", "1,88° / 1,18°"],
        ["", "u RMS", "0,207", "—", "0,248"]]
tt = table(s, 0.6, 1.4, 12.1, rows, [2.8, 2.5, 2.25, 2.25, 2.3], size=16, rowh=0.5, bold_first_col=True,
           zebra=False)
for i in (5, 6):
    for j in range(5):
        tt.cell(i, j).fill.solid(); tt.cell(i, j).fill.fore_color.rgb = LIGHT
for i in range(1, 9):
    r_ = tt.cell(i, 4).text_frame.paragraphs[0].runs[0]
    r_.font.bold = True
text(s, 0.6, 6.0, 12.1, 0.85, [
    "PiL ideal = MiL en todas las pruebas (RMSE 0). Escalón: sensor con linealidad, histéresis y ADC. "
    "Oleaje: encoder con ruido de 10 LSB; el MiL con el mismo encoder da lo mismo que el PiL.",
    "u RMS en el oleaje: la mayor de las tres válvulas. Sin prototipo físico: el PiL cumple ese papel."],
    size=12, color=GRAY, space_after=3)

# 15 · Requisitos -------------------------------------------------------------------------
s = new()
title(s, "Requisitos: anteproyecto contra final")
rows = [["Requisito", "Anteproyecto", "Final", "Medido", "Cumple", "Justificación"],
        ["Inclinación de la mesa", "< 0,2°, H_{s} 0,5 m", "≤ 1°, H_{s} 2 m, T_{p} 10 s", "0,58°", "Sí",
         "Oleaje 4× más alto (estado de mar 4)"],
        ["Sobreimpulso", "≤ 10 %", "≤ 10 %", "7,2 %", "Sí", "—"],
        ["Establecimiento (2 %)", "≤ 2 s", "≤ 2 s", "0,20 s", "Sí", "—"],
        ["Error en régimen", "< 2,3 mm", "< 2,3 mm", "0,03 mm", "Sí", "—"],
        ["Márgenes MG / MF", "—", "≥ 10 dB / ≥ 60°", "14,1 dB / 67,9°", "Sí", "Robustez ante el retardo de 8,8 ms"],
        ["Cálculo en el MCU", "—", "< T_{s} = 10 ms", "0,33 ms (3,3 %)", "Sí", "Lo exige el PiL"]]
table(s, 0.6, 1.4, 12.1, rows, [2.35, 1.75, 2.15, 1.85, 0.95, 3.05], size=14, rowh=0.62,
      bold_first_col=True, zebra=False)
text(s, 0.6, 6.0, 12.1, 0.8, "Medido: inclinación con el PiL y el encoder ruidoso; lazo de posición en el "
     "escalón de 10 mm (M_{p}, t_{s}) y de 0 a 0,40 m (e_{ss}). Con la base a 15° la mesa llega a 1,88°: caso de "
     "estrés, fuera del requisito.", size=12, color=GRAY)

# 16 · Conclusiones y recomendaciones -------------------------------------------------------
s = new()
title(s, "Conclusiones y recomendaciones")
card(s, 0.6, 1.4, 6.0, 5.35)
text(s, 0.85, 1.55, 5.5, 0.5, "Conclusiones", size=20, bold=True, color=TEAL, font=HEAD)
text(s, 0.85, 2.15, 5.5, 4.5, [
    "Prealimentación pura + 3 PI cumple 1°: mesa en 0,58° con H_{s} = 2 m y encoder ruidoso",
    "El código generado corre en 0,33 ms de 10 ms y reproduce exactamente el MiL",
    "La cinemática corregida (g 0,188 → 1) hizo posible la prealimentación",
    "A 15° el RMS baja 19,7 dB; el residuo es el atraso de los cilindros",
], size=18, space_after=16)
card(s, 6.75, 1.4, 6.0, 5.35, color=TINT)
text(s, 7.0, 1.55, 5.5, 0.5, "Recomendaciones", size=20, bold=True, color=ORANGE, font=HEAD)
text(s, 7.0, 2.15, 5.5, 4.5, [
    "IMU en la mesa con un lazo lento de corrección",
    "Modelar el IMU de la base y ejecutar la cinemática en el MCU",
    "Más caudal en las válvulas para bases de 10° a 15°",
    "Controlar también Z_{0}, x, y y yaw con la misma cinemática",
], size=18, space_after=16)

# 17 · Créditos ----------------------------------------------------------------------------
s = new(dark=True)
pic_fill(s, REN + r"\marlup_cam1.png", 7.2, 0, SW - 7.2, SH)
text(s, 0.7, 0.9, 6.2, 1.0, "¿Preguntas?", size=48, bold=True, color=WHITE, font=HEAD)
text(s, 0.7, 2.15, 6.2, 1.3, ["Aarón Salas Alvarado · Mónica Solís Murillo · Eduardo Valle Arriola",
                              "EL5409 · Prof. Adolfo Chaves Jiménez · TEC"], size=15, color=ICE, space_after=4)
text(s, 0.7, 3.55, 6.2, 0.5, "Créditos", size=20, bold=True, color=WHITE, font=HEAD)
text(s, 0.7, 4.1, 6.2, 2.3, [
    "Lanzadera de cohetes: Grupo de Ingeniería Aeroespacial (GIA), Escuela de Ingeniería Mecánica, "
    "Universidad de Costa Rica, equipo CRATER. Planos: M. Alfaro Benavides, 2015.",
    "Oleaje: espectro de Pierson–Moskowitz (1964). Prealimentación: Wang et al. (2025).",
    "Repositorio: github.com/aasalas/LAB-DE-CONTROL-GR5 (rama develop)"], size=13, color=ICE, space_after=10)

for i, s in enumerate(slides):
    if i not in (0,):
        footer(s, i + 1, dark=(i == len(slides) - 1))
    notes(s, i)

assert len(slides) == len(DIAPOS), (len(slides), len(DIAPOS))
prs.save(OUT)
print("ok", OUT, len(slides))
