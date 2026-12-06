"""Données personnelles (P7) : rien d'identifiant ne quitte le serveur.

`masquer_pii` remplace noms, téléphones et e-mails par des marqueurs avant TOUT appel externe ; il est appliqué
dans `tawjih.llm.structure`, le seul point de sortie vers un fournisseur. Les nombres de l'élève (notes, scores)
sont, eux, déjà remplacés par des renvois ⟦nK⟧ dans le NLU et la rédaction.
"""

from __future__ import annotations

import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Téléphones tunisiens (8 chiffres, avec ou sans +216 / 00216, espaces ou points) et numéros internationaux longs.
TELEPHONE = re.compile(r"(?:(?:\+|00)\d{2,3}[\s.-]?)?(?<!\d)(?:[2-9]\d[\s.-]?\d{3}[\s.-]?\d{3}|\d{2}(?:[\s.-]\d{2}){3})(?!\d)")
# « ena esmi X », « je m'appelle X », « my name is X », « اسمي X »… : le ou les deux mots qui suivent.
NOM = re.compile(
    r"(?P<intro>(?i:\b(?:ena |ana |enaya )?(?:esmi|ismi|asmi|smiti|esmiti)\s+|\bje m'?appelle\s+|\bmoi c'?est\s+|"
    r"\bmon (?:nom|prenom|prénom) (?:est|c'?est)\s+|\bmy name is\s+|\bi'?m called\s+|\bcall me\s+|"
    r"(?:اسمي|إسمي|انا اسمي)\s+))"
    # Le premier mot quelle que soit sa casse (« esmi amine »), puis jusqu'à deux mots à majuscule (« Ben Salah »)
    # ou une particule de nom de famille suivie d'un mot (« ben salah ») ; « and », « et » ne sont pas avalés.
    r"(?P<nom>[^\s,.;!?0-9]{2,}(?:\s+(?:[A-ZÀ-Ý][^\s,.;!?0-9]+|(?i:ben|bin|bel|ibn|bou|el)\s+[^\s,.;!?0-9]+)){0,2})")
# Signature en fin de message : « Merci, Youssef », ou une formule de fin sur une ligne puis le nom seul dessous.
SIGNATURE = re.compile(r"(?P<intro>(?:^|\n)\s*(?i:--|cordialement|merci|thanks|ya3tik sa7a)(?:[^\n]{0,40}\n|,?\s*\n?)\s*)(?P<nom>[A-ZÀ-Ý][a-zà-ÿ]+(?:\s+[A-ZÀ-Ý][a-zà-ÿ]+)?)\s*$")


def masquer_pii(texte: str) -> str:
    t = EMAIL.sub("⟦email⟧", texte)
    t = NOM.sub(lambda m: m.group("intro") + "⟦nom⟧", t)
    t = SIGNATURE.sub(lambda m: m.group("intro") + "⟦nom⟧", t)
    # Après les noms : un code de filière (5 chiffres) n'est pas un téléphone (8 chiffres).
    return TELEPHONE.sub("⟦tel⟧", t)


def contient_pii(texte: str) -> bool:
    return masquer_pii(texte) != texte
