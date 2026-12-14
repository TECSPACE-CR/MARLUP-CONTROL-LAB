# -*- coding: utf-8 -*-
import json
r = json.load(open(r"C:\Users\Lenovo Yoga\.claude\jobs\53a71c64\tmp\pres\segmentos_f0.json", encoding="utf-8"))
OUT = r"C:\Users\Lenovo Yoga\Desktop\SII 2026\LAB-DE-CONTROL-GR5\DOCS\PRESENTACION_FINAL\transcripcion_presentacion_avance4.md"

cambios = [0, 36.5, 80.5, 112.5, 149, 240.5, 278, 341.5, 428.5, 488.5, 533, 589, 647.5]
titulos = ["Portada", "Arquitectura del control", "Cinemática inversa", "Modelo del actuador",
           "Controlador PI y criterios", "Desempeño del controlador", "Saturación, anti-windup y discretización",
           "Processor in the Loop", "Seguimiento de consigna", "No idealidades de los sensores",
           "MiL contra PiL", "Rechazo de perturbación con oleaje nominal", "Perturbaciones mayores y conclusiones"]


def hablante(t):
    if t < 112.5:
        return "Hablante 1 (voz masculina)"
    if t < 341.5:
        return "Hablante 2 (voz masculina)"
    return "Mónica"


def mmss(t):
    return f"{int(t // 60):02d}:{int(t % 60):02d}"


r[0]["text"] = r[0]["text"].replace("(Transcrito por TurboScribe. Actualizar a Ilimitado para eliminar este mensaje.) ", "")
L = []
L.append("# Transcripción: video de la presentación del Avance 4 (grupo 6)\n")
L.append("- **Video:** `DOCS/AVANCES/AVANCE 4/video_actividad_4_grupo_6.mp4`, 1920 × 1080, "
         "**duración 12:19,7** (739,7 s). Habla desde 0:00,7 hasta 12:17,5.")
L.append("- **Transcripción:** TurboScribe (la hizo Aarón en línea; el archivo SRT/TXT está en "
         "`Downloads/video actividad 4 grupo 6.zip`). El intento local con faster-whisper (`small`, int8) "
         "no llegó a correr: el modelo no se pudo descargar porque el disco C: quedó sin espacio.")
L.append("- **Texto literal**, sin corregir. Errores del reconocimiento: *Marlock* = MARLUP, *PEI* = PI, "
         "*Inderloop* / *process in the loop* = Model / Processor-in-the-Loop, *modelo CAL* = modelo CAD, "
         "*antiwindow* = anti-windup, *para alimentación* = prealimentación, *rellenas por segundo* = "
         "radianes por segundo, *dos necesidades del transmisor y el receptor* = los dos LED (TX y RX), "
         "*mi controlador* = microcontrolador.")
L.append("- **Hablantes.** Nadie dice su nombre en el video. Se separaron por la frecuencia fundamental de la "
         "voz y el espectro promedio de cada segmento: de 0:00 a 5:38 la voz es masculina (F0 mediana "
         "≈ 120 Hz) y de 5:42 al final es femenina (≈ 195 Hz): **Mónica**, que además presenta el PiL "
         "desde su computadora (el teclado de la foto dice *Monika*). El espectro de 0:00–1:52 difiere del de "
         "1:53–5:38 (distancia 0,27–0,29 contra 0,12 entre 1:53–3:56 y 4:02–5:38), así que probablemente son "
         "**dos voces masculinas**; cuál es Aarón y cuál Eduardo no se puede saber por el audio: "
         "**confirmar con el equipo**.")
L.append("- **Cambios de diapositiva** detectados en el video (detección de escena): 0:36, 1:20, 1:52, 2:29, "
         "4:00, 4:38, 5:41, 7:08, 8:08, 8:53, 9:49, 10:47.\n")
L.append("| Hablante | Tramo | Tiempo hablado | Diapositivas |")
L.append("|---|---|---|---|")
L.append("| Hablante 1 (masculina) | 0:00 – 1:52 | 1:52 (15 %) | 1–3 |")
L.append("| Hablante 2 (masculina) | 1:53 – 5:38 | 3:46 (31 %) | 4–7 |")
L.append("| Mónica | 5:42 – 12:17 | 6:35 (54 %) | 8–13 |\n")

k = -1
prev_h = None
par = []
par_t = None


def flush():
    global par, par_t
    if par:
        L.append(f"**[{mmss(par_t)}] {prev_h}:** " + " ".join(par) + "\n")
    par = []; par_t = None


for i, s in enumerate(r):
    while k + 1 < len(cambios) and s["start"] >= cambios[k + 1] - 0.5:
        flush()
        k += 1
        L.append(f"## Diapositiva {k + 1}: {titulos[k]} ({mmss(cambios[k])})\n")
    h = hablante(s["start"])
    gap = s["start"] - r[i - 1]["end"] if i else 0
    if h != prev_h or gap > 1.2 or par_t is None:
        flush()
        prev_h = h
        par_t = s["start"]
    par.append(s["text"])
flush()
open(OUT, "w", encoding="utf-8").write("\n".join(L))
print("ok")
