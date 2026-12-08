"""Nombres dictés en arabe/darja : même traitement local que les chiffres.

Grammaire volontairement limitée aux cardinaux de 0 à 999 et décimales simples.
On ne change pas les mots alentour et on ne joint jamais deux nombres sans « و ».
"""

from __future__ import annotations

import re
import unicodedata

CHIFFRES = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def _cle(mot: str) -> str:
    mot = "".join(c for c in unicodedata.normalize("NFD", mot) if unicodedata.category(c) != "Mn")
    return re.sub("[أإآٱ]", "ا", mot).replace("ة", "ه").replace("ى", "ي").replace("ـ", "")


VALEURS = {}
for valeur, alias in {
    0: "صفر", 1: "واحد واحدة احد احدى", 2: "اثنان اثنين اثنتان اثنتين اثنا اثني اثنتا اثنتي زوز ثنين",
    3: "ثلاث ثلاثة ثلاثه", 4: "اربع اربعة اربعه", 5: "خمس خمسة خمسه",
    6: "ست ستة سته", 7: "سبع سبعة سبعه", 8: "ثمان ثمانية ثمانيه ثماني",
    9: "تسع تسعة تسعه", 10: "عشر عشرة عشره", 11: "احداش حداش",
    12: "اثناش ثناش", 13: "ثلاثتاش ثلطاش", 14: "اربعتاش اربطاش",
    15: "خمستاش خمسطاش", 16: "ستاش سطاش", 17: "سبعتاش سبعطاش",
    18: "ثمانتاش ثمنطاش", 19: "تسعتاش تسعطاش",
    20: "عشرون عشرين", 30: "ثلاثون ثلاثين", 40: "اربعون اربعين",
    50: "خمسون خمسين", 60: "ستون ستين", 70: "سبعون سبعين",
    80: "ثمانون ثمانين", 90: "تسعون تسعين",
    100: "مية ميه مائة مئه مئة", 200: "ميتين مائتين مئتين مئتان مائتان",
    300: "ثلاثمائة ثلاثمئة", 400: "اربعمائة اربعمئة", 500: "خمسمائة خمسمئة",
    600: "ستمائة ستمئة", 700: "سبعمائة سبعمئة", 800: "ثمانمائة ثمانمئة",
    900: "تسعمائة تسعمئة",
}.items():
    VALEURS.update({_cle(a): valeur for a in alias.split()})

MOT = re.compile(r"[\u0621-\u063a\u0641-\u065f\u0671]+|\d+(?:[.,٫،]\d+)?")


def convertir(texte: str) -> str:
    """Préserve les codes/arabizi et convertit les nombres avant extraction ou masquage."""
    texte = texte.translate(CHIFFRES)
    mots = list(MOT.finditer(texte))
    remplacements = []

    def lire(i):
        if i >= len(mots):
            return None, False
        t = _cle(mots[i].group())
        if t in VALEURS:
            return VALEURS[t], False
        if t.startswith("و") and t[1:] in VALEURS:
            return VALEURS[t[1:]], True
        if re.fullmatch(r"\d+(?:[.,٫،]\d+)?", t):
            return float(re.sub("[,٫،]", ".", t)), False
        return None, False

    def voisin(i, j):
        return j < len(mots) and not texte[mots[i].end():mots[j].start()].strip()

    def suite(i):
        j = i + 1
        if not voisin(i, j):
            return None, j
        v, lie = lire(j)
        if lie:
            return v, j
        if _cle(mots[j].group()) == "و" and voisin(j, j + 1):
            v, _ = lire(j + 1)
            return v, j + 1
        return None, j

    i = 0
    while i < len(mots):
        debut = i
        v, _ = lire(i)
        if v is None:
            i += 1
            continue
        # أحد عشر / ستة عشر… et مائة وثمانون / مية و واحد و ثمانين.
        if 1 <= v <= 9 and voisin(i, i + 1):
            suivant, lie = lire(i + 1)
            if suivant == 10 and not lie:
                v, i = 10 + v, i + 1
            elif suivant == 100 and not lie and v >= 3:
                v, i = 100 * v, i + 1
        if v >= 100 and v % 100 == 0:
            suivant, j = suite(i)
            if suivant is not None and 0 < suivant < 100:
                v, i = v + suivant, j
        unite = v % 100
        if 1 <= unite <= 9 and voisin(i, i + 1):
            suivant, lie = lire(i + 1)
            if suivant == 10 and not lie:
                v, i = v + 10, i + 1
                unite = v % 100
        if 1 <= unite <= 9:
            suivant, j = suite(i)
            if suivant is not None and 20 <= suivant <= 90 and suivant % 10 == 0:
                v, i = v + suivant, j
        # Notes : « سبعتاش فاصلة خمسة », « اثناش و نص ».
        if voisin(i, i + 1) and _cle(mots[i + 1].group()) in ("فاصله", "فاصل", "نقطه"):
            j = i + 2
            fraction, _ = lire(j)
            if voisin(i + 1, j) and fraction is not None and 0 <= fraction < 100 and fraction == int(fraction):
                v, i = v + fraction / (10 if fraction < 10 else 100), j
        elif voisin(i, i + 1) and _cle(mots[i + 1].group()) in ("ونص", "ونصف"):
            v, i = v + 0.5, i + 1
        elif voisin(i, i + 1) and _cle(mots[i + 1].group()) == "و" and voisin(i + 1, i + 2):
            if _cle(mots[i + 2].group()) in ("نص", "نصف"):
                v, i = v + 0.5, i + 2
        brut = texte[mots[debut].start():mots[i].end()]
        if not re.fullmatch(r"\d+(?:[.,٫،]\d+)?", brut):
            remplacements.append((mots[debut].start(), mots[i].end(), f"{v:g}"))
        i += 1
    for a, b, valeur in reversed(remplacements):
        texte = texte[:a] + valeur + texte[b:]
    return texte
