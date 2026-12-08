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
    return [(re.compile(rf"(?<![\w])(?:{e['alias']})(?![\w])"), e) for e in d["ecoles"]]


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
    (2, r"el (?:theltha|thelths|talta|tel?tha|tlatha|thletha|thaltha|thalta)|(?:ال)?ثالثه|the third(?: one)?|la troisieme|le troisieme|3rd one"),
    (-1, r"el (?:lekhra|ekhra|e5ra|le5ra|ekhira|lekhrania)|(?:ال)?اخيره|the last(?: one)?|la derniere|le dernier"),
]
AUTRE = r"l'?(?:okhra|o5ra|ou5ra|ekher|e5er|ekhr|ekhra)\b|lo5ra|lokhra|el o5ra|(?:ال)?(?:اخري|اخر)|the other(?: one)?|l'autre|lautre"
PRONOM = (r"\b(?:hiya|hia|hya|houwa|houa|fiha|fih|feha|menha|minha|3liha|3lih|mte3ha|mte3ou|mta3ha|n7ebhech|n7ebhach|n7ebha|it|that one|"
          r"this one|celle-ci|celle la|celle-la|celui-ci|celui la)\b|\b(?:هي|هو|فيها|فيه|متاعها|متاعو|عليها)\b")
MEME_NOMBRE = re.compile(r"(?:b |bel |with (?:the )?|avec (?:le )?|)(?:nafs|nefs|same|meme) (?:el |le |the )?(?:score|fg|moyenne|note)")
MEME_VILLE = re.compile(r"(?:fi |f |dans |in )?(?:nafs|nefs|same|meme) (?:el |la |the )?(?:blasa|blassa|ville|city|mdina|wileya|wilaya)")
ELLIPSE_VILLE = re.compile(r"^(?:w|ou|et|and|wel|w el|what about|و)?\s*(?:fi|f|a|à|in|في)\s+(\w+)\s*"
                           r"(?:plutot|zeda|barka|aussi|instead|then)?\s*(?:\?|؟|ma famech|famech|$)")
# « famma fi Sfax ? », « فما في صفاقس ؟ » : existe-t-il (le même sujet) dans cette ville ?
FAMMA_VILLE = re.compile(r"(?:famma|fama|fema|فما|y a|is there|are there)\w*\s+(?:\w+\s+)?(?:fi|f|a|à|in|في)\s+(\w+)")
# « kifkif l'ekher », « comme l'autre », « same as the other » : l'élément dont on parlait juste avant.
COMME_AVANT = re.compile(r"(?:kifkif|kif kif|kif|comme|same as)\s+(?:" + "l'?(?:ekher|e5er|ekhr|okhra|o5ra)|l'autre|the other(?: one)?" + r")")
# Choix proposé par l'assistant : « 135 hédhi FG wala score T ? »
OPTIONS = re.compile(r"([\w'’.-]+(?: [\w'’.-]+)?)\s+(?:wala|walla|ou bien|ou|or|ولا|والا)\s+([\w'’.-]+(?: [\w'’.-]+)?)\s*[?؟]\s*$")
CELLE_DE = re.compile(r"(?:celle|celui|elli|eli|the one) (?:de|du|d'|fi|f|in|a|à|في) ?(\w+)|(?:اللي|الي) (?:في|ف) ?(\w+)")


@dataclass
class Element:
    type: str
    valeur: str
    ville: str | None = None
    etiquette: str = ""  # « 31318 (IHEC Sousse) » : ce que l'assistant a écrit à côté du code


@dataclass
class Memoire:
    """Ce que les tours précédents ont mis sur la table, dans l'ordre (le plus récent à la fin)."""

    listes: list[list[Element]] = field(default_factory=list)  # éléments énumérés, tour par tour
    sujets: list[str] = field(default_factory=list)
    villes: list[str] = field(default_factory=list)
    nombres: list[float] = field(default_factory=list)
    sujets_eleve: list[str] = field(default_factory=list)  # sujets cités par l'élève lui-même
    villes_eleve: list[str] = field(default_factory=list)
    elements: list[Element] = field(default_factory=list)  # tout ce qui a été cité, dans l'ordre
    options: list[str] = field(default_factory=list)  # choix proposés par le dernier tour de l'assistant


