"""P5 : chercher_documents — filtre d'année, réécriture par le contexte, extraits exacts, abstention.

Les tests marqués « rag » demandent la base pgvector et les modèles BGE (lents) : TAWJIH_TESTS_RAG=1 pour les lancer.
"""

from __future__ import annotations

import os

import pytest

from tawjih import rag

RAG = pytest.mark.skipif(os.environ.get("TAWJIH_TESTS_RAG") != "1", reason="base pgvector + modèles : TAWJIH_TESTS_RAG=1")


@pytest.mark.parametrize("q,annee", [("seuil pharmacie 2019", 2019), ("calendrier 2026", 2026),
                                     ("score dernier orienté 2024 à 2025", 2024), ("kifech nsajel", None)])
def test_annee_demandee(q, annee):
    assert rag.annee_demandee(q) == annee


def test_annee_hors_corpus_abstention_sans_modele():
    r = rag.chercher_documents("quel était le seuil de médecine en 2018 ?")
    assert not r.suffisant and r.raison == "annee_hors_corpus:2018" and r.citations == []


def test_reecriture_par_le_contexte():
    q = rag.reecrire("w les conditions ?", {"sujets_vises": ["pharmacie"], "ville": "Monastir"})
    assert "Pharmacie" in q and "Monastir" in q
    assert rag.reecrire("w les conditions ?", None) == "w les conditions ?"  # rien n'est ajouté sans état


def test_extrait_est_une_sous_chaine():
    texte = "Le premier tour d'orientation commence le 20 juillet. Les choix se font en ligne sur orientation.tn."
    e = rag.extrait(texte, "choix en ligne")
    assert e and e in texte


@RAG
def test_citations_valides_dans_la_base():
    import psycopg

    r = rag.chercher_documents("comment remplir la fiche de choix en ligne")
    assert r.suffisant and r.citations
    with psycopg.connect(rag.url_pg()) as c:
        for cit in r.citations:
            (texte,) = c.execute("SELECT texte FROM passages WHERE id = %s", (cit.passage_id,)).fetchone()
            assert cit.extrait in texte  # page et extrait vérifiables


@RAG
def test_abstention_question_hors_guide():
    r = rag.chercher_documents("quelle est la meilleure pizzeria de Sousse ?")
    assert not r.suffisant and not r.citations


def test_glossaire_du_guide_dans_la_reecriture():
    """« bonus géographique » (français, arabizi) retrouve le terme du guide en arabe ; sans terme connu, rien."""
    from tawjih.rag import glossaire, reecrire

    assert "التنفيل الجغرافي" in glossaire("chnowa el bonus geographique ?")
    assert "التنفيل الجغرافي" in reecrire("kifech yet7seb el bonus 7% ?", None)
    assert glossaire("chnowa pharmacie ?") == "chnowa pharmacie ?"


@RAG
def test_annee_des_seuils_ne_vide_pas_la_recherche():
    """Les documents sd_par_* ne sont pas indexés : une question qui cite 2024 cherche quand même dans le guide."""
    r = rag.chercher_documents("bonus géographique 7 % en 2024 kifech yet7seb")
    assert r.raison != "aucun_passage" and r.passages
