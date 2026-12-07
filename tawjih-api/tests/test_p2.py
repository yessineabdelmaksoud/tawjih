"""P2 : conversation côté serveur, mémoire de faits, effacement complet, rien d'émotionnel stocké."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from tawjih.api.app import app
from tawjih.chat import faits as F
from tawjih.chat.memoire import SCHEMA, MemoireRAM, fixer_memoire

client = TestClient(app)


def _pg():
    try:
        from tawjih.chat.memoire import MemoirePG

        return MemoirePG()
    except Exception:  # base absente : les tests PG sont sautés
        return None


MEMOIRES = ["ram", "pg"]


@pytest.fixture(params=MEMOIRES)
def mem(request):
    m = MemoireRAM() if request.param == "ram" else _pg()
    if m is None:
        pytest.skip("PostgreSQL local indisponible")
    fixer_memoire(m)
    yield m
    fixer_memoire(None)


def envoyer(**k):
    r = client.post("/api/chat", json=k)
    assert r.status_code == 200, r.text
    return r.json()


def test_tour_simple_et_profil(mem):
    j = envoyer(message="a7sebli score fil pharma, ena sc exp")
    assert j["profil"]["section"] == "sciences_experimentales"
    assert [b["type"] for b in j["blocs"]][-1] == "clarif"
    p = client.get(f"/api/eleves/{j['eleve_id']}/profil").json()
    assert {f["cle"]: f["statut"] for f in p["faits"]}["section"] == "confirme"


def test_reprise_apres_clarification(mem):
    j = envoyer(message="a7sebli score fil pharma, ena sc exp")
    clarif = next(b for b in j["blocs"] if b["type"] == "clarif")
    assert clarif["mode"] == "notes"
    notes = {"MG": 14, "A": 12, "F": 12, "Ang": 15, "PH": 11, "M": 13, "SP": 15, "SVT": 16}
    j2 = envoyer(eleve_id=j["eleve_id"], conversation_id=j["conversation_id"],
                 clarification={"bloc_id": clarif["id"], "valeur": notes})
    assert any(b["type"] == "score" for b in j2["blocs"])
    assert j2["profil"]["notes"]["SVT"] == 16


def test_contradiction_demande_confirmation_et_garde_l_ancien(mem):
    j = envoyer(message="ena bac math")
    e, c = j["eleve_id"], j["conversation_id"]
    j2 = envoyer(eleve_id=e, conversation_id=c, message="ena sc exp")
    demande = next(b for b in j2["blocs"] if b["type"] == "confirmation")
    assert demande["ancienne"] and demande["nouvelle"]
    assert j2["profil"]["section"] == "mathematiques"  # rien ne change avant la confirmation
    j3 = envoyer(eleve_id=e, conversation_id=c, confirmation={"fait_id": demande["fait_id"], "accepte": True})
    assert j3["profil"]["section"] == "sciences_experimentales"
    hist = client.get(f"/api/eleves/{e}/profil", params={"historique": True}).json()["faits"]
    sections = [f for f in hist if f["cle"] == "section"]
    assert len(sections) == 2 and sections[0]["remplace_par"] == sections[1]["id"]  # l'ancien est gardé, marqué


def test_contradiction_refusee(mem):
    j = envoyer(message="ena bac math")
    e, c = j["eleve_id"], j["conversation_id"]
    j2 = envoyer(eleve_id=e, conversation_id=c, message="ena sc exp")
    demande = next(b for b in j2["blocs"] if b["type"] == "confirmation")
    j3 = envoyer(eleve_id=e, conversation_id=c, confirmation={"fait_id": demande["fait_id"], "accepte": False})
    assert j3["profil"]["section"] == "mathematiques"


def test_correction_par_l_eleve(mem):
    j = envoyer(message="ena bac math")
    r = client.put(f"/api/eleves/{j['eleve_id']}/faits", json={"cle": "section", "valeur": "economie_gestion"})
    assert r.status_code == 200 and r.json()["profil"]["section"] == "economie_gestion"
    assert client.put(f"/api/eleves/{j['eleve_id']}/faits", json={"cle": "humeur", "valeur": "triste"}).status_code == 422


def test_effacement_complet(mem):
    j = envoyer(message="ena bac math, n7eb informatique")
    e, c = j["eleve_id"], j["conversation_id"]
    envoyer(eleve_id=e, conversation_id=c, message="ena sc exp")
    assert mem.compter(e) > 0
    r = client.delete(f"/api/eleves/{e}").json()
    assert r["efface"] and sum(r["lignes"].values()) > 0
    assert mem.compter(e) == 0
    assert not mem.eleve_existe(e) and mem.conversation(c) is None
    assert client.get(f"/api/eleves/{e}/profil").status_code == 404


def test_tour_de_detresse_ne_garde_rien(mem):
    j = envoyer(message="ma 3adech nheb na3ych, kol chay ta7")
    assert any(b["type"] == "soutien" for b in j["blocs"])
    tours = mem.tours(j["conversation_id"], n=20)
    assert tours and all("na3ych" not in t.texte for t in tours)
    assert all(t.intention != "detresse" for t in tours)
    assert F.profil(mem.faits(j["eleve_id"])).section is None


def test_aucun_champ_emotionnel_dans_le_schema():
    colonnes = " ".join(re.findall(r"^\s+(\w+)\s", SCHEMA, flags=re.M)).lower()
    for mot in ("emotion", "humeur", "stress", "detresse", "sentiment", "mood", "anxi"):
        assert mot not in colonnes
    for cle in ("humeur", "emotion:triste", "detresse", "stress"):
        assert not F.cle_valide(cle, True)


def test_purge_retention():
    from datetime import timedelta

    from tawjih.chat.memoire import _maintenant

    m = MemoireRAM()
    e = m.creer_eleve()
    c = m.creer_conversation(e)
    m.ajouter_tour(c.id, "eleve", "salam", "salutation")
    assert m.purger(_maintenant() + timedelta(days=365)) >= 1
    assert m.conversation(c.id) is None


def test_sans_logique_metier_dans_le_front():
    """Le front n'a plus de NLU ni de construction de réponse : il appelle /api/chat."""
    from pathlib import Path

    racine = Path(__file__).resolve().parents[2] / "tawjih" / "src"
    if not racine.exists():
        pytest.skip("front absent")
    for nom in ("services/assistant.ts", "data/logique.ts"):
        assert not (racine / nom).exists(), f"{nom} doit être supprimé (logique côté serveur)"
