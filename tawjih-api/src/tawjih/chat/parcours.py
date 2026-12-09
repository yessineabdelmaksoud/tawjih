"""Choix progressifs issus du catalogue : parcours, villes, établissements.

Les regroupements reprennent les intitulés officiels. Ils ne créent ni diplôme,
ni spécialisation et ne transforment jamais une éligibilité en admission.
"""
from __future__ import annotations

from collections import defaultdict
from hashlib import blake2s
import re

from tawjih.moteur import catalogue, libelles
from tawjih.nlu.texte import normaliser
from tawjih.nlu.vocabulaire import VILLES, filieres_par_sujet, motifs
from tawjih.reco import depuis_profil, evaluer

from .blocs import Choix, ItemReco, Raison, Recommandations


# Traductions des intitulés, et non des promesses sur le contenu des cursus.
TITRES = {
    "الإجازة في علوم الإعلامية": ("Sciences informatiques", "Computer science"),
    "الإجازة في تكنولوجيات الإعلامية": ("Technologies informatiques", "Information technology"),
    "الإجازة في إعلامية التصرف": ("Informatique de gestion", "Business computing"),
    "الإجازة في هندسة نظم الإعلامية": ("Ingénierie des systèmes informatiques (licence)", "Computer systems engineering (licence)"),
    "الإجازة في علوم الإعلامية: البيانات الضخمة وتحليل البيانات": ("Sciences informatiques : big data et analyse de données", "Computer science: big data and data analysis"),
}
ALIASES_PARCOURS = {
    "الإجازة في علوم الإعلامية": r"sciences? info(?:rmatiques?)?|computer science|علوم الاعلاميه",
    "الإجازة في تكنولوجيات الإعلامية": r"technologies? info(?:rmatiques?)?|information technology|تكنولوجيات الاعلاميه",
    "الإجازة في إعلامية التصرف": r"info(?:rmatique)? (?:de )?gestion|business comput\w*|اعلاميه التصرف",
    "الإجازة في هندسة نظم الإعلامية": r"systemes? info(?:rmatiques?)?|computer systems|نظم الاعلاميه",
    "الإجازة في علوم الإعلامية: البيانات الضخمة وتحليل البيانات": r"big data|data analys\w*|analyse (?:de )?donnees|البيانات",
}


def identifiant(nom: str) -> str:
    return "p_" + blake2s(nom.encode(), digest_size=6).hexdigest()


def villes_dites(message: str, refusees: bool = False) -> list[str]:
    t = normaliser(message)
    mentions = [(m.start(), cle) for cle, motif in motifs("villes").items() for m in motif.finditer(t)]
    # Une ville rejetée (« pas Tunis ») ne devient pas une destination préférée.
    mentions = [(i, v) for i, v in mentions if bool(re.search(
        r"(?:pas|sauf|except|mouch|موش|مش|لا|ما نحبش)\s*$", t[max(0, i - 18):i])) == refusees]
    return list(dict.fromkeys(v for _, v in sorted(mentions)))


def dans_ville(f, ville: str) -> bool:
    lieu = VILLES.get(ville)
    if not lieu:
        return False
    # L'université de rattachement n'est pas la localisation de l'établissement.
    if f.gouvernorat:
        return normaliser(f.gouvernorat) in (normaliser(lieu), normaliser(ville))
    return normaliser(lieu) in normaliser(f.etablissement)


def partout(message: str) -> bool:
    return bool(re.search(r"partout|toute la tunisie|any(?:where| city)|no (?:city |location )?preference|"
                          r"peu importe|toutes les villes|najem neb3ed|najem nbaddel|ay blasa|"
                          r"اي بلاصه|اي ولايه|وين ما كان|المدن الكل", normaliser(message)))


def lieux_choisis(message: str) -> list[str] | None:
    if partout(message):
        exclus = set(villes_dites(message, refusees=True))
        return [v for v in VILLES if v not in exclus] if exclus else []
    return villes_dites(message) or None


