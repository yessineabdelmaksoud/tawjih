"""Gouvernorat (wilaya) de chaque établissement, et filières qui ouvrent droit au bonus géographique.

Le bonus de 7 % (guide 2026, p. 16) s'applique quand la filière est dans la wilaya d'origine de l'élève,
sauf pour les filières de la liste officielle (guide 2026, p. 68 : « قائمة الشعب التي لا يتمتع من يطلبها
بالتنفيل الجغرافي »), identifiées par leur code national (3 derniers chiffres du code filière).

- Gouvernorat : lu dans le nom officiel de l'établissement (« … بصفاقس », « … بقصر هلال »), via une table
  ville → gouvernorat écrite à la main ci-dessous (localisation administrative connue des villes).
  Un établissement sans ville reconnue sort en erreur : rien n'est deviné. Quatre noms sans ville ont
  leur siège noté à la main (SIEGES) ; les lieux à cheval sur deux gouvernorats restent vides (A_VERIFIER).
- Exclusions : codes nationaux de la page 68 (transcription vérifiée contre le catalogue, voir
  verifier_transcriptions.py).

    uv run scripts/gouvernorats.py

Sorties : data/clean/etablissements_gouvernorats.csv, data/clean/bonus_geographique.json
"""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
CATALOGUE = RACINE / "data/interim/catalogue_2026.csv"
PAGE_EXCLUSIONS = RACINE / "data/interim/rag/transcriptions/guide2026_p068.md"
SORTIE_ETABS = RACINE / "data/clean/etablissements_gouvernorats.csv"
SORTIE_BONUS = RACINE / "data/clean/bonus_geographique.json"

# Les 24 gouvernorats : nom arabe → nom français usuel.
GOUVERNORATS = {
    "تونس": "Tunis", "أريانة": "Ariana", "بن عروس": "Ben Arous", "منوبة": "Manouba", "نابل": "Nabeul",
    "زغوان": "Zaghouan", "بنزرت": "Bizerte", "باجة": "Béja", "جندوبة": "Jendouba", "الكاف": "Le Kef",
    "سليانة": "Siliana", "سوسة": "Sousse", "المنستير": "Monastir", "المهدية": "Mahdia", "صفاقس": "Sfax",
    "القيروان": "Kairouan", "القصرين": "Kasserine", "سيدي بوزيد": "Sidi Bouzid", "قابس": "Gabès",
    "مدنين": "Médenine", "تطاوين": "Tataouine", "قفصة": "Gafsa", "توزر": "Tozeur", "قبلي": "Kébili",
}

# Villes citées dans les noms d'établissements qui ne sont pas des chefs-lieux → gouvernorat.
VILLES = {
    "قرطاج": "تونس", "قرطاج درمش": "تونس", "المرسى": "تونس", "باردو": "تونس", "سيدي الظريف": "تونس",
    "حلق الوادي": "تونس", "الكرم": "تونس",
    "سكرة": "أريانة", "سيدي ثابت": "أريانة", "الغزالة": "أريانة", "اريانة": "أريانة",
    "رادس": "بن عروس", "برج السدرية": "بن عروس", "مقرين": "بن عروس", "حمام الأنف": "بن عروس",
    "المروج": "بن عروس", "فوشانة": "بن عروس", "المحمدية": "بن عروس",
    "الدندان": "منوبة", "طبربة": "منوبة", "بئر الباي": "بن عروس", "المنار": "تونس",
    "الحمامات": "نابل", "قليبية": "نابل", "قربة": "نابل", "منزل تميم": "نابل", "بني خيار": "نابل",
    "ماطر": "بنزرت", "منزل بورقيبة": "بنزرت",
    "مقرن": "زغوان",
    "مجاز الباب": "باجة", "تبرسق": "باجة",
    "طبرقة": "جندوبة",
    "حمام سوسة": "سوسة", "شط مريم": "سوسة", "مساكن": "سوسة", "القلعة الكبرى": "سوسة",
    "قصر هلال": "المنستير", "المكنين": "المنستير",
    "سبيطلة": "القصرين",
    "جربة": "مدنين", "جرجيس": "مدنين", "مدنين": "مدنين",
    "المتلوي": "قفصة",
    "نفطة": "توزر",
}

LIEUX = {**{g: g for g in GOUVERNORATS}, **VILLES}

# Lieux à la limite de plusieurs gouvernorats du Grand Tunis : pas de réponse tant qu'un humain n'a pas
# vérifié l'adresse (le bonus reste alors « inconnu », jamais supposé).
A_VERIFIER = {"قصر السعيد", "الشرقية"}

