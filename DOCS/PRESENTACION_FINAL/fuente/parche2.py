T = r"C:\Users\Lenovo Yoga\.claude\jobs\53a71c64\tmp\pres"
s = open(T + r"\ecuaciones.py", encoding="utf-8").read()
s = s.replace('    "g": (', '    "gcorr": (').replace('    "G": (', '    "Gs": (')
open(T + r"\ecuaciones.py", "w", encoding="utf-8").write(s)
b = open(T + r"\build_pptx.py", encoding="utf-8").read()
for a, c in [('eq(s, "g", 9.3', 'eq(s, "gcorr", 9.3'), ('eq(s, "G", 7.55', 'eq(s, "Gs", 7.55'),
             ('eq(s, "tustin", 0.8, 5.35, scale=1.75, maxw=4.4)', 'eq(s, "tustin", 0.8, 5.4, scale=1.6, maxw=4.2)'),
             ('text(s, 5.0, 5.4, 1.6, 1.2, ["Tustin"', 'text(s, 5.2, 5.38, 1.4, 1.2, ["Tustin"')]:
    assert a in b, a
    b = b.replace(a, c)
open(T + r"\build_pptx.py", "w", encoding="utf-8").write(b)
print("ok")
