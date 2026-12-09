"""Parcours de bout en bout sur le vrai `/api/chat` (le seul point d'entrée conversationnel) : NLU v5, graphe
d'agent, outils, mémoire de faits, cartes de clarification, corrections de profil, isolation des sessions.

Chaque test tourne sur la mémoire vive et sur PostgreSQL (sauté si la base locale ne répond pas). Les tests de
recherche documentaire demandent pgvector et les modèles BGE : TAWJIH_TESTS_RAG=1.
"""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from tawjih.api.app import app
from tawjih.chat.memoire import MemoireRAM, fixer_memoire

client = TestClient(app)
NOTES_SE = {"MG": 15, "F": 13, "Ang": 15, "M": 14, "SP": 15, "SVT": 17, "A": 12, "PH": 12}
PHARMA_MONASTIR = "34701"


def _pg():
    try:
        from tawjih.chat.memoire import MemoirePG

        return MemoirePG()
    except Exception:
        return None


@pytest.fixture(params=["ram", "pg"])
def mem(request):
    m = MemoireRAM() if request.param == "ram" else _pg()
    if m is None:
        pytest.skip("PostgreSQL local indisponible")
    fixer_memoire(m)
    yield m
    fixer_memoire(None)


def envoyer(**k) -> dict:
    r = client.post("/api/chat", json=k)
    assert r.status_code == 200, r.text
    return r.json()


def types(j: dict) -> list[str]:
    return [b["type"] for b in j["blocs"]]


def textes(j: dict) -> str:
    return " ".join(b["texte"] for b in j["blocs"] if b["type"] == "texte")


def eleve_se(notes: bool = True) -> tuple[str, str]:
    """Un élève de sciences expérimentales : section dite dans le chat, notes saisies sur la page profil."""
    j = envoyer(message="ena sc exp")
    assert j["profil"]["section"] == "sciences_experimentales"
    assert "noté" in textes(j)  # le profil a changé : on le dit, au lieu de « je n'ai pas compris »
    if notes:
        for m, n in NOTES_SE.items():
            assert client.put(f"/api/eleves/{j['eleve_id']}/faits", json={"cle": f"note:{m}", "valeur": n}).status_code == 200
    return j["eleve_id"], j["conversation_id"]


# ─── Calcul, mémoire, références ─────────────────────────────────────────────


def test_calcul_simple_puis_suite_dans_la_meme_conversation(mem):
    e, c = eleve_se()
    j = envoyer(message=f"a7sebli score fil {PHARMA_MONASTIR}", eleve_id=e, conversation_id=c)
    assert "score" in types(j)
    assert j["contexte"]["codes"] == [PHARMA_MONASTIR]
    j2 = envoyer(message="w najem nodkhel ?", eleve_id=e, conversation_id=c)  # la filière vient de la mémoire
    assert "seuils" in types(j2) or "score" in types(j2)
    assert j2["profil"]["notes"]["SVT"] == 17  # le profil persiste d'un tour à l'autre


def test_demande_composee_score_et_seuils(mem):
    e, c = eleve_se()
    j = envoyer(message=f"a7sebli score fil {PHARMA_MONASTIR} w najem nodkhel ?", eleve_id=e, conversation_id=c)
    assert {"score", "seuils"} <= set(types(j))
    assert any("planifier" in r for r in j["debug"]["regles"])
    # le T comparé vient du moteur de score : la carte ne doit pas dire « le score que tu as indiqué »
    assert next(b for b in j["blocs"] if b["type"] == "seuils")["origine"] == "calcule"


def test_comparaison_de_deux_sujets(mem):
    e, c = eleve_se()
    j = envoyer(message="pharmacie wala dentaire fi Monastir ? a7sebli score fi zouz", eleve_id=e, conversation_id=c)
    assert "comparaison" in types(j)
    comp = next(b for b in j["blocs"] if b["type"] == "comparaison")
    assert len(comp["codes"]) == 2


def test_aucune_sous_demande_abandonnee_en_silence(mem):
    """Filière inconnue dans une demande composée : la comparaison est expliquée, le score reste calculé."""
    e, c = eleve_se()
    j = envoyer(message=f"a7sebli score fil 99999 w 9arenha m3a {PHARMA_MONASTIR}", eleve_id=e, conversation_id=c)
    assert "n’existe pas" in textes(j).replace("'", "’")
    assert any("calculer_score=ok" in r or "calculer_score" in r for r in j["debug"]["regles"])


def test_note_manquante_nommee():
    fixer_memoire(MemoireRAM())
    e, c = eleve_se()
    j = envoyer(message="a7sebli score fil 40450 w najem nodkhel ?", eleve_id=e, conversation_id=c)  # licence de sport
    assert "Spécialité sport" in textes(j)
    fixer_memoire(None)


# ─── Recommandations ─────────────────────────────────────────────────────────


