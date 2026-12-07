"""Extrait le catalogue des filières du guide officiel de capacité (tour principal).

Entrée : data/raw/orientation.tn/guide_2026_tp.pdf
Sortie : data/interim/catalogue_2026.csv — une ligne par (code filière, type de bac) :
  code, filiere, etablissement, universite, specialites, domaine, type_bac,
  type_bac_ar, formule, capacite, score_2025, page

Les cellules fusionnées (filière, établissement, code) sont reportées vers le bas,
y compris d'une page à l'autre.

Usage : uv run scripts/extraire_guide.py [pdf] [sortie.csv]
"""

from __future__ import annotations

import csv
import re
import unicodedata
import sys
from pathlib import Path

import pymupdf

from commun import nombre, texte_ar, type_bac

RACINE = Path(__file__).resolve().parent.parent
PDF = RACINE / "data/raw/orientation.tn/guide_2026_tp.pdf"
CSV = RACINE / "data/interim/catalogue_2026.csv"

# Ordre des colonnes dans le PDF, de gauche à droite.
C_SCORE, C_CAPA, C_FORMULE, C_BAC, C_CODE, C_SPEC, C_ETAB, C_FILIERE = range(8)
TUTELLE = re.compile(r"\(([^()]*)\)")  # dernier groupe entre parenthèses : université ou direction
CODE = re.compile(r"^\s*(\d{5})\s*(.*)$", re.S)
DUREE = re.compile(r"^(.*?(?:\d+\s*سنوات|سنتان|سنة واحدة)(?:\s*\([^)]*\))?)\s*(.*)$")
FORMULE_OK = re.compile(r"FG(\+[-+*/().,A-Za-z0-9]+)?")


def domaine_de_la_page(page: pymupdf.Page, haut_tableau: float) -> str | None:
    """Le bandeau de domaine est un texte au-dessus du tableau."""
    morceaux = [
        b[4] for b in page.get_text("blocks") if b[3] <= haut_tableau + 1 and b[4].strip()
    ]
    # Le bandeau est déjà en ordre logique (formes de présentation seulement).
    texte = unicodedata.normalize("NFKC", " ".join(morceaux))
    return re.sub(r"\s+", " ", texte).strip() or None


def extraire(pdf: Path) -> list[dict]:
    doc = pymupdf.open(pdf)
    lignes: list[dict] = []
    filiere = etab = spec = code = restriction = domaine = None
    for no, page in enumerate(doc, start=1):
        tableaux = page.find_tables().tables
        if not tableaux:
            continue
        t = tableaux[0]
        domaine = domaine_de_la_page(page, t.bbox[1]) or domaine
        for cellules in t.extract():
            if len(cellules) != 8:
                continue
            # Les cellules fusionnées se mettent à jour avant tout filtrage,
            # sinon un code serait reporté sur les lignes d'une autre filière.
            nouveau = texte_ar(cellules[C_FILIERE])
            if nouveau and nouveau.startswith("الإجازة / الشعبة"):  # en-tête répété à chaque page
                nouveau = None
            # Une ligne sans code ni durée d'études porte la suite de la cellule filière (conditions),
            # pas une nouvelle filière : on la rattache à la filière en cours.
            if nouveau and filiere and not CODE.match(cellules[C_CODE] or "") and not DUREE.match(nouveau):
                if nouveau not in filiere:
                    filiere = f"{filiere} {nouveau}"
            elif nouveau:
                filiere = nouveau
            m_code = CODE.match(cellules[C_CODE] or "")
            if m_code:
                code = m_code.group(1)
                restriction = texte_ar(m_code.group(2))
                etab = texte_ar(cellules[C_ETAB]) or etab
                spec = texte_ar(cellules[C_SPEC])
            bac_ar = texte_ar(cellules[C_BAC])
            bac = type_bac(bac_ar)
            if bac is None:  # en-têtes, lignes vides
                if bac_ar and not bac_ar.startswith("نوع"):
                    print(f"  ? type de bac inconnu p.{no} : {bac_ar!r}")
                continue
            tutelles = list(TUTELLE.finditer(etab or ""))
            tutelle = tutelles[-1] if tutelles else None
            nom_etab = (etab or "")[: tutelle.start()].strip() if tutelle else (etab or "")
            note_etab = (etab or "")[tutelle.end():].strip() if tutelle else ""
            m_duree = DUREE.match(filiere or "")
            formule = (cellules[C_FORMULE] or "").strip().replace(" ", "")
            formule_ok = bool(FORMULE_OK.fullmatch(formule))
            capa = nombre(cellules[C_CAPA])
            lignes.append(
                {
                    "code": code,
                    "filiere": m_duree.group(1) if m_duree else filiere,
                    "conditions": m_duree.group(2) if m_duree else "",
                    "etablissement": nom_etab,
                    "tutelle": tutelle.group(1).strip() if tutelle else "",
                    "note_etablissement": note_etab,
                    "restriction": restriction,
                    "specialites": spec,
                    "domaine": domaine,
                    "type_bac": bac,
                    "type_bac_ar": bac_ar,
                    "matiere_exigee": "oui" if "+" in bac_ar else "",
                    "formule": formule if formule_ok else formule.replace("\n", " "),
                    "formule_a_verifier": "" if formule_ok else "oui",
                    "capacite": int(capa) if capa is not None else "",
                    "score_2025": nombre(cellules[C_SCORE]) if nombre(cellules[C_SCORE]) is not None else "",
                    "page": no,
                }
            )
    return completer_coupures(lignes)


def completer_coupures(lignes: list[dict]) -> list[dict]:
    """Cellule établissement coupée en bas de page (« …بتونس(الإدارة العامة », sans tutelle) :
    on reprend l'établissement complet d'une autre ligne du même code."""
    complet = {l["code"]: l for l in lignes if l["tutelle"]}
    for l in lignes:
        ref = complet.get(l["code"])
        if not l["tutelle"] and ref and l["etablissement"].startswith(ref["etablissement"]):
            for k in ("etablissement", "tutelle", "note_etablissement"):
                l[k] = ref[k]
    return lignes


def main() -> None:
    pdf = Path(sys.argv[1]) if len(sys.argv) > 1 else PDF
    sortie = Path(sys.argv[2]) if len(sys.argv) > 2 else CSV
    lignes = extraire(pdf)
    sortie.parent.mkdir(parents=True, exist_ok=True)
    with sortie.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(lignes[0]))
        w.writeheader()
        w.writerows(lignes)
    codes = {l["code"] for l in lignes}
    print(f"{len(lignes)} lignes, {len(codes)} codes filière → {sortie.relative_to(RACINE)}")


if __name__ == "__main__":
    main()
