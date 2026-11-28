"""Génère le rapport ProjetY5_<Nom1>_<Nom2>_rapport.docx (+ .pdf) à partir des résultats.

Toutes les valeurs chiffrées sont lues dans results/ (produits par les scripts du
dépôt). Tant qu'un résultat n'existe pas (entraînement non lancé), la section
correspondante affiche un encadré « en attente » au lieu d'un chiffre inventé.
Le README est mis à jour avec le même tableau de résultats.

Usage :  python src/build_report.py
"""
from __future__ import annotations

import csv
import datetime as dt
import math
import platform
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import FIGURES, RESULTS, ROOT, load_config, load_json  # noqa: E402

BLUE = RGBColor(0x1B, 0x3A, 0x5C)
GREY = RGBColor(0x59, 0x59, 0x59)
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
        "octobre", "novembre", "décembre"]


# --------------------------------------------------------------------- utilitaires de format
def fr(x, d=3):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "–"
    return f"{x:.{d}f}".replace(".", ",")


def pct(x, d=1):
    return fr(100 * x, d) + " %"


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, c - h), min(1.0, c + h))


# --------------------------------------------------------------------- document
class Rapport:
    def __init__(self):
        self.doc = Document()
        self.nfig = 0
        self.ntab = 0
        self.figs = {}
        self.tabs = {}
        self._styles()

    # ---- styles et mise en page
    def _styles(self):
        d = self.doc
        sec = d.sections[0]
        sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
        sec.top_margin = sec.bottom_margin = Cm(2.3)
        sec.left_margin = sec.right_margin = Cm(2.4)
        st = d.styles
        normal = st["Normal"]
        normal.font.name = "Calibri"
        normal.font.size = Pt(11)
        normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
        normal.paragraph_format.space_after = Pt(6)
        normal.paragraph_format.line_spacing = 1.15
        for name, size, before, after in (("Heading 1", 16, 18, 8), ("Heading 2", 13, 12, 6), ("Heading 3", 11.5, 10, 4)):
            h = st[name]
            h.font.name = "Calibri"
            rpr = h.element.get_or_add_rPr()
            rf = rpr.find(qn("w:rFonts"))
            if rf is None:
                rf = OxmlElement("w:rFonts"); rpr.append(rf)
            for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
                rf.set(qn(a), "Calibri")
            for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
                if rf.get(qn(a)) is not None:
                    del rf.attrib[qn(a)]
            h.font.size = Pt(size)
            h.font.bold = True
            h.font.color.rgb = BLUE
            h.paragraph_format.space_before = Pt(before)
            h.paragraph_format.space_after = Pt(after)
            h.paragraph_format.keep_with_next = True
        cap = st["Caption"]
        cap.font.name = "Calibri"; cap.font.size = Pt(9.5); cap.font.italic = True
        cap.font.color.rgb = GREY; cap.font.bold = False
        cap.paragraph_format.space_after = Pt(10)
        # mise à jour des champs à l'ouverture dans Word (table des matières)
        settings = d.settings.element
        uf = OxmlElement("w:updateFields"); uf.set(qn("w:val"), "true"); settings.append(uf)

    # ---- éléments de texte
    def h1(self, t, page_break=True):
        if page_break:
            self.page_break()
        return self.doc.add_heading(t, level=1)

    def h2(self, t):
        return self.doc.add_heading(t, level=2)

    def h3(self, t):
        return self.doc.add_heading(t, level=3)

    def p(self, text="", bold_prefix=None, align=None, size=None, italic=False, color=None, after=None):
        para = self.doc.add_paragraph()
        if bold_prefix:
            r = para.add_run(bold_prefix); r.bold = True
            if size: r.font.size = Pt(size)
        self._rich(para, text, size=size, italic=italic, color=color)
        if align == "center":
            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif align == "left":
            para.alignment = WD_ALIGN_PARAGRAPH.LEFT
        elif align == "justify" or align is None:
            para.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        if after is not None:
            para.paragraph_format.space_after = Pt(after)
        return para

    def _rich(self, para, text, size=None, italic=False, color=None):
        """**gras** et `code` simples dans le texte."""
        for part in re.split(r"(\*\*[^*]+\*\*|`[^`]+`|\*[^*\s][^*]*\*)", text):
            if not part:
                continue
            if part.startswith("**"):
                r = para.add_run(part[2:-2]); r.bold = True
            elif part.startswith("*") and part.endswith("*") and len(part) > 2:
                r = para.add_run(part[1:-1]); r.italic = True
            elif part.startswith("`"):
                r = para.add_run(part[1:-1]); r.font.name = "Consolas"; r.font.size = Pt(9.5)
            else:
                r = para.add_run(part)
            if size and not part.startswith("`"):
                r.font.size = Pt(size)
            if italic:
                r.italic = True
            if color is not None:
                r.font.color.rgb = color

    def bullets(self, items, style="List Bullet"):
        for it in items:
            para = self.doc.add_paragraph(style=style)
            self._rich(para, it)
            para.paragraph_format.space_after = Pt(3)

    def numbered(self, items):
        self.bullets(items, "List Number")

    def code(self, text):
        for line in text.strip("\n").split("\n"):
            para = self.doc.add_paragraph()
            para.paragraph_format.space_after = Pt(0)
            para.paragraph_format.line_spacing = 1.0
            para.paragraph_format.left_indent = Cm(0.4)
            r = para.add_run(line if line else " ")
            r.font.name = "Consolas"; r.font.size = Pt(8.5)
            self._shade(para, "F3F3F3")
        self.doc.add_paragraph().paragraph_format.space_after = Pt(2)

    def _shade(self, para, color):
        ppr = para._p.get_or_add_pPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), color)
        ppr.append(shd)

    def attente(self, text, titre="En attente des résultats d'entraînement. ", auto=True):
        para = self.doc.add_paragraph()
        r = para.add_run(titre)
        r.bold = True; r.font.color.rgb = RGBColor(0x9C, 0x4A, 0x00)
        self._rich(para, text + (" Cette partie est remplie automatiquement par `src/build_report.py` après "
                   "exécution des notebooks 02 et 03 sur Google Colab." if auto else ""))
        self._shade(para, "FDF0E3")
        para.paragraph_format.left_indent = Cm(0.3); para.paragraph_format.right_indent = Cm(0.3)
        para.paragraph_format.space_before = Pt(4); para.paragraph_format.space_after = Pt(10)

    def page_break(self):
        self.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    # ---- figures et tableaux numérotés
    def F(self, key):
        if key not in self.figs:
            self.nfig += 1; self.figs[key] = self.nfig
        return f"figure {self.figs[key]}"

    def T(self, key):
        if key not in self.tabs:
            self.ntab += 1; self.tabs[key] = self.ntab
        return f"tableau {self.tabs[key]}"

    def figure(self, key, path, caption, width_cm=15.5):
        path = Path(path)
        if not path.exists():
            return False
        self.F(key)
        para = self.doc.add_paragraph(); para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        para.paragraph_format.keep_with_next = True
        para.add_run().add_picture(str(path), width=Cm(width_cm))
        c = self.doc.add_paragraph(f"Figure {self.figs[key]} – {caption}", style="Caption")
        c.alignment = WD_ALIGN_PARAGRAPH.CENTER
        return True

    def table(self, key, headers, rows, caption, widths_cm=None, font=9.5, align_num=True):
        self.T(key)
        c = self.doc.add_paragraph(f"Tableau {self.tabs[key]} – {caption}", style="Caption")
        c.alignment = WD_ALIGN_PARAGRAPH.CENTER
        c.paragraph_format.keep_with_next = True
        c.paragraph_format.space_after = Pt(3)
        t = self.doc.add_table(rows=1, cols=len(headers))
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        if widths_cm is None:
            widths_cm = [16.2 / len(headers)] * len(headers)
        for i, h in enumerate(headers):
            cell = t.rows[0].cells[i]
            cell.text = ""
            r = cell.paragraphs[0].add_run(str(h)); r.bold = True; r.font.size = Pt(font)
            r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            self._cell_shade(cell, "1B3A5C")
        for ri, row in enumerate(rows):
            cells = t.add_row().cells
            for i, v in enumerate(row):
                cells[i].text = ""
                para = cells[i].paragraphs[0]
                self._rich(para, str(v), size=font)
                if align_num and i > 0 and re.fullmatch(r"[-+–]?[\d\s,.%]+(\s?(min|ms|Mo|M))?", str(v).strip() or "x"):
                    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                if ri % 2 == 1:
                    self._cell_shade(cells[i], "EEF3F8")
        for row in t.rows:
            for i, w in enumerate(widths_cm):
                row.cells[i].width = Cm(w)
                for para in row.cells[i].paragraphs:
                    para.paragraph_format.space_after = Pt(1)
                    para.paragraph_format.line_spacing = 1.0
        t.autofit = False
        tw = int(sum(widths_cm) * 567)
        tblpr = t._tbl.tblPr
        tblw = tblpr.find(qn("w:tblW"))
        if tblw is None:
            tblw = OxmlElement("w:tblW"); tblpr.append(tblw)
        tblw.set(qn("w:w"), str(tw)); tblw.set(qn("w:type"), "dxa")
        lay = OxmlElement("w:tblLayout"); lay.set(qn("w:type"), "fixed"); tblpr.append(lay)
        for gc, w in zip(t._tbl.tblGrid.findall(qn("w:gridCol")), widths_cm):
            gc.set(qn("w:w"), str(int(w * 567)))
        for i_row, row in enumerate(t.rows):           # tableau insécable (une page)
            trpr_ = row._tr.get_or_add_trPr()
            cs = OxmlElement("w:cantSplit"); cs.set(qn("w:val"), "true"); trpr_.append(cs)
            if i_row < len(t.rows) - 1:
                for cell in row.cells:
                    for para in cell.paragraphs:
                        para.paragraph_format.keep_with_next = True
        # en-tête répété
        trpr = t.rows[0]._tr.get_or_add_trPr()
        th = OxmlElement("w:tblHeader"); th.set(qn("w:val"), "true"); trpr.append(th)
        self.doc.add_paragraph().paragraph_format.space_after = Pt(4)
        return t

    def _cell_shade(self, cell, color):
        tcpr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), color)
        tcpr.append(shd)

    # ---- champs
    def _field(self, para, instr, placeholder=""):
        r = para.add_run(); f = OxmlElement("w:fldChar"); f.set(qn("w:fldCharType"), "begin"); r._r.append(f)
        r = para.add_run(); it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = instr
        r._r.append(it)
        r = para.add_run(); f = OxmlElement("w:fldChar"); f.set(qn("w:fldCharType"), "separate"); r._r.append(f)
        para.add_run(placeholder)
        r = para.add_run(); f = OxmlElement("w:fldChar"); f.set(qn("w:fldCharType"), "end"); r._r.append(f)

    def toc(self):
        para = self.doc.add_paragraph()
        self._field(para, 'TOC \\o "1-2" \\h \\z \\u',
                    "Table des matières : clic droit > Mettre à jour les champs (F9).")

    def hyperlink(self, para, url, text=None):
        part = para.part
        rid = part.relate_to(url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
                             is_external=True)
        h = OxmlElement("w:hyperlink"); h.set(qn("r:id"), rid)
        r = OxmlElement("w:r"); rpr = OxmlElement("w:rPr")
        c = OxmlElement("w:color"); c.set(qn("w:val"), "1F5FAF"); rpr.append(c)
        u = OxmlElement("w:u"); u.set(qn("w:val"), "single"); rpr.append(u)
        r.append(rpr); t = OxmlElement("w:t"); t.text = text or url; r.append(t); h.append(r)
        para._p.append(h)

    def footer(self, titre):
        for sec in self.doc.sections:
            sec.different_first_page_header_footer = True
            fp = sec.footer.paragraphs[0]
            fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = fp.add_run(f"{titre} — page "); r.font.size = Pt(8.5); r.font.color.rgb = GREY
            self._field(fp, "PAGE", "1")
            for run in fp.runs:
                run.font.size = Pt(8.5); run.font.color.rgb = GREY

    def save(self, path):
        self.doc.save(str(path))


