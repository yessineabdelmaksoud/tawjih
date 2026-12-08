"""P7 : rédaction contrôlée — masquage des données personnelles, validateur, repli déterministe, rétention."""

from __future__ import annotations

import pytest
from pydantic import BaseModel

from tawjih import llm
from tawjih.agent import redaction as R
from tawjih.chat.blocs import Citation, Reponse, Texte
from tawjih.securite import contient_pii, masquer_pii


@pytest.mark.parametrize("texte,absent", [
    ("ena esmi Ahmed Ben Salah, a7sebli score", "Ahmed"),
    ("je m'appelle Yasmine et j'ai 15 de moyenne", "Yasmine"),
    ("my name is Omar, what can I study?", "Omar"),
    ("اسمي مريم شنوة نقرا", "مريم"),
    ("ab3athli 3la ahmed.bs@gmail.com", "ahmed.bs@gmail.com"),
    ("noumrouti 22 345 678", "345"),
    ("appelle-moi au +216 98123456", "98123456"),
])
def test_masquage_pii(texte, absent):
    m = masquer_pii(texte)
    assert absent not in m and "⟦" in m


@pytest.mark.parametrize("texte", ["a7sebli score fil 10700", "MG 14.5, math 16, physique 15.25",
                                   "seuil 2025 de 40450 : 172.34", "fi Sousse wala Sfax"])
def test_pas_de_faux_positif(texte):
    assert not contient_pii(texte)  # codes de filière, notes et années ne sont pas des données personnelles


def test_structure_masque_avant_tout_appel(monkeypatch):
    class S(BaseModel):
        ok: bool

    envoye = {}

    def faux(**kw):
        envoye["contenu"] = kw["messages"][1]["content"]

        class R_:
            choices = [type("C", (), {"message": type("M", (), {"content": '{"ok": true}'})()})()]
            usage = None
            model = "faux"
        return R_()

    monkeypatch.setenv("TAWJIH_LLM_MODELE", "faux/modele")
    monkeypatch.setattr(llm, "_completion", faux)
    assert llm.structure("sys", "ena esmi Sami, sami@mail.tn, 55 123 456", S, tache="test").ok
    assert "Sami" not in envoye["contenu"] and "sami@mail.tn" not in envoye["contenu"]
    assert "55 123 456" not in envoye["contenu"]


FAITS = ["FG = 140.25", "T(10700) = 167.25", "seuil 2025 (10700) = 160.10", "10701 non ouverte à la section lettres"]


def test_validateur_accepte_les_nombres_du_dossier():
    r = Reponse(blocs=[Texte(texte="Ton T pour 10700 est 167.25 ; dernier orienté 2025 : 160.1.")])
    assert R.valider(r, FAITS)["ok"]


def test_validateur_refuse_un_nombre_invente():
    r = Reponse(blocs=[Texte(texte="Ton T pour 10700 est 171.00, tu passes.")])
    v = R.valider(r, FAITS)
    assert not v["ok"] and v["motif"] == "nombre_hors_dossier" and "171.00" in v["nombres_hors_dossier"]


def test_validateur_refuse_une_autre_annee():
    r = Reponse(blocs=[Texte(texte="En 2019 le seuil était bas.")])
    assert not R.valider(r, FAITS)["ok"]


def test_validateur_refuse_eligibilite_contredite():
    r = Reponse(blocs=[Texte(texte="La filière 10701 est ouverte à ta section.")])
    assert R.valider(r, FAITS)["motif"] == "eligibilite"


def test_validateur_refuse_citation_non_retrouvee():
    e = {"resultats": [{"outil": "chercher_documents", "sortie": {"ok": True, "donnees": {"citations": [
        {"document": "guide-2026", "page": 12}]}}}]}
    ok = Reponse(blocs=[Texte(texte="Voir le guide."), Citation(document="guide-2026", page=12, extrait="…")])
    ko = Reponse(blocs=[Texte(texte="Voir le guide."), Citation(document="guide-2026", page=99, extrait="…")])
    assert R.valider(ok, FAITS, e)["ok"] and R.valider(ko, FAITS, e)["motif"] == "citation"


