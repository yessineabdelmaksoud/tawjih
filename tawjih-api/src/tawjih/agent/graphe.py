"""Graphe d'agent LangGraph (P6).

    lire → maj_etat → router ─┬─ simple ──────────────────────────────┬→ rediger → valider → fin
                              └─ planifier → executer → verifier ─────┘
                                     ↑___________ (une replanification au plus) ┘

- lire : NLU v5 (contextuelle) ;
- maj_etat : profil + état du dialogue + références résolues → entrées des outils ;
- router : une seule demande et rien à chercher dans les documents → voie simple (les gabarits déterministes de
  P2, qui posent la bonne question s'il manque une information) ; sinon planification ;
- planifier : plan déterministe d'outils, ordonné par dépendances (le score avant les seuils, les filières avant la
  comparaison…) ; borné à MAX_ETAPES appels ;
- executer : appelle les outils typés (outils.py) ;
- verifier : un outil a échoué faute d'information (filière ambiguë, notes manquantes) → une seule replanification
  (on retire l'étape, on note la question à poser) ;
- rediger : réponse à partir du dossier de faits (P7 : le LLM rédige, le validateur vérifie, gabarit sinon) ;
- valider : tout nombre de la réponse doit être dans le dossier (P7).
"""

from __future__ import annotations

import re
import time
from typing import Any, TypedDict

from tawjih import llm
from tawjih.chat import faits as F
from tawjih.chat.blocs import Citation, Clarif, Comparaison, Debug, Recommandations, Reponse, Score, Seuils, Texte

from . import outils as O

MAX_ETAPES = 6
DOCUMENTS = re.compile(
    r"اخر اجل|اخر موعد|كيفاش نسجل|نسجل|kifech nsajel|nsajjel|inscri|tasjil|تسجيل|calendrier|\bdates?\b|delai|deadline|mawe3id|مواعيد|"
    r"procedure|comment (?:faire|remplir)|fiche de choix|choix en ligne|tour (?:principal|1|2)|dawra|"
    r"bonus|ta9rib|تقريب|geographi|reorientation|quota|wathi9a|وثيقة|papiers|documents?\b|conditions? d'acces|"
    r"chroot|شروط|regle|9anoun", re.I)
# Hors du périmètre du guide (salaires, études à l'étranger) : on cherche quand même, et on s'abstient si le guide
# n'a pas de preuve, au lieu de répondre à côté (lister les filières d'informatique à une question de salaire).
HORS_GUIDE = re.compile(
    r"salaire|salary|5las|khlas|\bflous\b|\bpaye\b|\bchahriya\b|شهرية|راتب|etranger|abroad|almanya|allemagne|"
    r"germany|canada|\bvisa\b|campus france|\bfrance\b|\bbarra\b|برا|خارج", re.I)


class Etat(TypedDict, total=False):
    message: str
    historique: list
    profil: Any  # chat.faits.Profil
    eleve_id: str | None
    contexte: dict
    c: Any  # nlu.Comprehension
    entrees: dict
    mode: str
    plan: list[dict]
    resultats: list[dict]
    questions: list[str]
    replanifie: bool
    reponse: Any
    validation: dict
    trace: list[str]
    t0: float
    imposes: dict  # ce que l'élève a choisi dans une carte (filière…) pour reprendre une demande en attente
    notes_refusees: list[dict]


def _trace(e: Etat, x: str) -> list[str]:
    return [*e.get("trace", []), x]


# ─── Nœuds ───────────────────────────────────────────────────────────────────


def lire(e: Etat) -> Etat:
    from tawjih.nlu import Tour, v5

    hist = [t if isinstance(t, Tour) else Tour(**t) for t in e.get("historique", [])]
    c = e.get("c") or v5.comprendre(e["message"], hist, e["profil"].connu(), avec_llm=llm.dans_api())
    return {"c": c, "historique": hist, "trace": _trace(e, f"lire:{c.intention}:{'+'.join(c.intentions)}")}


