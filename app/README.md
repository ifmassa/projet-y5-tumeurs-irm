---
title: Detection de tumeurs cerebrales IRM (YOLO11)
emoji: 🧠
colorFrom: gray
colorTo: blue
sdk: gradio
sdk_version: 6.32.0
python_version: "3.12"
app_file: app.py
pinned: false
license: agpl-3.0
---

# Détection de tumeurs cérébrales sur IRM — projet Y5

Démonstration pédagogique d'un détecteur YOLO11 entraîné sur le jeu *Brain Tumor* (Ultralytics).
L'utilisateur dépose une coupe IRM ; la zone suspecte est encadrée avec sa confiance.

**Outil pédagogique : ne pas utiliser pour un diagnostic.**

Fichiers : `app.py` (Gradio), `best.pt` (poids YOLO), `config_app.json` (seuil retenu),
`requirements.txt`, `packages.txt`, `exemples/`.
Lancement local : `pip install gradio ultralytics` puis `python app.py`.
