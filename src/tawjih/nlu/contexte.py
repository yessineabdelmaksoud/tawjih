"""NLU v5, couche contextuelle par règles (sans réseau, quelques ms) :

- liaison d'entités : sigles et noms d'établissements (INSAT, ISI, IHEC…) → établissements du guide et sujet ;
- références : « el thenya », « l'okhra », « hiya », « the second one », « celle de Sfax » → l'élément d'un tour
  précédent qu'elles désignent (code de filière listé par l'assistant, sujet cité, ville, nombre) ;
- ambiguïté : lectures concurrentes d'un message (nombre sans dire FG ou score…) ;
- demandes multiples : toutes les demandes d'un message, pas seulement la principale ;
- état du dialogue : profil + historique + message, une correction remplaçant l'ancienne valeur.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from .modele import Comprehension, Etat, ProfilConnu, Reference, Tour
from .texte import normaliser

CODE = re.compile(r"(?<!\d)\d{5}(?!\d)")


# ─── Liaison d'entités : établissements ──────────────────────────────────────


@dataclass(frozen=True)
class Ecole:
    alias: str
    sujet: str | None
    codes: tuple[str, ...]


@cache
def _ecoles() -> list[tuple[re.Pattern[str], dict]]:
    d = json.loads((Path(__file__).parent / "ecoles.json").read_text(encoding="utf-8"))
    return [(re.compile(rf"(?<![\w'])(?:{e['alias']})(?![\w])"), e) for e in d["ecoles"]]


@cache
def _codes_ecole(motif: str | None, exact: bool) -> tuple[str, ...]:
    if not motif:
        return ()
    from tawjih.moteur import catalogue

    m = re.compile(motif)
    out = []
    for f in catalogue().filieres.values():
        nom = normaliser(f.etablissement)
        if (nom == normaliser(motif)) if exact else m.search(nom):
            out.append(f.code)
    return tuple(sorted(out))


def ecoles(texte: str) -> list[Ecole]:
    """Établissements cités (texte brut ou normalisé), dans l'ordre du texte ; le plus long alias l'emporte."""
    t = normaliser(texte)
    trouves: list[tuple[int, int, Ecole]] = []
    for motif, e in _ecoles():
        for m in motif.finditer(t):
            trouves.append((m.start(), m.end(), Ecole(m.group(), e.get("sujet"),
                                                      _codes_ecole(e.get("motif"), bool(e.get("exact"))))))
    trouves.sort(key=lambda x: (x[0], -(x[1] - x[0])))
    out, fin = [], -1
    for a, b, e in trouves:
        if a >= fin:
            out.append(e)
            fin = b
    return out


# ─── Références à un tour précédent ──────────────────────────────────────────

ORDINAUX = [
    (0, r"el (?:loula|lowla|oula|ouwla|lewla|louwla)|(?:ال)?اولي|(?:ال)?لولى|the first(?: one)?|la premiere|le premier|1st one"),
    (1, r"el (?:thenya|thanya|thania|tanya|tenya|thenia|theni|thani|tani)|(?:ال)?ثانيه|the second(?: one)?|la (?:deuxieme|seconde)|le (?:deuxieme|second)|2nd one"),
    (2, r"el (?:theltha|thelths|talta|tel?tha)|(?:ال)?ثالثه|the third(?: one)?|la troisieme|le troisieme|3rd one"),
    (-1, r"el (?:lekhra|ekhra|e5ra|le5ra|ekhira|lekhrania)|(?:ال)?اخيره|the last(?: one)?|la derniere|le dernier"),
]
AUTRE = r"l'?(?:okhra|o5ra|ou5ra|ekher|e5er|ekhr|ekhra)\b|lo5ra|lokhra|el o5ra|(?:ال)?(?:اخري|اخر)|the other(?: one)?|l'autre|lautre"
PRONOM = (r"\b(?:hiya|hia|hya|houwa|houa|fiha|fih|feha|menha|minha|3liha|3lih|mte3ha|mte3ou|mta3ha|it|that one|"
          r"this one|celle-ci|celle la|celle-la|celui-ci|celui la)\b|\b(?:هي|هو|فيها|فيه|متاعها|متاعو|عليها)\b")
MEME_NOMBRE = re.compile(r"(?:b |bel |with (?:the )?|avec (?:le )?|)(?:nafs|nefs|same|meme) (?:el |le |the )?(?:score|fg|moyenne|note)")
MEME_VILLE = re.compile(r"(?:fi |f |dans |in )?(?:nafs|nefs|same|meme) (?:el |la |the )?(?:blasa|blassa|ville|city|mdina|wileya|wilaya)")
ELLIPSE_VILLE = re.compile(r"^(?:w|ou|et|and|wel|w el)?\s*(?:fi|f|a|à|in|في)\s+(\w+)\s*(?:\?|؟|ma famech|famech|$)")
CELLE_DE = re.compile(r"(?:celle|celui|elli|eli|the one) (?:de|du|d'|fi|f|in|a|à|في) ?(\w+)|(?:اللي|الي) (?:في|ف) ?(\w+)")


@dataclass
class Element:
    type: str
    valeur: str
    ville: str | None = None


@dataclass
class Memoire:
    """Ce que les tours précédents ont mis sur la table, dans l'ordre (le plus récent à la fin)."""

    listes: list[list[Element]] = field(default_factory=list)  # éléments énumérés, tour par tour
    sujets: list[str] = field(default_factory=list)
    villes: list[str] = field(default_factory=list)
    nombres: list[float] = field(default_factory=list)


