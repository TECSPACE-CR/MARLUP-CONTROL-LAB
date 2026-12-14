# -*- coding: utf-8 -*-
F = r"C:\Users\Lenovo Yoga\.claude\jobs\53a71c64\tmp\pres\build_pptx.py"
s = open(F, encoding="utf-8-sig").read()
P = [
('''            tf.paragraphs[0].text = ""
            r = tf.paragraphs[0].add_run()
            r.text = val
            r.font.size = Pt(size)
            r.font.name = BODY
            c.fill.solid()
            if i == 0:
                c.fill.fore_color.rgb = head_color
                r.font.bold = True
                r.font.color.rgb = WHITE
            else:
                c.fill.fore_color.rgb = LIGHT if (zebra and i % 2 == 0) else WHITE
                r.font.color.rgb = NAVY
                r.font.bold = bold_first_col and j == 0
''', '''            tf.paragraphs[0].text = ""
            c.fill.solid()
            if i == 0:
                c.fill.fore_color.rgb = head_color
                add_rich(tf.paragraphs[0], val, size, True, False, BODY, WHITE)
            else:
                c.fill.fore_color.rgb = LIGHT if (zebra and i % 2 == 0) else WHITE
                add_rich(tf.paragraphs[0], val, size, bold_first_col and j == 0, False, BODY, NAVY)
'''),
('''stat(s, 0.6, 5.65, 3.6, "Hs 2 m · Tp 10 s", "100 frecuencias × 50 direcciones, fases fijas", size=24)
''', '''eq(s, "pm", 0.6, 5.72, scale=1.75, maxw=4.0)
text(s, 0.6, 6.42, 4.1, 0.45, "H_{s} = 2 m, T_{p} = 10 s, f_{p} = 1/T_{p}; 100 frecuencias × 50 direcciones",
     size=11, color=GRAY)
'''),
('stat(s, 4.75, 5.65, 3.6, "2,87° / 0,95°"', 'stat(s, 4.95, 5.65, 3.6, "2,87° / 0,95°"'),
('"la cinemática ordena la rotación inversa R_bᵀ"', '"la cinemática ordena la rotación inversa R_{b}^{T}"'),
('"uno por cilindro, en el Arduino, Ts = 10 ms"', '"uno por cilindro, en el Arduino, T_{s} = 10 ms"'),
('''card(s, 9.1, 1.45, 3.65, 2.15)
text(s, 9.3, 1.55, 3.3, 2.0, [
    [("ℓᵢ = ‖R_bᵀ (pᵢ + Z₀k̂) − bᵢ‖", {"size": 18, "bold": True, "font": HEAD})],
    [("x_ref,i = ℓᵢ − ℓ₀ + x₀", {"size": 18, "bold": True, "font": HEAD})],
    [("R_B = 0,761 m · R_T = 0,143 m", {"size": 13, "color": GRAY})],
    [("Z₀ = 1,377 m · ℓ₀ = 1,509 m · x₀ = 0,23 m", {"size": 13, "color": GRAY})],
], space_after=6)
card(s, 9.1, 3.8, 3.65, 2.95, color=TINT)
text(s, 9.3, 3.9, 3.3, 0.7, "Corrección del 16 nov", size=16, bold=True, color=ORANGE)
text(s, 9.3, 4.3, 3.3, 0.9, "La mesa gira sobre el centro de la base, no sobre el suyo",
     size=13, color=NAVY)
text(s, 9.3, 5.05, 3.3, 0.7, "g: 0,188 → 1,00", size=30, bold=True, color=ORANGE, font=HEAD)
text(s, 9.3, 5.65, 3.3, 1.0, "antes g = R_T/R_B; medido después: 1,007 (roll) y 1,003 (pitch)",
     size=12, color=GRAY)
''', '''card(s, 9.1, 1.45, 3.65, 2.15)
eq(s, "ik", 9.3, 1.62, scale=1.9, maxw=3.3)
eq(s, "xref", 9.3, 2.12, scale=1.9, maxw=3.3)
text(s, 9.3, 2.65, 3.3, 0.9, ["R_{B} = 0,761 m · R_{T} = 0,143 m",
                              "Z_{0} = 1,377 m · ℓ_{0} = 1,509 m · x_{0} = 0,23 m"],
     size=13, color=GRAY, space_after=4)
card(s, 9.1, 3.8, 3.65, 2.95, color=TINT)
text(s, 9.3, 3.9, 3.3, 0.7, "Corrección del 16 nov", size=16, bold=True, color=ORANGE)
text(s, 9.3, 4.3, 3.3, 0.9, "La mesa gira sobre el centro de la base, no sobre el suyo",
     size=13, color=NAVY)
eq(s, "g", 9.3, 4.92, scale=1.85, maxw=3.3)
eq(s, "fix", 9.3, 5.65, scale=1.75, maxw=3.3)
text(s, 9.3, 6.1, 3.3, 0.6, "g medido: 1,007 (roll) y 1,003 (pitch)", size=12, color=GRAY)
'''),
('''text(s, 7.5, 2.15, 1.3, 0.6, "G(s) =", size=22, bold=True, font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
text(s, 8.8, 1.95, 3.8, 0.5, "0,636 · e^(−0,0088 s)", size=22, bold=True, font=HEAD, align=PP_ALIGN.CENTER)
ln = s.shapes.add_connector(1, Inches(8.9), Inches(2.47), Inches(12.5), Inches(2.47)); ln.line.color.rgb = NAVY; ln.line.width = Pt(1.5)
text(s, 8.8, 2.52, 3.8, 0.5, "s (0,0085 s + 1)", size=22, bold=True, font=HEAD, align=PP_ALIGN.CENTER)
''', '''eq(s, "G", 7.55, 2.0, scale=2.4, maxw=5.0, maxh=1.05)
'''),
('("(±0,02 … ±0,1) sobre el modelo no lineal en x₀ = 0,23 m", {})',
 '("(±0,02 … ±0,1) sobre el modelo no lineal en x_{0} = 0,23 m", {})'),
('[("Retardo 8,8 ms · τ = 8,5 ms", {"bold": True})],',
 '[("Retardo: ", {"bold": True}), ("8,8 ms;  constante de tiempo τ = 8,5 ms", {})],'),
('''text(s, 0.6, 1.4, 6.3, 0.8, [[("Kp = 27,5    Ki = 1", {"size": 34, "bold": True, "font": HEAD, "color": NAVY})]])
''', '''eq(s, "C", 0.6, 1.45, scale=2.3, maxw=6.1)
'''),
('stat(s, 0.6, 2.35, 3.0, "7,2 %"', 'stat(s, 0.6, 2.25, 3.0, "7,2 %"'),
('stat(s, 3.7, 2.35, 3.0, "0,20 s"', 'stat(s, 3.7, 2.25, 3.0, "0,20 s"'),
('stat(s, 0.6, 3.75, 3.0, "14,1 dB"', 'stat(s, 0.6, 3.5, 3.0, "14,1 dB"'),
('stat(s, 3.7, 3.75, 3.0, "67,9°"', 'stat(s, 3.7, 3.5, 3.0, "67,9°"'),
('''card(s, 0.6, 5.25, 6.1, 1.2)
text(s, 0.8, 5.35, 5.8, 1.05, [
    [("Requisitos: ", {"bold": True}), ("Mp ≤ 10 %, ts ≤ 2 s, |e_ss| < 2,3 mm, MG ≥ 10 dB, MF ≥ 60°", {})],
    [("Discreto: ", {"bold": True}), ("Tustin, Ts = 10 ms, anti-windup por clamping, u ∈ [−1, 1]", {})],
], size=14, space_after=6)
''', '''card(s, 0.6, 4.78, 6.1, 1.97)
text(s, 0.8, 4.86, 5.8, 0.4, [[("Requisitos: ", {"bold": True}),
                              ("M_{p} ≤ 10 %, t_{s} ≤ 2 s, |e_{ss}| < 2,3 mm, MG ≥ 10 dB, MF ≥ 60°", {})]],
     size=14)
eq(s, "tustin", 0.8, 5.35, scale=1.75, maxw=4.4)
text(s, 5.0, 5.4, 1.6, 1.2, ["Tustin", "T_{s} = 10 ms", "clamping", "u ∈ [−1, 1]"], size=12, color=GRAY,
     space_after=1)
'''),
('"(un cilindro)", "ts (2 %)"', '"(un cilindro)", "t_{s} (2 %)"'),
('["", "e_ss", "0,10 mm", "0,10 mm", "0,03 mm"],', '["", "e_{ss}", "0,10 mm", "0,10 mm", "0,03 mm"],'),
('["Escalón 0 → 0,40 m", "Mp",', '["Escalón 0 → 0,40 m", "M_{p}",'),
('"< Ts = 10 ms"', '"< T_{s} = 10 ms"'),
('"escalón de 10 mm (Mp, ts) y de 0 a 0,40 m (e_ss).', '"escalón de 10 mm (M_{p}, t_{s}) y de 0 a 0,40 m (e_{ss}).'),
]
for a, b in P:
    if a not in s:
        print("NO ENCONTRADO:", a[:70])
    s = s.replace(a, b)
open(F, "w", encoding="utf-8").write(s)
import re
for i, l in enumerate(s.splitlines(), 1):
    if re.search(r"e_ss|R_T/|\bts \(|Mp ≤|Ts = |Z₀|x₀|ℓ₀", l):
        print(i, l.strip()[:110])
