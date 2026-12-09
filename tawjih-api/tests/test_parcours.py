"""Guidance UX: choices really constrain the shortlist, without inventing admission."""
import pytest

from tawjih.chat.memoire import MemoireRAM
from tawjih.chat.service import RepClarif, RequeteChat, tour
from tawjih.chat import parcours
from tawjih.chat.faits import Profil
from tawjih.moteur import catalogue, libelles
from tawjih.nlu import v5
from tawjih.nlu.modele import Comprehension


class Eleve:
    def __init__(self):
        self.mem, self.r = MemoireRAM(), None

    def envoyer(self, message=None, choix=None, local=True):
        req = {'message': message}
        if self.r:
            req.update(eleve_id=self.r.eleve_id, conversation_id=self.r.conversation_id)
        if choix is not None:
            req['clarification'] = RepClarif(bloc_id=question(self.r).id, valeur=choix)
        comprendre = (lambda m, h, p: v5.comprendre(m, h, p, avec_llm=False)) if local else None
        self.r = tour(RequeteChat(**req), self.mem, comprendre=comprendre)
        return self.r


def question(r):
    return next(b for b in r.blocs if b.type == 'clarif')


def reco(r):
    return next(b for b in r.blocs if b.type == 'recommandations')


def pret():
    e = Eleve()
    e.envoyer('أنا باك انفورماتيك نحب البرمجة، شنوا تنصحني؟')
    assert question(e.r).mode == 'parcours'
    return e


def test_parcours_puis_villes_puis_institutions_distinctes():
    e = pret()
    q = question(e.r)
    assert q.options and q.titre and q.etape
    assert not any(b.type == 'recommandations' for b in e.r.blocs)
    choisi = q.options[0].valeur
    e.envoyer(choix=[choisi])
    assert question(e.r).mode == 'villes'
    e.envoyer(choix=['Sousse', 'Monastir'])
    codes = reco(e.r).codes
    fs = [catalogue().filieres[c] for c in codes]
    assert fs and len({f.etablissement for f in fs}) == len(fs)
    assert all(parcours.identifiant(libelles.intitule(f.nom)) == choisi for f in fs)
    assert all(any(parcours.dans_ville(f,v) for v in ['Sousse','Monastir']) for f in fs)
    assert all('sciences_informatique' in f.offres for f in fs)
    assert all(item.raisons for item in reco(e.r).items)


def test_ville_deja_donnee_pas_redemandee():
    e = Eleve()
    e.envoyer("Bac maths, j'aime programmer, quelles options à Sousse ?")
    assert question(e.r).mode == 'parcours'
    e.envoyer(choix=[])
    assert reco(e.r).codes
    assert not any(b.type == 'clarif' for b in e.r.blocs)
    assert e.r.contexte['orientation']['villes'] == ['Sousse']


@pytest.mark.parametrize('message', ['Sousse ou Monastir', 'نحب سوسة والمنستير', 'Sousse and Monastir'])
def test_villes_multiples_tapees(message):
    e = pret()
    e.envoyer(choix=[])
    e.envoyer(message)
    assert e.r.contexte['orientation']['villes'] == ['Sousse','Monastir']
    assert all(any(parcours.dans_ville(catalogue().filieres[c],v) for v in ['Sousse','Monastir']) for c in reco(e.r).codes)


def test_choix_libres_locaux_sans_dependre_du_llm(monkeypatch):
    e = pret()
    from tawjih import llm
    monkeypatch.setattr(llm, 'disponible', lambda: True)
    monkeypatch.setattr(llm, 'structure', lambda *a, **k: pytest.fail('Réponse guidée explicite : pas de modèle'))
    e.envoyer('la première', local=False)
    assert question(e.r).mode == 'villes'
    e.envoyer('Sousse ou Monastir', local=False)
    assert reco(e.r).codes
    e.envoyer('Changer les villes', local=False)
    assert question(e.r).mode == 'villes'


