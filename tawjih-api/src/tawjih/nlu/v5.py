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
from .nombres import convertir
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
    refs = contexte.references(message, historique, profil) if refs is None else refs
    detail = re.search(r"شنو.*نقرا|chn\w* (?:na9ra|n9ra)|9addech men 3am|combien d.annees|contenu|modules|curriculum", normaliser(message))
    ref_codes = [r.valeur for r in refs if r.type == "filiere"]
    if detail and ref_codes and c.nombre is None and c.intention not in ("detresse", "comparaison", "calcul_score"):
        c = c.model_copy(update={"intention": "info_filiere", "codes": ref_codes, "sujets": []})
        intentions = ["info_filiere"]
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
    from .comprendre import comprendre as regles, INFO, CALCUL, ADMISSION, COMPARATEUR, COMPARE_EXPLICITE

    c = cascade.comprendre(message, historique, profil, avec_llm=False)
    r = None
    if c.intention == "detresse" and c.source == "classifieur":
        r = regles(message, historique, profil)
        if r.intention != "detresse" and (r.sujets or r.codes or r.preferences):
            c = r.model_copy(update={"source": "regles", "alerte_detresse": True})
    r = r or regles(message, historique, profil)
    preference_seule = (r.preferences and not r.codes and not INFO.search(normaliser(message))
                        and not CALCUL.search(normaliser(message)) and not ADMISSION.search(normaliser(message))
                        and not COMPARATEUR.search(normaliser(message))
                        and not COMPARE_EXPLICITE.search(normaliser(message)))
    if preference_seule:
        r = regles(message, historique, profil, intention_imposee="recommandations")
    if r.intention in ("recommandations", "decouverte") and c.intention != "detresse":
        c = r.model_copy(update={"alerte_detresse": c.alerte_detresse})  # conserver le filet de soutien
    if (len(r.codes) == 1 and r.nombre is not None and r.sens_nombre == "score" and
            re.search(r"(?:score|scor|سكور)\s*t\b", normaliser(message)) and c.intention != "detresse"):
        c = r.model_copy(update={"intention": "question_admission", "alerte_detresse": c.alerte_detresse})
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


def trivial(c: Comprehension, message: str, profil: ProfilConnu | None = None) -> bool:
    """Messages dont les règles et le profil connu suffisent à interpréter les champs."""
    t = normaliser(message)
    if c.intention == "detresse" and c.source == "regles":
        return True
    from .comprendre import INFO, CALCUL

    if len(c.codes) == 1 and c.section and c.notes and c.intention == "calcul_score" and not c.alerte_detresse and CALCUL.search(t):
        from tawjih.agent.graphe import _besoin_documents

        if not _besoin_documents(message):
            return True  # codes et notes explicites, contrôlés ensuite par le validateur du moteur
    if c.source == "regles" and not c.alerte_detresse:
        from tawjih.agent.graphe import _besoin_documents

        if not _besoin_documents(message) and len(c.codes) == 1 and c.section and c.notes and c.intention == "calcul_score":
            return True
        if not _besoin_documents(message) and len(c.codes) == 1 and c.nombre is not None and c.sens_nombre == "score":
            return True
        if not _besoin_documents(message) and (c.intention == "decouverte" or (
                c.intention == "recommandations" and (c.section or (profil and profil.section)) and (c.interets or c.nombre is not None or c.preferences))):
            return True  # profil explicite et demande générale : les règles ont les champs nécessaires
    if c.intention == "recommandations" and c.source == "regles" and c.preferences and not INFO.search(t):
        return True  # un goût explicite sans question ne nécessite pas un appel distant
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
        sujets: list[CleSujet] = Field(description="Domaines d’études visés ou refusés, dans l’ordre du message ; exclure les seules mentions du parcours scolaire.")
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
    for liste in reversed(mem.listes):
        for e in liste:
            if (e.type, e.valeur) not in vus:
                vus.add((e.type, e.valeur))
                out.append(e)
    return out