# --------------------------------------------------------------------- données
def load_all():
    cfg = load_config()
    xp = None
    if (RESULTS / "experiments.csv").exists():
        with open(RESULTS / "experiments.csv", encoding="utf-8") as f:
            xp = list(csv.DictReader(f))
        for r in xp:
            for k in ("val_precision", "val_rappel", "val_mAP50", "val_mAP50_95", "parametres_M", "duree_min",
                      "inference_ms_gpu"):
                try:
                    r[k] = float(r[k])
                except (KeyError, ValueError):
                    r[k] = float("nan")
            r["epochs_effectues"] = int(float(r.get("epochs_effectues", 0) or 0))
        xp = sorted(xp, key=lambda r: r["id"])
    seuils = None
    if (RESULTS / "seuils_validation.csv").exists():
        with open(RESULTS / "seuils_validation.csv", encoding="utf-8") as f:
            seuils = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(f)]
    return {
        "cfg": cfg, "E": load_json(RESULTS / "exploration_stats.json"), "S": load_json(RESULTS / "split_summary.json"),
        "X": xp, "FM": load_json(RESULTS / "final_metrics.json"), "V": load_json(RESULTS / "vitesse_cpu.json"),
        "SEUILS": seuils,
    }


def nom(m):
    return str(m).replace("yolo", "YOLO")


def xp_by_id(X, i):
    return next((r for r in X if r["id"] == i), None) if X else None


def compare(a, b, what):
    """Phrase comparant deux expériences (b par rapport à a) sur la validation."""
    if not a or not b:
        return ""
    d50 = b["val_mAP50"] - a["val_mAP50"]
    d95 = b["val_mAP50_95"] - a["val_mAP50_95"]
    dr = b["val_rappel"] - a["val_rappel"]
    if abs(d50) < 0.005:
        verbe = "ne change pratiquement pas le mAP50"
    elif d50 > 0:
        verbe = "améliore le mAP50"
    else:
        verbe = "dégrade le mAP50"
    return (f"{what} ({b['id']} vs {a['id']}) {verbe} de validation ({fr(a['val_mAP50'])} → {fr(b['val_mAP50'])}, "
            f"soit {'+' if d50 >= 0 else ''}{fr(d50)}) ; le mAP50-95 varie de {'+' if d95 >= 0 else ''}{fr(d95)} "
            f"et le rappel de {'+' if dr >= 0 else ''}{fr(dr)}.")


