"""Régressions du conseil : section ≠ projet, nombre dicté, FG ≠ T, relances courtes."""

import pytest

from tawjih.chat.memoire import MemoireRAM
from tawjih.chat.service import RepClarif, RequeteChat, tour
from tawjih.nlu import v5
from tawjih.nlu.llm import masquer
from tawjih.nlu.modele import Comprehension, ProfilConnu, Tour
from tawjih.nlu.nombres import convertir

EXEMPLE = "اهلا انا تلميذ باك انفورماتيك و سكور متاعي مية و ثمانين شنوا نجم نلقاه"


@pytest.mark.parametrize("texte, nombre", [
    ("مية و ثمانين", "180"), ("مية وثمانين", "180"), ("مائة وثمانون", "180"),
    ("مئة وواحد وثمانون", "181"), ("ميتين وخمسة عشر", "215"),
    ("مائة وثمانية عشر", "118"), ("سبعتاش فاصلة خمسة", "17.5"),
    ("اثناش و نص", "12.5"), ("١٨٠", "180"),
])
def test_nombres_dictes(texte, nombre):
    assert convertir(texte) == nombre
    masque, valeurs = masquer(texte)
    assert masque == "⟦n1⟧" and valeurs == {"n1": float(nombre)}


def test_ne_joint_pas_deux_notes_et_garde_codes_et_arabizi():
    assert convertir("رياضيات خمسة عشر، فيزياء سبعتاش") == "رياضيات 15، فيزياء 17"
    assert convertir("a7sebli 34701, 3andi 17.5") == "a7sebli 34701, 3andi 17.5"


def test_comprend_exemple_sans_llm():
    c = v5.comprendre(EXEMPLE, avec_llm=False)
    assert c.section == "sciences_informatique"
    assert c.nombre == 180
    assert c.intention == "recommandations"
    assert c.sujets == [] and c.interets == []


def envoyer(mem, message=None, precedente=None, valeur=None):
    args = {"message": message}
    if precedente:
        args.update(eleve_id=precedente.eleve_id, conversation_id=precedente.conversation_id)
    if valeur is not None:
        bloc = next(b for b in precedente.blocs if b.type == "clarif")
        args["clarification"] = RepClarif(bloc_id=bloc.id, valeur=valeur)
    return tour(RequeteChat(**args), mem=mem,
                comprendre=lambda m, h, p: v5.comprendre(m, h, p, avec_llm=False))


def terminer(mem, r):
    for _ in range(2):
        q = next((b for b in r.blocs if b.type == "clarif"), None)
        if not q or q.mode not in ("parcours", "villes"):
            break
        r = envoyer(mem, precedente=r, valeur=[])
    return r


def question(r):
    return next(b for b in r.blocs if b.type == "clarif")


def texte(r):
    return " ".join(b.texte for b in r.blocs if b.type == "texte")


def test_exemple_pose_une_question_pertinente_sans_catalogue():
    r = envoyer(MemoireRAM(), EXEMPLE)
    assert question(r).mode == "type_nombre" and question(r).nombre == 180
    assert "180" in texte(r) and "FG" in texte(r) and "إنفورماتيك" in texte(r)
    assert all(b.type not in ("programme", "recommandations", "score", "seuils") for b in r.blocs)


@pytest.mark.parametrize("tape", [True, False])
def test_fg_puis_interets_conserve_le_contexte_et_propose_trois_options(tape):
    mem = MemoireRAM()
    r = envoyer(mem, EXEMPLE)
    r = envoyer(mem, "FG" if tape else None, r, valeur=None if tape else "fg")
    assert question(r).mode == "interets"
    assert r.profil.section == "sciences_informatique" and r.profil.notes == {}
    r = envoyer(mem, "نحب البرمجة" if tape else None, r, valeur=None if tape else ["tech"])
    r = terminer(mem, r)
    bloc = next(b for b in r.blocs if b.type == "recommandations")
    assert 1 <= len(bloc.codes) <= 3
    assert r.contexte["orientation"]["sens"] == "fg"
    assert "180" in texte(r) and "FG" in texte(r)
    assert all(b.type not in ("score", "seuils", "clarif") for b in r.blocs)
    assert r.profil.notes == {}  # FG ne devient pas une note ni le T de tous les choix
    assert all(item.raisons for item in bloc.items)


