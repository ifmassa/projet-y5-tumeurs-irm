"""Fonctions et chemins partagés par tous les scripts du projet Y5.

Projet Y5 - Détection de tumeurs cérébrales sur IRM (YOLO / Ultralytics).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

# Racine du dépôt (le dossier qui contient src/)
ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "brain-tumor"            # jeu officiel décompressé
SPLIT_DIR = DATA_DIR / "brain-tumor-split"    # jeu re-découpé train/val/test
SPLIT_LISTS = DATA_DIR / "splits"             # listes de fichiers (versionnées)
RESULTS = ROOT / "results"
FIGURES = RESULTS / "figures"
RUNS = ROOT / "runs"

DATASET_URL = "https://github.com/ultralytics/assets/releases/download/v0.0.0/brain-tumor.zip"
IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp"}


def load_config() -> dict:
    """Lit config.yaml (noms, liens, hyperparamètres)."""
    with open(ROOT / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def patient_group(filename: str) -> str:
    """Identifiant de groupe (patient / série) déduit du nom de fichier.

    Les coupes d'un même examen partagent un préfixe :
      - « 00097_65.jpg »   -> « P00097 » (patient 00097, coupe 65)
      - « 62 (3).jpg »     -> « N62 »    (série 62, 3e coupe)
      - « val_1 (12).jpg » -> « V1 »     (lot sans identifiant patient)
    Découper par groupe évite qu'un même patient se retrouve à la fois
    dans l'entraînement et dans le test (fuite de données).
    """
    stem = Path(filename).stem
    m = re.match(r"^(\d{5})_\d+", stem)
    if m:
        return "P" + m.group(1)
    if stem.startswith("val_1"):
        return "V1"
    m = re.match(r"^(\d+)", stem)
    if m:
        return "N" + m.group(1)
    return "X" + stem


def read_labels(label_path: Path) -> list[list[float]]:
    """Lit un fichier d'étiquettes YOLO : [classe, xc, yc, w, h] normalisés."""
    if not label_path.exists():
        return []
    rows = []
    for line in label_path.read_text().splitlines():
        parts = line.split()
        if len(parts) >= 5:
            rows.append([int(parts[0])] + [float(v) for v in parts[1:5]])
    return rows


def label_for(image_path: Path) -> Path:
    """Chemin du fichier .txt associé à une image (convention YOLO)."""
    parts = list(image_path.parts)
    idx = len(parts) - 1 - parts[::-1].index("images")
    parts[idx] = "labels"
    return Path(*parts).with_suffix(".txt")


def list_images(folder: Path) -> list[Path]:
    return sorted(p for p in folder.iterdir() if p.suffix.lower() in IMG_EXT)


def class_names(data_yaml: Path) -> dict[int, str]:
    with open(data_yaml, encoding="utf-8") as f:
        names = yaml.safe_load(f)["names"]
    if isinstance(names, list):
        names = dict(enumerate(names))
    return {int(k): v for k, v in names.items()}


def positive_class_id(names: dict[int, str]) -> int:
    """Classe « tumeur » : « tumor » (version actuelle) ou « positive » (ancienne)."""
    for k, v in names.items():
        if v.lower() in {"tumor", "positive", "tumour"}:
            return k
    return max(names)


def save_json(obj, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def load_json(path: Path, default=None):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default
