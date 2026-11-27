# -*- coding: utf-8 -*-
import sys, os
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
sys.path.insert(0, os.path.dirname(__file__))
import importlib, contenido
importlib.reload(contenido)
from contenido import DIAPOS, PREGUNTAS

OUT = r"C:\Users\Lenovo Yoga\Desktop\SII 2026\LAB-DE-CONTROL-GR5\DOCS\PRESENTACION_FINAL\MARLUP_guion_final.docx"
NAVY = RGBColor(0x0B, 0x2E, 0x3C)
TEAL = RGBColor(0x1C, 0x72, 0x93)
ORANGE = RGBColor(0xD9, 0x6C, 0x2C)
GRAY = RGBColor(0x55, 0x60, 0x68)

d = Document()
sec = d.sections[0]
sec.page_width, sec.page_height = Inches(8.5), Inches(11)
for m in ("left_margin", "right_margin"):
    setattr(sec, m, Inches(1))
sec.top_margin = sec.bottom_margin = Inches(0.9)

st = d.styles
st["Normal"].font.name = "Calibri"
st["Normal"].font.size = Pt(11.5)
st["Normal"].element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
st["Normal"].paragraph_format.space_after = Pt(6)
for nm, sz, col in (("Title", 24, NAVY), ("Heading 1", 16, NAVY), ("Heading 2", 13, TEAL)):
    s = st[nm]
    s.font.name = "Cambria"; s.font.size = Pt(sz); s.font.bold = True; s.font.color.rgb = col
    s.element.rPr.rFonts.set(qn("w:asciiTheme"), "") if False else None
    rf = s.element.rPr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts"); s.element.rPr.append(rf)
    for a in ("w:ascii", "w:hAnsi", "w:cs"):
        rf.set(qn(a), "Cambria")
    for a in ("w:asciiTheme", "w:hAnsiTheme", "w:cstheme", "w:eastAsiaTheme"):
        if rf.get(qn(a)) is not None:
            del rf.attrib[qn(a)]
    s.paragraph_format.keep_with_next = True
    s.paragraph_format.space_before = Pt(14 if nm != "Title" else 0)
    s.paragraph_format.space_after = Pt(4)


def mmss(x):
    return f"{x // 60}:{x % 60:02d}"


def shade(cell, hexcolor):
    tcPr = cell._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), hexcolor)
    tcPr.append(sh)


total = sum(x[2] for x in DIAPOS)
d.add_paragraph("MARLUP · Guion de la presentación final", style="Title")
p = d.add_paragraph()
p.add_run("EL5409 Laboratorio de Control Automático · Grupo 6 · viernes 27 de noviembre de 2026. ").bold = True
p.add_run(f"Duración objetivo: {mmss(total)} min para {len(DIAPOS)} diapositivas (el video del Avance 4 "
          "duró 12:20; el enunciado no fija la duración de la presentación final). Unas 1 550 palabras "
          "a ritmo tranquilo.")
d.add_paragraph("Antes de presentar: abrir la presentación en PowerPoint (no en el visor de PDF) para que "
                "el video de la diapositiva 12 se reproduzca; tener a mano simulacion_marlup.mp4 por si "
                "falla. Ensayar con cronómetro las diapositivas 6, 8 y 9, que son las más densas. Quien "
                "presenta cambia de diapositiva y le pasa la palabra al siguiente con una frase corta.")

# reparto
d.add_paragraph("Reparto del tiempo", style="Heading 1")
quienes = {}
for t, q, sgs, _ in DIAPOS:
    quienes.setdefault(q, []).append(sgs)
tb = d.add_table(rows=1, cols=3)
tb.style = "Table Grid"
hdr = tb.rows[0].cells
for c, h in zip(hdr, ("Integrante", "Diapositivas", "Tiempo")):
    c.text = ""; r = c.paragraphs[0].add_run(h); r.bold = True; r.font.color.rgb = RGBColor(255, 255, 255)
    shade(c, "0B2E3C")
for q in ("Aarón", "Mónica", "Eduardo"):
    nums = [str(i + 1) for i, x in enumerate(DIAPOS) if x[1] == q]
    row = tb.add_row().cells
    row[0].text = q
    row[1].text = ", ".join(nums)
    row[2].text = mmss(sum(quienes[q]))
row = tb.add_row().cells
row[0].text = "Total"; row[1].text = str(len(DIAPOS)); row[2].text = mmss(total)
for r_ in tb.rows:
    for c, w in zip(r_.cells, (Inches(1.6), Inches(3.4), Inches(1.5))):
        c.width = w

d.add_paragraph("Guion por diapositiva", style="Heading 1")
t0 = 0
for i, (t, q, sgs, guion) in enumerate(DIAPOS):
    d.add_paragraph(f"{i + 1}. {t}  ·  {mmss(t0)} – {mmss(t0 + sgs)}", style="Heading 2")
    p = d.add_paragraph()
    r = p.add_run(f"Habla: {q}"); r.bold = True; r.font.color.rgb = ORANGE
    r = p.add_run(f"   ·   {sgs} s"); r.font.color.rgb = GRAY
    d.add_paragraph(guion)
    t0 += sgs

d.add_paragraph("Preguntas probables", style="Heading 1")
d.add_paragraph("Responde quien presentó el tema; si no sabe, le pasa la pregunta a quien lo trabajó.")
for qq, aa in PREGUNTAS:
    p = d.add_paragraph(); r = p.add_run(qq); r.bold = True; r.font.color.rgb = NAVY
    p.paragraph_format.keep_with_next = True; p.paragraph_format.space_after = Pt(2)
    d.add_paragraph(aa)

OUT = sys.argv[1] if len(sys.argv) > 1 else OUT
d.save(OUT)
print("ok", OUT, mmss(total))
