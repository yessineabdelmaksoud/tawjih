"""Contrôle croisé des pages transcrites depuis l'image (data/interim/rag/transcriptions/).

Les transcriptions viennent d'une lecture d'image par un modèle : elles peuvent contenir des erreurs.
On les compare à deux sources extraites indépendamment :
  - le catalogue (guide de capacité, texte PDF lisible) : codes, intitulés, formules, scores 2025 ;
  - les règles (regles_2026.json, relues à la main) : formules FG par section ;
  - la couche texte du PDF elle-même : ses lettres arabes sont illisibles, mais ses chiffres sont bons.
    Chaque nombre lu sur l'image doit s'y retrouver (sinon : il vient d'une image, ou il est faux).
Ce qui concorde est confirmé deux fois ; ce qui ne concorde pas part en relecture humaine.

    uv run scripts/verifier_transcriptions.py

Sortie : data/interim/rag/verification_transcriptions.json (lignes confirmées, lignes à relire).
"""

from __future__ import annotations

import csv
import json
import re
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path

import pymupdf

RACINE = Path(__file__).resolve().parents[1]
TRANS = RACINE / "data/interim/rag/transcriptions"
SORTIE = RACINE / "data/interim/rag/verification_transcriptions.json"

DUREE = re.compile(r"\d+\s*سنوات|سنتان|سنة واحدة|\(أمد\)|أمد")
SEUIL_NOM = 0.85
BACS_AR = {
    "آداب": "lettres", "رياضيات": "mathematiques", "علوم تجريبية": "sciences_experimentales",
    "إقتصاد وتصرف": "economie_gestion", "اقتصاد وتصرف": "economie_gestion",
    "العلوم التقنية": "sciences_techniques", "علوم التقنية": "sciences_techniques",
    "علوم الإعلامية": "sciences_informatique", "رياضة": "sport",
}
SECTIONS_P18 = ["lettres", "mathematiques", "sciences_experimentales", "economie_gestion",
                "sciences_techniques", "sciences_informatique", "sport"]


