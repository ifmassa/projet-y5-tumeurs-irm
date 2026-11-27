"""Appariement prédictions / vérité terrain et balayage du seuil de confiance.

Indépendant d'Ultralytics (numpy seulement) pour pouvoir être testé seul.
Boîtes au format xyxy normalisé [0, 1].
"""
from __future__ import annotations

import numpy as np


def xywhn_to_xyxyn(b):
    b = np.asarray(b, dtype=float).reshape(-1, 4)
    return np.stack([b[:, 0] - b[:, 2] / 2, b[:, 1] - b[:, 3] / 2,
                     b[:, 0] + b[:, 2] / 2, b[:, 1] + b[:, 3] / 2], axis=1)


def iou_matrix(a, b):
    a = np.asarray(a, float).reshape(-1, 4)
    b = np.asarray(b, float).reshape(-1, 4)
    if len(a) == 0 or len(b) == 0:
        return np.zeros((len(a), len(b)))
    x1 = np.maximum(a[:, None, 0], b[None, :, 0]); y1 = np.maximum(a[:, None, 1], b[None, :, 1])
    x2 = np.minimum(a[:, None, 2], b[None, :, 2]); y2 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    area_a = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    area_b = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return inter / (area_a[:, None] + area_b[None, :] - inter + 1e-12)


def match_image(gt, pred, conf, thr, iou_thr=0.5):
    """Appariement glouton (confiance décroissante) pour un seuil donné.

    Renvoie (tp, fp, fn, gt_matched[bool], pred_is_tp[bool] pour les préd. gardées, keep_idx).
    """
    gt = np.asarray(gt, float).reshape(-1, 4)
    keep = np.where(np.asarray(conf) >= thr)[0]
    keep = keep[np.argsort(-np.asarray(conf)[keep])]
    p = np.asarray(pred, float).reshape(-1, 4)[keep]
    ious = iou_matrix(p, gt)
    gt_used = np.zeros(len(gt), bool)
    is_tp = np.zeros(len(p), bool)
    for i in range(len(p)):
        if len(gt) == 0:
            break
        cand = np.where(~gt_used & (ious[i] >= iou_thr))[0]
        if len(cand):
            j = cand[np.argmax(ious[i, cand])]
            gt_used[j] = True
            is_tp[i] = True
    tp = int(is_tp.sum())
    return tp, int(len(p) - tp), int(len(gt) - tp), gt_used, is_tp, keep


def fbeta(p, r, beta):
    b2 = beta * beta
    return (1 + b2) * p * r / (b2 * p + r) if (p + r) > 0 else 0.0


def sweep(samples, thresholds=None, iou_thr=0.5, beta=2.0):
    """samples : liste de dict {gt: (n,4), pred: (m,4), conf: (m,)}.

    Pour chaque seuil : précision, rappel (boîtes), F1, F-beta, et
    rappel « image » = part des images dont au moins une tumeur est trouvée.
    """
    if thresholds is None:
        thresholds = np.round(np.arange(0.05, 0.951, 0.025), 3)
    rows = []
    for t in thresholds:
        TP = FP = FN = 0
        img_hit = 0
        n_img_pos = 0
        for s in samples:
            tp, fp, fn, *_ = match_image(s["gt"], s["pred"], s["conf"], t, iou_thr)
            TP += tp; FP += fp; FN += fn
            if len(s["gt"]):
                n_img_pos += 1
                img_hit += tp > 0
        P = TP / (TP + FP) if TP + FP else 1.0
        R = TP / (TP + FN) if TP + FN else 0.0
        rows.append({"seuil": float(t), "precision": P, "rappel": R, "f1": fbeta(P, R, 1.0),
                     f"f{beta:g}": fbeta(P, R, beta), "tp": TP, "fp": FP, "fn": FN,
                     "rappel_image": img_hit / n_img_pos if n_img_pos else 0.0})
    return rows


def best_threshold(rows, beta=2.0):
    key = f"f{beta:g}"
    best = max(rows, key=lambda r: (round(r[key], 6), -r["seuil"]))
    return best