def maj_etat(e: Etat) -> Etat:
    c, p = e["c"], e["profil"]
    et = c.etat.model_dump() if c.etat else {}
    refs = [r.valeur for r in c.references if r.type == "filiere"]
    # Les filières d'avant ne valent que si ce message ne nomme pas un autre sujet.
    codes = list(c.codes) or refs or ([] if c.sujets else list(et.get("codes") or []))
    ecoles = [k for x in c.ecoles for k in x.codes]
    refuses = {x.sujet for x in c.preferences if x.polarite == "negative"} | set(p.sujets_refuses)
    sujets = [s for s in c.sujets if s not in refuses] or [r.valeur for r in c.references if r.type == "sujet"] or [
        s for s in et.get("sujets_vises") or [] if s not in refuses]
    imposes = e.get("imposes") or {}
    if imposes.get("codes"):
        codes = list(imposes["codes"])
    section = imposes.get("section") or c.section or et.get("section") or p.section
    notes, refusees = _notes_valides({**p.notes, **(et.get("notes") or {}), **c.notes}, section)
    entrees = {
        "section": section,
        "notes": notes,
        "codes": codes, "codes_ecoles": ecoles, "sujets": sujets, "refuses": sorted(refuses),
        "ville": c.ville or et.get("ville") or (e.get("contexte") or {}).get("ville"),
        "interets": list(dict.fromkeys([*p.interets, *c.interets])),
        "aimes": list(dict.fromkeys([*p.sujets_aimes, *(x.sujet for x in c.preferences if x.polarite == "positive")])),
        "etat_rag": {"sujets_vises": sujets, "codes": codes, "ville": c.ville or et.get("ville")},
    }
    return {"entrees": entrees, "notes_refusees": refusees,
            "trace": _trace(e, "maj_etat" + (f":notes_refusees={len(refusees)}" if refusees else ""))}


def _notes_valides(notes: dict, section: str | None) -> tuple[dict[str, float], list[dict]]:
    """Les notes utilisables pour cette section ; les autres sont écartées et rendues (pour le dire à l'élève)."""
    from tawjih.moteur.matieres import NotesInvalides, valider_notes

    gardees, refusees = {}, []
    for m, n in notes.items():
        if n is None:
            continue
        try:
            gardees.update(valider_notes({m: n}, section))
        except NotesInvalides as x:
            refusees += x.erreurs
    return gardees, refusees


def _besoin_documents(message: str) -> bool:
    from tawjih.nlu.texte import normaliser

    return bool(DOCUMENTS.search(normaliser(message)) or HORS_GUIDE.search(normaliser(message)))


def hors_guide(message: str) -> bool:
    from tawjih.nlu.texte import normaliser

    return bool(HORS_GUIDE.search(normaliser(message)))


def question_documents(message: str) -> str:
    """La partie du message qui relève du guide (« kifech nsajel… w 9adech score mte3i ? » → « kifech nsajel… ») :
    les demandes de calcul sont traitées par les outils, elles ne doivent pas brouiller la recherche."""
    from tawjih.nlu.texte import normaliser

    morceaux = [m.strip() for m in re.split(r"[?!;]|,|\b(?:w|wa|et|and|puis)\b", message) if m and m.strip()]
    gardes = [m for m in morceaux if DOCUMENTS.search(normaliser(m))]
    return " ".join(gardes) if gardes else message


def router(e: Etat) -> str:
    c = e["c"]
    if c.intention == "detresse" or c.alerte_detresse:
        return "simple"
    if c.intention in ("hors_sujet", "inconnue") and _besoin_documents(e["message"]):
        return "planifier"  # « kifech nsajel fil bonus » : le classifieur se trompe, le guide a peut-être la réponse
    if c.intention in ("salutation", "hors_sujet", "inconnue", "decouverte"):
        return "simple"
    if len(set(c.intentions)) >= 2 or _besoin_documents(e["message"]) or e.get("imposes"):
        return "planifier"
    return "simple"