def test_aucun_repli_silencieux_et_modification_des_villes():
    e = pret()
    q=question(e.r)
    data=next(o.valeur for o in q.options if 'البيانات' in o.label)
    e.envoyer(choix=[data])
    options = question(e.r).options
    sans = next(o.valeur for o in options if o.description.startswith('0 '))
    avec = next(o.valeur for o in options if not o.description.startswith('0 '))
    e.envoyer(choix=[sans])
    assert not any(b.type == 'recommandations' for b in e.r.blocs)
    assert e.r.suggestions
    e.envoyer('Changer les villes')
    assert question(e.r).mode == 'villes'
    e.envoyer(choix=[avec])
    assert reco(e.r).codes


def test_choix_falsifie_ne_fait_pas_sauter_les_etapes():
    e = pret()
    r = e.envoyer(choix=['programme-invente'])
    assert question(r).mode == 'parcours'
    assert not r.contexte['orientation'].get('parcours_confirmes')


def test_fg_annonce_aucune_comparaison_globale_aux_seuils():
    e = Eleve()
    e.envoyer('انا باك انفورماتيك، FG 180، نحب البرمجة في سوسة شنوا تنصحني؟')
    if question(e.r).mode == 'type_nombre':
        e.envoyer(choix='fg')
    e.envoyer(choix=[])
    assert reco(e.r).codes
    assert e.r.profil.notes == {}
    assert not any(b.type in ('score','seuils') for b in e.r.blocs)
    assert 'FG' in ' '.join(b.texte for b in e.r.blocs if b.type == 'texte')


def test_programmation_ne_devient_pas_mecanique_ou_physique():
    e = pret()
    options = question(e.r).options
    titres = {parcours.identifiant(libelles.intitule(f.nom)): f.nom for f in catalogue().filieres.values()}
    assert all('اعلاميه' in parcours.normaliser(titres[o.valeur]) for o in options)


def test_changement_d_interets_invalide_le_parcours():
    etat = {'sujets_focus':['informatique'], 'parcours':['ancien'], 'parcours_confirmes':True,
            'interets':['tech'], 'interets_requis':['sante']}
    parcours.actualiser(etat, Comprehension(intention='recommandations', interets=['creativite']), 'نحب التصميم')
    assert not etat.get('parcours_confirmes') and 'parcours' not in etat and 'interets_requis' not in etat


def test_classement_priorise_seuils_atteints_sans_masquer_les_autres():
    notes = dict.fromkeys(['MG','M','SP','F','Ang','A','PH','HG','Algo','STI','Info','EP'], 12)
    p = Profil(section='sciences_informatique', notes=notes, interets=['tech'])
    etat = {'sujets_focus':['informatique'], 'villes_confirmees':True}
    items = parcours.candidats(p, etat)
    assert any((i.faisabilite['annees_au_dessus'] or 0) > 0 for i in items)
    assert any(i.faisabilite['annees_au_dessus'] == 0 for i in items)
    bloc = parcours.shortlist(p, etat)
    premier = next(i for i in items if i.code == bloc.codes[0])
    assert premier.faisabilite['annees_au_dessus'] > 0


def test_question_precise_interrompt_les_choix():
    e = pret()
    e.envoyer('Parle-moi de la filière 30311')
    assert not any(b.type == 'clarif' and b.mode in ('villes','parcours') for b in e.r.blocs)


def test_tunis_est_le_lieu_et_pas_toute_l_universite():
    fs = list(catalogue().filieres.values())
    exemples = [f for f in fs if 'تونس' in f.tutelle and f.gouvernorat and parcours.normaliser(f.gouvernorat) not in ('تونس','tunis')]
    assert exemples and not any(parcours.dans_ville(f,'Tunis') for f in exemples)



def test_question_sur_les_parcours_repond_avant_de_reposer_le_choix(monkeypatch):
    from tawjih import llm
    e = pret()
    monkeypatch.setattr(llm, 'disponible', lambda: True)
    monkeypatch.setattr(llm, 'structure', lambda *a, **k: pytest.fail('Catalogue suffisant'))
    r = e.envoyer('Explique la différence entre ces parcours', local=False)
    assert question(r).mode == 'parcours'
    assert len([b for b in r.blocs if b.type == 'texte']) >= 3
    assert not any(b.type == 'recommandations' for b in r.blocs)


