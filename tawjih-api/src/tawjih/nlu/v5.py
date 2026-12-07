"""NLU v5 contextuelle (P3) : demandes multiples, préférences, références, ambiguïté, établissements, état du dialogue.

    comprendre(message, historique, profil, avec_llm) → Comprehension (champs v5 remplis)

Voie rapide (règles + classifieur + contexte.py, sans réseau) : toujours calculée. Elle suffit pour les messages
triviaux (salutation courte, détresse reconnue par le lexique) et quand le LLM n'est pas autorisé.
Voie LLM (si autorisée) : extraction structurée étendue (schéma ci-dessous) pour tout le reste ; le code revalide
chaque champ (listes fermées, références contre les éléments réellement présents dans l'historique) et garde
les nombres de l'élève (le LLM ne voit que des renvois ⟦nK⟧).

Réglages (REGLAGES, choisis sur le dev v2 et dev2 seulement) : d'où viennent les sujets, les préférences et
l'extraction quand les deux voies sont disponibles.
"""

from __future__ import annotations

import re
from functools import cache
from typing import Literal

from pydantic import BaseModel, Field

from .. import llm
from . import cascade, contexte, politique
from .comprendre import SALUTATION
from .llm import NOMBRE, NoteCitee, SYSTEME, lettre_arabizi, masquer
from .modele import Comprehension, EcoleCitee, Intention, Interet, ProfilConnu, Reference, Section, SensNombre, Tour
from .texte import normaliser
from .vocabulaire import VILLES, sujets

REGLAGES = {
    "sujets": "llm_si_regles_vides",  # regles | llm | union | llm_si_regles_vides
    "preferences": "union",  # regles | llm | union
    "extraction": "completer",  # regles | completer (règles, complétées par le LLM quand elles n'ont rien vu)
    "references": "llm_puis_regles",  # regles | llm_puis_regles
}


# ─── Voie rapide ─────────────────────────────────────────────────────────────


def _ecoles(c: Comprehension, message: str) -> Comprehension:
    vues = contexte.ecoles(message)
    if not vues:
        return c
    sujets_c = list(c.sujets)
    for e in vues:
        if e.sujet and e.sujet not in sujets_c:
            sujets_c.append(e.sujet)
    return c.model_copy(update={"sujets": sujets_c, "ecoles": [EcoleCitee(alias=e.alias, sujet=e.sujet,
                                                                          codes=list(e.codes)) for e in vues]})


def _finir(c: Comprehension, message: str, historique: list[Tour], profil: ProfilConnu,
           refs: list[Reference] | None = None, options: list[str] | None = None,
           intentions: list[str] | None = None) -> Comprehension:
    """Recalcule ce qui dépend de l'extraction : question (politique), candidates, état, champs v5."""
    refuses = {p.sujet for p in c.preferences if p.polarite == "negative"}
    vises = [s for s in c.sujets if s not in refuses]
    hors_guide = bool(vises) and sujets()[vises[0]].hors_guide and not c.codes
    q = politique.question(intention=c.intention, section=c.section or profil.section,
                           notes={**profil.notes, **c.notes}, sujets=vises, codes=c.codes, ville=c.ville,
                           interets=[*profil.interets, *c.interets], nombre=c.nombre, sens_nombre=c.sens_nombre,
                           hors_guide=hors_guide)
    cands = list(politique.candidates(vises, c.codes, c.ville))
    ecole_codes = [k for e in c.ecoles for k in e.codes]
    if ecole_codes and not c.codes:
        cands = [k for k in cands if k in ecole_codes] or ecole_codes
    refs = contexte.references(message, historique, profil) if refs is None else refs
    options = contexte.ambiguite(c, message, profil) if options is None else options
    its = intentions or contexte.intentions(c.model_copy(update={"references": refs}), message)
    if c.intention not in its:
        its = [c.intention, *its]
    c = c.model_copy(update={"question": q, "hors_guide": hors_guide, "candidates": cands[:50], "references": refs,
                             "ambigu": len(options) >= 2, "options": options if len(options) >= 2 else [],
                             "intentions": list(dict.fromkeys(its))})
    return c.model_copy(update={"etat": contexte.etat(c, historique, profil, refs)})


def _base(message: str, historique: list[Tour], profil: ProfilConnu) -> Comprehension:
    """Cascade sans LLM, corrigée de deux défauts connus du classifieur :
    - détresse vue par le seul classifieur sur un message d'orientation clair (sujets, préférences) : l'intention
      des règles est gardée, l'alerte reste levée (le soutien est ajouté à la réponse) ;
    - relance courte qui renvoie au contexte (« w el thenya ? ») : même demande que le tour précédent."""
    from .comprendre import comprendre as regles

    c = cascade.comprendre(message, historique, profil, avec_llm=False)
    r = None
    if c.intention == "detresse" and c.source == "classifieur":
        r = regles(message, historique, profil)
        if r.intention != "detresse" and (r.sujets or r.codes or r.preferences):
            c = r.model_copy(update={"source": "regles", "alerte_detresse": True})
    c = _ecoles(c, message)
    if historique and c.intention in ("hors_sujet", "inconnue", "info_filiere") and len(normaliser(message).split()) <= 8:
        if contexte.references(message, historique, profil):
            precedent = next((t.texte for t in reversed(historique) if t.role == "eleve"), None)
            if precedent:
                avant = regles(precedent, None, profil).intention
                if avant in ("calcul_score", "question_admission", "comparaison", "info_filiere"):
                    c = c.model_copy(update={"intention": avant})
                elif c.intention != "info_filiere":
                    c = c.model_copy(update={"intention": "info_filiere"})
    return c