# --------------------------------------------------------------------- contenu
def build():
    D = load_all()
    cfg, E, S, X, FM, V, SEUILS = D["cfg"], D["E"], D["S"], D["X"], D["FM"], D["V"], D["SEUILS"]
    if E is None or S is None:
        sys.exit("Lancer d'abord src/prepare_split.py et src/explore.py")
    eq, li, tr = cfg["equipe"], cfg["liens"], cfg["entrainement"]
    g, q = E["global"], E.get("qualite", {})
    sp = E["splits"]
    today = dt.date.today()
    date_txt = f"{today.day} {MOIS[today.month - 1]} {today.year}"
    best = xp_by_id(X, FM["meilleure_experience"]) if (X and FM) else None
    R = Rapport()

    # ================= PAGE DE TITRE =================
    for _ in range(3):
        R.p("")
    R.p("Projets YOLO : détection d'objets", align="center", size=12, color=GREY, after=2)
    R.p(eq["formation"], align="center", size=12, color=GREY, after=30)
    t = R.p("Détection de tumeurs cérébrales sur IRM avec YOLO11", align="center", size=24, after=6)
    for r in t.runs:
        r.bold = True; r.font.color.rgb = BLUE
    R.p("Projet Y5 — Rapport de projet", align="center", size=14, after=40)
    R.p(f"{eq['prenom1']} {eq['nom1']}  ·  {eq['prenom2']} {eq['nom2']}", align="center", size=13, after=4)
    R.p(f"Enseignant : {eq['enseignant']}", align="center", size=11, color=GREY, after=4)
    R.p(date_txt, align="center", size=11, color=GREY, after=40)
    for lab, url in (("Dépôt GitHub : ", li["github"]), ("Application déployée : ", li["application"])):
        para = R.doc.add_paragraph(); para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = para.add_run(lab); r.bold = True
        R.hyperlink(para, url)
    R.p("")
    R.p("Jeu de données : Brain Tumor Detection (Ultralytics), licence AGPL-3.0. "
        "Outil pédagogique : aucun usage diagnostique.", align="center", size=9.5, italic=True, color=GREY)

    # ================= RÉSUMÉ + TDM =================
    R.page_break()
    R.doc.add_heading("Résumé", level=1)
    n_img = g["images"]
    if FM:
        tu = FM["test_ultralytics"]; ts = FM["test_seuil_retenu"]
        res_txt = (f"Le meilleur modèle, {nom(FM['modele'])} ({FM['meilleure_experience']}), atteint un mAP50 de "
                   f"{fr(FM['val_mAP50_meilleur'])} sur la validation (objectif : 0,70) et, sur le test jamais vu, un mAP50 de "
                   f"{fr(tu['mAP50'])} et un mAP50-95 de {fr(tu['mAP50_95'])}. Au seuil de confiance {fr(FM['seuil']['valeur'], 3)} "
                   f"choisi sur la validation pour favoriser le rappel, il retrouve {pct(ts['rappel'])} des tumeurs du test "
                   f"pour une précision de {pct(ts['precision'])}.")
    else:
        res_txt = ("Les résultats chiffrés (mAP50, mAP50-95, rappel au seuil retenu) seront insérés ici à l'issue de "
                   "l'entraînement sur Colab.")
    fn_txt = ""
    if FM:
        _am = FM["erreurs_test"].get("aire_mediane_manquees_pct"); _at = FM["erreurs_test"].get("aire_mediane_trouvees_pct")
        if _am is not None and _at is not None and _am < 0.8 * _at:
            fn_txt = " Les tumeurs manquées sont nettement plus petites que les tumeurs trouvées."
    R.p(f"Ce projet construit un détecteur de tumeurs cérébrales sur coupes IRM 2D destiné à l'aide pédagogique à la lecture "
        f"d'images. Nous utilisons le jeu Brain Tumor d'Ultralytics ({n_img} images, {g['boites']} boîtes, une classe "
        f"« tumor »), re-découpé **par patient** en entraînement ({sp['train']['images']}), validation "
        f"({sp['val']['images']}) et test ({sp['test']['images']}) pour éviter toute fuite entre coupes d'un même examen. "
        f"Quatre expériences comparent YOLO11n et YOLO11s pré-entraînés sur COCO, avec et sans augmentation mosaïque ; le "
        f"modèle est choisi sur la validation, puis le seuil de confiance est fixé en maximisant le score F2, qui donne "
        f"plus de poids au rappel car une tumeur manquée est l'erreur la plus grave. {res_txt}{fn_txt} Le jeu ne contenant aucune image saine, le modèle "
        f"n'est pas validé sur des examens normaux. L'application Gradio, déployée gratuitement sur Hugging Face Spaces, "
        f"encadre la zone suspecte avec sa confiance et affiche un avertissement « outil pédagogique » : {li['application']}.")
    R.doc.add_heading("Table des matières", level=1)
    R.toc()

    # ================= 1. INTRODUCTION =================
    R.h1("1. Introduction")
    R.h2("1.1 Contexte")
    R.p("Les tumeurs cérébrales, primitives (gliomes, méningiomes, adénomes hypophysaires…) ou secondaires (métastases), "
        "sont diagnostiquées et suivies principalement par imagerie par résonance magnétique (IRM). Un examen comporte des "
        "dizaines à des centaines de coupes par séquence, et leur lecture exige un temps d'expert important. Les méthodes "
        "d'apprentissage profond ont montré leur capacité à localiser automatiquement des lésions dans les images médicales "
        "[10, 11] ; un détecteur rapide peut servir d'outil de pré-lecture qui attire l'œil sur une zone suspecte, ou d'outil "
        "d'enseignement pour des étudiants qui apprennent à reconnaître l'aspect d'une tumeur.")
    R.h2("1.2 Objectif et utilisateurs visés")
    R.p("Le sujet Y5 demande de construire un détecteur d'objets YOLO (Ultralytics) qui **localise la zone suspecte sur une "
        "coupe IRM** et de le mettre à disposition sous forme d'application web gratuite. Les utilisateurs visés sont des "
        "étudiants et enseignants (démonstration pédagogique) ; à terme, un tel outil pourrait être un « second lecteur » pour "
        "un radiologue, ce qui supposerait une validation clinique hors de portée de ce projet (section 5.5).")
    R.p("Le travail demandé comporte cinq points, traités dans ce rapport : (1) explorer les images et les annotations "
        "(section 2) ; (2) entraîner YOLO11n et YOLO11s et les comparer (section 4) ; (3) analyser les faux négatifs et "
        "choisir un seuil favorisant le rappel (sections 4.4 et 5) ; (4) étudier l'effet de l'augmentation de données en "
        "désactivant la mosaïque (section 4.3) ; (5) discuter de l'usage médical et des limites (section 5.5).")
    R.h2("1.3 Métrique principale")
    R.p("L'erreur la plus grave est le **faux négatif** : une tumeur présente mais non signalée peut retarder une prise en "
        "charge, alors qu'une fausse alarme est simplement écartée par le lecteur. La métrique principale est donc le "
        "**rappel** de la classe tumeur (part des tumeurs annotées retrouvées avec un IoU ≥ 0,5), mesuré au seuil de "
        "confiance retenu. Pour comparer les modèles indépendamment du seuil, nous utilisons le **mAP50** (aire sous la courbe "
        "précision-rappel à IoU 0,5), dont l'objectif minimal fixé par le sujet est **0,70 sur la validation pour la classe "
        "positive** ; le mAP50-95, plus exigeant sur la précision de la boîte, est rapporté en complément.")
    R.h2("1.4 Remarque sur la version du jeu de données")
    R.p(f"Le sujet décrit le jeu Brain Tumor avec deux classes (« negative », « positive ») et environ 890 images "
        f"d'entraînement pour 220 de validation. La version téléchargée par Ultralytics au moment du projet (fichier "
        f"`brain-tumor.yaml` de la bibliothèque, archive vérifiée le 26/11/2026) est différente : **une seule classe, "
        f"« tumor »**, 994 images d'entraînement et 121 de validation, **toutes annotées avec au moins une tumeur**. La "
        f"classe « tumor » joue donc le rôle de la classe positive du sujet, et l'objectif « mAP50 ≥ 0,70 pour la classe "
        f"positive » lui est appliqué. Le code du dépôt détecte automatiquement la classe positive (« tumor » ou "
        f"« positive ») et fonctionne avec les deux versions.")

    # ================= 2. DONNÉES =================
    R.h1("2. Données")
    R.h2("2.1 Source et licence")
    R.table("source", ["Élément", "Valeur"], [
        ["Nom", "Brain Tumor Detection (Ultralytics)"],
        ["Accès", "`data=\"brain-tumor.yaml\"` dans Ultralytics ; archive brain-tumor.zip (≈ 4 Mo) sur GitHub"],
        ["Documentation", "docs.ultralytics.com/datasets/detect/brain-tumor/"],
        ["Licence", "AGPL-3.0 (fichier LICENSE.txt de l'archive)"],
        ["Format", "Images JPEG + étiquettes YOLO (.txt : classe, xc, yc, w, h normalisés)"],
        ["Classes", ", ".join(f"{k} : {v}" for k, v in E["classes"].items())],
        ["Contenu", f"{n_img} coupes IRM 2D, {g['boites']} boîtes"],
    ], "Fiche du jeu de données utilisé", widths_cm=[4, 12.2])
    R.h2("2.2 Taille, classes et déséquilibre")
    R.p(f"Le jeu contient {n_img} images et {g['boites']} boîtes, toutes de la classe « tumor » ({R.T('effectifs')}, "
        f"{R.F('effectifs')}). La grande majorité des images contient une seule tumeur ; quelques-unes en contiennent deux "
        f"ou trois. **Aucune image n'est sans boîte** : le déséquilibre n'est donc pas entre classes, mais entre la tumeur et "
        f"le fond. En surface, une tumeur occupe en médiane {fr(g['aire_relative_pct']['mediane'], 2)} % de l'image : plus de "
        f"98 % des pixels sont du fond, ce que YOLO gère grâce à sa perte de classification calculée sur toutes les cellules "
        f"de la grille. L'absence d'images saines est en revanche une limite importante : le modèle n'apprend jamais à ne "
        f"rien détecter sur un cerveau normal (section 5.4).")
    rows = []
    for k, lab in (("train", "Entraînement"), ("val", "Validation"), ("test", "Test")):
        s = sp[k]; bpi = s["boites_par_image"]
        rows.append([lab, s["images"], s["patients"], s["boxes"], bpi.get("1", 0), bpi.get("2", 0), bpi.get("3", 0),
                     s["images_sans_boite"]])
    rows.append(["Total", n_img, sum(sp[k]["patients"] for k in sp), g["boites"],
                 sum(sp[k]["boites_par_image"].get("1", 0) for k in sp), sum(sp[k]["boites_par_image"].get("2", 0) for k in sp),
                 sum(sp[k]["boites_par_image"].get("3", 0) for k in sp), 0])
    R.table("effectifs", ["Jeu", "Images", "Patients / séries", "Boîtes", "1 boîte", "2 boîtes", "3 boîtes", "Sans boîte"],
            rows, "Effectifs par jeu après découpage (images, patients, boîtes par image)",
            widths_cm=[2.8, 1.8, 2.4, 1.8, 1.8, 1.9, 1.9, 1.8])
    R.figure("effectifs", FIGURES / "explo_effectifs.png", "Nombre d'images et de boîtes par jeu", 12)
    R.h2("2.3 Images")
    tailles = g["tailles_images"]
    top = list(tailles.items())
    R.p(f"Les coupes proviennent de plusieurs sources et orientations (axiales, sagittales, coronales) ; d'après "
        f"l'inspection visuelle, elles semblent majoritairement en pondération T1 avec injection de produit de contraste, où la tumeur apparaît souvent comme une zone hyperintense "
        f"(blanche) cerclant un centre nécrotique. Les résolutions sont hétérogènes ({R.F('tailles')}) : "
        f"{top[0][1]} images en {top[0][0].replace('x', '×')}, {top[1][1]} en {top[1][0].replace('x', '×')} et "
        f"{top[2][1]} en {top[2][0].replace('x', '×')}, le reste se répartissant en {len(top) - 3} autres formats. Certaines "
        f"images de faible résolution présentent un aspect pixelisé (agrandissement d'une coupe d'origine plus petite). La "
        f"{R.F('exemples')} montre douze exemples tirés au hasard avec leur boîte.")
    R.figure("tailles", FIGURES / "explo_tailles.png", "Répartition des résolutions d'image (largeur × hauteur)", 12)
    R.figure("exemples", FIGURES / "explo_exemples.png", "Exemples de coupes IRM avec la boîte annotée (graine 0)", 15.5)
    R.h2("2.4 Taille et position des boîtes")
    a = g["aire_relative_pct"]
    R.p(f"Les tumeurs sont **petites** ({R.F('boites')}) : l'aire d'une boîte vaut en médiane {fr(a['mediane'], 2)} % de "
        f"l'image (quartiles {fr(a['q1'], 2)} % et {fr(a['q3'], 2)} %, maximum {fr(a['max'], 1)} %), soit un côté équivalent "
        f"médian de {fr(g['cote_equivalent_px']['mediane'], 0)} pixels dans la résolution d'origine. "
        f"{fr(g['petites_boites_pct'], 1)} % des boîtes couvrent moins de 1 % de l'image. Les boîtes sont proches du carré "
        f"(largeur et hauteur corrélées). Ces petits objets seront surtout prédits par la sortie P3 (1/8) de YOLO et "
        f"constituent un risque de faux négatifs.")
    R.figure("boites", FIGURES / "explo_boites.png", "Aire relative des boîtes et rapport largeur / hauteur", 15.5)
    R.p(f"Les centres des boîtes se concentrent dans la région du crâne ({R.F('positions')}), centre moyen en "
        f"x = {fr(g['centre_x_moyen'], 2)} et y = {fr(g['centre_y_moyen'], 2)}, avec deux foyers symétriques correspondant "
        f"aux deux hémisphères. Aucune boîte n'est en bordure d'image : la mosaïque, qui juxtapose quatre images et place des "
        f"objets dans des positions inhabituelles, pourrait donc être moins utile ici que sur des scènes naturelles, d'où "
        f"l'expérience sans mosaïque.")
    R.figure("positions", FIGURES / "explo_positions.png", "Carte de densité des centres de boîtes", 8.5)
    R.h2("2.5 Qualité des annotations")
    R.p(f"Nous avons vérifié automatiquement que chaque image possède son fichier d'étiquettes, qu'aucune boîte ne déborde "
        f"de l'image ({q.get('boites_hors_image', '–')} cas), qu'aucune boîte n'est dégénérée (< 4 pixels : "
        f"{q.get('boites_degenerees_lt4px', '–')} cas) et qu'il n'existe aucun doublon exact entre images "
        f"({q.get('groupes_doublons_exacts', '–')} groupe de doublons, {q.get('doublons_entre_jeux', '–')} entre jeux). "
        f"L'inspection visuelle ({R.F('exemples')}) montre des boîtes généralement serrées autour de la lésion, mais tracées "
        f"de façon variable : certaines incluent l'œdème périlésionnel, d'autres seulement la partie rehaussée. Cette variabilité "
        f"d'annotation pénalise surtout le mAP50-95, sensible à la précision des bords.")
    R.h2("2.6 Découpage entraînement / validation / test")
    cpp = g["coupes_par_patient"]
    R.p(f"Le jeu officiel ne fournit que deux parties (entraînement et validation). Or le sujet impose un jeu de test "
        f"utilisé une seule fois. Les noms de fichiers révèlent que **plusieurs coupes proviennent du même patient** "
        f"(`00097_65.jpg`, `00097_68.jpg`… ; `62.jpg`, `62 (2).jpg`…) : médiane de {fr(cpp['mediane'], 0)} coupes par patient, "
        f"jusqu'à {cpp['max']} ({R.F('patients')}). Des coupes voisines d'un même examen sont presque identiques ; un découpage "
        f"aléatoire image par image placerait le même patient dans l'entraînement et dans le test, et le score de test "
        f"mesurerait alors la mémorisation plutôt que la généralisation.")
    R.p(f"Nous avons donc prélevé le test **par patient** dans l'entraînement officiel, avec la graine {S['seed']} et une cible "
        f"de {fr(100 * S['test_fraction'], 0)} % des images : {S['images']['test']} images issues de {S['patients']['test']} "
        f"patients/séries. La validation officielle ({S['images']['val']} images, {S['patients']['val']} patients) est conservée "
        f"telle quelle : elle ne partage aucun patient avec l'entraînement. Le lot `val_1 (n).jpg` ({cpp['lot_V1_sans_id']} images) "
        f"ne porte pas d'identifiant patient ; par prudence il reste entièrement dans l'entraînement. Le script vérifie par "
        f"assertion qu'aucun patient n'est commun à deux jeux. Les listes de fichiers sont versionnées (`data/splits/`).")
    R.figure("patients", FIGURES / "explo_patients.png", "Nombre de coupes par patient ou série (hors lot val_1)", 12)
    R.h2("2.7 Prétraitements")
    R.p("Les étiquettes étant déjà au format YOLO, aucune conversion n'est nécessaire. Aucun prétraitement n'est appliqué hors "
        "ligne : à l'entraînement comme à l'inférence, Ultralytics redimensionne chaque image à 640 pixels de côté en "
        "conservant les proportions (*letterbox*, bandes grises de remplissage), convertit en RGB et normalise les intensités "
        "dans [0, 1]. Les images en niveaux de gris sont lues sur trois canaux identiques, ce qui permet de réutiliser les "
        "poids pré-entraînés sur des images couleur. Les augmentations sont appliquées à la volée (section 3.4).")

    # ================= 3. MÉTHODES =================
    R.h1("3. Méthodes")
    R.h2("3.1 Démarche")
    R.p(f"La démarche suit les étapes communes du sujet ({R.F('demarche')}) : un modèle de référence simple (E1), puis une "
        f"seule modification à la fois, chaque expérience étant notée dans un tableau. Tous les choix (modèle, seuil) se "
        f"font sur la validation ; le test n'est évalué qu'une fois, à la fin.")
    R.figure("demarche", FIGURES / "schema_demarche.png", "Démarche du projet, des données à l'application", 16)
    R.h2("3.2 Architecture YOLO11")
    R.p(f"YOLO (*You Only Look Once*) [1] est une famille de détecteurs en une seule étape : un unique réseau convolutif "
        f"prédit directement, sur une grille, les boîtes et les scores de classe, ce qui le rend rapide et déployable sur CPU. "
        f"Nous utilisons **YOLO11** [2], publié par Ultralytics en 2024 ({R.F('yolo')}). Le *backbone* extrait des "
        f"caractéristiques à trois échelles (P3, P4, P5, soit 1/8, 1/16 et 1/32 de la résolution) avec des blocs C3k2, un "
        f"module SPPF (agrégation multi-échelle) et un bloc d'attention C2PSA. Le *neck* PAN-FPN fusionne ces cartes par un "
        f"chemin descendant puis montant, pour que chaque échelle dispose à la fois d'information fine et de contexte. La "
        f"tête, **découplée et sans ancres**, prédit séparément la boîte (perte CIoU [7] et *Distribution Focal Loss* [8]) "
        f"et la classe (entropie croisée binaire). Une suppression des non-maxima (NMS) élimine les doublons.")
    R.figure("yolo", FIGURES / "schema_yolo11.png", "Schéma simplifié de l'architecture YOLO11 utilisée", 16)
    R.p(f"Deux tailles sont comparées ({R.T('modeles')}) : la version *nano* (n), la plus légère, et la version *small* (s), "
        f"environ trois fois et demie plus lourde. Les valeurs de ce tableau sont celles publiées par Ultralytics pour COCO ; "
        f"le nombre de paramètres mesuré sur nos modèles (une seule classe) figure dans le tableau des expériences (section 4.1).")
    R.table("modeles", ["Modèle", "Paramètres (COCO)", "GFLOPs (640)", "mAP50-95 COCO", "Usage visé"], [
        ["YOLO11n", "2,6 M", "6,5", "39,5", "CPU, application légère"],
        ["YOLO11s", "9,4 M", "21,5", "47,0", "meilleure précision, plus lent"],
    ], "Caractéristiques publiées des modèles comparés [2]", widths_cm=[2.6, 3.2, 2.6, 3.0, 4.8])
    R.h2("3.3 Apprentissage par transfert")
    R.p("Avec moins de mille images d'entraînement, apprendre un détecteur à partir de zéro serait très instable. Les deux "
        "modèles partent donc des poids **pré-entraînés sur COCO** [3] (`yolo11n.pt`, `yolo11s.pt`) : les premières couches, "
        "qui détectent bords, textures et formes, sont génériques et se transfèrent bien aux IRM. Tout le réseau est ensuite "
        "réentraîné (*fine-tuning*), la tête de classification étant réinitialisée pour une seule classe.")
    R.h2("3.4 Augmentation de données")
    R.p(f"Les augmentations par défaut d'Ultralytics sont appliquées à la volée ({R.T('augment')}). La **mosaïque** [4] "
        f"assemble quatre images en une : elle multiplie les contextes et les échelles, mais crée des images sans réalité "
        f"anatomique (quatre demi-crânes juxtaposés). Elle est désactivée automatiquement pendant les 10 dernières époques "
        f"(`close_mosaic=10`). Le retournement horizontal est conservé : la symétrie gauche-droite du cerveau le rend "
        f"anatomiquement plausible, contrairement au retournement vertical, qui reste désactivé.")
    R.table("augment", ["Augmentation", "Paramètre", "Valeur", "Rôle"], [
        ["Teinte / saturation / luminosité", "hsv_h / hsv_s / hsv_v", "0,015 / 0,7 / 0,4", "robustesse au contraste"],
        ["Translation", "translate", "0,1", "position de la lésion"],
        ["Mise à l'échelle", "scale", "0,5", "taille de la lésion"],
        ["Retournement horizontal", "fliplr", "0,5", "symétrie des hémisphères"],
        ["Retournement vertical", "flipud", "0", "non plausible anatomiquement"],
        ["Mosaïque", "mosaic", "1,0 (E1, E2) / 0 (E3, E4)", "variable étudiée"],
        ["Arrêt de la mosaïque", "close_mosaic", "10 dernières époques", "fin d'entraînement réaliste"],
    ], "Augmentations de données appliquées à l'entraînement", widths_cm=[4.4, 3.6, 3.6, 4.6])
    R.h2("3.5 Hyperparamètres")
    R.table("hyper", ["Hyperparamètre", "Valeur", "Justification"], [
        ["Époques max. / patience", f"{tr['epochs']} / {tr['patience']}", "arrêt anticipé si le mAP de validation stagne"],
        ["Taille d'image", str(tr["imgsz"]), "valeur de pré-entraînement ; préserve les petites tumeurs"],
        ["Lot (batch)", str(tr["batch"]), "tient dans la mémoire d'un GPU T4 pour YOLO11s"],
        ["Optimiseur", "auto (AdamW, lr choisi par Ultralytics)", "réglage par défaut adapté aux petits jeux"],
        ["Graine / déterminisme", f"{tr['seed']} / oui", "reproductibilité des expériences"],
        ["Sélection des poids", "best.pt (fitness max. en validation)", "pas de choix sur le test"],
    ], "Hyperparamètres communs aux quatre expériences", widths_cm=[4.4, 4.6, 7.2])
    R.p(f"Les quatre expériences sont décrites dans le {R.T('plan')} ; chacune ne diffère de sa référence que par un "
        f"paramètre.")
    R.table("plan", ["Id", "Modèle", "Mosaïque", "Question posée"],
            [[e["id"], e["modele"].replace(".pt", ""), fr(e["mosaic"], 1), e["description"]] for e in tr["experiences"]],
            "Plan d'expériences (une modification à la fois)", widths_cm=[1.4, 2.6, 2.2, 10.0])
    R.h2("3.6 Métriques et choix du seuil")
    R.p("Une prédiction est un **vrai positif** si elle chevauche une tumeur annotée avec un IoU (intersection sur union) "
        "d'au moins 0,5 ; chaque tumeur ne peut être appariée qu'une fois. La **précision** est la part des prédictions "
        "correctes, le **rappel** la part des tumeurs retrouvées. L'**AP** est l'aire sous la courbe précision-rappel obtenue "
        "en faisant varier le seuil de confiance ; le **mAP50** est l'AP à IoU 0,5 et le **mAP50-95** la moyenne des AP pour des "
        "IoU de 0,5 à 0,95 [5, 6].")
    R.p("Le seuil de confiance de l'application est choisi sur la validation en maximisant le score F-bêta avec β = 2 : "
        "F2 = 5·P·R / (4·P + R). Ce score donne au rappel un poids quatre fois supérieur à celui de la précision dans la "
        "moyenne harmonique, ce qui traduit le fait qu'une tumeur manquée coûte davantage qu'une fausse alarme. En cas "
        "d'égalité, le seuil le plus bas (le plus favorable au rappel) est retenu.")
    R.h2("3.7 Matériel et logiciels")
    mat = X[0].get("materiel", "") if X else ""
    R.p(f"L'exploration et la préparation des données ont été réalisées sur CPU. Les entraînements sont exécutés sur "
        f"**Google Colab** avec un GPU gratuit{(' (' + mat + ')') if mat else ' (NVIDIA T4)'} via le notebook "
        f"`02_entrainement_colab.ipynb`. Logiciels : Python {platform.python_version()}, Ultralytics "
        f"{(V or {}).get('ultralytics', '≥ 8.3')}, PyTorch, ONNX Runtime pour l'export, Gradio pour l'application.")

    # ================= 4. EXPÉRIENCES ET RÉSULTATS =================
    R.h1("4. Expériences et résultats")
    R.h2("4.1 Tableau des expériences")
    if X:
        R.p(f"Le {R.T('experiences')} rassemble les quatre entraînements. Toutes les métriques sont mesurées sur la "
            f"**validation** avec les poids `best.pt` de chaque expérience. La {R.F('courbes')} montre l'évolution du mAP50 "
            f"de validation au fil des époques et les pertes du meilleur modèle ; la {R.F('comparaison')} compare les scores "
            f"finaux.")
        R.table("experiences", ["Id", "Modèle", "Mosaic", "Ép.", "Param.", "Durée", "Précision", "Rappel", "mAP50",
                                "mAP50-95"],
                [[r["id"] + (" ★" if best and r["id"] == best["id"] else ""), r["modele"], fr(float(r["mosaic"]), 1),
                  r["epochs_effectues"], fr(r["parametres_M"], 2) + " M", fr(r["duree_min"], 1) + " min",
                  fr(r["val_precision"]), fr(r["val_rappel"]), fr(r["val_mAP50"]), fr(r["val_mAP50_95"])] for r in X],
                "Résultats des expériences sur la validation (★ : modèle retenu)",
                widths_cm=[1.4, 1.8, 1.5, 1.1, 1.7, 1.9, 1.8, 1.6, 1.6, 1.8], font=9)
        R.figure("courbes", FIGURES / "courbes_apprentissage.png", "Courbes d'apprentissage (validation) et pertes du meilleur modèle", 16)
        R.figure("comparaison", FIGURES / "comparaison_experiences.png", "Comparaison des expériences sur la validation", 14)
    else:
        R.T("experiences")
        R.attente("Le tableau des expériences E1 à E4 (précision, rappel, mAP50, mAP50-95 de validation, nombre "
                  "d'époques, durée, nombre de paramètres) et les courbes d'apprentissage seront insérés ici.")
    R.h2("4.2 YOLO11n contre YOLO11s")
    if X:
        e1, e2, e3, e4 = (xp_by_id(X, i) for i in ("E1", "E2", "E3", "E4"))
        txt = compare(e1, e2, "Passer de YOLO11n à YOLO11s")
        if e1 and e2:
            ratio = e2["parametres_M"] / e1["parametres_M"] if e1["parametres_M"] else float("nan")
            txt += (f" Ce gain éventuel se paie par un modèle {fr(ratio, 1)} fois plus lourd et un entraînement de "
                    f"{fr(e2['duree_min'], 0)} min contre {fr(e1['duree_min'], 0)} min.")
        if e3 and e4:
            txt += " " + compare(e3, e4, "Sans mosaïque, la même comparaison")
        R.p(txt)
        if V:
            R.p(f"Pour l'application, qui tourne sur un CPU gratuit, la vitesse compte : le modèle retenu met "
                f"{fr(V['cpu_pt_ms'], 0)} ms par image sur CPU avec PyTorch (section 6.3).")
    else:
        R.attente("La comparaison chiffrée de YOLO11n (E1) et YOLO11s (E2), en score et en coût (paramètres, durée, "
                  "vitesse), sera rédigée ici à partir du tableau des expériences.")
    R.h2("4.3 Effet de l'augmentation mosaïque")
    if X:
        e1, e2, e3, e4 = (xp_by_id(X, i) for i in ("E1", "E2", "E3", "E4"))
        txt = compare(e1, e3, "Désactiver la mosaïque sur YOLO11n")
        if e2 and e4:
            txt += " " + compare(e2, e4, "Sur YOLO11s, la même désactivation")
        d = [(b["val_mAP50"] - a["val_mAP50"]) for a, b in ((e1, e3), (e2, e4)) if a and b]
        if d:
            if all(x > 0.005 for x in d):
                concl = ("La mosaïque est donc défavorable sur ce jeu : les images composites, sans réalité anatomique, "
                         "n'aident pas le modèle à localiser des lésions toujours situées dans un crâne centré.")
            elif all(x < -0.005 for x in d):
                concl = ("La mosaïque reste donc bénéfique malgré son caractère artificiel : elle agit comme une "
                         "régularisation utile sur un petit jeu en multipliant les contextes et les échelles des lésions.")
            else:
                concl = ("L'effet de la mosaïque est donc faible ou de signe variable selon le modèle : avec "
                         "121 images de validation, ces écarts restent dans la marge de variabilité entre entraînements.")
            txt += " " + concl
        R.p(txt)
        if best:
            ecart = max(r["val_mAP50"] for r in X) - min(r["val_mAP50"] for r in X)
            if ecart < 0.015:
                leger = min(X, key=lambda r: r["parametres_M"])
                R.p(f"**Choix du modèle.** Les quatre expériences sont très proches : leurs mAP50 de validation ne "
                    f"diffèrent que de {fr(ecart)} au plus. {best['id']} ({nom(best['modele'])}, mosaïque "
                    f"{fr(float(best['mosaic']), 1)}) est retenu par la règle fixée avant les expériences (meilleur mAP50 "
                    f"de validation), mais cet avantage est inférieur à la variabilité attendue sur 121 images. "
                    + (f"{nom(leger['modele'])}, {fr(best['parametres_M'] / leger['parametres_M'], 1)} fois plus léger, "
                       f"serait un choix tout aussi défendable pour une application sur CPU."
                       if leger["modele"] != best["modele"] else ""))
    else:
        R.attente("La comparaison avec et sans mosaïque (E1 vs E3, E2 vs E4) et son interprétation seront insérées ici.")
    R.h2("4.4 Choix du seuil favorisant le rappel")
    if FM and SEUILS:
        sv = FM["seuil"]["validation"]
        R.p(f"La {R.F('seuil')} montre, sur la validation, la précision, le rappel et le F2 du modèle {FM['meilleure_experience']} "
            f"en fonction du seuil de confiance. Le maximum de F2 est atteint pour un seuil de **{fr(FM['seuil']['valeur'], 3)}** : "
            f"précision {pct(sv['precision'])}, rappel {pct(sv['rappel'])}, F2 = {fr(sv['f2'])}. Le {R.T('seuils')} détaille "
            f"quelques seuils, dont la valeur par défaut d'Ultralytics (0,25).")
        R.figure("seuil", FIGURES / "seuil_validation.png", "Précision, rappel et F2 selon le seuil (validation)", 13)
        pick = sorted({0.1, 0.25, 0.5, 0.75, FM["seuil"]["valeur"]})
        rows = []
        for t in pick:
            r = min(SEUILS, key=lambda s: abs(s["seuil"] - t))
            rows.append([fr(r["seuil"], 3) + (" (retenu)" if abs(r["seuil"] - FM["seuil"]["valeur"]) < 1e-9 else ""),
                         pct(r["precision"]), pct(r["rappel"]), fr(r["f1"]), fr(r["f2"]), int(r["tp"]), int(r["fp"]),
                         int(r["fn"])])
        R.table("seuils", ["Seuil", "Précision", "Rappel", "F1", "F2", "VP", "FP", "FN"], rows,
                "Effet du seuil de confiance sur la validation (IoU ≥ 0,5)",
                widths_cm=[3.0, 2.2, 2.2, 1.6, 1.6, 1.6, 1.6, 1.6])
    else:
        R.attente("La courbe précision / rappel / F2 en fonction du seuil, calculée sur la validation, et le seuil retenu "
                  "seront présentés ici.")
    R.h2("4.5 Résultats sur le jeu de test")
    if FM:
        tu, ts, t25 = FM["test_ultralytics"], FM["test_seuil_retenu"], FM["test_seuil_0_25"]
        er = FM["erreurs_test"]
        lo, hi = wilson(int(ts["tp"]), int(ts["tp"] + ts["fn"]))
        R.p(f"Le modèle {FM['meilleure_experience']} ({nom(FM['modele'])}) est évalué une seule fois sur les {er['images_test']} "
            f"images de test ({er['tumeurs_test']} tumeurs, {S['patients']['test']} patients jamais vus) "
            f"({R.T('test')}). Les métriques indépendantes du seuil sont calculées par Ultralytics ; les métriques au seuil "
            f"sont calculées par notre script d'appariement (IoU ≥ 0,5).")
        R.table("test", ["Mesure (test)", "Valeur"], [
            ["mAP50", fr(tu["mAP50"])], ["mAP50-95", fr(tu["mAP50_95"])],
            ["Précision / rappel (point de fonctionnement Ultralytics)", f"{fr(tu['precision'])} / {fr(tu['rappel'])}"],
            [f"Précision au seuil retenu ({fr(FM['seuil']['valeur'], 3)})", pct(ts["precision"])],
            [f"Rappel au seuil retenu ({fr(FM['seuil']['valeur'], 3)})",
             f"{pct(ts['rappel'])} (IC 95 % : {pct(lo)} – {pct(hi)})"],
            ["Tumeurs trouvées / manquées / fausses alarmes", f"{int(ts['tp'])} / {int(ts['fn'])} / {int(ts['fp'])}"],
            ["Images dont au moins une tumeur est trouvée", pct(ts["rappel_image"])],
            ["Précision / rappel au seuil par défaut 0,25", f"{pct(t25['precision'])} / {pct(t25['rappel'])}"],
            ["Temps d'inférence GPU (Ultralytics)", fr(tu["vitesse_ms"].get("inference", float("nan")), 1) + " ms/image"],
        ], "Performances du modèle retenu sur le jeu de test", widths_cm=[10.2, 6.0])
        val50 = FM["val_mAP50_meilleur"]
        ok = val50 >= 0.70
        R.p(f"**Objectif du sujet** : mAP50 de validation ≥ 0,70 pour la classe positive. Le modèle retenu obtient "
            f"{fr(val50)} : l'objectif est **{'atteint' if ok else 'non atteint'}**. "
            + ("Le score de test confirme que la performance se généralise à des patients jamais vus."
               if tu["mAP50"] >= 0.70 else
               "Le score de test, plus bas, indique un écart de généralisation discuté à la section 5.")
            + f" L'intervalle de confiance du rappel (méthode de Wilson) rappelle qu'avec {int(ts['tp'] + ts['fn'])} tumeurs "
              f"de test, l'incertitude statistique est de plusieurs points.")
        dtp, dfp = int(ts["tp"] - t25["tp"]), int(ts["fp"] - t25["fp"])
        if abs(FM["seuil"]["valeur"] - 0.25) > 1e-9:
            if dtp > 0:
                R.p(f"**Effet du seuil sur le test.** Par rapport au seuil par défaut 0,25, le seuil retenu "
                    f"({fr(FM['seuil']['valeur'], 3)}) retrouve {dtp} tumeur{'s' if dtp > 1 else ''} de plus "
                    f"({int(ts['tp'])} contre {int(t25['tp'])}) au prix de {dfp} fausse{'s' if dfp > 1 else ''} "
                    f"alarme{'s' if dfp > 1 else ''} supplémentaire{'s' if dfp > 1 else ''} ({int(ts['fp'])} contre "
                    f"{int(t25['fp'])}). Le gain de rappel est réel mais modeste : la courbe F2 est très plate entre 0,1 et "
                    f"0,4 (tableau détaillé en annexe B), et sur le test le F2 vaut {fr(ts['f2'])} au seuil retenu contre "
                    f"{fr(t25['f2'])} à 0,25. Ce choix reste cohérent avec l'objectif : une tumeur retrouvée de plus vaut "
                    f"davantage que quelques fausses alarmes, écartées en un coup d'œil par le lecteur.")
            else:
                R.p(f"**Effet du seuil sur le test.** Sur le test, le seuil retenu ({fr(FM['seuil']['valeur'], 3)}) ne "
                    f"retrouve pas plus de tumeurs que le seuil par défaut 0,25 ({int(ts['tp'])} contre {int(t25['tp'])}) "
                    f"et ajoute {dfp} fausses alarmes : le gain observé en validation ne se confirme pas, ce qui rappelle "
                    f"la petite taille des jeux.")
        R.figure("pr", FIGURES / "test_PR_curve.png", "Courbe précision-rappel sur le test (Ultralytics)", 12)
    else:
        R.T("test")
        R.attente("Les performances du modèle retenu sur le test (mAP50, mAP50-95, précision et rappel au seuil retenu avec "
                  "intervalle de confiance, comparaison avec le seuil 0,25, courbe précision-rappel) et le constat sur "
                  "l'objectif mAP50 ≥ 0,70 seront insérés ici.")

    # ================= 5. ANALYSE DES ERREURS =================
    R.h1("5. Analyse des erreurs")
    R.h2("5.1 Matrice de confusion")
    if FM and (FIGURES / "test_confusion_matrix.png").exists():
        ts = FM["test_seuil_retenu"]
        R.p(f"En détection, la matrice de confusion d'Ultralytics ({R.F('cm')}) croise la classe « tumor » et le "
            f"« fond » (background) : la case tumor/background compte les **tumeurs manquées** (faux négatifs), la case "
            f"background/tumor les **fausses alarmes** (faux positifs). Au seuil retenu, notre appariement donne "
            f"{int(ts['tp'])} vrais positifs, {int(ts['fn'])} faux négatifs et {int(ts['fp'])} faux positifs sur le test. "
            f"Il n'existe pas de vrais négatifs « image » puisque toutes les images de test contiennent une tumeur.")
        R.figure("cm", FIGURES / "test_confusion_matrix.png", "Matrice de confusion sur le test (Ultralytics)", 10.5)
    else:
        R.attente("La matrice de confusion du test (tumor / fond) et sa lecture seront insérées ici.")
    R.h2("5.2 Faux négatifs : tumeurs manquées")
    if FM:
        er = FM["erreurs_test"]
        ae = cfg.get("analyse_erreurs") or {}
        am, at = er.get("aire_mediane_manquees_pct"), er.get("aire_mediane_trouvees_pct")
        ref_fn = R.F("fn")
        ref_t = R.F("tailles_fn")
        taille = ""
        if am is not None and at is not None:
            taille = (f" Les tumeurs manquées ont une aire médiane de {fr(am, 2)} % de l'image contre {fr(at, 2)} % pour "
                      f"les tumeurs trouvées ({ref_t}) : "
                      + ("**les petites lésions sont nettement plus souvent manquées**, ce qui est cohérent avec la "
                         "distribution des tailles observée à la section 2.4." if am < 0.8 * at else
                         "la taille n'explique pas à elle seule les oublis ; le contraste et l'aspect de la lésion jouent "
                         "aussi."))
        R.p(f"Au seuil retenu, {er['images_avec_fn']} images du test contiennent au moins une tumeur comptée comme "
            f"manquée ({ref_fn}).{taille}")
        R.figure("fn", FIGURES / "test_faux_negatifs.png", "Faux négatifs sur le test (vert : annotation, orange : prédiction)", 15.5)
        if ae.get("faux_negatifs"):
            R.p("Commentaire image par image :")
            R.bullets([f"**{k}** : {v}" for k, v in ae["faux_negatifs"].items()])
            if ae.get("synthese_fn"):
                R.p(ae["synthese_fn"])
        else:
            R.p("L'examen des exemples permet de distinguer plusieurs causes typiques, à confirmer image par image : "
                "(a) lésion **petite ou peu contrastée**, proche du bruit ou d'une structure normale ; (b) **prédiction mal "
                "placée** dont l'IoU reste inférieur à 0,5 (la lésion est vue mais la boîte englobe aussi l'œdème, ou au "
                "contraire seulement le centre) ; (c) **deuxième lésion** d'une même coupe, moins visible que la première ; "
                "(d) coupe de **faible résolution** agrandie, où la texture tumorale est lissée. Dans le cas (b), la tumeur "
                "serait en pratique vue par l'utilisateur : le rappel « image » du tableau de la section 4.5 en tient compte.")
        R.figure("tailles_fn", FIGURES / "test_tailles_fn.png", "Taille des tumeurs trouvées et manquées (test)", 12)
    else:
        R.attente("La galerie commentée des faux négatifs du test, la comparaison des tailles des tumeurs trouvées et "
                  "manquées et l'analyse de leurs causes seront insérées ici.")
    R.h2("5.3 Faux positifs")
    if FM and (FIGURES / "test_faux_positifs.png").exists():
        ae = cfg.get("analyse_erreurs") or {}
        er = FM["erreurs_test"]
        ts = FM["test_seuil_retenu"]
        if ae.get("faux_positifs"):
            R.p(f"Au seuil retenu, le test compte {int(ts['fp'])} fausses alarmes réparties sur {er['images_avec_fp']} "
                f"images ; la {R.F('fp')} en montre huit. " + ae["faux_positifs"])
        else:
            R.p(f"La {R.F('fp')} présente des fausses alarmes du test. Les causes typiques à rechercher sur ces exemples sont "
                f"des structures hyperintenses normales (vaisseaux rehaussés, plexus choroïdes, graisse orbitaire ou du scalp), "
                f"une seconde boîte sur la même lésion, ou une lésion réelle non annotée. Au seuil bas retenu pour favoriser "
                f"le rappel, ces fausses alarmes sont le prix accepté.")
        R.figure("fp", FIGURES / "test_faux_positifs.png", "Exemples de faux positifs sur le test", 15.5)
    else:
        R.attente("Les exemples de faux positifs du test et leur interprétation seront insérés ici.")
    R.h2("5.4 Limites et biais du modèle")
    R.bullets([
        "**Aucune image saine** : toutes les coupes d'entraînement contiennent une tumeur. Le modèle a appris « où est la "
        "tumeur », jamais « y a-t-il une tumeur ». Sur une IRM normale, il risque de signaler une zone ; son taux de faux "
        "positifs sur examens sains n'est pas mesuré.",
        "**Données 2D et JPEG** : une coupe isolée, compressée, sans contexte 3D ni séquences complémentaires (FLAIR, T2), "
        "alors qu'un radiologue interprète le volume entier.",
        f"**Petit jeu, sources mal documentées** : {n_img} coupes d'un nombre limité de patients, issues de plusieurs "
        "collections sans information sur les machines, protocoles ou populations ; les performances peuvent chuter sur "
        "d'autres centres (décalage de domaine).",
        "**Annotations par boîte, sans type de tumeur** : la boîte ne distingue pas gliome, méningiome ou métastase et "
        "inclut variablement l'œdème ; le mAP50-95 en est pénalisé.",
        "**Groupement patient approximatif** : il repose sur les noms de fichiers ; le lot `val_1` sans identifiant a été "
        "laissé en entraînement pour ne pas créer de fuite vers le test.",
        f"**Test de taille modeste** ({S['images']['test']} images, {S['patients']['test']} patients) : les métriques ont "
        "une incertitude de plusieurs points (intervalle de confiance donné pour le rappel).",
    ])
    R.h2("5.5 Usage médical")
    R.p("Ce modèle est un **outil pédagogique**. Un logiciel destiné à aider au diagnostic est un dispositif médical : en "
        "Europe, il relève du règlement (UE) 2017/745 (marquage CE) et exige une évaluation clinique sur des données "
        "représentatives, multicentriques, incluant des examens normaux, avec des performances rapportées par sous-groupes. "
        "Rien de tel n'a été fait ici. Utilisé comme second lecteur, un détecteur de ce type devrait de plus être intégré au "
        "flux de travail radiologique (DICOM, volume 3D), expliquer ses décisions et être surveillé après déploiement. "
        "L'application affiche donc en permanence l'avertissement « outil pédagogique — ne pas utiliser pour un "
        "diagnostic » et rappelle que le modèle n'a jamais vu de cerveau sain.")

    # ================= 6. DÉPLOIEMENT =================
    R.h1("6. Déploiement")
    R.h2("6.1 Technologie choisie")
    R.p("Nous avons retenu **Hugging Face Spaces avec Gradio**, solution recommandée par le sujet : quelques lignes de "
        "Python suffisent, le service héberge gratuitement le fichier de poids, fournit une adresse publique permanente et "
        "un matériel « CPU basic » (2 vCPU, 16 Go de mémoire) suffisant pour le modèle retenu"
        + (f" ({nom(FM['modele'])} : environ {fr(V['cpu_pt_ms'], 0)} ms par image sur CPU, section 6.3)" if (FM and V) else "")
        + ". Les alternatives ont été écartées pour les raisons du tableau suivant.")
    R.table("deploiement", ["Solution", "Raison du choix ou du rejet"], [
        ["Hugging Face Spaces + Gradio", "retenue : simple, gratuite, gros fichiers acceptés, lien public"],
        ["Streamlit Community Cloud", "ressources plus limitées, PyTorch lourd à installer"],
        ["Render (API FastAPI)", "mise en veille rapide, mémoire faible pour PyTorch"],
        ["GitHub Pages + ONNX Runtime Web", "pré/post-traitement YOLO à réécrire en JavaScript"],
        ["Colab + lien Gradio « share »", "lien temporaire : pas un déploiement final"],
    ], "Comparaison des solutions de déploiement gratuites", widths_cm=[5.6, 10.6])
    R.h2("6.2 Architecture de l'application")
    cfg_app = load_json(ROOT / "app" / "config_app.json")
    seuil_app = fr(cfg_app["seuil"], 3) if cfg_app else "retenu à la section 4.4"
    R.p(f"L'application ({R.F('archi')}) charge le modèle une seule fois au démarrage. La fonction `detecter()` reçoit "
        f"l'image et le seuil choisi avec un curseur (valeur par défaut : {seuil_app}), convertit l'image de RGB (Gradio) "
        f"vers BGR (convention OpenCV/YOLO) — oublier cette conversion fausse les couleurs et dégrade la détection —, lance "
        f"la prédiction sur CPU, dessine chaque zone suspecte avec sa confiance et renvoie un résumé (nombre de zones, "
        f"confiances, temps d'inférence). L'avertissement pédagogique est affiché en tête de page. Les fichiers déployés "
        f"sont `app.py`, `best.pt`, `config_app.json`, `requirements.txt` (PyTorch CPU), `packages.txt` (bibliothèques "
        f"système d'OpenCV) et `README.md` (configuration du Space).")
    R.figure("archi", FIGURES / "schema_application.png", "Architecture de l'application déployée", 16)
    R.h2("6.3 Export ONNX et vitesse sur CPU")
    if V:
        R.p(f"Le modèle est exporté au format ONNX ({fr(V['taille_onnx_Mo'], 1)} Mo, contre {fr(V['taille_pt_Mo'], 1)} Mo "
            f"pour le fichier PyTorch). Le {R.T('vitesse')} compare les temps d'inférence moyens sur CPU, mesurés sur "
            f"{V['images']} images du test après trois images de chauffe.")
        R.table("vitesse", ["Format", "Taille", "Temps moyen CPU"], [
            ["PyTorch (.pt)", fr(V["taille_pt_Mo"], 1) + " Mo", fr(V["cpu_pt_ms"], 1) + " ms/image"],
            ["ONNX Runtime (.onnx)", fr(V["taille_onnx_Mo"], 1) + " Mo", fr(V["cpu_onnx_ms"], 1) + " ms/image"],
        ], "Vitesse d'inférence sur CPU (machine Colab)", widths_cm=[5.4, 4.4, 6.4])
    else:
        R.T("vitesse")
        R.attente("Les tailles des fichiers .pt et .onnx et les temps d'inférence CPU mesurés (PyTorch vs ONNX Runtime) "
                  "seront insérés ici.")
    R.h2("6.4 Captures, lien public et temps de réponse")
    cap = ROOT / "app" / "capture_app.png"
    if cap.exists():
        R.p(f"La {R.F('capture')} montre l'application en ligne sur une coupe IRM.")
        R.figure("capture", cap, "Application déployée sur Hugging Face Spaces", 15.5)
    else:
        R.attente("Ajouter une capture de l'application en ligne dans `app/capture_app.png`, puis relancer "
                  "`python src/build_report.py` : elle sera insérée ici.", titre="À compléter après le déploiement. ",
                  auto=False)
    para = R.doc.add_paragraph(); para.add_run("Lien public : ").bold = True; R.hyperlink(para, li["application"])
    trep = li.get("temps_reponse_ms")
    if trep:
        R.p(f"Temps de réponse mesuré en ligne (dépôt d'une image jusqu'à l'affichage du résultat) : environ "
            f"{fr(float(trep), 0)} ms. Après une longue inactivité, le Space se met en veille ; la première requête "
            f"déclenche alors un redémarrage de quelques dizaines de secondes.")
    else:
        R.p("Le temps d'inférence de chaque requête est affiché dans le résumé de l'application. Le temps de réponse "
            "total mesuré en ligne est à reporter dans `config.yaml` (`liens: temps_reponse_ms`). Après une longue "
            "inactivité, le Space se met en veille et la première requête est plus lente.")
    R.p("Conformément à la check-list du sujet, l'application doit aussi être testée avec des coupes qui ne viennent pas du "
        "jeu de données (par exemple des IRM pédagogiques libres de droits) ; ce test illustre la limite de la section 5.4.")

    # ================= 7. CONCLUSION =================
    R.h1("7. Conclusion et perspectives")
    R.h2("7.1 Bilan")
    if FM:
        tu, ts = FM["test_ultralytics"], FM["test_seuil_retenu"]
        R.p(f"Nous avons construit une chaîne complète et reproductible : exploration, découpage par patient, quatre "
            f"expériences, sélection et seuil sur la validation, évaluation unique sur le test, export et déploiement. Le "
            f"modèle retenu ({nom(FM['modele'])}, {FM['meilleure_experience']}) obtient un mAP50 de {fr(FM['val_mAP50_meilleur'])} "
            f"en validation (objectif 0,70 {'atteint' if FM['val_mAP50_meilleur'] >= 0.7 else 'non atteint'}) et de "
            f"{fr(tu['mAP50'])} en test, avec un rappel de {pct(ts['rappel'])} au seuil {fr(FM['seuil']['valeur'], 3)}.")
    else:
        R.attente("Le bilan chiffré (meilleur modèle, mAP50 de validation et de test, rappel au seuil retenu) sera "
                  "inséré ici.")
    R.p("**Ce qui a fonctionné** : l'apprentissage par transfert depuis COCO sur un petit jeu, le découpage par patient "
        "(qui rend le score de test crédible), le choix explicite d'un seuil orienté rappel, et le déploiement léger sur CPU. "
        "**Ce qui reste limité** : l'absence d'images saines, les plus petites lésions (risque identifié dès l'exploration) "
        "et la variabilité des annotations.")
    R.h2("7.2 Améliorations possibles")
    R.bullets([
        "Ajouter des **coupes sans tumeur** (jeux publics d'IRM normales) comme images de fond, pour mesurer et réduire les "
        "fausses alarmes sur examens sains.",
        "**Segmentation** avec YOLO11n-seg si des masques sont disponibles (par exemple BraTS [9]), plus précise qu'une "
        "boîte pour suivre le volume tumoral.",
        "Comparer avec un **classifieur CNN** tumeur / pas de tumeur sur les mêmes images (bonus du sujet), le détecteur "
        "servant ensuite à localiser.",
        "Réduire les **boîtes doublons** sur une même lésion (principale source de fausses alarmes) en abaissant le "
        "seuil IoU de la suppression des non-maxima (0,7 par défaut) ou en fusionnant les boîtes qui se recouvrent.",
        "Augmenter la **résolution d'entrée** (imgsz 800–1024) ou utiliser l'inférence par tuiles pour les petites lésions.",
        "**Validation croisée par patient** (k plis) pour réduire l'incertitude liée à la petite taille du test.",
        "Exploiter le **contexte 3D** (coupes voisines empilées en canaux) au lieu de coupes isolées.",
    ])
    R.h2("7.3 Répartition du travail")
    R.bullets(eq["repartition"])
    R.p("Les deux membres ont participé à la relecture du rapport et à la préparation de la présentation orale "
        "(15 minutes avec démonstration en direct de l'application).")

    # ================= RÉFÉRENCES =================
    R.h1("Références")
    refs = [
        "[1] J. Redmon, S. Divvala, R. Girshick, A. Farhadi, « You Only Look Once: Unified, Real-Time Object Detection », "
        "CVPR, 2016.",
        "[2] G. Jocher, J. Qiu, « Ultralytics YOLO11 », logiciel, version 11, 2024. https://github.com/ultralytics/ultralytics ; "
        "documentation : https://docs.ultralytics.com/models/yolo11/",
        "[3] T.-Y. Lin et al., « Microsoft COCO: Common Objects in Context », ECCV, 2014.",
        "[4] A. Bochkovskiy, C.-Y. Wang, H.-Y. M. Liao, « YOLOv4: Optimal Speed and Accuracy of Object Detection », "
        "arXiv:2004.10934, 2020.",
        "[5] M. Everingham et al., « The PASCAL Visual Object Classes (VOC) Challenge », IJCV, 88(2), 2010.",
        "[6] R. Padilla, S. L. Netto, E. A. B. da Silva, « A Survey on Performance Metrics for Object-Detection "
        "Algorithms », IWSSIP, 2020.",
        "[7] Z. Zheng et al., « Distance-IoU Loss: Faster and Better Learning for Bounding Box Regression », AAAI, 2020.",
        "[8] X. Li et al., « Generalized Focal Loss: Learning Qualified and Distributed Bounding Boxes for Dense Object "
        "Detection », NeurIPS, 2020.",
        "[9] B. H. Menze et al., « The Multimodal Brain Tumor Image Segmentation Benchmark (BRATS) », IEEE TMI, 34(10), 2015.",
        "[10] G. Litjens et al., « A Survey on Deep Learning in Medical Image Analysis », Medical Image Analysis, 42, 2017.",
        "[11] A. Esteva et al., « Deep learning-enabled medical computer vision », npj Digital Medicine, 4, 2021.",
        "[12] Ultralytics, « Brain Tumor Dataset », jeu de données, licence AGPL-3.0. "
        "https://docs.ultralytics.com/datasets/detect/brain-tumor/",
        "[13] A. Abid et al., « Gradio: Hassle-Free Sharing and Testing of ML Models in the Wild », arXiv:1906.02569, 2019.",
        "[14] Hugging Face, « Spaces » (documentation), https://huggingface.co/docs/hub/spaces ; ONNX Runtime, "
        "https://onnxruntime.ai",
        "[15] Règlement (UE) 2017/745 du Parlement européen et du Conseil relatif aux dispositifs médicaux, 5 avril 2017.",
    ]
    for r in refs:
        para = R.p(r, size=10, after=3, align="left")
        para.paragraph_format.left_indent = Cm(0.8); para.paragraph_format.first_line_indent = Cm(-0.8)

    # ================= ANNEXES =================
    R.h1("Annexes")
    R.h2("A. Extraits de code")
    R.p("**A.1 – Identification du patient à partir du nom de fichier** (`src/common.py`)")
    R.code('''def patient_group(filename: str) -> str:
    stem = Path(filename).stem
    m = re.match(r"^(\\d{5})_\\d+", stem)       # 00097_65.jpg -> P00097
    if m:
        return "P" + m.group(1)
    if stem.startswith("val_1"):                # lot sans identifiant patient
        return "V1"
    m = re.match(r"^(\\d+)", stem)               # 62 (3).jpg -> N62
    if m:
        return "N" + m.group(1)
    return "X" + stem''')
    R.p("**A.2 – Prélèvement du test par patient** (`src/prepare_split.py`)")
    R.code('''candidates = sorted(g for g in groups if g != "V1")
rng = random.Random(seed); rng.shuffle(candidates)
target = round(test_fraction * total)
test_groups, n_test = [], 0
for g in candidates:
    if n_test >= target:
        break
    test_groups.append(g); n_test += len(groups[g])
assert not (gsets["train"] & gsets["test"]), "fuite train/test"''')
    R.p("**A.3 – Entraînement d'une expérience** (`src/train.py`)")
    R.code('''model = YOLO(exp["modele"])                 # yolo11n.pt ou yolo11s.pt (COCO)
model.train(data=str(data_yaml), epochs=100, patience=25, imgsz=640, batch=16,
            seed=0, deterministic=True, mosaic=exp["mosaic"],
            project=str(RUNS), name=exp["id"])
m = YOLO(save_dir / "weights" / "best.pt").val(data=str(data_yaml), split="val")''')
    R.p("**A.4 – Choix du seuil par maximisation de F2** (`src/metrics_utils.py`)")
    R.code('''for t in thresholds:                         # 0,05 à 0,95 par pas de 0,025
    TP = FP = FN = 0
    for s in samples:                        # appariement glouton, IoU >= 0,5
        tp, fp, fn, *_ = match_image(s["gt"], s["pred"], s["conf"], t, iou_thr)
        TP += tp; FP += fp; FN += fn
    P = TP / (TP + FP) if TP + FP else 1.0
    R = TP / (TP + FN) if TP + FN else 0.0
    rows.append({"seuil": t, "precision": P, "rappel": R, "f2": fbeta(P, R, 2.0)})
best = max(rows, key=lambda r: (round(r["f2"], 6), -r["seuil"]))''')
    R.p("**A.5 – Fonction de détection de l'application** (`app/app.py`)")
    R.code('''def detecter(image, seuil):
    bgr = np.ascontiguousarray(image[:, :, ::-1])     # RGB (Gradio) -> BGR (YOLO)
    r = modele.predict(bgr, conf=seuil, device="cpu", verbose=False)[0]
    for (x1, y1, x2, y2), c in zip(r.boxes.xyxy.cpu().numpy().astype(int),
                                   r.boxes.conf.cpu().numpy()):
        cv2.rectangle(sortie, (x1, y1), (x2, y2), (40, 40, 230), epais)
        ...                                            # étiquette « zone suspecte 0,87 »
    return sortie[:, :, ::-1], resume''')
    R.h2("B. Tableaux détaillés")
    R.p(f"**B.1 – Patients et séries placés dans le jeu de test** (graine {S['seed']}) : "
        + ", ".join(S["test_groups"]) + ".", size=10)
    if SEUILS:
        rows = [[fr(r["seuil"], 3), pct(r["precision"]), pct(r["rappel"]), fr(r["f2"]), int(r["tp"]), int(r["fp"]),
                 int(r["fn"])] for r in SEUILS[::2]]
        R.table("seuils_complet", ["Seuil", "Précision", "Rappel", "F2", "VP", "FP", "FN"], rows,
                "Balayage complet du seuil sur la validation (un seuil sur deux)",
                widths_cm=[2.4, 2.6, 2.6, 2.0, 2.2, 2.2, 2.2], font=8.5)
    R.h2("C. Reproduire les expériences")
    R.code('''git clone <dépôt> && cd projet-y5-tumeurs-irm
pip install -r requirements.txt
python src/prepare_split.py      # téléchargement + découpage par patient
python src/explore.py            # statistiques et figures des données
python src/train.py              # E1..E4 (GPU recommandé : Colab)
python src/evaluate.py           # modèle, seuil, test, erreurs
python src/export.py             # ONNX, vitesse CPU, dossier app/
python src/build_report.py       # ce rapport (DOCX + PDF)''')

    R.footer("Projet Y5 — Détection de tumeurs cérébrales sur IRM")
    out = ROOT / "rapport" / f"ProjetY5_{eq['nom1']}_{eq['nom2']}_rapport.docx"
    out.parent.mkdir(parents=True, exist_ok=True)
    R.save(out)
    print(f"DOCX : {out.relative_to(ROOT)}  ({R.nfig} figures, {R.ntab} tableaux)")
    return out, D