def actualiser(etat: dict, c, message: str) -> None:
    villes = lieux_choisis(message)
    if villes is not None:
        etat.update(villes=villes, ville=villes[0] if villes else None, villes_confirmees=True)
    if c.section and etat.get("section") != c.section:
        etat.pop("parcours", None)
        etat.pop("parcours_confirmes", None)
        etat["section"] = c.section
    if any(p.polarite == "negative" for p in c.preferences):
        etat.pop("parcours", None)
        etat.pop("parcours_confirmes", None)
    focus = [p.sujet for p in c.preferences if p.polarite == "positive"]
    if not focus and c.interets and re.search(r"programm|coding|software|برمجه|تطوير البرمجيات", normaliser(message)):
        focus = ["informatique"]
    if focus and focus != etat.get("sujets_focus"):
        etat["sujets_focus"] = focus
        etat.pop("parcours", None)
        etat.pop("parcours_confirmes", None)
        etat.pop("interets_requis", None)
    elif c.interets and etat.get("interets") and set(c.interets) != set(etat["interets"]):
        etat.pop("parcours", None)
        etat.pop("parcours_confirmes", None)
        etat.pop("sujets_focus", None)
        etat.pop("interets_requis", None)
    if c.interets:
        etat["interets"] = list(c.interets)


def candidats(profil, etat: dict, *, lieux: bool = False, parcours: bool = False):
    items = evaluer(depuis_profil(profil))
    focus = [s for s in etat.get("sujets_focus", profil.sujets_aimes) if s not in profil.sujets_refuses]
    if focus:
        codes = set().union(*(set(filieres_par_sujet(s)) for s in focus))
        items = [i for i in items if i.code in codes]
    elif etat.get("interets") or profil.interets:
        actifs = set(etat.get("interets") or profil.interets)
        items = [i for i in items if actifs & set(i.alignement["interets_correspondants"])]
    if etat.get("interets_requis"):
        items = [i for i in items if set(etat["interets_requis"]) & set(i.alignement["interets_correspondants"])]
    if parcours and etat.get("parcours"):
        items = [i for i in items if identifiant(libelles.intitule(i.nom)) in etat["parcours"]]
    if lieux and etat.get("villes"):
        items = [i for i in items if any(dans_ville(catalogue().filieres[i.code], v) for v in etat["villes"])]
    return items


def choix_parcours(profil, etat: dict) -> list[Choix]:
    groupes = defaultdict(list)
    # Montrer d'abord les parcours réellement disponibles dans les villes déjà données.
    items = candidats(profil, etat, lieux=True)
    for item in items:
        groupes[libelles.intitule(item.nom)].append(item)
    ordre = sorted(groupes, key=lambda n: (-max(i.score for i in groupes[n]), -len(groupes[n]), n))
    ar = etat.get("langue") == "ar"
    options = []
    for nom in ordre[:8]:
        n = len(set(i.etablissement for i in groupes[nom]))
        titre = TITRES.get(nom)
        label = nom if ar or not titre else titre[1 if etat.get("langue") == "en" else 0]
        description = f"{n} مؤسسات في الدليل" if ar else f"{n} institutions in the guide" if etat.get("langue") == "en" else f"{n} établissements dans le guide"
        specialites = list(dict.fromkeys(catalogue().filieres[i.code].specialites.strip() for i in groupes[nom]
                                        if catalogue().filieres[i.code].specialites.strip()))
        if specialites:
            description += (" · أمثلة تخصصات حسب المؤسسة: " if ar else " · Guide examples, depending on institution: "
                            if etat.get("langue") == "en" else " · Exemples du guide, selon l’établissement : ") + specialites[0][:220]
        options.append(Choix(valeur=identifiant(nom), label=label, description=description))
    return options


def choix_villes(profil, etat: dict) -> list[Choix]:
    fs = [catalogue().filieres[i.code] for i in candidats(profil, etat, parcours=True)]
    # Les villes sans offre restent choisissables : annoncer zéro, jamais substituer un lieu.
    return [Choix(valeur=v, label=VILLES[v] if etat.get("langue") == "ar" else v,
                  description=(f"{n} مؤسسات" if etat.get("langue") == "ar" else f"{n} établissements"))
            for v, n in sorted(((v, len({f.etablissement for f in fs if dans_ville(f, v)})) for v in VILLES),
                               key=lambda x: (-x[1], x[0]))]


def demande_details(message: str, attente: dict | None) -> bool:
    from tawjih.agent.graphe import _besoin_documents

    if _besoin_documents(message) or re.search(r"(?<!\d)\d{5}(?!\d)", message):
        return False
    return bool(attente and attente.get("suite") == "orientation" and attente.get("mode") == "parcours" and re.search(
        r"difference|فرق|mieux|better|which (?:one|path|is)|lequel|laquelle|علاش|pourquoi|explique|explain|شنو.*(?:نقرا|نختار)|شنية (?:الفرق|احسن|افضل|المسار)", normaliser(message)))