def rapide(message: str, historique: list[Tour] | None = None, profil: ProfilConnu | None = None) -> Comprehension:
    historique, profil = historique or [], profil or ProfilConnu()
    return _finir(_base(message, historique, profil), message, historique, profil)


def trivial(c: Comprehension, message: str) -> bool:
    """Messages pour lesquels le LLM n'apporte rien : salutation courte, détresse vue par le lexique."""
    t = normaliser(message)
    if c.intention == "detresse" and c.source == "regles":
        return True
    return c.intention == "salutation" and bool(SALUTATION.search(t)) and len(t.split()) <= 5


# ─── Voie LLM ────────────────────────────────────────────────────────────────

SYSTEME_V5 = SYSTEME + """

## demandes multiples
- intentions : TOUTES les demandes du message (mêmes valeurs que intention), la principale incluse. Une seule demande → [intention].

## préférences
- preferences : chaque goût (positive) ou refus (negative) EXPRIMÉ pour un sujet de la liste (« n7eb el finance » → finance positive ; « ma n7ebch el tob », « anything but medicine », « pas la médecine » → medecine negative). Demander une information n'est pas un goût. Attention aux doubles négations.

## références au contexte
- references : expressions du message qui renvoient à un élément des tours précédents (« el thenya », « l'okhra », « hiya », « the second one », « celle de Sfax »). Pour chacune : expression = les mots exacts du message ; element = l'identifiant E1, E2… de la liste <elements> si l'élément y est ; sinon type + valeur (clé de sujet, ville). Sans historique → [].

## ambiguïté
- ambigu = true seulement si le message admet plusieurs lectures qui changeraient la réponse (un nombre sans dire FG ou score ; « info » qui peut être la section ou la filière ; un sigle qui désigne plusieurs choses). options = au moins deux lectures courtes. Sinon false et []."""


class RefLLM(BaseModel):
    expression: str
    element: str | None = Field(default=None, description="E1, E2… si l'élément est dans <elements>.")
    type: Literal["filiere", "sujet", "ville", "nombre", "option"] | None = None
    valeur: str | None = None


class PrefLLM(BaseModel):
    sujet: str
    polarite: Literal["positive", "negative"]


@cache
def _schema_v5():
    CleSujet = Literal[tuple(sujets())]  # type: ignore[valid-type]
    Ville = Literal[tuple(VILLES)]  # type: ignore[valid-type]

    class ExtractionV5(BaseModel):
        intention: Intention
        intentions: list[Intention]
        section: Section | None = Field(description="Section du bac dite dans CE message, sinon null.")
        notes: list[NoteCitee] = Field(description="Notes sur 20 citées, chacune liée à son renvoi.")
        sujets: list[CleSujet] = Field(description="Domaines mentionnés, refusés compris, dans l'ordre du message.")
        codes: list[str] = Field(description="Codes de filière à 5 chiffres cités tels quels dans CE message.")
        ville: Ville | None = Field(description="Ville citée pour étudier (pas le pays).")
        interets: list[Interet]
        nombre: str | None = Field(description="Renvoi (nK) du FG ou du score cité, pas une note sur 20.")
        sens_nombre: SensNombre | None
        preferences: list[PrefLLM]
        references: list[RefLLM]
        ambigu: bool
        options: list[str]

    return ExtractionV5


def _elements(mem: contexte.Memoire) -> list[contexte.Element]:
    vus, out = set(), []
    for liste in mem.listes:
        for e in liste:
            if (e.type, e.valeur) not in vus:
                vus.add((e.type, e.valeur))
                out.append(e)
    return out


def _contenu_v5(message: str, historique: list[Tour], elements: list[contexte.Element]) -> tuple[str, dict]:
    masque, valeurs = masquer(message)

    def cacher(t: str) -> str:  # nombres de l'élève masqués, codes de filière (publics) gardés
        return NOMBRE.sub(lambda m: m.group() if re.fullmatch(r"\d{5}", m.group()) or lettre_arabizi(m) else "⟦·⟧", t)

    tours = "".join(f"<tour role=\"{t.role}\">{cacher(t.texte)}</tour>\n" for t in historique[-6:])
    els = "".join(f"E{i + 1} : {e.type} {e.valeur}" + (f" ({e.ville})" if e.ville else "") + "\n"
                  for i, e in enumerate(elements))
    ctx = (f"<historique>\n{tours}</historique>\n<elements>\n{els}</elements>\n" if tours else "")
    return f"{ctx}<message>{masque}</message>", valeurs