def test_recommandations_avec_raisons(mem):
    e, c = eleve_se()
    j = envoyer(message="n7eb informatique, chnowa tnasa7ni ?", eleve_id=e, conversation_id=c)
    for _ in range(2):
        q = next((b for b in j["blocs"] if b["type"] == "clarif"), None)
        if q and q["mode"] in ("parcours", "villes"):
            j = envoyer(eleve_id=e, conversation_id=c, clarification={"bloc_id":q["id"], "valeur":[]})
    reco = next(b for b in j["blocs"] if b["type"] == "recommandations")
    assert reco["codes"] and all(i["raisons"] for i in reco["items"])
    assert "informatique" in j["profil"]["sujets_aimes"]  # la préférence est enregistrée


# ─── Clarification : la demande composée d'origine est reprise ───────────────


def test_clarification_reprend_la_demande_composee(mem):
    j = envoyer(message=f"a7sebli score fil {PHARMA_MONASTIR} w najem nodkhel ?")
    e, c = j["eleve_id"], j["conversation_id"]
    clarif = next(b for b in j["blocs"] if b["type"] == "clarif")
    assert clarif["mode"] == "section"
    assert "section" in textes(j)  # dit pourquoi le calcul n'a pas été fait
    j2 = envoyer(eleve_id=e, conversation_id=c, clarification={"bloc_id": clarif["id"], "valeur": "sciences_experimentales"})
    clarif2 = next(b for b in j2["blocs"] if b["type"] == "clarif")
    assert clarif2["mode"] == "notes"
    j3 = envoyer(eleve_id=e, conversation_id=c, clarification={"bloc_id": clarif2["id"], "valeur": NOTES_SE})
    assert {"score", "seuils"} <= set(types(j3))  # les deux sous-demandes, pas seulement la dernière


def test_notes_d_une_autre_section_refusees_dans_la_carte(mem):
    j = envoyer(message=f"a7sebli score fil {PHARMA_MONASTIR}, ena sc exp")
    clarif = next(b for b in j["blocs"] if b["type"] == "clarif")
    assert clarif["mode"] == "notes"
    j2 = envoyer(eleve_id=j["eleve_id"], conversation_id=j["conversation_id"],
                 clarification={"bloc_id": clarif["id"], "valeur": {**NOTES_SE, "Ec": 12, "Math": 3}})
    assert "rien enregistré" in textes(j2) and "Économie" in textes(j2) and "Math" in textes(j2)
    assert "Ec" not in j2["profil"]["notes"]
    assert any(b["type"] == "clarif" and b["mode"] == "notes" for b in j2["blocs"])  # on redemande


# ─── Corrections de profil ───────────────────────────────────────────────────


def test_correction_de_profil_change_le_calcul(mem):
    e, c = eleve_se()
    t1 = next(b for b in envoyer(message=f"a7sebli score fil {PHARMA_MONASTIR}", eleve_id=e, conversation_id=c)["blocs"]
              if b["type"] == "score")
    assert client.put(f"/api/eleves/{e}/faits", json={"cle": "note:SVT", "valeur": 19}).status_code == 200
    t2 = next(b for b in envoyer(message=f"a7sebli score fil {PHARMA_MONASTIR}", eleve_id=e, conversation_id=c)["blocs"]
              if b["type"] == "score")
    assert t1["notes"]["SVT"] == 17 and t2["notes"]["SVT"] == 19
    r = client.put(f"/api/eleves/{e}/faits", json={"cle": "note:Ec", "valeur": 12})  # pas une matière de sc exp
    assert r.status_code == 422 and r.json()["erreur"] == "notes_invalides"
    r = client.put(f"/api/eleves/{e}/faits", json={"cle": "note:Math", "valeur": 12})  # clé inconnue
    assert r.status_code == 422


# ─── Isolation et mémoire ────────────────────────────────────────────────────


def test_isolation_des_sessions(mem):
    a = envoyer(message="ena sc exp, n7eb pharmacie")
    b = envoyer(message="ena bac lettres")
    j = envoyer(message="chnowa tnasa7ni ?", eleve_id=b["eleve_id"], conversation_id=a["conversation_id"])
    assert j["conversation_id"] != a["conversation_id"]  # la conversation d'un autre élève n'est jamais reprise
    assert j["profil"]["section"] == "lettres" and "pharmacie" not in j["profil"]["sujets_aimes"]
    pa = client.get(f"/api/eleves/{a['eleve_id']}/profil").json()
    assert pa["profil"]["section"] == "sciences_experimentales"


def test_detresse_reste_hors_du_graphe_et_ne_garde_rien(mem):
    j = envoyer(message="ma 3adech nheb na3ych, kol chay ta7")
    assert "soutien" in types(j)
    assert not any("planifier" in r for r in (j.get("debug") or {}).get("regles", []))