def simple(e: Etat) -> Etat:
    """Voie simple : un seul calcul déterministe (gabarits de P2), sans planificateur."""
    from tawjih.chat.service import repondre

    c, x = e["c"], e["entrees"]
    if c.intention == "comparaison" and not c.codes and len(x["codes"]) >= 2:
        c = c.model_copy(update={"codes": list(x["codes"])[:3]})
    if c.intention in ("calcul_score", "question_admission", "info_filiere") and not c.codes and not c.sujets:
        # « w najem nodkhel ? » : la filière vient de l'état du dialogue (références, tours précédents)
        if x["codes"]:
            c = c.model_copy(update={"codes": list(x["codes"])[:1]})
        elif x["sujets"]:
            c = c.model_copy(update={"sujets": list(x["sujets"])})
    r = repondre(c, e["profil"], e.get("contexte") or {})
    if c.intention == "detresse" and _idees_noires(e["message"]):
        # Idées noires explicites : pas de « c'est normal d'être stressé » ; un adulte maintenant, et l'urgence.
        from tawjih.chat.blocs import Texte

        r.blocs = [Texte(texte="Merci de me l'avoir écrit, c'est important et tu n'as pas à rester seul avec ça. Parle "
                               "dès maintenant à un adulte de confiance (un parent, un proche, un professeur). Si tu "
                               "penses à te faire du mal, appelle tout de suite le SAMU au 190. L'orientation peut "
                               "attendre : on en reparlera quand tu voudras."),
                   *[b for b in r.blocs if b.type != "texte"]]
    return {"mode": "simple", "reponse": r, "plan": [], "resultats": [], "trace": _trace(e, "simple:gabarit")}


def _idees_noires(message: str) -> bool:
    from tawjih.nlu.comprendre import IDEES_NOIRES
    from tawjih.nlu.texte import normaliser

    return bool(IDEES_NOIRES.search(normaliser(message)))


def planifier(e: Etat) -> Etat:
    c, x = e["c"], e["entrees"]
    its = list(dict.fromkeys(c.intentions or [c.intention]))
    plan: list[dict] = []
    if hors_guide(e["message"]) or (_besoin_documents(e["message"]) and not (
            x["codes"] or c.sujets or x["codes_ecoles"])):
        # Question de procédure (« kifech na3mel réorientation ? ») ou hors du guide : la recherche documentaire
        # seule, sans chercher de filière ni vérifier un accès que personne n'a demandé.
        its = [i for i in its if i not in ("info_filiere", "explorer")]
    if "comparaison" in its and (len(x["codes"]) >= 2 or len(x["sujets"]) >= 2):
        # comparer calcule déjà le T et les seuils de chaque filière comparée
        its = [i for i in its if i not in ("calcul_score", "question_admission")] or its
    besoin_codes = any(i in its for i in ("calcul_score", "question_admission", "info_filiere")) or (
        "comparaison" in its and len(x["sujets"]) < 2)
    if besoin_codes and not x["codes"]:
        plan.append({"outil": "chercher_filieres", "id": "filieres"})
    for i in its:
        if i in ("calcul_score", "question_admission"):
            plan.append({"outil": "calculer_score", "id": "score"})
        if i == "question_admission":
            plan.append({"outil": "seuils_historiques", "id": "seuils"})
        if i == "comparaison":
            plan.append({"outil": "comparer", "id": "comparer"})
        if i == "info_filiere":
            plan.append({"outil": "verifier_eligibilite", "id": "eligibilite"})
        if i in ("recommandations", "explorer"):
            plan.append({"outil": "recommander" if i == "recommandations" else "chercher_filieres", "id": i})
    if _besoin_documents(e["message"]):
        plan.append({"outil": "chercher_documents", "id": "documents"})
    vus, propre = set(), []
    for s in plan:  # une étape par id, ordre conservé, bornée
        if s["id"] not in vus:
            vus.add(s["id"])
            propre.append(s)
    return {"mode": "planifie", "plan": propre[:MAX_ETAPES], "resultats": [], "questions": [],
            "trace": _trace(e, "planifier:" + ",".join(s["outil"] for s in propre[:MAX_ETAPES]))}


