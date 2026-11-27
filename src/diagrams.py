"""Schémas du rapport : démarche, architecture YOLO11, architecture de l'application."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plotstyle  # noqa: E402,F401
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402
from common import FIGURES  # noqa: E402

FILL = {"data": "#cce3fd", "model": "#d9f2ea", "eval": "#fde6d6", "app": "#f2e8fb", "neutral": "#f2f2f2"}
EDGE = "#7a7a7a"


def box(ax, x, y, w, h, text, kind="neutral", fs=8.5, bold=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=FILL[kind], ec=EDGE, lw=1))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs,
            fontweight="bold" if bold else "normal", color="#191919", wrap=True)


def arrow(ax, x1, y1, x2, y2):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle="-|>", color="#555555", lw=1.2, shrinkA=0, shrinkB=0))


def demarche():
    fig, ax = plt.subplots(figsize=(10, 3.0)); ax.set_axis_off(); ax.set_xlim(0, 10); ax.set_ylim(0, 3)
    steps = [("brain-tumor.zip\n1 115 IRM\n(Ultralytics)", "data"),
             ("Découpage\npar patient\ntrain/val/test", "data"),
             ("Entraînement\nE1..E4\n(YOLO11n/s,\nmosaic on/off)", "model"),
             ("Sélection\nsur la val\n(mAP50)", "eval"),
             ("Seuil\nsur la val\n(max F2)", "eval"),
             ("Test unique\n+ analyse\ndes erreurs", "eval"),
             ("Export ONNX\n+ app Gradio\n(HF Spaces)", "app")]
    w, gap = 1.22, 0.2
    for i, (t, k) in enumerate(steps):
        x = 0.1 + i * (w + gap)
        box(ax, x, 0.8, w, 1.4, t, k)
        if i:
            arrow(ax, x - gap, 1.5, x, 1.5)
    ax.text(5, 0.35, "Le jeu de test n'est utilisé qu'une fois, à la fin ; tous les choix se font sur la validation.",
            ha="center", fontsize=8.5, color="#666666", style="italic")
    fig.savefig(FIGURES / "schema_demarche.png"); plt.close(fig)


def yolo11():
    fig, ax = plt.subplots(figsize=(10, 4.4)); ax.set_axis_off(); ax.set_xlim(0, 10); ax.set_ylim(0, 4.4)
    box(ax, 0.1, 1.6, 1.1, 1.2, "Image\n640×640×3\n(letterbox)", "data")
    ax.text(2.7, 4.15, "Backbone (extraction)", ha="center", fontsize=9, fontweight="bold")
    ax.text(5.6, 4.15, "Neck (fusion multi-échelle)", ha="center", fontsize=9, fontweight="bold")
    ax.text(8.55, 4.15, "Head (prédiction)", ha="center", fontsize=9, fontweight="bold")
    bb = [("Conv ↓2 ×2\n(stem)", 3.1), ("C3k2 + Conv ↓2\n→ P3 (1/8)", 2.35), ("C3k2 + Conv ↓2\n→ P4 (1/16)", 1.6),
          ("C3k2 + Conv ↓2\n+ SPPF + C2PSA\n→ P5 (1/32)", 0.55)]
    for t, y in bb:
        box(ax, 1.8, y, 1.8, 0.62 if y > 0.6 else 0.85, t, "model", fs=7.8)
    arrow(ax, 1.2, 2.2, 1.8, 3.4)
    box(ax, 4.4, 0.55, 2.4, 3.2, "PAN-FPN\n\nchemin descendant\n(upsample + concat + C3k2)\n\nchemin montant\n(Conv ↓2 + concat + C3k2)",
        "model", fs=7.8)
    for y in (2.66, 1.91, 0.97):
        arrow(ax, 3.6, y, 4.4, y)
    heads = [("P3 80×80\npetites tumeurs", 3.0), ("P4 40×40", 1.85), ("P5 20×20\ngrandes tumeurs", 0.7)]
    for t, y in heads:
        box(ax, 7.4, y, 2.4, 0.75, "Tête découplée, sans ancre\n" + t, "eval", fs=7.6)
        arrow(ax, 6.8, y + 0.37, 7.4, y + 0.37)
    ax.text(5.0, 0.12, "Sorties : boîte (4 valeurs, perte CIoU + DFL) et score de classe « tumor » (BCE) par cellule ; "
                       "puis suppression des non-maxima (NMS).", ha="center", fontsize=8, color="#666666", style="italic")
    fig.savefig(FIGURES / "schema_yolo11.png"); plt.close(fig)


def application():
    fig, ax = plt.subplots(figsize=(10, 3.6)); ax.set_axis_off(); ax.set_xlim(0, 10); ax.set_ylim(0, 3.6)
    box(ax, 0.1, 1.35, 1.7, 1.0, "Navigateur\nutilisateur\n(dépôt d'une coupe)", "neutral")
    box(ax, 2.4, 0.15, 7.4, 2.75, "", "app")
    ax.text(2.6, 0.6, "Hugging Face Space\n(CPU basic, 2 vCPU, 16 Go)\nGradio", ha="left", fontsize=8.5, fontweight="bold")
    box(ax, 2.7, 1.35, 1.9, 1.0, "gr.Interface\nimage + curseur seuil", "neutral", fs=8)
    box(ax, 5.1, 1.35, 2.0, 1.0, "detecter()\nRGB→BGR\nYOLO.predict (CPU)", "model", fs=8)
    box(ax, 7.6, 1.35, 2.0, 1.0, "Dessin des boîtes\n+ résumé\n+ avertissement", "eval", fs=8)
    box(ax, 5.1, 0.3, 2.0, 0.75, "best.pt + config_app.json\n(seuil retenu)", "data", fs=7.6)
    arrow(ax, 1.8, 1.85, 2.7, 1.85); arrow(ax, 4.6, 1.85, 5.1, 1.85); arrow(ax, 7.1, 1.85, 7.6, 1.85)
    arrow(ax, 6.1, 1.05, 6.1, 1.35)
    ax.annotate("", xy=(0.95, 2.35), xytext=(8.6, 2.35), arrowprops=dict(arrowstyle="-|>", color="#555555", lw=1.0,
                connectionstyle="arc3,rad=0.18"))
    ax.text(4.8, 3.2, "réponse : image annotée + texte (temps d'inférence affiché)", fontsize=8, color="#666666",
            style="italic", ha="center")
    fig.savefig(FIGURES / "schema_application.png"); plt.close(fig)


def main():
    FIGURES.mkdir(parents=True, exist_ok=True)
    demarche(); yolo11(); application()


if __name__ == "__main__":
    main()
