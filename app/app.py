# Application web : détection de tumeurs cérébrales sur coupe IRM (YOLO11 entraîné, projet Y5)
# Lancement local : python app.py   puis ouvrir http://127.0.0.1:7860
import json
import time
from pathlib import Path

import cv2
import gradio as gr
import numpy as np
from ultralytics import YOLO

ICI = Path(__file__).parent
CONFIG = json.loads((ICI / "config_app.json").read_text(encoding="utf-8")) if (ICI / "config_app.json").exists() else {}
SEUIL_DEFAUT = float(CONFIG.get("seuil", 0.25))
modele = YOLO(str(ICI / "best.pt"))  # chargé une seule fois au démarrage

AVERTISSEMENT = (
    "⚠️ **Outil pédagogique — ne pas utiliser pour un diagnostic.** "
    "Ce modèle a été entraîné dans le cadre d'un projet de Master sur environ 900 coupes IRM, "
    "toutes porteuses d'une tumeur : il n'a jamais vu de cerveau sain et peut donc signaler une zone "
    "même en l'absence de tumeur. Seul un radiologue peut interpréter une IRM."
)


def detecter(image, seuil):
    """Encadre les zones suspectes ; renvoie l'image annotée et un résumé."""
    if image is None:
        return None, "Déposer une coupe IRM (JPG/PNG)."
    if image.ndim == 2:
        image = np.stack([image] * 3, axis=-1)
    image = image[:, :, :3]
    bgr = np.ascontiguousarray(image[:, :, ::-1])  # Gradio donne du RGB ; YOLO/OpenCV attendent du BGR
    t0 = time.perf_counter()
    r = modele.predict(bgr, conf=seuil, device="cpu", verbose=False)[0]
    ms = (time.perf_counter() - t0) * 1000

    sortie = bgr.copy()
    epais = max(2, sortie.shape[1] // 200)
    zones = []
    for (x1, y1, x2, y2), c in zip(r.boxes.xyxy.cpu().numpy().astype(int), r.boxes.conf.cpu().numpy()):
        zones.append(float(c))
        cv2.rectangle(sortie, (x1, y1), (x2, y2), (40, 40, 230), epais)
        texte = f"zone suspecte {c:.2f}"
        (tw, th), _ = cv2.getTextSize(texte, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
        y_txt = max(th + 4, y1 - 4)
        cv2.rectangle(sortie, (x1, y_txt - th - 4), (x1 + tw + 4, y_txt + 2), (40, 40, 230), -1)
        cv2.putText(sortie, texte, (x1 + 2, y_txt - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)
    sortie = sortie[:, :, ::-1]  # retour en RGB pour l'affichage

    if not zones:
        resume = f"Aucune zone suspecte au-dessus du seuil {seuil:.2f}. (inférence : {ms:.0f} ms)"
    else:
        confs = ", ".join(f"{c:.2f}" for c in sorted(zones, reverse=True))
        resume = (f"{len(zones)} zone(s) suspecte(s) — confiance : {confs} "
                  f"(seuil {seuil:.2f}, inférence CPU : {ms:.0f} ms)")
    return sortie, resume


exemples = [[str(p), SEUIL_DEFAUT] for p in sorted((ICI / "exemples").glob("*.jpg"))]
info = ""
if CONFIG:
    info = (f" Modèle {CONFIG.get('modele', '')} ({CONFIG.get('experience', '')}) — "
            f"mAP50 test {CONFIG.get('test_mAP50', '?')}, rappel test au seuil "
            f"{SEUIL_DEFAUT:.2f} : {CONFIG.get('test_rappel_seuil', '?')}.")

demo = gr.Interface(
    fn=detecter,
    inputs=[gr.Image(type="numpy", label="Coupe IRM"),
            gr.Slider(0.05, 0.95, value=SEUIL_DEFAUT, step=0.025, label="Seuil de confiance "
                      "(bas = plus de rappel, plus de fausses alarmes)")],
    outputs=[gr.Image(label="Zones suspectes"), gr.Textbox(label="Résumé")],
    examples=exemples or None,
    title="Détection de tumeurs cérébrales sur IRM (YOLO11) — projet Y5",
    description=AVERTISSEMENT + "\n\nDéposer une coupe IRM : la zone suspecte est encadrée avec sa confiance."
                + info + " Le seuil par défaut a été choisi sur la validation pour favoriser le rappel.",
    flagging_mode="never",
)

if __name__ == "__main__":
    demo.launch()