def lire_choix(message: str, attente: dict | None):
    if not attente or attente.get("suite") != "orientation" or attente.get("mode") not in ("parcours", "villes"):
        return None
    from tawjih.nlu.comprendre import CALCUL, DETRESSE, INFO, extraire_sujets
    from tawjih.agent.graphe import _besoin_documents

    t = normaliser(message)
    if _besoin_documents(message) or demande_details(message, attente) or DETRESSE.search(t) or CALCUL.search(t) or INFO.search(t) or re.search(r"(?<!\d)\d{5}(?!\d)", t):
        return None
    if attente["mode"] == "villes":
        if extraire_sujets(t) or re.search(r"parle[- ]moi|tell me about|احكيلي|حدثني", t):
            return None
        if re.fullmatch(r"(?:تونس|tounes)[ .!?؟]*", t):
            return ["Tunis"]
        return lieux_choisis(message)
    if re.fullmatch(r"(?:tout|tous|toutes|all|الكل|الكلهم|ما نعرفش|je ne sais pas|i don.t know)[ .!?؟]*", t):
        return []
    if re.search(r"\b(?:pas|not|mouch)\b|ما نحبش|لا اريد|موش", t):
        return None
    options = attente.get("options") or []
    autorises = {o["valeur"] for o in options}
    if message.strip() in autorises:
        return [message.strip()]
    # Un intitulé complet prime sur le nom de sa famille contenu dans cet intitulé.
    mentions = sorted((m.start(), m.end(), o["valeur"]) for o in options
                      for m in re.finditer(re.escape(normaliser(o["label"])), t))
    exacts = [cle for a, b, cle in mentions if not any(
        aa <= a and b <= bb and bb - aa > b - a for aa, bb, _ in mentions)]
    if exacts:
        return list(dict.fromkeys(exacts))
    alias = [identifiant(nom) for nom, motif in ALIASES_PARCOURS.items()
             if re.search(motif, t) and identifiant(nom) in autorises]
    if alias:
        return alias
    if len(t.split()) <= 5:
        from tawjih.nlu.contexte import ORDINAUX

        for index, motif in ORDINAUX:
            if re.search(motif, t) and options:
                return [options[index]["valeur"]] if -len(options) <= index < len(options) else None
        if re.fullmatch(r"[1-8]", t) and int(t) <= len(options):
            return [options[int(t)-1]["valeur"]]
    return None


def shortlist(profil, etat: dict):
    items = candidats(profil, etat, lieux=True, parcours=True)
    # Les scores calculés passent avant les options sous tous les seuils connus.
    # Sans notes, aucune évaluation d'admission n'est attribuée au classement.
    def ordre(i):
        k = i.faisabilite["annees_au_dessus"]
        accessibilite = 0 if k is not None and k > 0 else 2 if k == 0 else 1
        return accessibilite, -i.score, i.code

    items.sort(key=ordre)
    choisis, vus = [], set()
    for i in items:
        if i.etablissement in vus:
            continue
        choisis.append(i)
        vus.add(i.etablissement)
        if len(choisis) == 3:
            break
    if not choisis:
        return None
    bloc = Recommandations(codes=[i.code for i in choisis], items=[])
    for i in choisis:
        raisons = [Raison(texte=r.texte, champ=r.champ) for r in i.raisons]
        if etat.get("villes"):
            villes = [v for v in etat["villes"] if dans_ville(catalogue().filieres[i.code], v)]
            raisons.append(Raison(texte="Ville choisie : " + ", ".join(villes), champ="orientation.villes"))
        if etat.get("parcours"):
            raisons.insert(0, Raison(texte="Parcours choisi : " + libelles.intitule(i.nom), champ="orientation.parcours"))
        ecarts = [r.texte for r in i.ecarts]
        f = catalogue().filieres[i.code]
        if f.conditions:
            ecarts.insert(0, "Condition du guide : " + f.conditions)
        bloc.items.append(ItemReco(code=i.code, categorie=i.categorie, raisons=raisons, ecarts=ecarts))
    return bloc