def norm(s: str) -> str:
    """Comparaison tolérante : sans durée, diacritiques, tatweel, variantes d'alif, ponctuation."""
    s = DUREE.sub(" ", s)
    s = re.sub(r"[ً-ْـ]", "", s)
    s = s.translate(str.maketrans("إأآٱىة", "اااايه"))
    s = re.sub(r"[^\w]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def proche(a: str, b: str) -> float:
    return SequenceMatcher(None, norm(a), norm(b)).ratio()


def formule(s: str) -> str:
    """Formule comparable : sans espaces, virgule décimale = point, parenthèses du PDF retournées."""
    s = s.replace(" ", "").replace(",", ".").upper()
    return re.sub(r"[()]", "", s)


def lignes_tableau(texte: str) -> list[list[str]]:
    return [[c.strip() for c in l.strip().strip("|").split("|")]
            for l in texte.splitlines() if l.strip().startswith("|") and not re.match(r"^\|[-| ]+\|$", l.strip())]


def main() -> None:
    cat = list(csv.DictReader((RACINE / "data/interim/catalogue_2026.csv").open(encoding="utf-8")))
    par_code = defaultdict(list)
    noms_nationaux = defaultdict(set)
    for x in cat:
        par_code[x["code"]].append(x)
        noms_nationaux[x["code"][2:]].add(x["filiere"])
    regles = json.loads((RACINE / "data/clean/regles_2026.json").read_text(encoding="utf-8"))

    pdfs = {nom: pymupdf.open(RACINE / f"data/raw/orientation.tn/{nom}.pdf") for nom in ("guide2026", "guideBE26")}
    nombres = {"lus": 0, "retrouves": 0}
    non_retrouves: list[dict] = []
    confirme: list[dict] = []
    a_relire: list[dict] = []

    def ajoute(ok: bool, page: str, quoi: str, lu: str, attendu: str, score: float | None = None) -> None:
        e = {"page": page, "quoi": quoi, "lu": lu, "attendu": attendu}
        if score is not None:
            e["similarite"] = round(score, 2)
        (confirme if ok else a_relire).append(e)

    for f in sorted(TRANS.glob("*.md")):
        page = f.stem
        texte = f.read_text(encoding="utf-8")

        # 0. Nombres lus vs nombres de la couche texte du PDF (même page).
        doc, no = page.rsplit("_p", 1)
        compte = lambda t: Counter(re.findall(r"\d+(?:[.,]\d+)?", t))
        lus = compte(re.sub(r"<!--.*?-->", "", texte))
        pdf = compte(pdfs[doc][int(no) - 1].get_text())
        nombres["lus"] += sum(lus.values())
        nombres["retrouves"] += sum((lus & pdf).values())
        if manque := lus - pdf:
            non_retrouves.append({"page": page, "nombres": sorted(manque)})

        # 1. Tableau des codes nationaux (3 chiffres) : intitulé lu vs intitulé du catalogue.
        for cells in lignes_tableau(texte):
            if len(cells) == 2 and re.fullmatch(r"\d{3}", cells[0]):
                nat, nom = cells
                cands = noms_nationaux.get(nat)
                if not cands:
                    ajoute(False, page, f"code national {nat}", nom, "absent du catalogue 2026")
                    continue
                meilleur = max(cands, key=lambda c: proche(nom, c))
                s = proche(nom, meilleur)
                ajoute(s >= SEUIL_NOM, page, f"code national {nat}", nom, meilleur, s)

        # 2. Lignes filière (code 5 chiffres) : intitulé, puis formule et score 2025 par bac.
        code = None
        for cells in lignes_tableau(texte):
            m = next((re.fullmatch(r"(\d{5})", c) for c in cells if re.fullmatch(r"\d{5}", c)), None)
            if m:
                code = m.group(1)
                if code.startswith("99"):  # bourses et prépas à l'étranger : hors catalogue du tour principal
                    code = None
                    continue
                if code not in par_code:
                    ajoute(False, page, f"code {code}", " | ".join(cells)[:120], "absent du catalogue 2026")
                    code = None
                    continue
                nom = next((c for c in cells if c and not re.fullmatch(r"[\d.\-]+", c)), "")
                if len(cells) == 3:  # tableau d'exemple (n°, code, intitulé)
                    nom = cells[2]
                s = proche(nom.split(" - ")[0], par_code[code][0]["filiere"])
                ajoute(s >= SEUIL_NOM - 0.15, page, f"intitulé {code}", nom[:100], par_code[code][0]["filiere"], s)
            if code and len(cells) >= 7:
                bac = BACS_AR.get(cells[4].strip())
                ref = next((x for x in par_code[code] if x["type_bac"] == bac), None)
                if not bac or not ref:
                    continue
                ajoute(formule(cells[5]) == formule(ref["formule"]), page, f"formule {code} {bac}",
                       cells[5], ref["formule"])
                lu = cells[6].strip()
                attendu = ref["score_2025"] or "-"
                egal = (lu in ("-", "") and attendu == "-") or (
                    lu not in ("-", "") and attendu != "-" and abs(float(lu) - float(attendu)) < 0.005)
                ajoute(egal, page, f"score 2025 {code} {bac}", lu, attendu)

        # 3. Formules FG par section (page 18) vs règles relues à la main.
        fg = re.findall(r"^FG\s*=\s*(.+)$", texte, re.M)
        if len(fg) == len(SECTIONS_P18):
            for sec, lu in zip(SECTIONS_P18, fg):
                attendu = regles["formules_fg"][sec]["texte"].split("=", 1)[1]
                ajoute(formule(lu) == formule(attendu), page, f"FG {sec}", lu.strip(), attendu.strip())

    SORTIE.write_text(json.dumps({"confirme": confirme, "a_relire": a_relire, "nombres": nombres,
                                  "nombres_non_retrouves": non_retrouves}, ensure_ascii=False, indent=1),
                      encoding="utf-8")
    pages = defaultdict(lambda: [0, 0])
    for e in confirme:
        pages[e["page"]][0] += 1
    for e in a_relire:
        pages[e["page"]][1] += 1
    for p, (ok, ko) in sorted(pages.items()):
        print(f"{p:18s} confirmé {ok:3d}   à relire {ko:3d}")
    print(f"\nTotal : {len(confirme)} éléments confirmés par une autre source, {len(a_relire)} à relire")
    for e in a_relire:
        print(f"  {e['page']} · {e['quoi']} : lu « {e['lu'][:70]} » / attendu « {e['attendu'][:70]} »"
              + (f" ({e['similarite']})" if "similarite" in e else ""))
    print(f"\nNombres : {nombres['retrouves']}/{nombres['lus']} lus sur l'image se retrouvent dans la couche texte"
          " du PDF.")
    for e in non_retrouves:
        print(f"  {e['page']} : {', '.join(e['nombres'][:12])}")
    print(f"→ {SORTIE.relative_to(RACINE)}")


if __name__ == "__main__":
    main()