# Établissements dont le nom ne cite pas de ville : siège connu (campus), noté comme tel dans la sortie.
SIEGES = {
    "المدرسة العليا لعلوم و تكنولوجيات التصميم": ("الدندان", "منوبة"),
    "المعهد العالي للاعلامية": ("أريانة", "أريانة"),
    "معهد الصحافة وعلوم الإخبار": ("منوبة (campus)", "منوبة"),
    "المعهد العالي للدراسات التكنولوجية قصر هلال": ("قصر هلال", "المنستير"),
    # « بتونس » dans le nom, mais le campus est hors du gouvernorat de Tunis.
    "المعهد العالي للدراسات التكنولوجية في المواصلات بتونس": ("الغزالة", "أريانة"),
    "المعهد العالي للتوثيق بتونس": ("منوبة (campus)", "منوبة"),
    # Siège pas assez sûr pour trancher : à vérifier.
    "المعهد العالي لتكنولوجيات البيئة والعمران والبنيان": ("", ""),
    "المعهد العالي للتربية المختصة": ("", ""),
}


def norm(s: str) -> str:
    s = re.sub(r"[ً-ْـ]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def gouvernorat_de(nom: str) -> tuple[str, str] | None:
    """(lieu lu, gouvernorat) : le lieu le plus long précédé de « ب » (« بصفاقس », « بالكاف »)."""
    n = norm(nom)
    for lieu in sorted(LIEUX | {l: "" for l in A_VERIFIER}, key=len, reverse=True):
        for forme in {lieu, lieu.replace("أ", "ا")}:
            if re.search(rf"(?:^|\s)ب{re.escape(forme)}(?:\s|$|\()", n):
                return lieu, LIEUX.get(lieu, "")
    return None


def exclusions() -> dict[str, str]:
    """Codes nationaux (3 chiffres) sans bonus géographique, avec l'intitulé lu dans le guide."""
    out = {}
    for ligne in PAGE_EXCLUSIONS.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\|\s*(\d{3})\s*\|\s*(.+?)\s*\|$", ligne)
        if m:
            out[m.group(1)] = m.group(2)
    return out


def main() -> None:
    lignes = list(csv.DictReader(CATALOGUE.open(encoding="utf-8")))
    etabs = sorted({(x["etablissement"].strip(), x["tutelle"].strip()) for x in lignes})
    sortie, inconnus = [], []
    for nom, univ in etabs:
        if nom in SIEGES:
            (lieu, gouv), methode = SIEGES[nom], "siège connu (nom sans ville)"
        elif r := gouvernorat_de(nom):
            (lieu, gouv), methode = r, "ville lue dans le nom"
        else:
            inconnus.append(nom)
            continue
        if not gouv:
            methode = "à vérifier (limite de gouvernorats)"
        elif lieu == "تونس" and nom not in SIEGES:
            # « de Tunis » peut désigner la ville comme marque : plusieurs campus sont en Ariana ou Manouba.
            methode = "ville lue dans le nom (Grand Tunis : adresse à confirmer)"
        sortie.append({"etablissement": nom, "universite": univ, "lieu_lu": lieu, "gouvernorat_ar": gouv,
                       "gouvernorat": GOUVERNORATS.get(gouv, ""), "methode": methode})
    if inconnus:
        print("Établissements sans lieu reconnu (ajouter la ville à VILLES) :", *inconnus, sep="\n  ")
        sys.exit(1)

    with SORTIE_ETABS.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(sortie[0]))
        w.writeheader()
        w.writerows(sortie)

    excl = exclusions()
    codes = sorted({x["code"] for x in lignes})
    sans_bonus = [c for c in codes if c[2:] in excl]
    SORTIE_BONUS.write_text(json.dumps({
        "taux": 0.07,
        "source": "guide2026.pdf p. 16 (règle) et p. 68 (liste des filières exclues, transcription vérifiée)",
        "regle": "T × 1,07 si la filière est dans le gouvernorat d'origine de l'élève (lycée ou centre d'examen),"
                 " sauf filières exclues. Si sa filière n'existe pas dans son gouvernorat : établissement le plus"
                 " proche du chef-lieu (non calculé ici, faute de distances officielles).",
        "codes_nationaux_exclus": excl,
        "codes_filiere_exclus": sans_bonus,
    }, ensure_ascii=False, indent=1), encoding="utf-8")

    par_gouv: dict[str, int] = {}
    for s in sortie:
        par_gouv[s["gouvernorat"] or "à vérifier"] = par_gouv.get(s["gouvernorat"] or "à vérifier", 0) + 1
    a_verifier = par_gouv.pop("à vérifier", 0)
    print(f"{len(sortie) - a_verifier} établissements localisés dans {len(par_gouv)} gouvernorats, {a_verifier} à vérifier : "
          + ", ".join(f"{g} {n}" for g, n in sorted(par_gouv.items(), key=lambda x: -x[1])))
    print(f"{len(excl)} codes nationaux exclus du bonus → {len(sans_bonus)} filières sur {len(codes)}")
    print(f"→ {SORTIE_ETABS.relative_to(RACINE)}, {SORTIE_BONUS.relative_to(RACINE)}")


if __name__ == "__main__":
    main()
