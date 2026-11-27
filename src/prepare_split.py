"""Téléchargement du jeu Brain Tumor (Ultralytics) et découpage train / val / test.

Le jeu officiel ne contient que train et val. On prélève un jeu de TEST dans
train, **par patient** (toutes les coupes d'un patient vont du même côté), avec
une graine fixe. La validation officielle est conservée telle quelle : elle sert
à choisir le modèle et le seuil ; le test n'est utilisé qu'une fois, à la fin.

Usage :  python src/prepare_split.py
"""
from __future__ import annotations

import random
import shutil
import sys
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (DATA_DIR, DATASET_URL, RAW_DIR, ROOT, SPLIT_DIR, SPLIT_LISTS,  # noqa: E402
                    class_names, label_for, list_images, load_config, patient_group)


def download() -> None:
    """Télécharge et décompresse brain-tumor.zip (~4 Mo) si nécessaire."""
    if (RAW_DIR / "images" / "train").exists():
        print(f"Jeu déjà présent : {RAW_DIR.relative_to(ROOT)}")
        return
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    zpath = DATA_DIR / "brain-tumor.zip"
    if not zpath.exists():
        print(f"Téléchargement de {DATASET_URL} ...")
        urllib.request.urlretrieve(DATASET_URL, zpath)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zpath) as z:
        z.extractall(RAW_DIR)
    print(f"Décompressé dans {RAW_DIR.relative_to(ROOT)}")


def split(seed: int, test_fraction: float) -> dict:
    train_imgs = list_images(RAW_DIR / "images" / "train")
    val_imgs = list_images(RAW_DIR / "images" / "val")
    total = len(train_imgs) + len(val_imgs)

    groups = defaultdict(list)
    for p in train_imgs:
        groups[patient_group(p.name)].append(p)

    # Le lot « V1 » (val_1 (n).jpg) n'a pas d'identifiant patient : on ne peut
    # pas garantir l'absence de fuite, il reste donc entièrement en train.
    candidates = sorted(g for g in groups if g != "V1")
    rng = random.Random(seed)
    rng.shuffle(candidates)

    target = round(test_fraction * total)
    test_groups, n_test = [], 0
    for g in candidates:
        if n_test >= target:
            break
        test_groups.append(g)
        n_test += len(groups[g])

    test_set = {p for g in test_groups for p in groups[g]}
    final = {
        "train": [p for p in train_imgs if p not in test_set],
        "val": val_imgs,
        "test": sorted(test_set),
    }

    # Contrôle anti-fuite : aucun patient commun entre les trois jeux
    gsets = {k: {patient_group(p.name) for p in v} for k, v in final.items()}
    assert not (gsets["train"] & gsets["test"]), "fuite train/test"
    assert not (gsets["val"] & gsets["test"]), "fuite val/test"
    assert not (gsets["train"] & gsets["val"]), "fuite train/val"

    # Copie physique dans data/brain-tumor-split/{images,labels}/{train,val,test}
    if SPLIT_DIR.exists():
        shutil.rmtree(SPLIT_DIR)
    SPLIT_LISTS.mkdir(parents=True, exist_ok=True)
    for name, imgs in final.items():
        (SPLIT_DIR / "images" / name).mkdir(parents=True)
        (SPLIT_DIR / "labels" / name).mkdir(parents=True)
        for p in imgs:
            shutil.copy2(p, SPLIT_DIR / "images" / name / p.name)
            lab = label_for(p)
            if lab.exists():
                shutil.copy2(lab, SPLIT_DIR / "labels" / name / lab.name)
        (SPLIT_LISTS / f"{name}.txt").write_text("\n".join(p.name for p in imgs) + "\n", encoding="utf-8")

    names = class_names(RAW_DIR / "brain-tumor.yaml")
    lines = [f"path: {SPLIT_DIR.as_posix()}", "train: images/train", "val: images/val",
             "test: images/test", "names:"] + [f"  {k}: {v}" for k, v in names.items()]
    (SPLIT_DIR / "data.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")

    summary = {
        "seed": seed, "test_fraction": test_fraction,
        "images": {k: len(v) for k, v in final.items()},
        "patients": {k: len(v) for k, v in gsets.items()},
        "test_groups": sorted(test_groups),
    }
    print("Découpage :", summary["images"], "| groupes patients :", summary["patients"])
    return summary


if __name__ == "__main__":
    from common import RESULTS, save_json  # noqa: E402
    cfg = load_config()["donnees"]
    download()
    s = split(cfg["seed"], cfg["test_fraction"])
    save_json(s, RESULTS / "split_summary.json")
    print(f"data.yaml écrit : {(SPLIT_DIR / 'data.yaml').relative_to(ROOT)}")