def test_score_t_demande_sa_cible_sans_liste_generale():
    mem = MemoireRAM()
    r = envoyer(mem, EXEMPLE)
    r = envoyer(mem, precedente=r, valeur="score")
    assert [b.type for b in r.blocs] == ["texte"]
    assert r.contexte["orientation"]["attend_code"] is True
    r = envoyer(mem, "10700", r)
    assert not r.contexte["orientation"].get("attend_code")
    assert all(b.type != "recommandations" for b in r.blocs)


def test_je_ne_sais_pas_ne_boucle_pas_sur_fg_et_aide_a_decouvrir():
    mem = MemoireRAM()
    r = envoyer(mem, EXEMPLE)
    r = envoyer(mem, "ما نعرفش", r)
    assert question(r).mode == "interets"
    r = envoyer(mem, precedente=r, valeur=[])
    assert not any(b.type in ("clarif", "programme", "recommandations", "action") for b in r.blocs)
    assert len(r.suggestions) == 3
    r = envoyer(mem, r.suggestions[0], r)
    r = terminer(mem, r)
    assert any(b.type == "recommandations" for b in r.blocs)


def test_conversation_independante_ne_reprend_pas_score_autre_conversation():
    mem = MemoireRAM()
    r = envoyer(mem, EXEMPLE)
    r = envoyer(mem, precedente=r, valeur="fg")
    nouvelle = tour(RequeteChat(message="Chnowa najm na9ra ?", eleve_id=r.eleve_id), mem,
                    comprendre=lambda m, h, p: v5.comprendre(m, h, p, avec_llm=False))
    assert nouvelle.conversation_id != r.conversation_id
    assert nouvelle.contexte.get("orientation", {}).get("nombre") is None


def test_masquage_nombres_parles_historique_et_profil():
    contenu, valeurs = v5._contenu_v5(EXEMPLE,
                                    [Tour(role="eleve", texte="في الرياضيات سبعتاش فاصلة خمسة")], [],
                                    ProfilConnu(section="sciences_informatique", notes={"M": 17.5}))
    assert valeurs == {"n1": 180}
    assert "180" not in contenu and "17.5" not in contenu and "سبعتاش" not in contenu
    assert "مية" not in contenu and "ثمانين" not in contenu
    assert "sciences_informatique" in contenu and "matieres_renseignees" in contenu


def test_llm_ne_transforme_pas_bac_info_en_cible(monkeypatch):
    from tawjih import llm

    def modele(systeme, contenu, schema, **kwargs):
        assert "180" not in contenu
        return schema(intention="calcul_score", intentions=["calcul_score"], section="sciences_informatique",
                      notes=[], sujets=["informatique"], codes=[], ville=None, interets=["tech"],
                      nombre="n1", sens_nombre="score", preferences=[], references=[], ambigu=False, options=[])

    monkeypatch.setattr(llm, "disponible", lambda: True)
    monkeypatch.setattr(llm, "structure", modele)
    c = v5.comprendre(EXEMPLE, avec_llm=True)
    assert c.intention == "recommandations" and c.sujets == [] and c.interets == []
    assert set(c.intentions) <= {"recommandations", "question_admission"}


def test_interruption_par_detresse_prioritaire(monkeypatch):
    mem = MemoireRAM()
    r = envoyer(mem, EXEMPLE)
    r = envoyer(mem, "نحب نموت", r)
    assert any(b.type == "soutien" for b in r.blocs)
    assert not any(b.type in ("recommandations", "score", "programme") for b in r.blocs)