def lire_historique(historique: list[Tour], profil: ProfilConnu | None = None) -> Memoire:
    from tawjih.moteur import catalogue

    from .comprendre import comprendre as regles

    cat = catalogue()
    m = Memoire()
    for t in historique:
        codes = list(dict.fromkeys(CODE.findall(t.texte)))
        c = regles(t.texte, None, profil)
        if codes:
            def etiquette(k: str) -> str:
                x = re.search(rf"{k}\s*\(([^)]{{1,60}})\)", t.texte)
                return normaliser(x.group(1)) if x else ""

            liste = [Element("filiere", k, cat.filieres[k].gouvernorat or None if k in cat.filieres else None,
                             etiquette(k)) for k in codes]
        else:
            liste = [Element("sujet", s) for s in c.sujets]
        if codes or len(c.sujets) >= 2 or (c.sujets and t.role == "eleve"):
            m.listes.append(liste)
        m.elements += [e for e in liste if e not in m.elements[-3:]]
        m.sujets += [s for s in c.sujets if s not in m.sujets[-3:]]
        if c.ville:
            m.villes.append(c.ville)
        if t.role == "eleve":
            m.sujets_eleve += c.sujets
            if c.ville:
                m.villes_eleve.append(c.ville)
        if c.nombre is not None:
            m.nombres.append(c.nombre)
    if historique and historique[-1].role == "assistant":
        x = OPTIONS.search(historique[-1].texte.strip())
        if x:
            m.options = [x.group(1).split()[-1] if len(x.group(1).split()) > 1 and not x.group(1)[0].isupper()
                         else x.group(1), x.group(2)]
    return m


def references(message: str, historique: list[Tour], profil: ProfilConnu | None = None,
               memoire: Memoire | None = None) -> list[Reference]:
    if not historique:
        return []
    t = normaliser(message)
    m = memoire or lire_historique(historique, profil)
    derniere = m.listes[-1] if m.listes else []
    out: list[Reference] = []
    premiers = re.search(r"les (?:deux|2) premi(?:eres|ers)|the first (?:two|2)|اول (?:2|زوز|اثنين|اثنتين)(?!\w)|الزوز اللولين", t)
    if premiers:
        out.extend(Reference(expression=premiers.group(), type=e.type, valeur=e.valeur) for e in derniere[:2])
    for i, motif in ORDINAUX:
        for x in re.finditer(motif, t):
            if m.options and i in (0, 1, -1):  # réponse au choix que l'assistant vient de proposer
                out.append(Reference(expression=x.group(), type="option", valeur=m.options[i]))
            elif derniere and (i < len(derniere)):
                e = derniere[i]
                out.append(Reference(expression=x.group(), type=e.type, valeur=e.valeur))
    x = COMME_AVANT.search(t)
    if x:
        # L'élément cité juste avant celui dont on parle maintenant (celui du message, sinon le dernier cité).
        propres = set(extraire_sujets_(t)) | set(CODE.findall(t))
        els = [e for e in m.elements if e.valeur not in propres]
        if not propres and len(els) >= 2:
            els = els[:-1]
        if els:
            out.append(Reference(expression=x.group(), type=els[-1].type, valeur=els[-1].valeur))
    for x in ([] if COMME_AVANT.search(t) else re.finditer(AUTRE, t)):
        if len(derniere) <= 1:
            # « et l'autre ? » après qu'on a parlé d'une des deux : la liste de deux d'avant, l'autre élément.
            courant = derniere[0].valeur if derniere else (m.sujets[-1] if m.sujets else None)
            paire = next((l for l in reversed(m.listes) if len(l) == 2 and courant in {e.valeur for e in l}), None)
            if paire:
                e = paire[0] if paire[1].valeur == courant else paire[1]
                out.append(Reference(expression=x.group(), type=e.type, valeur=e.valeur))
        if len(derniere) == 2:
            # « l'autre » : celle des deux dont on ne vient pas de parler (la deuxième par défaut).
            courant = m.sujets[-1] if m.sujets else None
            e = derniere[0] if derniere[1].valeur == courant and derniere[1].type == "sujet" else derniere[1]
            out.append(Reference(expression=x.group(), type=e.type, valeur=e.valeur))
    for x in CELLE_DE.finditer(t):
        mot = next(g for g in x.groups() if g)
        from .comprendre import extraire_ville

        v = extraire_ville(mot)
        e = next((e for e in derniere if v and e.ville == v), None) or next(
            (e for e in derniere if len(mot) >= 3 and re.search(rf"\b{re.escape(mot)}\b", e.etiquette)), None)
        if e:
            out.append(Reference(expression=x.group(), type=e.type, valeur=e.valeur))
    x = MEME_NOMBRE.search(t)
    if x and m.nombres:
        out.append(Reference(expression=x.group().strip(), type="nombre", valeur=f"{m.nombres[-1]:g}"))
    x = MEME_VILLE.search(t)
    if x and m.villes:  # la ville que l'élève a citée, sinon la dernière citée
        out.append(Reference(expression=x.group().strip(), type="ville", valeur=(m.villes_eleve or m.villes)[-1]))
    for e in ecoles(message):  # « celle de l'IHEC » : la filière listée qui appartient à cet établissement
        el = next((el for el in derniere if el.type == "filiere" and el.valeur in e.codes), None) or next(
            (el for el in derniere if el.type == "filiere" and re.search(rf"\b{re.escape(e.alias)}\b", el.etiquette)), None)
        if el and re.search(r"(?:celle|celui|elli|eli|the one)\b", t):
            out.append(Reference(expression=e.alias, type="filiere", valeur=el.valeur))
    from .comprendre import extraire_sujets, extraire_ville

    x = ELLIPSE_VILLE.search(t) or FAMMA_VILLE.search(t)
    if x and extraire_ville(x.group(1)) and not extraire_sujets(t) and m.sujets and not CODE.search(t):
        # « w fi Sousse ? » : même sujet que le tour précédent, autre ville.
        out.append(Reference(expression=x.group().strip(" ?؟"), type="sujet", valeur=m.sujets[-1]))
    if not out and len(t.split()) <= 12:
        x = re.search(PRONOM, t)
        if x and (derniere or m.sujets):
            e = derniere[-1] if len(derniere) == 1 else None
            if e is None and m.sujets:  # le sujet que l'élève a lui-même amené, sinon le dernier cité
                e = Element("sujet", (m.sujets_eleve or m.sujets)[-1])
            if e:
                out.append(Reference(expression=x.group(), type=e.type, valeur=e.valeur))
    vus, uniques = set(), []
    for r in out:
        if (r.type, r.valeur) not in vus:
            vus.add((r.type, r.valeur))
            uniques.append(r)
    return uniques


