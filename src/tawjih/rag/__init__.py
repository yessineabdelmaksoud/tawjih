"""Recherche documentaire branchée (P5) : l'outil `chercher_documents`.

    chercher_documents(question, etat?) → Recherche{requete, passages, suffisant, raison, citations, reclasse, ms}

1. Réécriture : glossaire du guide (« bonus géographique » → « التنفيل الجغرافي ») puis état du dialogue (sujets
   visés, ville, filières citées ou désignées par une référence) — « w fi Sousse ? » devient une question complète.
   Déterministe.
2. Filtre d'année : le corpus est celui de l'orientation 2026 (année universitaire 2026-2027) et des seuils
   2023-2025. Une question sur une autre année n'a pas de réponse dans le corpus : abstention, sans recherche.
3. Recherche dense BGE-M3 (pgvector, cosinus) : la meilleure voie mesurée en P1 sur le RAG v2.
4. Preuve suffisante, avec reclassement conditionnel : score dense haut → suffisant ; bas → abstention ;
   entre les deux, le reclasseur BGE (cross-encodeur) relit les N premiers et tranche. Seuils réglés sur le dev.
5. Citations : document, page et extrait exact du passage retenu (l'extrait est une sous-chaîne du passage).

Le modèle n'est chargé qu'au premier appel (extra `rag` : torch, transformers, psycopg).
"""

from __future__ import annotations

import os
import re
import threading
import time
from dataclasses import asdict, dataclass, field
from functools import cache

MODELE = "BAAI/bge-m3"
RECLASSEUR = "BAAI/bge-reranker-v2-m3"
# Réglés sur le split dev de questions_rag_v2 (tawjih-data/scripts/regler_rag.py) ; voir resultats/p5/.
SEUILS = {"dense_haut": 0.54, "dense_bas": 0.46, "reclasseur": -4.0, "n_reclasser": 5}  # réglés sur le dev (tawjih-eval rag regler, resultats/p5/reglage.json)
ANNEES_CORPUS = {2026, 2027}
ANNEES_SEUILS = {2023, 2024, 2025}
_verrou = threading.Lock()


@dataclass
class Passage:
    id: int
    document: str
    page: int | None
    titre: str | None
    code: str | None
    texte: str
    score_dense: float
    score_reclasseur: float | None = None


@dataclass
class Citation:
    document: str
    page: int | None
    extrait: str
    passage_id: int


@dataclass
class Recherche:
    question: str
    requete: str
    passages: list[Passage] = field(default_factory=list)
    suffisant: bool = False
    raison: str = ""
    citations: list[Citation] = field(default_factory=list)
    reclasse: bool = False
    ms: float = 0.0

    def dict(self) -> dict:
        return asdict(self)


def url_pg() -> str:
    return os.environ.get("TAWJIH_PG_URL") or (
        f"postgresql://tawjih:{os.environ.get('TAWJIH_PG_MDP', 'tawjih-local')}@127.0.0.1:5433/tawjih")


@cache
def _encodeur():
    import torch
    from huggingface_hub import snapshot_download
    from transformers import AutoModel, AutoTokenizer

    d = snapshot_download(MODELE, allow_patterns=["*.json", "*.bin", "*.pt", "*.model"], local_files_only=True)
    torch.set_num_threads(os.cpu_count() or 4)
    return torch, AutoTokenizer.from_pretrained(d), AutoModel.from_pretrained(d).eval()


@cache
def _reclasseur(quantifie: bool = False):
    import torch
    from huggingface_hub import snapshot_download
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    d = snapshot_download(RECLASSEUR, local_files_only=True)
    m = AutoModelForSequenceClassification.from_pretrained(d).eval()
    if quantifie:  # int8 dynamique sur les couches linéaires (CPU)
        m = torch.ao.quantization.quantize_dynamic(m, {torch.nn.Linear}, dtype=torch.qint8)
    return torch, AutoTokenizer.from_pretrained(d), m


