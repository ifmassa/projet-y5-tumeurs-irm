"""Exploration du jeu Brain Tumor : effectifs, tailles d'images, boîtes, positions.

Produit les figures results/figures/explo_*.png et results/exploration_stats.json.
Usage :  python src/explore.py   (après src/prepare_split.py)
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plotstyle  # noqa: E402,F401
from plotstyle import GT_COLOR, SERIES, SEQ_CMAP, TEXT2  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from common import (FIGURES, RAW_DIR, RESULTS, SPLIT_DIR, class_names, label_for,  # noqa: E402
                    list_images, patient_group, read_labels, save_json)

SPLITS = ["train", "val", "test"]


def collect():
    rows = []  # une ligne par boîte
    imgs = []  # une ligne par image
    for sp in SPLITS:
        for p in list_images(SPLIT_DIR / "images" / sp):
            w, h = Image.open(p).size
            labs = read_labels(label_for(p))
            imgs.append({"split": sp, "file": p.name, "w": w, "h": h, "n": len(labs),
                         "group": patient_group(p.name)})
            for c, xc, yc, bw, bh in labs:
                rows.append({"split": sp, "cls": c, "xc": xc, "yc": yc, "bw": bw, "bh": bh,
                             "bw_px": bw * w, "bh_px": bh * h, "area": bw * bh})
    return imgs, rows


def main():
    FIGURES.mkdir(parents=True, exist_ok=True)
    names = class_names(SPLIT_DIR / "data.yaml")
    imgs, boxes = collect()
    stats = {"classes": names, "splits": {}}

    for sp in SPLITS:
        I = [r for r in imgs if r["split"] == sp]
        B = [r for r in boxes if r["split"] == sp]
        stats["splits"][sp] = {
            "images": len(I), "boxes": len(B), "patients": len({r["group"] for r in I}),
            "images_sans_boite": sum(r["n"] == 0 for r in I),
            "boites_par_classe": {names[k]: v for k, v in sorted(Counter(b["cls"] for b in B).items())},
            "boites_par_image": dict(sorted(Counter(r["n"] for r in I).items())),
        }
    area = np.array([b["area"] for b in boxes]) * 100
    side = np.sqrt(np.array([b["bw_px"] * b["bh_px"] for b in boxes]))
    sizes = Counter(f"{r['w']}x{r['h']}" for r in imgs)
    stats["global"] = {
        "images": len(imgs), "boites": len(boxes),
        "tailles_images": dict(sizes.most_common()),
        "aire_relative_pct": {"min": float(area.min()), "q1": float(np.percentile(area, 25)),
                              "mediane": float(np.median(area)), "q3": float(np.percentile(area, 75)),
                              "max": float(area.max()), "moyenne": float(area.mean())},
        "cote_equivalent_px": {"mediane": float(np.median(side)), "min": float(side.min()),
                               "max": float(side.max())},
        "petites_boites_pct": float((area < 1.0).mean() * 100),   # < 1 % de l'image
        "centre_x_moyen": float(np.mean([b["xc"] for b in boxes])),
        "centre_y_moyen": float(np.mean([b["yc"] for b in boxes])),
        "groupes_officiel": {
            "train": len({patient_group(p.name) for p in list_images(RAW_DIR / "images" / "train")}),
            "val": len({patient_group(p.name) for p in list_images(RAW_DIR / "images" / "val")}),
        },
    }

    # Figure 1 : effectifs par jeu
    fig, ax = plt.subplots(figsize=(6, 3.2))
    x = np.arange(len(SPLITS))
    ni = [stats["splits"][s]["images"] for s in SPLITS]
    nb = [stats["splits"][s]["boxes"] for s in SPLITS]
    ax.bar(x - 0.2, ni, 0.38, label="Images", color=SERIES[0])
    ax.bar(x + 0.2, nb, 0.38, label="Boîtes « tumor »", color=SERIES[1])
    for i in range(len(SPLITS)):
        ax.text(x[i] - 0.2, ni[i] + 10, str(ni[i]), ha="center", fontsize=9, color=TEXT2)
        ax.text(x[i] + 0.2, nb[i] + 10, str(nb[i]), ha="center", fontsize=9, color=TEXT2)
    ax.set_xticks(x, ["Entraînement", "Validation", "Test"])
    ax.set_ylabel("Effectif")
    ax.set_title("Images et boîtes par jeu (après découpage)")
    ax.legend(loc="upper right")
    fig.savefig(FIGURES / "explo_effectifs.png"); plt.close(fig)

    # Figure 2 : tailles d'images
    fig, ax = plt.subplots(figsize=(6, 3.2))
    labels, vals = zip(*sizes.most_common())
    ax.barh(labels[::-1], vals[::-1], color=SERIES[0])
    for i, v in enumerate(vals[::-1]):
        ax.text(v + 5, i, str(v), va="center", fontsize=9, color=TEXT2)
    ax.set_xlabel("Nombre d'images"); ax.set_title("Résolution des images (largeur x hauteur, pixels)")
    fig.savefig(FIGURES / "explo_tailles.png"); plt.close(fig)

    # Figure 3 : taille des boîtes
    fig, axs = plt.subplots(1, 2, figsize=(9, 3.4))
    axs[0].hist(area, bins=40, color=SERIES[0], edgecolor="white", linewidth=0.5)
    axs[0].axvline(np.median(area), color=SERIES[1], linestyle="--", linewidth=1.5)
    axs[0].text(np.median(area) + 0.2, axs[0].get_ylim()[1] * 0.9, f"médiane {np.median(area):.2f} %",
                color=TEXT2, fontsize=9)
    axs[0].set_xlabel("Aire de la boîte (% de l'image)"); axs[0].set_ylabel("Nombre de boîtes")
    axs[0].set_title("Distribution de l'aire des boîtes")
    axs[1].scatter([b["bw"] for b in boxes], [b["bh"] for b in boxes], s=10, alpha=0.45, color=SERIES[0])
    axs[1].set_xlabel("Largeur normalisée"); axs[1].set_ylabel("Hauteur normalisée")
    axs[1].set_title("Largeur / hauteur des boîtes")
    lim = max(max(b["bw"] for b in boxes), max(b["bh"] for b in boxes)) * 1.05
    axs[1].set_xlim(0, lim); axs[1].set_ylim(0, lim); axs[1].set_aspect("equal")
    fig.tight_layout(); fig.savefig(FIGURES / "explo_boites.png"); plt.close(fig)

    # Figure 4 : position des centres
    fig, ax = plt.subplots(figsize=(4.2, 3.8))
    h = ax.hist2d([b["xc"] for b in boxes], [b["yc"] for b in boxes], bins=20,
                  range=[[0, 1], [0, 1]], cmap=SEQ_CMAP)
    fig.colorbar(h[3], ax=ax, label="Nombre de boîtes")
    ax.invert_yaxis(); ax.set_aspect("equal"); ax.grid(False)
    ax.set_xlabel("x du centre (normalisé)"); ax.set_ylabel("y du centre (normalisé)")
    ax.set_title("Position des tumeurs dans l'image")
    fig.savefig(FIGURES / "explo_positions.png"); plt.close(fig)

    # Figure 5 : coupes par patient
    fig, ax = plt.subplots(figsize=(6, 3.0))
    per_group = Counter(r["group"] for r in imgs if r["group"] != "V1")
    ax.hist(list(per_group.values()), bins=range(1, max(per_group.values()) + 2), color=SERIES[0],
            edgecolor="white", linewidth=0.5)
    ax.set_xlabel("Nombre de coupes du même patient / série"); ax.set_ylabel("Nombre de patients")
    ax.set_title("Plusieurs coupes par patient : risque de fuite si découpage aléatoire")
    fig.savefig(FIGURES / "explo_patients.png"); plt.close(fig)
    stats["global"]["coupes_par_patient"] = {"mediane": float(np.median(list(per_group.values()))),
                                            "max": int(max(per_group.values())),
                                            "lot_V1_sans_id": sum(r["group"] == "V1" for r in imgs)}

    # Figure 6 : exemples annotés (12 images, graine fixe)
    rng = np.random.default_rng(0)
    pick = [imgs[i] for i in rng.choice(len(imgs), 12, replace=False)]
    fig, axs = plt.subplots(3, 4, figsize=(10, 7.8))
    for ax, r in zip(axs.flat, pick):
        p = SPLIT_DIR / "images" / r["split"] / r["file"]
        im = Image.open(p).convert("RGB")
        d = ImageDraw.Draw(im)
        lw = max(2, im.width // 150)
        for c, xc, yc, bw, bh in read_labels(label_for(p)):
            W, H = im.size
            d.rectangle([(xc - bw / 2) * W, (yc - bh / 2) * H, (xc + bw / 2) * W, (yc + bh / 2) * H],
                        outline=GT_COLOR, width=lw)
        ax.imshow(im); ax.set_axis_off()
        ax.set_title(f"{r['file']} ({r['w']}x{r['h']})", fontsize=8, fontweight="normal")
    fig.suptitle("Exemples d'IRM avec la boîte annotée (vert)", fontweight="bold")
    fig.tight_layout(); fig.savefig(FIGURES / "explo_exemples.png"); plt.close(fig)

    # Contrôles qualité : coordonnées valides, boîtes dégénérées, doublons exacts entre jeux
    import hashlib
    hors = sum(1 for b in boxes if not (0 <= b["xc"] - b["bw"] / 2 + 1e-6 and b["xc"] + b["bw"] / 2 <= 1 + 1e-6
                                        and 0 <= b["yc"] - b["bh"] / 2 + 1e-6 and b["yc"] + b["bh"] / 2 <= 1 + 1e-6))
    degen = sum(1 for b in boxes if b["bw_px"] < 4 or b["bh_px"] < 4)
    hashes = {}
    for r in imgs:
        h = hashlib.md5((SPLIT_DIR / "images" / r["split"] / r["file"]).read_bytes()).hexdigest()
        hashes.setdefault(h, []).append(r["split"])
    dup = [v for v in hashes.values() if len(v) > 1]
    stats["qualite"] = {"boites_hors_image": hors, "boites_degenerees_lt4px": degen,
                        "groupes_doublons_exacts": len(dup),
                        "doublons_entre_jeux": sum(1 for v in dup if len(set(v)) > 1)}

    save_json(stats, RESULTS / "exploration_stats.json")
    return stats


if __name__ == "__main__":
    s = main()
    print({k: (v["images"], v["boxes"], v["patients"]) for k, v in s["splits"].items()})
    print(s["global"]["aire_relative_pct"], s["global"]["petites_boites_pct"])
