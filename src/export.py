"""Export du meilleur modèle (ONNX), mesure de vitesse CPU et préparation de app/.

- export ONNX (opset par défaut, taille fixe imgsz) ;
- vitesse moyenne sur CPU : PyTorch (.pt) vs ONNX Runtime, sur 50 images du test ;
- copie de best.pt dans app/ et écriture de app/config_app.json (seuil retenu) ;
- épinglage de la version d'ultralytics dans app/requirements.txt.

Usage :  python src/export.py   (après src/evaluate.py)
"""
from __future__ import annotations

import re
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RESULTS, ROOT, SPLIT_DIR, list_images, load_config, load_json, save_json  # noqa: E402

APP = ROOT / "app"


def bench(model, images, imgsz, n_warm=3):
    for p in images[:n_warm]:
        model.predict(source=str(p), imgsz=imgsz, device="cpu", verbose=False)
    t0 = time.perf_counter()
    for p in images:
        model.predict(source=str(p), imgsz=imgsz, device="cpu", verbose=False)
    return (time.perf_counter() - t0) / len(images) * 1000


def main():
    import ultralytics
    from ultralytics import YOLO

    cfg = load_config()
    imgsz = cfg["entrainement"]["imgsz"]
    fm = load_json(RESULTS / "final_metrics.json")
    if fm is None:
        sys.exit("Lancer d'abord : python src/evaluate.py")
    pt = ROOT / fm["poids"]
    onnx_path = Path(YOLO(pt).export(format="onnx", imgsz=imgsz, simplify=True, dynamic=False))

    images = list_images(SPLIT_DIR / "images" / "test")[:50]
    ms_pt = bench(YOLO(pt), images, imgsz)
    ms_onnx = bench(YOLO(onnx_path, task="detect"), images, imgsz)
    speed = {"cpu_pt_ms": round(ms_pt, 1), "cpu_onnx_ms": round(ms_onnx, 1), "images": len(images),
             "taille_pt_Mo": round(pt.stat().st_size / 1e6, 1),
             "taille_onnx_Mo": round(onnx_path.stat().st_size / 1e6, 1),
             "ultralytics": ultralytics.__version__}
    save_json(speed, RESULTS / "vitesse_cpu.json")
    print("Vitesse CPU (ms/image) :", speed)

    shutil.copy2(pt, APP / "best.pt")
    shutil.copy2(onnx_path, APP / "best.onnx")
    save_json({"seuil": fm["seuil"]["valeur"], "modele": fm["modele"], "experience": fm["meilleure_experience"],
               "test_mAP50": round(fm["test_ultralytics"]["mAP50"], 3),
               "test_rappel_seuil": round(fm["test_seuil_retenu"]["rappel"], 3)}, APP / "config_app.json")

    req = APP / "requirements.txt"
    txt = req.read_text(encoding="utf-8")
    txt = re.sub(r"ultralytics==[\w.]+", f"ultralytics=={ultralytics.__version__}", txt)
    req.write_text(txt, encoding="utf-8")
    print(f"app/ prêt : best.pt, best.onnx, config_app.json (ultralytics=={ultralytics.__version__})")


if __name__ == "__main__":
    main()