def lire_historique(historique: list[Tour], profil: ProfilConnu | None = None) -> Memoire:
    from tawjih.moteur import catalogue

    from .comprendre import comprendre as regles

    cat = catalogue()
    m = Memoire()
    for t in historique:
        codes = list(dict.fromkeys(CODE.findall(t.texte)))
        c = regles(t.texte, None, profil)
        if codes:
            m.listes.append([Element("filiere", k, cat.filieres[k].gouvernorat or None if k in cat.filieres else None)
                             for k in codes])
        elif len(c.sujets) >= 2:
            m.listes.append([Element("sujet", s) for s in c.sujets])
        elif len(c.sujets) == 1 and t.role == "eleve":
            m.listes.append([Element("sujet", c.sujets[0])])
        m.sujets += [s for s in c.sujets if s not in m.sujets[-3:]]
        if c.ville:
            m.villes.append(c.ville)
        if c.nombre is not None:
            m.nombres.append(c.nombre)
    return m


def references(message: str, historique: list[Tour], profil: ProfilConnu | None = None,
               memoire: Memoire | None = None) -> list[Reference]:
    if not historique:
        return []
    t = normaliser(message)
    m = memoire or lire_historique(historique, profil)
    derniere = m.listes[-1] if m.listes else []
    out: list[Reference] = []
    for i, motif in ORDINAUX:
        for x in re.finditer(motif, t):
            if derniere and (i < len(derniere)):
                e = derniere[i]
                out.append(Reference(expression=x.group(), type=e.type, valeur=e.valeur))
    for x in re.finditer(AUTRE, t):
        if len(derniere) == 2:
            # « l'autre » : celle des deux dont on ne vient pas de parler (la deuxième par défaut).
            courant = m.sujets[-1] if m.sujets else None
            e = derniere[0] if derniere[1].valeur == courant and derniere[1].type == "sujet" else derniere[1]
            out.append(Reference(expression=x.group(), type=e.type, valeur=e.valeur))
    for x in CELLE_DE.finditer(t):
        mot = next(g for g in x.groups() if g)
        from .comprendre import extraire_ville

        v = extraire_ville(mot)
        e = next((e for e in derniere if v and e.ville == v), None)
        if e:
            out.append(Reference(expression=x.group(), type=e.type, valeur=e.valeur))
    x = MEME_NOMBRE.search(t)
    if x and m.nombres:
        out.append(Reference(expression=x.group().strip(), type="nombre", valeur=f"{m.nombres[-1]:g}"))
    x = MEME_VILLE.search(t)
    if x and m.villes:
        out.append(Reference(expression=x.group().strip(), type="ville", valeur=m.villes[-1]))
    for e in ecoles(message):  # « celle de l'IHEC » : la filière listée qui appartient à cet établissement
        el = next((el for el in derniere if el.type == "filiere" and el.valeur in e.codes), None)
        if el and re.search(r"(?:celle|celui|elli|eli|the one)\b", t):
            out.append(Reference(expression=e.alias, type="filiere", valeur=el.valeur))
    from .comprendre import extraire_sujets, extraire_ville

    x = ELLIPSE_VILLE.search(t)
    if x and extraire_ville(x.group(1)) and not extraire_sujets(t) and m.sujets:
        # « w fi Sousse ? » : même sujet que le tour précédent, autre ville.
        out.append(Reference(expression=x.group().strip(" ?؟"), type="sujet", valeur=m.sujets[-1]))
    if not out and len(t.split()) <= 12:
        x = re.search(PRONOM, t)
        if x and derniere:
            e = derniere[-1] if len(derniere) == 1 else None
            if e is None and m.sujets:
                e = Element("sujet", m.sujets[-1])
            if e:
                out.append(Reference(expression=x.group(), type=e.type, valeur=e.valeur))
    vus, uniques = set(), []
    for r in out:
        if (r.type, r.valeur) not in vus:
            vus.add((r.type, r.valeur))
            uniques.append(r)
    return uniques