def extraire_sujets_(t: str) -> list[str]:
    from .comprendre import extraire_sujets

    return extraire_sujets(t)


# ─── Ambiguïté et demandes multiples ─────────────────────────────────────────


PETIT_NOMBRE = re.compile(r"(?<![\w.,])(1?\d(?:[.,]\d+)?|20)(?![\w.,%]|\s*/)")
SCIENCES_VAGUE = re.compile(r"\b(?:sciences? student|bac (?:de )?sciences?|section sciences?|bac science)\b"
                            r"(?!\s*(?:exp|experimentales?|info\w*|tech\w*|eco\w*))")
FORMULE = re.compile(r"\bcoef\w*|\bmatieres? (?:au|du|de la|fil|f) (?:fg|formule)|\bformule\b|\bfg\b.{0,25}matier|"
                     r"matier.{0,25}\bfg\b")
DELAI = re.compile(r"\bdelai|\bdeadline|date limite|akher ajal|a5er ajal|آخر اجل|\bajal\b")
PRECISION_DELAI = re.compile(r"tour|reorient|inscri|tasjil|fiche|choix|paiement|resultat|1er|2e|principal")
MOYENNE_DITE = re.compile(r"moyenne|\bmoy\b|mo3ad|average|\bavg\b|معدل|\bmg\b|bac\b.{0,6}\d|\d.{0,8}bac\b")
CORRECTION = re.compile(r"\b(?:pas|not|machi|mouch|ghalt\w*|oops|plutot|instead|sorry|pardon)\b")