def test_dossier_masque_pour_le_llm():
    masques, valeurs = R._masquer_dossier(FAITS)
    assert "167.25" not in " ".join(masques) and "10700" in " ".join(masques)
    assert set(valeurs.values()) >= {"167.25", "160.10", "140.25"}


def test_repli_si_le_llm_invente(monkeypatch):
    """Le LLM renvoie un nombre absent du dossier → le validateur refuse → gabarit déterministe."""
    pytest.importorskip("langgraph")
    from tawjih.agent.graphe import executer_agent
    from tawjih.chat.faits import Profil

    monkeypatch.setattr(llm, "dans_api", lambda: True)
    monkeypatch.setattr(llm, "disponible", lambda: True)
    monkeypatch.setattr(llm, "modele", lambda: None)  # le NLU ne sort pas : aucun appel réseau dans les tests
    monkeypatch.setattr(R, "rediger_llm", lambda m, f: "Ton T est 199.99, admission garantie.")
    R.STATS.clear()
    notes = {"MG": 15, "A": 12, "F": 13, "Ang": 15, "PH": 12, "M": 14, "SP": 15, "SVT": 17, "HG": 12, "Info": 13,
             "SpSport": 14, "IT": 14, "All": 14, "Esp": 14}
    e = executer_agent("a7sebli score fil 40450 w najem nodkhel ?", Profil(section="sciences_experimentales", notes=notes))
    assert e["reponse"].debug.source == "gabarit" and "199.99" not in e["reponse"].blocs[0].texte
    assert R.STATS["repli:validateur:nombre_hors_dossier"] == 1 and e["validation"]["ok"]


def test_llm_accepte_si_valide(monkeypatch):
    pytest.importorskip("langgraph")
    from tawjih.agent.graphe import executer_agent
    from tawjih.chat.faits import Profil

    def propre(message, faits):
        t = next(f for f in faits if f.startswith("T("))
        return f"D'après le guide, {t.replace('=', 'vaut')}. Ce n'est pas une garantie."

    monkeypatch.setattr(llm, "dans_api", lambda: True)
    monkeypatch.setattr(llm, "disponible", lambda: True)
    monkeypatch.setattr(llm, "modele", lambda: None)  # le NLU ne sort pas : aucun appel réseau dans les tests
    monkeypatch.setattr(R, "rediger_llm", propre)
    notes = {"MG": 15, "A": 12, "F": 13, "Ang": 15, "PH": 12, "M": 14, "SP": 15, "SVT": 17, "HG": 12, "Info": 13,
             "SpSport": 14, "IT": 14, "All": 14, "Esp": 14}
    e = executer_agent("a7sebli score fil 40450 w najem nodkhel ?", Profil(section="sciences_experimentales", notes=notes))
    assert e["reponse"].debug.source == "llm" and e["validation"]["ok"]


def test_purge_retention_horaire():
    from datetime import timedelta

    from tawjih.chat import memoire as M

    mem = M.MemoireRAM()
    e = mem.creer_eleve()
    conv = mem.creer_conversation(e)
    mem.ajouter_tour(conv.id, "eleve", "aslema", None)
    M._derniere_purge = None
    plus_tard = conv.expire_le + timedelta(seconds=1)
    assert M.purger_si_du(mem, plus_tard) == 1 and mem.compter(e) == 1  # l'élève reste, ses conversations partent
    assert M.purger_si_du(mem, plus_tard + timedelta(minutes=5)) == 0  # au plus une purge par heure


def test_plus_de_route_agent_separee(monkeypatch):
    from fastapi.testclient import TestClient

    from tawjih.api.app import app

    assert TestClient(app).post("/api/agent", json={"message": "aslema"}).status_code in (404, 405)  # /api/chat seul