def test_refus_d_un_parcours_n_est_pas_une_selection_positive():
    e = pret()
    assert parcours.lire_choix('pas la première', question(e.r).model_dump()) is None


def test_tunis_comme_reponse_arabe_a_la_question_de_ville():
    e = pret()
    e.envoyer(choix=[])
    e.envoyer('تونس')
    assert e.r.contexte['orientation']['villes'] == ['Tunis']
    assert reco(e.r).codes


def test_ville_rejetee_pas_dans_les_choix():
    e = pret()
    e.envoyer(choix=[])
    e.envoyer('pas Tunis, plutôt Sousse')
    assert e.r.contexte['orientation']['villes'] == ['Sousse']
    assert all(parcours.dans_ville(catalogue().filieres[c], 'Sousse') for c in reco(e.r).codes)



@pytest.mark.parametrize('message,profil', [
    ("ena bac eco gestion jebt 11.25, n7eb comptabilité fi Sfax. chnowa tnasa7ni?", None),
    ('أحب اللغات وأريد الدراسة في سوسة', 'lettres'),
])
def test_preferences_claires_ne_deviennent_pas_une_recherche_institution_llm(message,profil,monkeypatch):
    from tawjih import llm
    from tawjih.nlu.modele import ProfilConnu
    monkeypatch.setattr(llm, 'disponible', lambda: True)
    monkeypatch.setattr(llm, 'structure', lambda *a, **k: pytest.fail('Préférence explicite : pas de modèle'))
    c = v5.comprendre(message, profil=ProfilConnu(section=profil), avec_llm=True)
    assert c.intention == 'recommandations'



@pytest.mark.parametrize('message', [
    'وقتاش آخر أجل التسجيل في سوسة؟',
    'Parle-moi de médecine à Sfax.',
])
@pytest.mark.parametrize('etape', ['parcours','villes'])
def test_question_precise_avec_ville_ne_relance_pas_orientation(message,etape,monkeypatch):
    from tawjih.agent import outils
    from tawjih.agent.outils import Sortie
    monkeypatch.setattr(outils, 'chercher_documents', lambda e: Sortie(ok=False, erreur='recherche_indisponible:Test'))
    e = pret()
    if etape == 'villes':
        e.envoyer(choix=[])
    e.envoyer(message)
    assert not e.r.contexte['orientation'].get('villes_confirmees')
    assert not any(b.type == 'clarif' and b.mode in ('parcours','villes') for b in e.r.blocs)
    assert not any(b.type == 'recommandations' for b in e.r.blocs)


@pytest.mark.parametrize('langue', ['ar','fr','en'])
def test_intitule_specifique_tape_ne_selectionne_pas_aussi_la_famille_generale(langue):
    p = Profil(section='sciences_informatique', interets=['tech'])
    options = parcours.choix_parcours(p, {'langue':langue,'sujets_focus':['informatique']})
    cle = parcours.identifiant('الإجازة في علوم الإعلامية: البيانات الضخمة وتحليل البيانات')
    choisi = next(o for o in options if o.valeur == cle)
    attente = {'suite':'orientation','mode':'parcours','options':[o.model_dump() for o in options]}
    assert parcours.lire_choix(choisi.label, attente) == [cle]



@pytest.mark.parametrize('message', ['je ne sais pas','ما نعرفش',"I don't know"])
def test_indecision_sur_les_parcours_permet_de_continuer(message):
    e = pret()
    e.envoyer(message)
    assert question(e.r).mode == 'villes'


def test_toutes_les_villes_sauf_une_respecte_l_exclusion():
    e = pret()
    e.envoyer(choix=[])
    e.envoyer('Toutes les villes sauf Tunis')
    assert 'Tunis' not in e.r.contexte['orientation']['villes']
    assert all(not parcours.dans_ville(catalogue().filieres[c], 'Tunis') for c in reco(e.r).codes)