def ambiguite(c: Comprehension, message: str, profil: ProfilConnu | None) -> list[str]:
    """Lectures concurrentes qui changeraient la réponse ; [] si le message est clair.

    Règles, chacune une source de réponse différente : le sens d'un nombre (score T, FG, moyenne, note), la
    section quand la réponse en dépend (« sciences », formule du FG), l'établissement qui existe dans plusieurs
    villes, le délai de quelle étape. Une filière à choisir parmi plusieurs n'en est pas : la carte de choix y répond."""
    if c.intention == "detresse":
        return []
    t = normaliser(message)
    if DELAI.search(t) and not PRECISION_DELAI.search(t):
        return ["délai du tour principal", "délai de réorientation"]
    if c.intention in ("salutation", "hors_sujet"):
        return []
    from tawjih.moteur import catalogue

    section_profil = profil.section if profil else None
    section = c.section or section_profil
    refs = [r for r in c.references if r.type == "filiere"]
    if c.nombre is not None and c.sens_nombre == "inconnu":
        n = f"{c.nombre:g}"
        return [f"{n} = score T", f"{n} = FG"]
    petits = [x.group(1) for x in PETIT_NOMBRE.finditer(CODE.sub(" ", t)) if 8 <= float(x.group(1).replace(",", ".")) <= 20]
    seule_mg = set(c.notes) == {"MG"} and not MOYENNE_DITE.search(t)  # « 3andi 13 », « with 15 »
    if c.nombre is None and (not c.notes or seule_mg) and len(petits) == 1 and not CORRECTION.search(t):
        return [f"{petits[0]} = moyenne du bac", f"{petits[0]} = note d'une matière"]
    if not section_profil and SCIENCES_VAGUE.search(t):  # la section lue dans « bac sciences » n'est qu'une supposition
        return ["sciences expérimentales", "sciences de l'informatique", "sciences techniques"]
    if not section and FORMULE.search(t):
        return ["section mathématiques", "section sciences expérimentales", "autre section"]
    if c.codes or refs:
        return []
    cat = catalogue()
    for e in ([] if c.intention == "calcul_score" or c.sujets and len(c.ecoles) > 1 else c.ecoles):
        villes = list(dict.fromkeys(cat.filieres[k].gouvernorat for k in e.codes if k in cat.filieres))
        if not c.ville and len(villes) >= 2:
            return [f"{e.alias.upper()} {v}" for v in villes[:3]]
    return []


ELIGIBLE = re.compile(r"\bouverte?s?\b|\bopen to\b|\baccessibles?\b|maft?ou?7a|مفتوح[ه]?|ta9bel|accept\w* (?:le )?bac")
COMPARER = re.compile(r"\b9aren\w*|\bcompar\w*|\bvs\b|\bversus\b|قارن|farra9|far9|difference|a7sen|\bkhir\b|خير|"
                      r"laquelle|lequel|which one|better|افضل")
# Seconde demande d'information sur une filière : seuil, débouchés, lieu, inscription, délai.
INFO = re.compile(r"seuil|cutoff|debouch|nsajel|inscri|men 3am|men l3am|وين موجود|win mawjoud|delai|deadline|اجل|"
                  r"قداش (?:ال)?سكور متاع")
PEUX = re.compile(r"je peux|j'peux|njem|najem|nejem|can i|fits?\b|passe\b|ca passe|نجم")
VILLE_OUVERTE = re.compile(r"available in|win fi|famma fi|chnouma les licences|chnouwa famma fi|rester a|je veux rester|"
                           r"what'?s (?:there|available)|شنوة فما في")
CONSEIL = re.compile(r"tna?s+a7ni|tansa7ni|conseill\w*|recommand\w*|recommend\w*|suggest\w*|تنصحني")


def intentions(c: Comprehension, message: str) -> list[str]:
    """Toutes les demandes : la principale d'abord, puis celles que les indices montrent aussi."""
    from .comprendre import ADMISSION, CALCUL, EXPLORER

    t = normaliser(message)
    out = [c.intention]
    if c.intention in ("detresse", "hors_sujet", "inconnue") or (c.intention == "salutation" and not INFO.search(t)):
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
    deux = len(set(c.codes) | {r.valeur for r in refs}) >= 2 or len(c.sujets) >= 2 or len(c.ecoles) >= 2
    comparaison_explicite = re.search(r"compar|قارن|9aren|فرق|far9|difference|\bvs\b", t)
    preference_seule = c.intention == "recommandations" and c.preferences and not comparaison_explicite
    if COMPARER.search(t) and deux and not preference_seule:
        out.append("comparaison")
    if c.intention in ("comparaison", "calcul_score", "explorer", "salutation") and INFO.search(t) and (
            contenu or c.intention == "salutation") and (deux or c.intention != "comparaison"):
        out.append("info_filiere")
    if c.intention in ("comparaison", "recommandations") and c.nombre is not None and PEUX.search(t):
        out.append("question_admission")
    if CONSEIL.search(t):
        out.append("recommandations")
    if c.ville and (EXPLORER.search(t) or VILLE_OUVERTE.search(t)) and any(
            i in out for i in ("recommandations", "comparaison", "calcul_score")):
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