def encoder(texte: str) -> list[float]:
    torch, tok, m = _encodeur()
    with _verrou, torch.inference_mode():
        x = tok([texte], padding=True, truncation=True, max_length=128, return_tensors="pt")
        h = m(**x).last_hidden_state
        return torch.nn.functional.normalize(h[:, 0], dim=-1)[0].tolist()


def reclasser(question: str, textes: list[str], quantifie: bool = False) -> list[float]:
    if not textes:
        return []
    torch, tok, m = _reclasseur(quantifie)
    with _verrou, torch.inference_mode():
        x = tok([[question, t] for t in textes], padding=True, truncation=True, max_length=384, return_tensors="pt")
        return m(**x).logits.view(-1).float().tolist()


# ─── Étapes ──────────────────────────────────────────────────────────────────


# Glossaire du guide : le guide 2026 est en arabe, les élèves écrivent souvent en français ou en arabizi. Sans ce
# pont, « bonus géographique » ne retrouve pas « التنفيل الجغرافي » (diagnostic P5 : bonne page classée première,
# mais score dense sous le seuil d'abstention). Vocabulaire du domaine, pas réglé sur le test.
GLOSSAIRE: list[tuple[str, str]] = [
    (r"bonus\s*(?:g[ée]o\w*|jogr\w*|7\s*%)|ta9rib|tanfil|التقريب", "التنفيل الجغرافي"),
    (r"r[ée]orientation|reorient\w*", "إعادة التوجيه"),
    (r"r[ée]affectation|r[ée]assignation", "إعادة التعيين"),
    (r"inscription universitaire|nsaj+el|tasjil|inscri\w*", "التسجيل الجامعي"),
    (r"fiche de choix|choix en ligne|liste des choix|ikhtiyarat", "بطاقة الاختيارات"),
    (r"tour principal|dawra (?:loula|ra2isiya)", "الدورة الرئيسية"),
    (r"capacit[ée] d'accueil|places disponibles", "طاقة الاستيعاب"),
    (r"formule globale|\bfg\b", "الصيغة الإجمالية"),
    (r"score\s*t\b|mjmou3 (?:el )?ni9at|majmou3", "مجموع النقاط"),
    (r"test d'aptitude|concours d'entr[ée]e|ikhtibar", "اختبارات"),
]


def glossaire(question: str) -> str:
    """Termes du guide (en arabe) ajoutés à la requête quand la question les dit autrement."""
    ajouts = [ar for motif, ar in GLOSSAIRE if re.search(motif, question, re.I) and ar not in question]
    return question if not ajouts else f"{question} ({' ؛ '.join(dict.fromkeys(ajouts))})"


def reecrire(question: str, etat: dict | None) -> str:
    """Question complétée par le glossaire du guide, puis par le contexte du dialogue (rien sans état)."""
    question = glossaire(question)
    if not etat:
        return question
    from tawjih.moteur import catalogue
    from tawjih.moteur.libelles import intitule
    from tawjih.nlu import sujets

    morceaux = []
    s = sujets()
    for k in etat.get("sujets_vises") or []:
        if k in s and s[k].libelle.lower() not in question.lower():
            morceaux.append(s[k].libelle)
    cat = catalogue().filieres
    for code in etat.get("codes") or []:
        if code in cat and code not in question:
            morceaux.append(f"{intitule(cat[code].nom)} ({code}, {cat[code].etablissement})")
    if etat.get("ville") and etat["ville"].lower() not in question.lower():
        morceaux.append(etat["ville"])
    return question if not morceaux else f"{question} — contexte : {' ; '.join(morceaux)}"


def annee_demandee(question: str) -> int | None:
    ans = [int(a) for a in re.findall(r"(?<!\d)(20[0-3]\d)(?!\d)", question)]
    hors = [a for a in ans if a not in ANNEES_CORPUS and a not in ANNEES_SEUILS]
    return hors[0] if hors else (ans[0] if ans else None)