def update_readme(D):
    """Remplace le bloc résultats du README entre les balises <!-- RESULTATS --> ... <!-- /RESULTATS -->."""
    readme = ROOT / "README.md"
    if not readme.exists():
        return
    X, FM, V = D["X"], D["FM"], D["V"]
    lines = []
    if X:
        lines += ["| Exp. | Modèle | Mosaïque | Précision (val) | Rappel (val) | mAP50 (val) | mAP50-95 (val) |",
                  "|---|---|---|---|---|---|---|"]
        for r in X:
            star = " ★" if FM and r["id"] == FM["meilleure_experience"] else ""
            lines.append(f"| {r['id']}{star} | {r['modele']} | {r['mosaic']} | {r['val_precision']:.3f} | "
                         f"{r['val_rappel']:.3f} | {r['val_mAP50']:.3f} | {r['val_mAP50_95']:.3f} |")
    if FM:
        tu, ts = FM["test_ultralytics"], FM["test_seuil_retenu"]
        lines += ["", f"**Test (modèle {FM['meilleure_experience']}, jamais vu pendant les choix)** : mAP50 = {tu['mAP50']:.3f}, "
                  f"mAP50-95 = {tu['mAP50_95']:.3f} ; au seuil {FM['seuil']['valeur']:.3f} (max F2 en validation) : "
                  f"rappel = {ts['rappel']:.3f}, précision = {ts['precision']:.3f}."]
    if V:
        lines += ["", f"Inférence CPU : {V['cpu_pt_ms']:.0f} ms/image (PyTorch), {V['cpu_onnx_ms']:.0f} ms/image (ONNX)."]
    if not lines:
        lines = ["*Résultats à venir : exécuter les notebooks 02 et 03 sur Colab, puis `python src/build_report.py`.*"]
    txt = readme.read_text(encoding="utf-8")
    new = re.sub(r"<!-- RESULTATS -->.*?<!-- /RESULTATS -->",
                 "<!-- RESULTATS -->\n" + "\n".join(lines) + "\n<!-- /RESULTATS -->", txt, flags=re.S)
    readme.write_text(new, encoding="utf-8")


if __name__ == "__main__":
    import diagrams
    diagrams.main()
    out, D = build()
    update_readme(D)
    if "--no-pdf" not in sys.argv:
        from office_convert import update_and_export
        update_and_export(out)
