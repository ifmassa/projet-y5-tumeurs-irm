# Données — Brain Tumor (Ultralytics)

Les images ne sont pas versionnées. Pour les obtenir :

```bash
python src/prepare_split.py
```

Le script télécharge `brain-tumor.zip` (~4 Mo) depuis
<https://github.com/ultralytics/assets/releases/download/v0.0.0/brain-tumor.zip>
(c'est l'archive utilisée par `data="brain-tumor.yaml"` dans Ultralytics), la décompresse dans
`data/brain-tumor/`, puis crée `data/brain-tumor-split/` avec trois jeux :

| Jeu | Images | Patients / séries | Origine |
|---|---|---|---|
| train | 859 | 126 | train officiel moins le test |
| val | 121 | 25 | val officiel, inchangé |
| test | 135 | 32 | prélevé dans le train officiel **par patient** (graine 42) |

Les listes exactes de fichiers sont versionnées dans `data/splits/{train,val,test}.txt`.

- Licence du jeu : AGPL-3.0 (fichier `LICENSE.txt` de l'archive).
- Version utilisée : 1 classe `tumor`, 994 + 121 images, toutes annotées (vérifié le 26/11/2026).
  Le sujet décrit une ancienne version à deux classes (`negative`, `positive`) : le code gère les deux.