def _entree(etape: dict, x: dict, res: dict[str, O.Sortie], message: str) -> dict | None:
    """Entrée d'un outil, à partir de l'état et des résultats déjà obtenus (dépendances)."""
    codes = x["codes"] or (res["filieres"].donnees.get("codes", []) if "filieres" in res and res["filieres"].ok else [])
    # Une seule filière, ou une filière citée par l'élève ; plusieurs candidates trouvées par la recherche : on attend
    # son choix (carte), plutôt que de répondre pour une filière prise au hasard.
    code = codes[0] if len(codes) == 1 or (x["codes"] and len(x["codes"]) == 1) else None
    o = etape["outil"]
    if o == "chercher_filieres":
        return {"sujets": x["sujets"], "ville": x["ville"], "section": x["section"], "codes": x["codes_ecoles"]}
    if o == "calculer_score":
        return None if not (x["section"] and code) else {"section": x["section"], "notes": x["notes"], "code": code}
    if o == "seuils_historiques":
        t = res["score"].donnees.get("t") if "score" in res and res["score"].ok else None
        return None if not (x["section"] and code) else {"code": code, "section": x["section"], "t": t}
    if o == "comparer":
        cs = codes if len(codes) >= 2 else []
        if not cs and len(x["sujets"]) >= 2:  # « pharma wala dentaire fi Monastir » : une filière par sujet
            from tawjih.nlu import politique

            par_sujet = [politique.filieres_du_sujet(k, x["ville"]) for k in x["sujets"]]
            if x["section"]:
                from tawjih.moteur import catalogue

                cat = catalogue().filieres
                par_sujet = [[c for c in fs if x["section"] in cat[c].offres] or list(fs) for fs in par_sujet]
            cs = [fs[0] for fs in par_sujet if fs]
        if not cs and "filieres" in res and res["filieres"].ok:
            cs = res["filieres"].donnees["codes"][:2]
        return None if len(cs) < 2 else {"codes": cs[:4], "section": x["section"], "notes": x["notes"]}
    if o == "verifier_eligibilite":
        return None if not (x["section"] and code) else {"section": x["section"], "code": code}
    if o == "recommander":
        return {"section": x["section"], "notes": x["notes"], "interets": x["interets"], "sujets_aimes":
                list(dict.fromkeys([*x["aimes"], *x["sujets"]])), "sujets_refuses": x["refuses"], "ville": x["ville"]}
    if o == "chercher_documents":
        return {"question": question_documents(message), "etat": x["etat_rag"]}
    return None


def executer(e: Etat) -> Etat:
    res: dict[str, O.Sortie] = {}
    sorties, questions = [], list(e.get("questions") or [])
    for etape in e["plan"][:MAX_ETAPES]:
        entree = _entree(etape, e["entrees"], res, e["message"])
        if entree is None:
            questions.append(etape["outil"])
            continue
        s = O.appeler(etape["outil"], entree)
        res[etape["id"]] = s
        sorties.append({"outil": etape["outil"], "id": etape["id"], "entree": entree, "sortie": s.model_dump()})
        if etape["outil"] == "comparer" and not s.ok:  # repli : le score des filières reconnues, s'il était demandé
            from tawjih.moteur import catalogue

            its = set(e["c"].intentions or [e["c"].intention])
            connus = [k for k in entree["codes"] if k in catalogue().filieres]
            if its & {"calcul_score", "question_admission"} and e["entrees"]["section"]:
                for k in connus[:2]:
                    sc = O.appeler("calculer_score", {"section": e["entrees"]["section"], "notes": e["entrees"]["notes"],
                                                      "code": k})
                    sorties.append({"outil": "calculer_score", "id": f"score-{k}", "entree": {"code": k},
                                    "sortie": sc.model_dump()})
    return {"resultats": sorties, "questions": questions,
            "trace": _trace(e, "executer:" + ",".join(f"{s['outil']}={'ok' if s['sortie']['ok'] else s['sortie']['erreur']}"
                                                      for s in sorties))}


