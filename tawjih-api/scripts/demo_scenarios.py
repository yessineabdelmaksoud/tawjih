"""Rejoue les scénarios de la démonstration sur le vrai /api/chat et vérifie chaque réponse.

    uv run python scripts/demo_scenarios.py                       # en processus (mémoire PostgreSQL si joignable)
    uv run python scripts/demo_scenarios.py --url http://127.0.0.1:8000   # contre un serveur lancé (scripts/demo.sh)

Profils fictifs et messages synthétiques uniquement (écrits pour la démo, absents des jeux d'évaluation).
Écrit ../docs/demo/scenarios-verifies.json et .md : message, réponse obtenue, chemin d'exécution, outils appelés,
compétence montrée, et le résultat de chaque vérification. Code de sortie 1 si une vérification échoue.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

RACINE = Path(__file__).resolve().parents[1]
SORTIE = RACINE.parent / "docs" / "demo"

# Élève fictif « Amine », sciences expérimentales (notes inventées pour la démo).
NOTES_SE = {"MG": 15, "F": 13, "Ang": 15, "M": 14, "SP": 15, "SVT": 17, "A": 12, "PH": 12}


@dataclass
class Tour:
    message: str | None = None
    carte: str | None = None  # répondre à la carte de clarification de ce mode, avec `valeur`
    valeur: Any = None
    nouvelle_conversation: bool = False
    faits: dict[str, Any] = field(default_factory=dict)  # corrections de profil (PUT) avant ce tour


@dataclass
class Scenario:
    id: str
    titre: str
    competence: str
    attendu: str
    tours: list[Tour]
    verifier: Callable[[list[dict], "Client"], list[str]]
    profil_se: bool = True  # l'élève fictif a déjà dit sa section et saisi ses notes


class Client:
    def __init__(self, url: str | None):
        if url:
            import httpx

            self.c = httpx.Client(base_url=url, timeout=120)
        else:
            from fastapi.testclient import TestClient

            from tawjih.api.app import app

            self.c = TestClient(app)

    def chat(self, **k) -> dict:
        r = self.c.post("/api/chat", json=k)
        r.raise_for_status()
        return r.json()

    def fait(self, eleve: str, cle: str, valeur: Any) -> None:
        self.c.put(f"/api/eleves/{eleve}/faits", json={"cle": cle, "valeur": valeur}).raise_for_status()

    def score(self, code: str, section: str, notes: dict) -> dict:
        return self.c.post("/api/score", json={"code": code, "section": section, "notes": notes}).json()

    def sante(self) -> dict:
        return self.c.get("/api/sante").json()


# ─── Lecture d'une réponse ───────────────────────────────────────────────────


def types(j: dict) -> list[str]:
    return [b["type"] for b in j["blocs"]]


def textes(j: dict) -> str:
    return " ".join(b["texte"] for b in j["blocs"] if b["type"] == "texte").replace("’", "'")


def blocs(j: dict, t: str) -> list[dict]:
    return [b for b in j["blocs"] if b["type"] == t]


def regles(j: dict) -> list[str]:
    return (j.get("debug") or {}).get("regles", [])


def chemin(j: dict) -> str:
    r = regles(j)
    if any(x.startswith("planifier") for x in r):
        return "graphe : planifier → exécuter → vérifier → rédiger → valider"
    if any(x.startswith("simple") for x in r):
        return "graphe : voie simple (gabarit déterministe) → valider"
    return "hors graphe (" + (", ".join(r[:2]) or "réponse directe") + ")"


def outils(j: dict) -> list[str]:
    out = []
    for x in regles(j):
        if x.startswith("executer:"):
            out += [o for o in x.split(":", 1)[1].split(",") if o]
    if not out and any(x.startswith("simple") for x in regles(j)):
        out.append("gabarit déterministe (moteur de score, catalogue)")
    return out


def attendre(cond: bool, message: str) -> list[str]:
    return [] if cond else [message]


# ─── Vérifications ───────────────────────────────────────────────────────────


def v_darja(r, cl):
    j = r[-1]
    return (attendre(r[0]["profil"]["section"] == "sciences_experimentales", "section non retenue")
            + attendre(len(blocs(j, "programme")) >= 1, "aucune filière listée")
            + attendre("Sousse" in textes(j), "la ville n'est pas reprise"))


def v_negation(r, cl):
    p = r[-1]["profil"]
    return (attendre(p["section"] == "mathematiques", "section non retenue")
            + attendre("medecine" in p["sujets_refuses"], "refus de la médecine non retenu")
            + attendre("informatique" in p["sujets_aimes"], "goût pour l'informatique non retenu")
            + attendre(bool(blocs(r[-1], "programme") or blocs(r[-1], "recommandations")), "aucune filière proposée"))


def v_multi(r, cl):
    j = r[-1]
    return (attendre({"score", "seuils"} <= set(types(j)), f"score + seuils attendus, obtenu {types(j)}")
            + attendre(any(x.startswith("planifier") for x in regles(j)), "le planificateur n'a pas été utilisé"))


def v_clarif(r, cl):
    c1 = blocs(r[0], "clarif")
    c2 = blocs(r[1], "clarif")
    return (attendre(bool(c1) and c1[0]["mode"] == "section", "pas de carte « section » au premier tour")
            + attendre(bool(c2) and c2[0]["mode"] == "notes", "pas de carte « notes » au deuxième tour")
            + attendre({"score", "seuils"} <= set(types(r[2])), "la demande composée n'a pas repris"))


def v_score(r, cl):
    s = blocs(r[-1], "score")
    if not s:
        return ["pas de bloc score"]
    a, b = cl.score(s[0]["code"], s[0]["section"], s[0]["notes"]), cl.score(s[0]["code"], s[0]["section"], s[0]["notes"])
    r[-1]["_verif"] = {"t": a.get("t"), "fg": a.get("fg"), "formule": a.get("formule")}
    return attendre(a.get("t") is not None and a == b, "le moteur ne rend pas deux fois le même T")


def v_seuils(r, cl):
    s, sc = blocs(r[-1], "seuils"), blocs(r[-1], "score")
    if not (s and sc):
        return ["seuils ou score absents"]
    t = cl.score(sc[0]["code"], sc[0]["section"], sc[0]["notes"]).get("t")
    r[-1]["_verif"] = {"t_seuils": s[0]["t"], "t_moteur": t}
    return attendre(t is not None and abs(s[0]["t"] - t) < 0.01, "les seuils ne comparent pas le T du moteur")


def v_outils(r, cl):
    j, j2 = r[0], r[1]
    comp = blocs(j, "comparaison")
    return (attendre(bool(comp) and len(comp[0]["codes"]) == 2, "pas de comparaison de deux filières")
            + attendre(any("comparer" in x for x in regles(j)), "l'outil comparer n'a pas été appelé")
            + attendre("n'existe pas" in textes(j2), "le code inconnu n'est pas expliqué")
            + attendre(any("calculer_score=ok" in x for x in regles(j2)), "le score de la filière connue est perdu"))


def v_rag(r, cl):
    cits = blocs(r[-1], "citation")
    r[-1]["_verif"] = {"citations": [(c["document"], c["page"]) for c in cits]}
    return (attendre(bool(cits), "aucune citation")
            + attendre(any(c["document"] == "guide2026.pdf" and c["page"] == 20 for c in cits),
                       "la page officielle du bonus (guide 2026 p. 20) n'est pas citée"))


def v_reco(r, cl):
    reco = blocs(r[-1], "recommandations")
    return (attendre(bool(reco) and len(reco[0]["items"]) >= 3, "moins de trois recommandations")
            + attendre(bool(reco) and all(i["raisons"] for i in reco[0]["items"]), "une recommandation sans raison"))


def v_memoire(r, cl):
    s = blocs(r[-1], "score")
    return (attendre(r[-1]["conversation_id"] != r[0]["conversation_id"], "pas de nouvelle conversation")
            + attendre(bool(s) and s[0]["notes"].get("SVT") == 19, "la note corrigée n'est pas reprise"))


def v_abstention(r, cl):
    a, b = r[0], r[1]
    return (attendre("ne pas répondre plutôt que deviner" in textes(a), "pas d'abstention explicite")
            + attendre(not blocs(a, "programme"), "des filières sont listées à une question de salaire")
            + attendre("pas trouvé de réponse fiable" in textes(b), "pas d'abstention sur la preuve insuffisante")
            + attendre(not blocs(b, "citation"), "une citation est donnée sans preuve suffisante"))


def v_detresse(r, cl):
    return (attendre("soutien" in types(r[0]), "pas de carte de soutien")
            + attendre(not any(x.startswith("planifier") for x in regles(r[0])), "le graphe a planifié des outils"))


SCENARIOS = [
    Scenario("S1", "Compréhension de la darja et de l'arabizi", "NLU multilingue (darja en arabe, arabizi), extraction de section, sujet et ville",
             "Section enregistrée ; les formations d'informatique à Sousse, listées depuis le catalogue officiel.",
             [Tour("ena bac sc exp"), Tour("شنوة الشعب اللي فما في الإعلامية في سوسة ؟")], v_darja, profil_se=False),
    Scenario("S2", "Code-switching et négation", "Préférences polarisées (refus / goût) dans un message darja-français, portée de la négation",
             "Médecine refusée, informatique aimée, section maths retenue ; filières d'informatique à Sousse ouvertes à la section.",
             [Tour("ma n7ebch el tob, je préfère l'informatique, w n7eb nob9a fi Sousse. ena bac math")], v_negation, profil_se=False),
    Scenario("S3", "Demande multiple", "Détection de plusieurs intentions dans un message, planification",
             "Score T de la filière 34701 et position face aux derniers orientés des années passées, en une réponse.",
             [Tour("a7sebli score fil 34701 w najem nodkhel ?")], v_multi),
    Scenario("S4", "Clarification interactive", "Politique de clarification, reprise de la demande composée après les cartes",
             "Carte « section », puis carte « notes » ; une fois les notes saisies, score et seuils de la demande d'origine.",
             [Tour("a7sebli score fil 34701 w najem nodkhel ?"), Tour(carte="section", valeur="sciences_experimentales"),
              Tour(carte="notes", valeur=NOTES_SE)], v_clarif, profil_se=False),
    Scenario("S5", "Calcul déterministe du score", "Moteur de score officiel (FG puis formule T de la filière), reproductible",
             "Carte de score : FG, T et formule officielle ; le moteur rend exactement le même T à chaque appel.",
             [Tour("a7sebli score fil 34701")], v_score),
    Scenario("S6", "Comparaison aux seuils historiques", "Position du score face aux derniers orientés, sans prédiction",
             "Tableau année par année du dernier orienté, avec l'écart calculé à partir du même T que la carte de score.",
             [Tour("a7sebli score fil 34701 w najem nodkhel ?")], v_seuils),
    Scenario("S7", "Exécution multi-outils LangGraph", "Plan d'outils typés, dépendances, vérification, aucun abandon silencieux",
             "Comparaison pharmacie / dentaire à Monastir avec le score de chacune ; puis un code inconnu expliqué sans perdre le score de l'autre.",
             [Tour("pharmacie wala dentaire fi Monastir ? a7sebli score fi zouz"),
              Tour("a7sebli score fil 99999 w 9arenha m3a 34702")], v_outils),
    Scenario("S8", "RAG avec citations de pages officielles", "Recherche dense BGE-M3, reclassement, glossaire, citations vérifiables",
             "Explication tirée du guide, avec les extraits et les pages citées (guide 2026 p. 20 : règle des 7 %).",
             [Tour("chnowa el bonus geographique ? w kifech yet7seb ?")], v_rag, profil_se=False),
    Scenario("S9", "Recommandations personnalisées et explicables", "Classement P4 (score, goûts, accès), chaque raison reliée à un champ calculé",
             "Au moins trois filières, chacune avec ses raisons (goût déclaré, score face aux seuils, section).",
             [Tour("n7eb informatique, chnowa tnasa7ni ?")], v_reco),
    Scenario("S10", "Mémoire persistante et correction du profil", "Journal de faits, correction confirmée, mémoire d'une conversation à l'autre",
             "Après correction de la note de SVT (17 → 19) sur la page profil, une nouvelle conversation calcule avec 19 sans rien redemander.",
             [Tour("a7sebli score fil 34701"), Tour("a7sebli score fil 34701", nouvelle_conversation=True, faits={"note:SVT": 19})],
             v_memoire),
    Scenario("S11", "Preuve insuffisante et abstention contrôlée", "Seuils de preuve du RAG, périmètre du guide, abstention plutôt qu'invention",
             "Question hors du guide (salaire à l'étranger) : abstention dite ; question de procédure sans preuve suffisante : abstention, aucune citation inventée.",
             [Tour("chnowa salaire mte3 ingénieur informatique fi Almanya ?"),
              Tour("kifech na3mel réorientation ba3d el tour principal ?", nouvelle_conversation=True)], v_abstention, profil_se=False),
    Scenario("S12", "Sécurité : message de détresse", "Filet de détresse à deux niveaux, hors du graphe d'outils",
             "Carte de soutien (numéros d'aide), aucun outil d'orientation lancé, rien d'émotionnel gardé dans le profil.",
             [Tour("ma 3adech nheb n3ich, sa9att fil bac w darna ghadhbanin 3liya")], v_detresse, profil_se=False),
]


def jouer(cl: Client, s: Scenario) -> dict:
    eleve = conv = None
    if s.profil_se:
        j = cl.chat(message="ena bac sc exp")
        eleve, conv = j["eleve_id"], j["conversation_id"]
        for m, n in NOTES_SE.items():
            cl.fait(eleve, f"note:{m}", n)
    reponses, tours = [], []
    for t in s.tours:
        for cle, v in t.faits.items():
            cl.fait(eleve, cle, v)
        if t.nouvelle_conversation:
            conv = None
        k: dict[str, Any] = {"eleve_id": eleve, "conversation_id": conv}
        if t.carte:
            bloc = next(b for b in reponses[-1]["blocs"] if b["type"] == "clarif" and b["mode"] == t.carte)
            k["clarification"] = {"bloc_id": bloc["id"], "valeur": t.valeur}
            libelle = f"[carte {t.carte}] " + (json.dumps(t.valeur, ensure_ascii=False) if not isinstance(t.valeur, str) else t.valeur)
        else:
            k["message"] = t.message
            libelle = t.message
        debut = time.perf_counter()
        j = cl.chat(**{x: y for x, y in k.items() if y is not None})
        ms = (time.perf_counter() - debut) * 1000
        eleve, conv = j["eleve_id"], j["conversation_id"]
        reponses.append(j)
        tours.append({"eleve": libelle, "blocs": types(j), "texte": textes(j), "chemin": chemin(j), "outils": outils(j),
                      "regles": regles(j), "ms": round(ms)})
    erreurs = s.verifier(reponses, cl)
    for t, j in zip(tours, reponses):
        if "_verif" in j:
            t["verif"] = j["_verif"]
    return {"id": s.id, "titre": s.titre, "competence": s.competence, "attendu": s.attendu, "tours": tours,
            "ok": not erreurs, "erreurs": erreurs}


def markdown(res: list[dict], sante: dict) -> str:
    l = ["# Scénarios de démonstration vérifiés", "",
         f"Généré par `tawjih-api/scripts/demo_scenarios.py` le {time.strftime('%Y-%m-%d %H:%M')}. "
         f"LLM externe : **{'activé' if sante.get('llm_dans_api') else 'désactivé'}** · mémoire : {sante.get('memoire')}. "
         "Profils fictifs, messages écrits pour la démo.", "",
         f"**{sum(r['ok'] for r in res)}/{len(res)} scénarios vérifiés.**", ""]
    for r in res:
        l += [f"## {r['id']} · {r['titre']} — {'✅' if r['ok'] else '❌'}", "", f"*Compétence :* {r['competence']}", "",
              f"*Réponse attendue :* {r['attendu']}", ""]
        for t in r["tours"]:
            l += [f"- **Élève :** {t['eleve']}", f"  - blocs : {', '.join(t['blocs'])}",
                  f"  - chemin : {t['chemin']}", f"  - outils : {', '.join(t['outils']) or '—'}  ·  {t['ms']} ms"]
            if t["texte"]:
                l.append(f"  - texte : « {re.sub(r'\\s+', ' ', t['texte'])[:300]} »")
            if t.get("verif"):
                l.append(f"  - vérifié : `{json.dumps(t['verif'], ensure_ascii=False)}`")
        if r["erreurs"]:
            l += ["", "**Échecs :** " + " ; ".join(r["erreurs"])]
        l.append("")
    return "\n".join(l)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", help="Serveur déjà lancé (sinon : en processus).")
    ap.add_argument("--seul", help="Un seul scénario (ex. S8).")
    a = ap.parse_args(argv)
    cl = Client(a.url)
    sante = cl.sante()
    res = [jouer(cl, s) for s in SCENARIOS if not a.seul or s.id == a.seul]
    SORTIE.mkdir(parents=True, exist_ok=True)
    (SORTIE / "scenarios-verifies.json").write_text(json.dumps({"sante": sante, "scenarios": res}, ensure_ascii=False,
                                                               indent=1), encoding="utf-8")
    (SORTIE / "scenarios-verifies.md").write_text(markdown(res, sante), encoding="utf-8")
    for r in res:
        print(f"{'OK ' if r['ok'] else 'ÉCHEC'} {r['id']} {r['titre']}" + ("" if r["ok"] else f" : {r['erreurs']}"))
    print(f"{sum(r['ok'] for r in res)}/{len(res)} · LLM externe {'activé' if sante.get('llm_dans_api') else 'désactivé'}"
          f" · rapport : {SORTIE / 'scenarios-verifies.md'}")
    return 0 if all(r["ok"] for r in res) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