def _avec_llm(base: Comprehension, message: str, historique: list[Tour], profil: ProfilConnu) -> Comprehension | None:
    mem = contexte.lire_historique(historique, profil) if historique else contexte.Memoire()
    elements = _elements(mem)
    contenu, valeurs = _contenu_v5(message, historique, elements)
    x = llm.structure(SYSTEME_V5, contenu, _schema_v5(), tache="nlu_v5")
    if x is None:
        return None
    connus = sujets()
    R = REGLAGES
    # Extraction : les règles d'abord (plus fiables sur les nombres et les sections), complétées par le LLM.
    notes_llm = {n.matiere: valeurs[n.renvoi] for n in x.notes if n.renvoi in valeurs and 0 <= valeurs[n.renvoi] <= 20}
    nombre_llm = valeurs.get(x.nombre) if x.nombre else None
    codes_llm = [k for k in dict.fromkeys(x.codes) if re.fullmatch(r"\d{5}", k) and k in message]
    maj: dict = {}
    if R["extraction"] == "completer":
        if base.section is None and x.section:
            maj["section"] = x.section
        if not base.notes and notes_llm:
            maj["notes"] = notes_llm
        if base.nombre is None and nombre_llm is not None:
            maj["nombre"], maj["sens_nombre"] = nombre_llm, x.sens_nombre
        if not base.codes and codes_llm:
            maj["codes"] = codes_llm
        if base.ville is None and x.ville:
            maj["ville"] = x.ville
    s_llm = [s for s in dict.fromkeys(x.sujets) if s in connus]
    s_reg = list(base.sujets)
    maj["sujets"] = {"regles": s_reg, "llm": s_llm or s_reg, "union": list(dict.fromkeys(s_reg + s_llm)),
                     "llm_si_regles_vides": s_reg or s_llm}[R["sujets"]]
    p_llm = [p for p in x.preferences if p.sujet in connus]
    from .modele import Preference

    p_reg = [(p.sujet, p.polarite) for p in base.preferences]
    choix = {"regles": p_reg, "llm": [(p.sujet, p.polarite) for p in p_llm],
             "union": p_reg + [(p.sujet, p.polarite) for p in p_llm if p.sujet not in {s for s, _ in p_reg}]}[R["preferences"]]
    maj["preferences"] = [Preference(sujet=s, polarite=pol) for s, pol in dict.fromkeys(choix)]
    for s, pol in choix:  # un sujet dont on parle est dans `sujets`, même refusé
        if s not in maj["sujets"]:
            maj["sujets"].append(s)
    interets = list(dict.fromkeys([*base.interets, *x.interets])) if base.intention in (
        "recommandations", "decouverte", "explorer") or x.intention in ("recommandations", "decouverte", "explorer") else list(base.interets)
    maj["interets"] = interets
    maj["intention"] = x.intention
    maj["source"], maj["confiance"] = "llm", None
    c = base.model_copy(update=maj)
    # Références : celles du LLM, revalidées contre l'historique ; sinon celles des règles.
    refs: list[Reference] = []
    villes_hist = set(mem.villes)
    for r in x.references:
        if r.element and re.fullmatch(r"E\d+", r.element) and 0 < int(r.element[1:]) <= len(elements):
            e = elements[int(r.element[1:]) - 1]
            refs.append(Reference(expression=r.expression, type=e.type, valeur=e.valeur))
        elif r.type == "sujet" and r.valeur in connus and r.valeur in mem.sujets:
            refs.append(Reference(expression=r.expression, type="sujet", valeur=r.valeur))
        elif r.type == "ville" and r.valeur in VILLES and r.valeur in villes_hist:
            refs.append(Reference(expression=r.expression, type="ville", valeur=r.valeur))
    if not historique:
        refs = []
    elif not refs or R["references"] == "regles":
        refs = contexte.references(message, historique, profil, mem)
    options_regles = contexte.ambiguite(c, message, profil)
    options = options_regles or ([o for o in x.options if o.strip()][:4] if x.ambigu else [])
    its = [i for i in dict.fromkeys([x.intention, *x.intentions])]
    return _finir(c, message, historique, profil, refs=refs, options=options, intentions=its)


def comprendre(message: str, historique: list[Tour] | None = None, profil: ProfilConnu | None = None,
               avec_llm: bool = True) -> Comprehension:
    historique, profil = historique or [], profil or ProfilConnu()
    base = _base(message, historique, profil)
    if avec_llm and llm.disponible() and not trivial(base, message):
        x = _avec_llm(base, message, historique, profil)
        if x is not None:
            # Filet détresse : l'alerte de la voie rapide reste levée.
            return x.model_copy(update={"alerte_detresse": base.alerte_detresse and x.intention != "detresse"})
    return _finir(base, message, historique, profil)
