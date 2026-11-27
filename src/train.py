"""Entraînement des expériences définies dans config.yaml (E1..E4).

Chaque expérience ne change qu'un paramètre par rapport à sa référence.
Les métriques sont mesurées sur la VALIDATION (jamais sur le test ici).
Résultat : results/experiments.csv + courbes results/runs/<id>_results.csv

Usage :  python src/train.py            (toutes les expériences)
         python src/train.py E1 E3      (sélection)
"""
from __future__ import annotations

import csv
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RESULTS, RUNS, SPLIT_DIR, class_names, load_config, positive_class_id  # noqa: E402


def run_one(exp: dict, tr: dict, data_yaml: Path, device) -> dict:
    from ultralytics import YOLO

    model = YOLO(exp["modele"])          # poids pré-entraînés COCO (transfer learning)
    n_params = sum(p.numel() for p in model.model.parameters())
    t0 = time.time()
    model.train(
        data=str(data_yaml), epochs=tr["epochs"], patience=tr["patience"], imgsz=tr["imgsz"],
        batch=tr["batch"], seed=tr["seed"], deterministic=True, mosaic=exp["mosaic"],
        project=str(RUNS), name=exp["id"], exist_ok=True, device=device, plots=True, verbose=False,
    )
    minutes = (time.time() - t0) / 60
    save_dir = Path(model.trainer.save_dir)
    best = YOLO(save_dir / "weights" / "best.pt")
    m = best.val(data=str(data_yaml), split="val", imgsz=tr["imgsz"], device=device,
                 project=str(RUNS), name=f"{exp['id']}_val", exist_ok=True, plots=True, verbose=False)

    names = class_names(data_yaml)
    pos = positive_class_id(names)
    idx = list(m.box.ap_class_index).index(pos) if pos in list(m.box.ap_class_index) else 0
    epochs_done = sum(1 for _ in open(save_dir / "results.csv")) - 1

    (RESULTS / "runs").mkdir(parents=True, exist_ok=True)
    shutil.copy2(save_dir / "results.csv", RESULTS / "runs" / f"{exp['id']}_results.csv")
    return {
        "id": exp["id"], "modele": exp["modele"].replace(".pt", ""), "mosaic": exp["mosaic"],
        "description": exp["description"], "epochs_effectues": epochs_done,
        "parametres_M": round(n_params / 1e6, 2), "duree_min": round(minutes, 1),
        "val_precision": round(float(m.box.p[idx]), 4), "val_rappel": round(float(m.box.r[idx]), 4),
        "val_mAP50": round(float(m.box.ap50[idx]), 4), "val_mAP50_95": round(float(m.box.ap[idx]), 4),
        "inference_ms_gpu": round(float(m.speed.get("inference", float("nan"))), 2),
        "poids": str((save_dir / "weights" / "best.pt").relative_to(RUNS.parent)),
    }


def main(selection: list[str]) -> None:
    import torch
    cfg = load_config()
    tr = cfg["entrainement"]
    data_yaml = SPLIT_DIR / "data.yaml"
    if not data_yaml.exists():
        sys.exit("Lancer d'abord : python src/prepare_split.py")
    device = 0 if torch.cuda.is_available() else "cpu"
    print("Matériel :", torch.cuda.get_device_name(0) if device == 0 else "CPU")

    out = RESULTS / "experiments.csv"
    rows = {}
    if out.exists():
        with open(out, encoding="utf-8") as f:
            rows = {r["id"]: r for r in csv.DictReader(f)}
    for exp in tr["experiences"]:
        if selection and exp["id"] not in selection:
            continue
        print(f"\n===== {exp['id']} : {exp['description']} =====")
        rows[exp["id"]] = run_one(exp, tr, data_yaml, device)
        rows[exp["id"]]["materiel"] = torch.cuda.get_device_name(0) if device == 0 else "CPU"
        print(rows[exp["id"]])
        with open(out, "w", newline="", encoding="utf-8") as f:   # sauvegarde après chaque run
            keys = list(next(iter(rows.values())).keys())
            w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
            w.writeheader()
            for k in sorted(rows):
                w.writerow(rows[k])
    print(f"\nTableau des expériences : {out}")


if __name__ == "__main__":
    main(sys.argv[1:])