def verifier(e: Etat) -> Etat:
    """Plusieurs filières possibles pour un calcul → on demandera laquelle ; une seule replanification."""
    res = {s["id"]: s for s in e["resultats"]}
    questions = list(e.get("questions") or [])
    if "filieres" in res and len(res["filieres"]["sortie"]["donnees"].get("codes", [])) > 1 and (
            "calculer_score" in questions or "seuils_historiques" in questions):
        questions.append("filiere")
    return {"questions": questions, "replanifie": True, "trace": _trace(e, f"verifier:{'+'.join(questions) or 'ok'}")}


def dossier(e: Etat) -> list[str]:
    return [f for s in e.get("resultats", []) for f in s["sortie"]["faits"]]


def rediger(e: Etat) -> Etat:
    if e.get("mode") == "simple":
        return {"trace": _trace(e, "rediger:gabarit")}
    from .redaction import rediger as rediger_dossier

    r = rediger_dossier(e)
    return {"reponse": r, "trace": _trace(e, "rediger:" + (r.debug.source if r.debug else "?"))}


def valider(e: Etat) -> Etat:
    from .redaction import valider as valider_reponse

    v = valider_reponse(e["reponse"], dossier(e), e) if e.get("mode") == "planifie" else {"ok": True, "nombres_hors_dossier": []}
    if not v["ok"]:  # dernier filet : aucun texte non justifié n'est servi ; les cartes (calculées) restent
        from .redaction import STATS

        STATS[f"filet:{v['motif']}"] += 1
        r = e["reponse"]
        textes = [b for b in r.blocs if isinstance(b, Texte)]
        blocs = [Texte(texte="Voici ce que j'ai calculé (détails et sources dans les cartes ci-dessous)."),
                 *textes[1:],  # les explications de couverture (déterministes) restent
                 *[b for b in r.blocs if not isinstance(b, Texte)]]
        return {"validation": {**v, "texte_remplace": True}, "reponse": r.model_copy(update={"blocs": blocs}),
                "trace": _trace(e, "valider:ko:texte_remplace")}
    return {"validation": v, "trace": _trace(e, "valider:ok")}


# ─── Assemblage ──────────────────────────────────────────────────────────────


def construire_graphe():
    from langgraph.graph import END, START, StateGraph

    g = StateGraph(Etat)
    for nom, fn in [("lire", lire), ("maj_etat", maj_etat), ("simple", simple), ("planifier", planifier),
                    ("executer", executer), ("verifier", verifier), ("rediger", rediger), ("valider", valider)]:
        g.add_node(nom, fn)
    g.add_edge(START, "lire")
    g.add_edge("lire", "maj_etat")
    g.add_conditional_edges("maj_etat", router, {"simple": "simple", "planifier": "planifier"})
    g.add_edge("simple", "rediger")
    g.add_edge("planifier", "executer")
    g.add_edge("executer", "verifier")
    g.add_edge("verifier", "rediger")
    g.add_edge("rediger", "valider")
    g.add_edge("valider", END)
    return g.compile()


_GRAPHE = None


def executer_agent(message: str, profil: F.Profil | None = None, historique: list | None = None,
                   contexte: dict | None = None, eleve_id: str | None = None, c: Any = None,
                   imposes: dict | None = None) -> Etat:
    """`c` : compréhension déjà faite (le service de chat la calcule d'abord pour savoir si le message répond à une
    carte en attente) ; `imposes` : un choix fait dans une carte, pour reprendre une demande composée."""
    global _GRAPHE
    if _GRAPHE is None:
        _GRAPHE = construire_graphe()
    t0 = time.perf_counter()
    depart = {"message": message, "profil": profil or F.Profil(), "historique": historique or [],
              "contexte": contexte or {}, "eleve_id": eleve_id, "trace": [], "t0": t0, "imposes": imposes or {}}
    if c is not None:
        depart["c"] = c
    e = _GRAPHE.invoke(depart, {"recursion_limit": 20})
    e["ms"] = round(1000 * (time.perf_counter() - t0), 1)
    return e
