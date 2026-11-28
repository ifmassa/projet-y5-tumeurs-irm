"""Évaluation finale : choix du modèle, choix du seuil (rappel), test, analyse des erreurs.

1. Meilleure expérience = plus grand mAP50 de VALIDATION (classe tumeur).
2. Seuil de confiance choisi sur la VALIDATION en maximisant F2 (rappel privilégié).
3. Le TEST n'est utilisé qu'ici, une seule fois, avec ce modèle et ce seuil.
4. Faux négatifs (tumeurs manquées) et faux positifs : galeries + tailles.

Usage :  python src/evaluate.py
"""
from __future__ import annotations

import csv
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plotstyle  # noqa: E402,F401
from plotstyle import GT_COLOR, PRED_COLOR, SERIES, TEXT2  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from common import (FIGURES, RESULTS, RUNS, ROOT, SPLIT_DIR, class_names, label_for,  # noqa: E402
                    list_images, load_config, positive_class_id, read_labels, save_json)
from metrics_utils import best_threshold, match_image, sweep, xywhn_to_xyxyn  # noqa: E402


def load_experiments():
    with open(RESULTS / "experiments.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k in ("val_precision", "val_rappel", "val_mAP50", "val_mAP50_95", "parametres_M"):
            r[k] = float(r[k])
    return rows


def predict_split(model, split, pos, imgsz, device):
    samples = []
    for p in list_images(SPLIT_DIR / "images" / split):
        r = model.predict(source=str(p), conf=0.001, imgsz=imgsz, device=device, verbose=False)[0]
        b = r.boxes
        keep = (b.cls.cpu().numpy().astype(int) == pos)
        gt = [l for l in read_labels(label_for(p)) if l[0] == pos]
        samples.append({
            "file": p.name, "path": p,
            "gt": xywhn_to_xyxyn([l[1:] for l in gt]) if gt else np.zeros((0, 4)),
            "pred": b.xyxyn.cpu().numpy()[keep], "conf": b.conf.cpu().numpy()[keep],
        })
    return samples


def draw(sample, thr, iou_thr):
    im = Image.open(sample["path"]).convert("RGB")
    W, H = im.size
    d = ImageDraw.Draw(im)
    lw = max(2, W // 160)
    for g in sample["gt"]:
        d.rectangle([g[0] * W, g[1] * H, g[2] * W, g[3] * H], outline=GT_COLOR, width=lw)
    for box, c in zip(sample["pred"], sample["conf"]):
        if c >= thr:
            d.rectangle([box[0] * W, box[1] * H, box[2] * W, box[3] * H], outline=PRED_COLOR, width=lw)
            d.text((box[0] * W + 2, max(0, box[1] * H - 11)), f"{c:.2f}", fill=PRED_COLOR)
    return im


def gallery(items, title, path, thr, iou_thr, ncol=4):
    if not items:
        return False
    n = len(items)
    nrow = int(np.ceil(n / ncol))
    fig, axs = plt.subplots(nrow, ncol, figsize=(2.6 * ncol, 2.8 * nrow))
    axs = np.atleast_1d(axs).ravel()
    for ax in axs:
        ax.set_axis_off()
    for ax, (s, note) in zip(axs, items):
        ax.imshow(draw(s, thr, iou_thr))
        ax.set_title(f"{s['file']}\n{note}", fontsize=7, fontweight="normal")
    fig.suptitle(title + "  (vert = vérité terrain, orange = prédiction)", fontweight="bold", fontsize=10)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return True


def curves(rows, best_id):
    import pandas as pd
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.6))
    for i, r in enumerate(rows):
        f = RESULTS / "runs" / f"{r['id']}_results.csv"
        if not f.exists():
            continue
        df = pd.read_csv(f)
        df.columns = [c.strip() for c in df.columns]
        axs[0].plot(df["epoch"], df["metrics/mAP50(B)"], color=SERIES[i], linewidth=1.6,
                    label=f"{r['id']} ({r['modele']}, mosaic={r['mosaic']})")
        if r["id"] == best_id:
            axs[1].plot(df["epoch"], df["train/box_loss"], color=SERIES[0], label="train box_loss")
            axs[1].plot(df["epoch"], df["val/box_loss"], color=SERIES[1], label="val box_loss")
            axs[1].plot(df["epoch"], df["train/cls_loss"], color=SERIES[0], linestyle="--", label="train cls_loss")
            axs[1].plot(df["epoch"], df["val/cls_loss"], color=SERIES[1], linestyle="--", label="val cls_loss")
    axs[0].set_title("mAP50 de validation par époque"); axs[0].set_xlabel("Époque"); axs[0].set_ylabel("mAP50")
    axs[0].legend(fontsize=8)
    axs[1].set_title(f"Pertes de {best_id} (meilleur modèle)"); axs[1].set_xlabel("Époque"); axs[1].set_ylabel("Perte")
    axs[1].legend(fontsize=8)
    fig.tight_layout(); fig.savefig(FIGURES / "courbes_apprentissage.png"); plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 3.4))
    x = np.arange(len(rows))
    a = [r["val_mAP50"] for r in rows]; b = [r["val_mAP50_95"] for r in rows]
    ax.bar(x - 0.2, a, 0.38, color=SERIES[0], label="mAP50")
    ax.bar(x + 0.2, b, 0.38, color=SERIES[1], label="mAP50-95")
    for i in range(len(rows)):
        ax.text(x[i] - 0.2, a[i] + 0.01, f"{a[i]:.3f}", ha="center", fontsize=8, color=TEXT2)
        ax.text(x[i] + 0.2, b[i] + 0.01, f"{b[i]:.3f}", ha="center", fontsize=8, color=TEXT2)
    ax.axhline(0.70, color=TEXT2, linestyle=":", linewidth=1.2)
    ax.text(len(rows) - 0.5, 0.715, "objectif mAP50 ≥ 0,70", ha="right", fontsize=8, color=TEXT2)
    ax.set_xticks(x, [f"{r['id']}\n{r['modele']}\nmosaic={r['mosaic']}" for r in rows], fontsize=8)
    ax.set_ylim(0, 1.05); ax.set_ylabel("Score (validation)"); ax.legend(loc="upper left", ncol=2)
    ax.set_title("Comparaison des expériences sur la validation")
    fig.savefig(FIGURES / "comparaison_experiences.png"); plt.close(fig)