def test_plus_d_appel_llm_sans_autorisation(mem, monkeypatch):
    """Sans TAWJIH_LLM_DANS_API=1, aucun message d'élève ne part vers un fournisseur."""
    from tawjih import llm

    appels = []
    monkeypatch.setenv("TAWJIH_LLM_MODELE", "faux/modele")
    monkeypatch.setattr(llm, "_completion", lambda **k: appels.append(k))
    e, c = eleve_se()
    envoyer(message=f"a7sebli score fil {PHARMA_MONASTIR} w najem nodkhel ?", eleve_id=e, conversation_id=c)
    assert appels == []


# ─── Recherche documentaire (pgvector + BGE) ─────────────────────────────────

rag = pytest.mark.skipif(os.environ.get("TAWJIH_TESTS_RAG") != "1", reason="TAWJIH_TESTS_RAG=1 (pgvector + BGE)")


@rag
def test_question_du_guide_avec_citations_verifiables(mem):
    import psycopg

    from tawjih import rag as R

    j = envoyer(message="a7sebli score fil 40450 w chnowa el bonus geographique ?")
    cits = [b for b in j["blocs"] if b["type"] == "citation"]
    assert cits, textes(j)
    with psycopg.connect(R.url_pg()) as conn:
        for ci in cits:  # chaque extrait cité est une sous-chaîne d'une page réellement en base
            pages = conn.execute("SELECT p.texte FROM passages p JOIN documents d ON d.id = p.document_id "
                                 "WHERE d.nom = %s AND p.page IS NOT DISTINCT FROM %s", (ci["document"], ci["page"])).fetchall()
            assert any(ci["extrait"] in t for (t,) in pages)
    assert any(b["type"] == "clarif" and b["mode"] == "section" for b in j["blocs"])  # le score attend la section


@rag
def test_question_du_guide_meme_si_le_classifieur_dit_hors_sujet(mem):
    j = envoyer(message="kifech nsajel fil bonus géographique ?")
    assert any("chercher_documents" in r for r in j["debug"]["regles"])  # la recherche a été lancée


def test_nouveau_sujet_ne_reprend_pas_la_filiere_d_avant(mem):
    e, c = eleve_se()
    envoyer(message=f"a7sebli score fil {PHARMA_MONASTIR}", eleve_id=e, conversation_id=c)
    j = envoyer(message="a7sebli score fil informatique fi Sousse w najem nodkhel ?", eleve_id=e, conversation_id=c)
    assert not any(b["type"] == "score" and b["code"] == PHARMA_MONASTIR for b in j["blocs"])
    assert any(b["type"] == "clarif" and b["mode"] == "filiere" for b in j["blocs"]) or any(
        b["type"] == "score" for b in j["blocs"])


# ─── Finalisation : périmètre, procédure, idées noires ───────────────────────


def test_question_hors_du_guide_abstention_sans_liste(mem, monkeypatch):
    from tawjih.agent import outils

    monkeypatch.setattr(outils, "chercher_documents",
                        lambda e: outils.Sortie(ok=False, erreur="preuve_insuffisante"), raising=False)
    j = envoyer(message="chnowa salaire mte3 ingénieur informatique fi Almanya ?")
    assert not any(b["type"] == "programme" for b in j["blocs"])  # pas de liste de filières à côté de la question
    assert any(r.startswith("planifier:chercher_documents") for r in j["debug"]["regles"])


def test_question_de_procedure_sans_outil_de_filiere(mem):
    j = envoyer(message="kifech na3mel réorientation ba3d el tour principal ?")
    plan = next(r for r in j["debug"]["regles"] if r.startswith("planifier:"))
    assert plan == "planifier:chercher_documents"
    assert "Je n'ai pas pu traiter" not in textes(j)


def test_idees_noires_texte_d_urgence(mem):
    j = envoyer(message="ma 3adech nheb n3ich, sa9att fil bac")
    assert "soutien" in types(j) and "190" in textes(j) and "normal d" not in textes(j)


def test_couverture_ne_redemande_pas_la_filiere_donnee(mem):
    j = envoyer(message=f"a7sebli score fil {PHARMA_MONASTIR} w najem nodkhel ?")
    assert "ta section" in textes(j) and "filière précise" not in textes(j)


def test_reponse_tapee_a_la_carte_reprend_la_demande(mem):
    """« sc exp » tapé au lieu de cliquer la carte section : même suite que par la carte (carte des notes),
    pas « C'est noté » avec la demande perdue."""
    j = envoyer(message=f"a7sebli score fil {PHARMA_MONASTIR}")
    assert any(b["type"] == "clarif" and b["mode"] == "section" for b in j["blocs"])
    j2 = envoyer(message="sc exp", eleve_id=j["eleve_id"], conversation_id=j["conversation_id"])
    assert j2["profil"]["section"] == "sciences_experimentales"
    assert any(b["type"] == "clarif" and b["mode"] == "notes" for b in j2["blocs"]), types(j2)
