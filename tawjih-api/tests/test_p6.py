"""P6 : graphe d'agent — routage, plan borné, outils typés, dépendances, aucune exception qui casse le graphe."""

from __future__ import annotations

import pytest

pytest.importorskip("langgraph")

from tawjih.agent import outils as O
from tawjih.agent.graphe import MAX_ETAPES, executer_agent
from tawjih.chat.faits import Profil

NOTES = {"MG": 15, "A": 12, "F": 13, "Ang": 15, "PH": 12, "M": 14, "SP": 15, "SVT": 17, "HG": 12, "Info": 13,
         "SpSport": 14, "IT": 14, "All": 14, "Esp": 14}
SE = Profil(section="sciences_experimentales", notes=NOTES)


def test_huit_outils_types():
    assert set(O.OUTILS) == {"chercher_filieres", "calculer_score", "verifier_eligibilite", "seuils_historiques",
                             "chercher_documents", "recommander", "comparer", "mettre_a_jour_profil"}


def test_entree_invalide_rendue_pas_levee():
    s = O.appeler("calculer_score", {"section": "sciences_experimentales"})
    assert not s.ok and s.erreur.startswith("entree_invalide")


@pytest.mark.parametrize("message", ["aslema", "bonjour", "merci barcha", "chnowa el FG ?", "n7eb na9ra informatique"])
def test_simple_sans_planificateur(message):
    e = executer_agent(message, SE)
    assert e["mode"] == "simple" and e["plan"] == []
    assert not any(t.startswith("planifier") for t in e["trace"])


def test_score_puis_seuils_dans_l_ordre():
    e = executer_agent("a7sebli score fil 40450 w najem nodkhel ?", SE)
    assert e["mode"] == "planifie"
    outils = [s["outil"] for s in e["resultats"]]
    assert outils.index("calculer_score") < outils.index("seuils_historiques")
    seuils = next(s for s in e["resultats"] if s["outil"] == "seuils_historiques")
    score = next(s for s in e["resultats"] if s["outil"] == "calculer_score")
    assert seuils["entree"]["t"] == score["sortie"]["donnees"]["t"]  # dépendance : le T passe aux seuils
    assert len(e["plan"]) <= MAX_ETAPES and e["validation"]["ok"]


def test_comparaison_de_deux_sujets():
    e = executer_agent("pharmacie wala dentaire fi Monastir ? a7sebli score fi zouz", SE)
    comp = next(s for s in e["resultats"] if s["outil"] == "comparer")
    assert comp["sortie"]["ok"] and len(comp["entree"]["codes"]) == 2
    assert e["validation"]["ok"]


def test_section_manquante_pose_la_question():
    e = executer_agent("a7sebli score fil 40450 w najem nodkhel ?", Profil())
    assert any(b.type == "clarif" for b in e["reponse"].blocs) or "section" in e["reponse"].blocs[0].texte


def test_texte_sans_nombre_hors_dossier():
    from tawjih.agent.graphe import dossier
    from tawjih.agent.redaction import valider

    e = executer_agent("10700 wala 10265 ? a7sebli score w 9arenhom", SE)
    assert valider(e["reponse"], dossier(e), e)["ok"]


def test_gabarit_explorer_entierement_justifie():
    """Régression : le gabarit citait 8 filières alors que le dossier n'en justifiait que 5."""
    from tawjih.agent.graphe import dossier
    from tawjih.agent.redaction import valider

    e = executer_agent("n7eb informatique, chnowa tnasa7ni w a3tini les filieres fi Sousse", SE)
    assert e["mode"] == "planifie" and valider(e["reponse"], dossier(e), e)["ok"]
