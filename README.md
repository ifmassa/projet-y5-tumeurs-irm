# Projet Y5 — Détection de tumeurs cérébrales sur IRM (YOLO11)

Cours *Application à la reconnaissance des formes*, Master 2 — Projets YOLO : détection d'objets.

**Objectif** : aide pédagogique à la lecture d'IRM. Un détecteur YOLO11 (Ultralytics) localise la zone suspecte sur une
coupe IRM. Il est entraîné sur le jeu *Brain Tumor Detection* (Ultralytics) et déployé gratuitement sur Hugging Face Spaces.

| | |
|---|---|
| Application en ligne | https://huggingface.co/spaces/&lt;utilisateur&gt;/detection-tumeurs-irm |
| Rapport | [`rapport/ProjetY5_Nom1_Nom2_rapport.pdf`](rapport/) (et `.docx`) |
| Équipe | Prénom1 Nom1, Prénom2 Nom2 |

> ⚠️ Outil pédagogique : ne pas utiliser pour un diagnostic.

## Résultats principaux

<!-- RESULTATS -->
*Résultats à venir : exécuter les notebooks 02 et 03 sur Colab, puis `python src/build_report.py`.*
<!-- /RESULTATS -->

Objectif du sujet : mAP50 de validation ≥ 0,70 pour la classe positive (ici `tumor`) et analyse du rappel.

<!-- Ajouter ici la capture de l'application : ![Application](app/capture_app.png) -->

## Données

- 1 115 coupes IRM, 1 180 boîtes, **une classe `tumor`** (version actuelle du jeu ; le sujet décrit une ancienne
  version à deux classes `negative` / `positive`, et le code gère les deux).
- Toutes les images contiennent une tumeur. Les boîtes sont petites (aire médiane 1,4 % de l'image).
- Le test est **prélevé par patient** dans l'entraînement officiel (graine 42) pour éviter les fuites entre coupes d'un
  même examen : train 859 / val 121 / test 135 images (126 / 25 / 32 patients). Détails dans [`data/README.md`](data/README.md).

## Expériences (une modification à la fois)

| Id | Modèle | Mosaïque | Question |
|---|---|---|---|
| E1 | YOLO11n (COCO) | 1.0 | référence |
| E2 | YOLO11s (COCO) | 1.0 | modèle plus grand |
| E3 | YOLO11n | 0.0 | effet de la mosaïque |
| E4 | YOLO11s | 0.0 | effet de la mosaïque |

Le modèle est choisi sur la validation (mAP50). Le seuil de confiance est aussi choisi sur la validation en maximisant F2,
qui privilégie le rappel. Le test n'est évalué qu'une fois.

## Organisation du dépôt

```
README.md            ce fichier
requirements.txt     bibliothèques (Python 3.9-3.13)
config.yaml          noms, liens, hyperparamètres, plan d'expériences
notebooks/           01_exploration (exécuté), 02_entrainement_colab, 03_evaluation_export_colab
src/                 prepare_split, explore, train, evaluate, export, build_report, ...
app/                 application Gradio déployée (app.py, requirements.txt, packages.txt, README.md, exemples/)
results/             tableaux et figures produits par les scripts (versionnés)
rapport/             rapport .docx et .pdf
data/README.md       comment obtenir les données (non versionnées) ; data/splits/ : listes train/val/test
```

## Réinstaller et relancer

**Sur Google Colab (recommandé, GPU T4 gratuit)** : ouvrir `notebooks/02_entrainement_colab.ipynb`, renseigner l'URL du
dépôt dans la première cellule, choisir *Exécution > Modifier le type d'exécution > GPU*, tout exécuter, puis faire de même
avec `notebooks/03_evaluation_export_colab.ipynb`. Récupérer `resultats_y5.zip` et le décompresser dans le dépôt.

**En local** (Python 3.9 à 3.13) :

```bash
pip install -r requirements.txt
python src/prepare_split.py      # téléchargement (~4 Mo) + découpage par patient
python src/explore.py            # statistiques et figures des données
python src/train.py              # E1..E4 (GPU conseillé)
python src/evaluate.py           # choix du modèle et du seuil, test, analyse des erreurs
python src/export.py             # ONNX, vitesse CPU, copie du modèle dans app/
python src/build_report.py       # rapport DOCX + PDF (LibreOffice) avec les résultats
```

Avant `build_report.py`, compléter `config.yaml` (noms, liens GitHub / Hugging Face, temps de réponse mesuré en ligne) et
ajouter une capture `app/capture_app.png`.

## Déploiement (Hugging Face Spaces + Gradio)

1. Créer un Space (SDK **Gradio**, matériel *CPU basic*, public).
2. Envoyer le contenu de `app/` : `app.py`, `best.pt`, `config_app.json`, `requirements.txt`, `packages.txt`, `README.md`
   (l'en-tête configure le Space), `exemples/`.
3. Attendre l'état *Running*, puis tester avec les exemples **et avec des coupes qui ne viennent pas du jeu de données**.

Test local : `cd app && pip install gradio ultralytics && python app.py`, puis ouvrir http://127.0.0.1:7860.

## Licence et références

Jeu de données *Brain Tumor* © Ultralytics, licence AGPL-3.0 ; Ultralytics YOLO11 (AGPL-3.0).
Code du projet sous licence AGPL-3.0 pour rester compatible.