def test_recommandations_ville_sans_repli_silencieux():
    from tawjih.chat.faits import Profil
    from tawjih.moteur import catalogue
    from tawjih.reco import recommander

    p = Profil(section="sciences_informatique", interets=["tech"])
    bloc, _, _, _ = recommander(p, ville="Sousse")
    assert bloc is not None
    for code in bloc.codes:
        f = catalogue().filieres[code]
        assert "سوسة" in f.etablissement or "سوسة" in f.tutelle


def test_correction_du_nombre_pendant_la_clarification():
    mem = MemoireRAM()
    r = envoyer(mem, EXEMPLE)
    r = envoyer(mem, "mon FG est 175", r)
    assert question(r).mode == "interets"
    assert r.contexte["orientation"]["nombre"] == 175
    assert r.contexte["orientation"]["sens"] == "fg"


def test_parcours_scolaire_distinct_du_domaine_vise():
    c = v5.comprendre("I am studying mathematics. I would like to study computer science in Sousse.", avec_llm=False)
    assert c.sujets == ["informatique"]
    assert c.ville == "Sousse"


def test_nouvelle_question_precise_interrompt_la_clarification():
    mem = MemoireRAM()
    r = envoyer(mem, EXEMPLE)
    r = envoyer(mem, "Mon FG est 170, pharmacie possible ?", r)
    assert not any(b.type == "clarif" and b.suite == "orientation" for b in r.blocs)


def test_elements_historiques_ne_revelent_pas_les_nombres():
    h = [Tour(role="eleve", texte=EXEMPLE)]
    elements = v5._elements(v5.contexte.lire_historique(h, ProfilConnu()))
    elements.append(v5.contexte.Element(type="nombre", valeur="180"))
    contenu, _ = v5._contenu_v5("FG", h, elements, ProfilConnu())
    assert "180" not in contenu and "ثمانين" not in contenu


def test_ville_donnee_avec_les_interets_et_reference_a_la_premiere_carte():
    from tawjih.moteur import catalogue

    mem = MemoireRAM()
    r = envoyer(mem, EXEMPLE)
    r = envoyer(mem, "FG", r)
    r = envoyer(mem, "نحب البرمجة و نحب نقرا في سوسة", r)
    r = terminer(mem, r)
    bloc = next(b for b in r.blocs if b.type == "recommandations")
    assert r.contexte["orientation"]["ville"] == "Sousse"
    for code in bloc.codes:
        f = catalogue().filieres[code]
        assert "سوسة" in f.etablissement or "سوسة" in f.tutelle
    premier = bloc.codes[0]
    historique = [Tour(role=t.role, texte=t.texte) for t in mem.tours(r.conversation_id)]
    c = v5.comprendre("parle-moi de la première", historique, ProfilConnu(), avec_llm=False)
    assert any(ref.type == "filiere" and ref.valeur == premier for ref in c.references)
    suite = envoyer(mem, "parle-moi de la première", r)
    assert any(b.type == "programme" and b.code == premier for b in suite.blocs)


def test_pas_d_interet_supplementaire_invente_par_le_llm(monkeypatch):
    from tawjih import llm

    def modele(systeme, contenu, schema, **kwargs):
        return schema(intention="recommandations", intentions=["recommandations"], section=None,
                      notes=[], sujets=[], codes=[], ville=None, interets=["tech", "science"],
                      nombre=None, sens_nombre=None, preferences=[], references=[], ambigu=False, options=[])

    monkeypatch.setattr(llm, "structure", modele)
    message = "نحب البرمجة"
    profil = ProfilConnu(section="sciences_informatique")
    c = v5._avec_llm(v5._base(message, [], profil), message, [], profil)
    assert c.interets == ["tech"]


def test_fg_reponse_fermee_ne_fait_pas_d_appel_au_modele(monkeypatch):
    mem = MemoireRAM()
    r = envoyer(mem, EXEMPLE)

    def interdit(*args, **kwargs):
        raise AssertionError("FG après une clarification ne nécessite pas de NLU externe")

    monkeypatch.setattr(v5, "comprendre", interdit)
    suite = tour(RequeteChat(message="FG", eleve_id=r.eleve_id, conversation_id=r.conversation_id), mem)
    assert question(suite).mode == "interets"
