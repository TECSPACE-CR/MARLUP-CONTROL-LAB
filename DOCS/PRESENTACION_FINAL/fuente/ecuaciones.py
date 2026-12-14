# -*- coding: utf-8 -*-
"""Compila cada ecuación con pdflatex y la deja como PNG transparente (600 dpi)."""
import os, subprocess
import numpy as np
from PIL import Image

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "eq")
os.makedirs(D, exist_ok=True)
NAVY = (0x0B, 0x2E, 0x3C)
ORANGE = (0xD9, 0x6C, 0x2C)

EQ = {
    "ik": (r"\ell_i=\bigl\lVert R_b^{\top}\,(\mathbf{p}_i+Z_0\,\hat{\mathbf{k}})-\mathbf{b}_i\bigr\rVert", NAVY),
    "xref": (r"x_{\mathrm{ref},i}=\ell_i-\ell_0+x_0", NAVY),
    "gcorr": (r"g=\dfrac{R_T}{R_B}=0{,}188\;\longrightarrow\;g\approx 1", ORANGE),
    "fix": (r"\mathbf{d}_i=R\,\bigl(\mathbf{p}_{P,i}+z\,\hat{\mathbf{k}}\bigr)-\mathbf{b}_i", NAVY),
    "Gs": (r"G(s)=\dfrac{X(s)}{U(s)}=\dfrac{0{,}636\;e^{-0{,}0088\,s}}{s\,(0{,}0085\,s+1)}", NAVY),
    "C": (r"C(s)=K_p+\dfrac{K_i}{s},\qquad K_p=27{,}5,\quad K_i=1", NAVY),
    "tustin": (r"\begin{aligned}I_i[k]&=I_i[k-1]+\tfrac{K_i T_s}{2}\bigl(e_i[k]+e_i[k-1]\bigr)\\"
               r"u_i[k]&=\operatorname{sat}\bigl(K_p\,e_i[k]+I_i[k]\bigr)\end{aligned}", NAVY),
    "pm": (r"S(f)=\dfrac{5}{16}\,H_s^2\,f_p^4\,f^{-5}\exp\!\Bigl[-\dfrac{5}{4}\Bigl(\dfrac{f_p}{f}\Bigr)^{4}\Bigr]", NAVY),
}

TEX = r"""\documentclass[border=1pt]{standalone}
\usepackage{amsmath,amssymb,bm}
\begin{document}
$\displaystyle %s$
\end{document}
"""

for name, (expr, color) in EQ.items():
    tex = os.path.join(D, name + ".tex")
    open(tex, "w", encoding="ascii").write(TEX % expr)
    r = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", name + ".tex"],
                       cwd=D, capture_output=True, text=True)
    if r.returncode != 0:
        print("ERROR", name, r.stdout[-800:])
        continue
    subprocess.run(["pdftoppm", "-png", "-r", "600", "-singlefile", name + ".pdf", name + "_gris"], cwd=D,
                   capture_output=True)
    g = np.asarray(Image.open(os.path.join(D, name + "_gris.png")).convert("L"), dtype=np.float32)
    a = (255 - g)
    out = np.zeros(g.shape + (4,), dtype=np.uint8)
    out[..., 0], out[..., 1], out[..., 2] = color
    out[..., 3] = np.clip(a, 0, 255).astype(np.uint8)
    Image.fromarray(out, "RGBA").save(os.path.join(D, name + ".png"))
    h, w = g.shape
    print(name, w, h, f"{w / 600:.2f} x {h / 600:.2f} in a tamaño natural")