def test_filet_final_remplace_un_texte_non_justifie(monkeypatch):
    """Même un gabarit fautif ne sert jamais un nombre hors dossier : le texte est remplacé, les cartes restent."""
    pytest.importorskip("langgraph")
    from tawjih.agent.graphe import executer_agent
    from tawjih.chat.faits import Profil

    monkeypatch.setattr(R, "gabarit", lambda e, faits: "Ton T est 123.45.")
    notes = {"MG": 15, "A": 12, "F": 13, "Ang": 15, "PH": 12, "M": 14, "SP": 15, "SVT": 17, "HG": 12, "Info": 13,
             "SpSport": 14, "IT": 14, "All": 14, "Esp": 14}
    e = executer_agent("a7sebli score fil 40450 w najem nodkhel ?", Profil(section="sciences_experimentales", notes=notes))
    assert e["validation"]["texte_remplace"] and "123.45" not in e["reponse"].blocs[0].texte
    assert any(b.type == "score" for b in e["reponse"].blocs)


def test_role_des_nombres_verifie():
    """Un nombre du dossier mis à la mauvaise place (le T pris pour un code ou un seuil) fait revenir au gabarit."""
    from tawjih.agent.redaction import roles_respectes

    faits = ["FG = ⟦f1⟧", "T(34701) = ⟦f2⟧", "seuil 2025 (34701) = ⟦f3⟧"]
    assert roles_respectes("Ton score T pour la filière 34701 est ⟦f2⟧ (FG ⟦f1⟧), le seuil 2025 était ⟦f3⟧.", faits)
    assert not roles_respectes("Ton score pour la filière ⟦f2⟧ est calculé selon ton FG ⟦f1⟧.", faits)
    assert not roles_respectes("Le seuil pour ⟦f2⟧ en 2025 est de ⟦f3⟧.", faits)
    assert not roles_respectes("Ton FG est ⟦f2⟧.", faits)


@pytest.mark.parametrize("texte", [
    "T(167.25) = 167.25.",
    "T(160.10) = 167.25.",
    "T(10700.00) = 167.25.",
])
def test_score_ne_remplace_pas_le_code_de_t(texte):
    r = Reponse(blocs=[Texte(texte=texte)])
    assert R.valider(r, FAITS)["motif"] == "code_filiere"


def test_code_de_t_valide_reste_accepte():
    r = Reponse(blocs=[Texte(texte="T(10700) = 167.25.")])
    assert R.valider(r, FAITS)["ok"]


def test_role_code_t_masque_refuse_avant_demasquage():
    faits = ["FG = ⟦f1⟧", "T(34701) = ⟦f2⟧"]
    assert not R.roles_respectes("T(⟦f2⟧) = ⟦f2⟧.", faits)
    assert R.roles_respectes("T(34701) = ⟦f2⟧.", faits)


def test_repli_si_score_sans_code_de_filiere(monkeypatch):
    """Réponse observée en test réel : valeur correcte mais filière remplacée par le score."""
    from tawjih.agent.graphe import executer_agent
    from tawjih.chat.faits import Profil

    monkeypatch.setattr(llm, "dans_api", lambda: True)
    monkeypatch.setattr(llm, "disponible", lambda: True)
    monkeypatch.setattr(llm, "modele", lambda: None)
    monkeypatch.setattr(R, "rediger_llm", lambda m, f: "L score dyalek f 166.00 huwa 166.00.")
    notes = {"MG": 15, "M": 14, "SP": 15, "SVT": 17, "F": 13, "Ang": 15}
    e = executer_agent("a7sebli score fil 34701 w najem nodkhel ?",
                       Profil(section="sciences_experimentales", notes=notes))
    assert e["reponse"].debug.source == "gabarit" and e["validation"]["ok"]
    assert "34701" in e["reponse"].blocs[0].texte
    assert any(b.type == "score" for b in e["reponse"].blocs)