def main():
    import torch
    from ultralytics import YOLO

    cfg = load_config()
    tr, sc = cfg["entrainement"], cfg["seuil"]
    beta, iou_thr = float(sc["beta"]), float(sc["iou_match"])
    device = 0 if torch.cuda.is_available() else "cpu"
    data_yaml = SPLIT_DIR / "data.yaml"
    names = class_names(data_yaml)
    pos = positive_class_id(names)

    rows = load_experiments()
    best = max(rows, key=lambda r: (r["val_mAP50"], -r["parametres_M"]))
    print("Meilleure expérience (validation) :", best["id"], best["val_mAP50"])
    curves(rows, best["id"])
    model = YOLO(ROOT / best["poids"])

    # --- seuil choisi sur la validation ---
    val_s = predict_split(model, "val", pos, tr["imgsz"], device)
    vrows = sweep(val_s, iou_thr=iou_thr, beta=beta)
    chosen = best_threshold(vrows, beta)
    thr = chosen["seuil"]
    with open(RESULTS / "seuils_validation.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(vrows[0].keys())); w.writeheader(); w.writerows(vrows)
    fig, ax = plt.subplots(figsize=(6.5, 3.5))
    t = [r["seuil"] for r in vrows]
    ax.plot(t, [r["precision"] for r in vrows], color=SERIES[0], label="Précision")
    ax.plot(t, [r["rappel"] for r in vrows], color=SERIES[1], label="Rappel")
    ax.plot(t, [r[f"f{beta:g}"] for r in vrows], color=SERIES[2], label=f"F{beta:g}")
    ax.axvline(thr, color=TEXT2, linestyle="--", linewidth=1.2)
    ax.text(thr + 0.01, 0.05, f"seuil retenu = {thr:.3f}", fontsize=8, color=TEXT2)
    ax.axvline(0.25, color=TEXT2, linestyle=":", linewidth=1)
    ax.set_xlabel("Seuil de confiance"); ax.set_ylabel("Score (validation)"); ax.set_ylim(0, 1.02)
    ax.set_title("Choix du seuil sur la validation (IoU ≥ %.1f)" % iou_thr); ax.legend(loc="lower left")
    fig.savefig(FIGURES / "seuil_validation.png"); plt.close(fig)

    # --- test : métriques officielles Ultralytics ---
    m = model.val(data=str(data_yaml), split="test", imgsz=tr["imgsz"], device=device,
                  project=str(RUNS), name="test_final", exist_ok=True, plots=True, verbose=False)
    idx = list(m.box.ap_class_index).index(pos) if pos in list(m.box.ap_class_index) else 0
    tdir = Path(m.save_dir)
    for src, dst in [("confusion_matrix.png", "test_confusion_matrix.png"),
                     ("confusion_matrix_normalized.png", "test_confusion_matrix_normalized.png"),
                     ("BoxPR_curve.png", "test_PR_curve.png"), ("PR_curve.png", "test_PR_curve.png"),
                     ("BoxF1_curve.png", "test_F1_curve.png"), ("F1_curve.png", "test_F1_curve.png")]:
        if (tdir / src).exists():
            shutil.copy2(tdir / src, FIGURES / dst)

    # --- test : au seuil retenu et au seuil par défaut 0,25 ---
    test_s = predict_split(model, "test", pos, tr["imgsz"], device)
    at = {r["seuil"]: r for r in sweep(test_s, thresholds=[thr, 0.25], iou_thr=iou_thr, beta=beta)}

    # --- analyse des erreurs au seuil retenu ---
    fn_items, fp_items, tp_items, fn_areas, tp_areas = [], [], [], [], []
    for s in test_s:
        tp, fp, fn, gt_used, is_tp, keep = match_image(s["gt"], s["pred"], s["conf"], thr, iou_thr)
        areas = (s["gt"][:, 2] - s["gt"][:, 0]) * (s["gt"][:, 3] - s["gt"][:, 1]) * 100
        fn_areas += list(areas[~gt_used]); tp_areas += list(areas[gt_used])
        if fn:
            mx = float(s["conf"].max()) if len(s["conf"]) else 0.0
            fn_items.append((s, f"{fn} tumeur(s) manquée(s), conf. max {mx:.2f}"))
        if fp:
            fp_items.append((s, f"{fp} fausse(s) alarme(s)"))
        if tp and not fn and not fp:
            tp_items.append((s, "détection correcte"))
    gallery(fn_items[:12], f"Faux négatifs sur le test (seuil {thr:.3f})", FIGURES / "test_faux_negatifs.png", thr, iou_thr)
    gallery(fp_items[:8], f"Faux positifs sur le test (seuil {thr:.3f})", FIGURES / "test_faux_positifs.png", thr, iou_thr)
    gallery(tp_items[:8], "Détections correctes sur le test", FIGURES / "test_bonnes_detections.png", thr, iou_thr)

    fig, ax = plt.subplots(figsize=(6.5, 3.3))
    bins = np.linspace(0, max(tp_areas + fn_areas + [1]), 25)
    ax.hist(tp_areas, bins=bins, color=SERIES[0], alpha=0.85, label=f"Tumeurs trouvées (n={len(tp_areas)})")
    ax.hist(fn_areas, bins=bins, color=SERIES[1], alpha=0.85, label=f"Tumeurs manquées (n={len(fn_areas)})")
    ax.set_xlabel("Aire de la tumeur annotée (% de l'image)"); ax.set_ylabel("Nombre")
    ax.set_title("Taille des tumeurs trouvées vs manquées (test)"); ax.legend()
    fig.savefig(FIGURES / "test_tailles_fn.png"); plt.close(fig)

    res = {
        "meilleure_experience": best["id"], "modele": best["modele"], "mosaic": best["mosaic"],
        "poids": best["poids"], "classe_positive": names[pos],
        "seuil": {"valeur": thr, "critere": f"max F{beta:g} sur la validation", "validation": chosen},
        "test_ultralytics": {"precision": float(m.box.p[idx]), "rappel": float(m.box.r[idx]),
                             "mAP50": float(m.box.ap50[idx]), "mAP50_95": float(m.box.ap[idx]),
                             "vitesse_ms": {k: float(v) for k, v in m.speed.items()}},
        "test_seuil_retenu": at[thr], "test_seuil_0_25": at[0.25],
        "erreurs_test": {
            "images_test": len(test_s), "tumeurs_test": int(sum(len(s["gt"]) for s in test_s)),
            "images_avec_fn": len(fn_items), "images_avec_fp": len(fp_items),
            "aire_mediane_trouvees_pct": float(np.median(tp_areas)) if tp_areas else None,
            "aire_mediane_manquees_pct": float(np.median(fn_areas)) if fn_areas else None,
            "fichiers_fn": [s["file"] for s, _ in fn_items],
        },
        "objectif_mAP50_val_0_70_atteint": best["val_mAP50"] >= 0.70,
        "val_mAP50_meilleur": best["val_mAP50"],
    }
    save_json(res, RESULTS / "final_metrics.json")
    print("Seuil retenu :", thr, "| test mAP50 :", round(res["test_ultralytics"]["mAP50"], 4),
          "| rappel au seuil :", round(at[thr]["rappel"], 4))


if __name__ == "__main__":
    main()