# ─── Ambiguïté et demandes multiples ─────────────────────────────────────────


def ambiguite(c: Comprehension, message: str, profil: ProfilConnu | None) -> list[str]:
    """Lectures concurrentes qui changeraient la réponse ; [] si le message est clair."""
    options: list[str] = []
    if c.nombre is not None and c.sens_nombre == "inconnu":
        n = f"{c.nombre:g}"
        options = [f"{n} = score T", f"{n} = FG"]
    return options


ELIGIBLE = re.compile(r"\bouverte?s?\b|\bopen to\b|\baccessibles?\b|maft?ou?7a|مفتوحة|ta9bel|accept\w* (?:le )?bac")
COMPARER = re.compile(r"\b9aren\w*|\bcompar\w*|\bvs\b|\bversus\b|قارن")
CONSEIL = re.compile(r"tna?s+a7ni|tansa7ni|conseill\w*|recommand\w*|recommend\w*|suggest\w*|تنصحني")


def intentions(c: Comprehension, message: str) -> list[str]:
    """Toutes les demandes : la principale d'abord, puis celles que les indices montrent aussi."""
    from .comprendre import ADMISSION, CALCUL, EXPLORER

    t = normaliser(message)
    out = [c.intention]
    if c.intention in ("detresse", "salutation", "hors_sujet", "inconnue"):
        return out
    refs = [r for r in c.references if r.type == "filiere" and r.valeur]
    contenu = bool(c.sujets or c.codes or c.ecoles or refs or c.nombre is not None)
    if c.intention != "calcul_score" and CALCUL.search(t) and (
            c.intention in ("question_admission", "comparaison") or contenu):
        out.append("calcul_score")
    if c.intention != "question_admission" and ADMISSION.search(t) and contenu and c.intention in (
            "calcul_score", "comparaison"):
        out.append("question_admission")
    if ELIGIBLE.search(t) and (c.codes or c.sujets or refs):
        out.append("info_filiere")
    if COMPARER.search(t) and (len(set(c.codes) | {r.valeur for r in refs}) >= 2 or len(c.sujets) >= 2):
        out.append("comparaison")
    if CONSEIL.search(t):
        out.append("recommandations")
    if "recommandations" in out and EXPLORER.search(t) and c.ville:
        out.append("explorer")
    return list(dict.fromkeys(out))


# ─── État du dialogue ────────────────────────────────────────────────────────


def etat(c: Comprehension, historique: list[Tour], profil: ProfilConnu | None, refs: list[Reference]) -> Etat | None:
    """Ce que Tawjih tient pour confirmé après ce tour. None sans historique (le profil suffit)."""
    if not historique:
        return None
    from .comprendre import comprendre as regles

    profil = profil or ProfilConnu()
    section, notes, interets = profil.section, dict(profil.notes), list(profil.interets)
    vises: list[str] = []
    refuses: list[str] = []
    ville, codes = None, []
    tours = [regles(t.texte, None, profil) for t in historique if t.role == "eleve"] + [c]
    for x in tours:
        section = x.section or section
        notes.update(x.notes)
        interets += [i for i in x.interets if i not in interets]
        neg = {p.sujet for p in x.preferences if p.polarite == "negative"}
        pos = {p.sujet for p in x.preferences if p.polarite == "positive"}
        refuses = [s for s in refuses if s not in pos] + [s for s in neg if s not in refuses]
        nouveaux = [s for s in x.sujets if s not in neg]
        if nouveaux:
            vises = nouveaux
        vises = [s for s in vises if s not in refuses]
        ville = x.ville or ville
        if x.codes:
            codes = list(x.codes)
        elif nouveaux:  # un nouveau sujet remplace les filières d'avant (« w informatique fi Sousse ? »)
            codes = []
    ref_codes = [r.valeur for r in refs if r.type == "filiere"]
    ref_sujets = [r.valeur for r in refs if r.type == "sujet"]
    if ref_codes:
        codes = ref_codes
    if ref_sujets and not c.sujets:
        vises = ref_sujets
    return Etat(section=section, notes=notes, interets=interets, sujets_vises=vises, sujets_refuses=refuses,
                ville=ville, codes=codes)