def _contenu_v5(message: str, historique: list[Tour], elements: list[contexte.Element],
                profil: ProfilConnu | None = None) -> tuple[str, dict]:
    masque, valeurs = masquer(message)

    def cacher(t: str) -> str:  # nombres de l'élève masqués, codes de filière (publics) gardés
        return NOMBRE.sub(lambda m: m.group() if re.fullmatch(r"\d{5}", m.group()) or lettre_arabizi(m) else "⟦·⟧", convertir(t))

    tours = "".join(f"<tour role=\"{t.role}\">{cacher(t.texte)}</tour>\n" for t in historique[-6:])
    els = "".join(f"E{i + 1} : {e.type} {cacher(str(e.valeur))}" + (f" ({e.ville})" if e.ville else "") + "\n"
                  for i, e in enumerate(elements))
    ctx = (f"<historique>\n{tours}</historique>\n<elements>\n{els}</elements>\n" if tours else "")
    if profil is not None:
        import json

        connu = {"section": profil.section, "interets": profil.interets, "matieres_renseignees": list(profil.notes)}
        ctx += "<profil_connu>" + json.dumps(connu, ensure_ascii=False) + "</profil_connu>\n"
    return f"{ctx}<message>{masque}</message>", valeurs


def _avec_llm(base: Comprehension, message: str, historique: list[Tour], profil: ProfilConnu) -> Comprehension | None:
    mem = contexte.lire_historique(historique, profil) if historique else contexte.Memoire()
    elements = _elements(mem)
    contenu, valeurs = _contenu_v5(message, historique, elements, profil)
    x = llm.structure(SYSTEME_V5, contenu, _schema_v5(), tache="nlu_v5")
    if x is None:
        return None
    connus = sujets()
    R = REGLAGES
    # Extraction : les règles d'abord (plus fiables sur les nombres et les sections), complétées par le LLM.
    notes_llm = {n.matiere: valeurs[n.renvoi] for n in x.notes if n.renvoi in valeurs and 0 <= valeurs[n.renvoi] <= 20}
    nombre_llm = valeurs.get(x.nombre) if x.nombre else None
    if nombre_llm is not None and not 40 <= nombre_llm <= 240:
        nombre_llm = None  # une moyenne sur 20 ne devient jamais FG/T via une étiquette du LLM
    codes_llm = [k for k in dict.fromkeys(x.codes) if re.fullmatch(r"\d{5}", k) and k in message]
    maj: dict = {}
    if R["extraction"] == "completer":
        if base.section is None and x.section:
            maj["section"] = x.section
        if notes_llm:
            maj["notes"] = {**notes_llm, **base.notes}
        if base.nombre is None and nombre_llm is not None:
            maj["nombre"], maj["sens_nombre"] = nombre_llm, x.sens_nombre
        if base.nombre == nombre_llm and base.sens_nombre == "inconnu" and nombre_llm is not None:
            from .comprendre import INDICE_FG, INDICE_SCORE

            indice = INDICE_FG if x.sens_nombre == "fg" else INDICE_SCORE if x.sens_nombre == "score" else None
            if indice and indice.search(normaliser(message)):
                maj["sens_nombre"] = x.sens_nombre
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
    interets = list(dict.fromkeys(base.interets or x.interets)) if base.intention in (
        "recommandations", "decouverte", "explorer") or x.intention in ("recommandations", "decouverte", "explorer") else list(base.interets)
    maj["interets"] = interets
    maj["intention"] = x.intention
    maj["source"], maj["confiance"] = "llm", None
    # Une recherche générale explicite avec sa section ne vise pas cette section comme formation.
    from .comprendre import comprendre as regles

    explicite = regles(message, None, profil)
    recherche_generale = (explicite.intention == "recommandations" and explicite.section and not explicite.sujets
                          and not explicite.codes and x.intention != "detresse")
    if recherche_generale:
        maj.update(intention="recommandations", sujets=[], preferences=[], interets=explicite.interets)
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
    refs_regles = contexte.references(message, historique, profil, mem)
    if len([r for r in refs_regles if r.type == "filiere"]) >= 2:
        refs = refs_regles  # « les deux premières » vise la dernière liste, pas une ancienne
    options_regles = contexte.ambiguite(c, message, profil)
    options = options_regles or ([o for o in x.options if o.strip()][:4] if x.ambigu else [])
    its = (contexte.intentions(c, message) if recherche_generale else
           [i for i in dict.fromkeys([x.intention, *x.intentions])])
    return _finir(c, message, historique, profil, refs=refs, options=options, intentions=its)


def comprendre(message: str, historique: list[Tour] | None = None, profil: ProfilConnu | None = None,
               avec_llm: bool = True) -> Comprehension:
    historique, profil = historique or [], profil or ProfilConnu()
    base = _base(message, historique, profil)
    if avec_llm and llm.disponible() and not trivial(base, message, profil):
        x = _avec_llm(base, message, historique, profil)
        if x is not None:
            # Filet détresse : l'alerte de la voie rapide reste levée.
            return x.model_copy(update={"alerte_detresse": base.alerte_detresse and x.intention != "detresse"})
    return _finir(base, message, historique, profil)