def _dense(requete: str, k: int, annee: int | None) -> list[Passage]:
    import psycopg

    filtre = "AND d.nom ILIKE 'sd\\_par\\_%%'" if annee in ANNEES_SEUILS else ""
    v = "[" + ",".join(f"{x:.6f}" for x in encoder(requete)) + "]"
    with psycopg.connect(url_pg(), connect_timeout=3) as c:
        lignes = c.execute(
            f"""SELECT p.id, d.nom, p.page, p.titre, p.code, p.texte, 1 - (p.dense <=> %(v)s::vector)
                FROM passages p JOIN documents d ON d.id = p.document_id
                WHERE p.dense IS NOT NULL {filtre}
                ORDER BY p.dense <=> %(v)s::vector LIMIT %(k)s""", {"v": v, "k": k}).fetchall()
    return [Passage(id=i, document=doc, page=pg, titre=t, code=(code or "").strip() or None, texte=tx,
                    score_dense=round(float(s), 4)) for i, doc, pg, t, code, tx, s in lignes]


def extrait(texte: str, requete: str, n: int = 280) -> str:
    """Une fenêtre du passage autour des mots de la requête (sous-chaîne exacte du passage)."""
    mots = [m for m in re.findall(r"\w{4,}", requete.lower())]
    bas = texte.lower()
    pos = min((bas.find(m) for m in mots if m in bas), default=0)
    debut = max(0, pos - n // 3)
    return texte[debut:debut + n].strip()


def chercher_documents(question: str, etat: dict | None = None, k: int = 5, reclassement: str = "conditionnel",
                       seuils: dict | None = None, quantifie: bool = False) -> Recherche:
    """reclassement : conditionnel (défaut) | jamais | toujours."""
    s = {**SEUILS, **(seuils or {})}
    t0 = time.perf_counter()
    requete = reecrire(question, etat)
    r = Recherche(question=question, requete=requete)
    annee = annee_demandee(question)
    if annee is not None and annee not in ANNEES_CORPUS and annee not in ANNEES_SEUILS:
        r.raison = f"annee_hors_corpus:{annee}"
        r.ms = round(1000 * (time.perf_counter() - t0), 1)
        return r
    profondeur = max(k, int(s["n_reclasser"]))
    passages = _dense(requete, profondeur, annee)
    if not passages and annee in ANNEES_SEUILS:
        # Les documents des scores (sd_par_*) ne sont pas indexés : sans repli, toute question qui cite 2023–2025
        # finissait en « aucun passage ». Les seuils eux-mêmes viennent de l'outil seuils_historiques.
        passages = _dense(requete, profondeur, None)
    if not passages:
        r.raison = "aucun_passage"
        r.ms = round(1000 * (time.perf_counter() - t0), 1)
        return r
    haut = passages[0].score_dense
    doit = reclassement == "toujours" or (reclassement == "conditionnel" and s["dense_bas"] < haut < s["dense_haut"])
    if doit:
        lus = passages[: int(s["n_reclasser"])]
        for p, sc in zip(lus, reclasser(requete, [((p.titre + "\n") if p.titre else "") + p.texte for p in lus],
                                        quantifie)):
            p.score_reclasseur = round(sc, 3)
        lus.sort(key=lambda p: -p.score_reclasseur)
        passages = lus + passages[len(lus):]
        r.reclasse = True
        r.suffisant = passages[0].score_reclasseur >= s["reclasseur"]
        r.raison = "reclasseur" + ("" if r.suffisant else ":preuve_insuffisante")
    else:
        r.suffisant = haut >= s["dense_haut"] if reclassement == "conditionnel" else haut > s["dense_bas"]
        r.raison = "dense_haut" if r.suffisant else "dense_bas:preuve_insuffisante"
    r.passages = passages[:k]
    if r.suffisant:
        r.citations = [Citation(document=p.document, page=p.page, extrait=extrait(p.texte, requete), passage_id=p.id)
                       for p in r.passages[:3]]
    r.ms = round(1000 * (time.perf_counter() - t0), 1)
    return r
