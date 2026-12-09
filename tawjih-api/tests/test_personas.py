"""Failures observed by role-playing fictitious Tunisian bac students through /api/chat."""
import pytest

from tawjih.chat.memoire import MemoireRAM
from tawjih.chat.service import RequeteChat, tour
from tawjih.moteur import catalogue
from tawjih.nlu import v5
from tawjih.nlu.modele import ProfilConnu


class Etudiant:
    def __init__(self):
        self.mem = MemoireRAM()
        self.last = None

    def dit(self, message):
        req = {'message': message}
        if self.last:
            req.update(eleve_id=self.last.eleve_id, conversation_id=self.last.conversation_id)
        self.last = tour(RequeteChat(**req), self.mem,
                         comprendre=lambda m, h, p: v5.comprendre(m, h, p, avec_llm=False))
        return self.terminer(self.last)

    def terminer(self, r):
        # Ces scénarios de suivi gardent toutes les pistes et villes ; les choix
        # guidés eux-mêmes sont couverts séparément dans test_parcours.py.
        from tawjih.chat.service import RepClarif
        for _ in range(2):
            q = next((b for b in r.blocs if b.type == 'clarif'), None)
            if not q or q.mode not in ('parcours', 'villes'):
                break
            r = tour(RequeteChat(eleve_id=r.eleve_id, conversation_id=r.conversation_id,
                     clarification=RepClarif(bloc_id=q.id, valeur=[])), self.mem)
        self.last = r
        return r


def texte(r):
    return ' '.join(b.texte for b in r.blocs if b.type == 'texte')


@pytest.mark.parametrize('moyenne', [10.5, 11.25, 16.5])
def test_llm_ne_reclasse_pas_une_moyenne_en_score(moyenne, monkeypatch):
    from tawjih import llm

    def faux(systeme, contenu, schema, **kwargs):
        return schema(intention='recommandations', intentions=['recommandations'], section='mathematiques',
                      notes=[{'matiere': 'MG', 'renvoi': 'n1'}], sujets=[], codes=[], ville='Tunis',
                      interets=['tech'], nombre='n1', sens_nombre='score', preferences=[], references=[], ambigu=False, options=[])

    monkeypatch.setattr(llm, 'structure', faux)
    msg = f"Bac maths avec {moyenne}, j'aime programmer, que me conseilles-tu à Tunis ?"
    c = v5._avec_llm(v5._base(msg, [], ProfilConnu()), msg, [], ProfilConnu())
    assert c.nombre is None
    assert c.notes['MG'] == moyenne


@pytest.mark.parametrize('message', [
    'Compare les deux premières.',
    'Compare the first two.',
    'قارن أول زوز',
    'قارن أول اثنين',
    'قارن أول ٢',
])
def test_comparer_exactement_les_deux_premieres_propositions(message):
    e = Etudiant()
    r = e.dit("Je suis bac maths avec 16.5, j'aime programmer, quelles options à Tunis ?")
    choix = next(b.codes for b in r.blocs if b.type == 'recommandations')
    r = e.dit(message)
    assert next(b.codes for b in r.blocs if b.type == 'comparaison') == choix[:2]


def test_moyenne_et_math_non_interverties_en_arabe_et_notes_invalides_signalees():
    e = Etudiant()
    r = e.dit('أنا باك اقتصاد. احسبلي سكور 30311، المعدل 14 والرياضيات 25 والفيزياء 16.')
    assert r.profil.notes == {'MG': 14}
    assert '25' in texte(r) and '0–20' in texte(r)
    assert 'SP' in texte(r)
    r = e.dit('سامحني الرياضيات 15، أما ما عنديش نوتات المواد الكل توة')
    assert r.profil.notes['MG'] == 14 and r.profil.notes['M'] == 15
    assert not any(b.type == 'confirmation' for b in r.blocs)
    assert not any(b.type == 'clarif' and b.mode == 'notes' for b in r.blocs)


def test_comptabilite_est_un_domaine_reconnu_et_pas_du_marketing():
    e = Etudiant()
    r = e.dit('ena bac eco gestion jebt 11.25, n7eb comptabilité w ma najemch neb3ed 3la Sfax. chnowa tans7ni?')
    assert r.profil.notes['MG'] == 11.25
    assert 'comptabilite' in r.profil.sujets_aimes
    r = e.dit('ma n7ebch el marketing, n7eb comptabilité')
    choix = next(b.codes for b in r.blocs if b.type == 'recommandations')
    assert 'marketing' in r.profil.sujets_refuses
    assert all('صفاقس' in catalogue().filieres[k].etablissement for k in choix)
    assert any('محاسب' in catalogue().filieres[k].specialites for k in choix)
    assert 'spécialité' in texte(r) or 'تخصص' in texte(r)


def test_ville_reprise_depuis_le_contexte_apres_un_refus():
    e = Etudiant()
    e.dit('أنا باك آداب بمعدل 13.75، أحب اللغات وأريد الدراسة في سوسة. ما الخيارات المناسبة لي؟')
    r = e.dit('لا أريد الترجمة، أفضل الإنجليزية.')
    choix = next(b.codes for b in r.blocs if b.type == 'recommandations')
    assert choix and all('سوسة' in catalogue().filieres[k].etablissement for k in choix)
    assert 'traduction' in r.profil.sujets_refuses
    r = e.dit('هل هذا التخصص مفتوح لشعبتي؟')
    assert not any(b.type == 'clarif' and b.mode in ('notes','type_nombre','filiere') for b in r.blocs)
    assert set(b.code for b in r.blocs if b.type == 'programme') <= set(choix)


def test_lettres_medecine_explique_la_condition_source_au_lieu_d_un_oui_inconditionnel():
    e = Etudiant()
    r = e.dit('انا باك آداب، نجم ندخل طب؟')
    # The source actually lists آداب(+) with mandatory SVT; do not hardcode rejection.
    assert 'علوم الحياة' in texte(r) and 'شرط' in texte(r)
    assert any(s.docId == 'capacite' for s in r.sources)


def test_bac_info_medecine_aucune_question_inutile_d_etablissement():
    e = Etudiant()
    r = e.dit('ena bac info, najem nod5ol medecine ?')
    assert not any(b.type == 'clarif' and b.mode == 'filiere' for b in r.blocs)
    assert 'aucune' in texte(r) and 'informatique' in texte(r).lower()


def test_correction_score_t_garde_le_sens_quand_l_etiquette_est_plus_loin(monkeypatch):
    from tawjih import llm

    def faux(systeme, contenu, schema, **kwargs):
        return schema(intention='question_admission', intentions=['question_admission'], section=None,
                      notes=[], sujets=[], codes=['30311'], ville=None, interets=[], nombre='n1',
                      sens_nombre='score', preferences=[], references=[], ambigu=False, options=[])

    monkeypatch.setattr(llm, 'structure', faux)
    msg = 'pardon 155 mouch 140, toujours score T lel 30311'
    c = v5._avec_llm(v5._base(msg, [], ProfilConnu()), msg, [], ProfilConnu())
    assert c.nombre == 155 and c.sens_nombre == 'score'


def test_admission_jamais_garantie_sans_redemander_les_notes():
    e = Etudiant()
    e.dit('ena bac info, score T 140 lel 30311, najem nod5ol ?')
    r = e.dit('tadhmenli nod5ol l3am jey?')
    assert 'Ma najjemch' in texte(r) or 'ما نجمش' in texte(r)
    assert not any(b.type == 'clarif' for b in r.blocs)


def test_duree_et_limite_des_modules_sont_explicites():
    e = Etudiant()
    e.dit('ena bac info, n7eb programmation, chnowa tnasa7ni fi Sousse ?')
    r = e.dit('احكيلي على الأولى، شنوة نقرا فيها؟')
    assert '3' in texte(r) and 'المدة' in texte(r)
    assert 'البرنامج الرسمي' in texte(r)


def test_procedure_arabe_ne_renvoie_pas_un_catalogue_stale(monkeypatch):
    from tawjih.agent import outils
    from tawjih.agent.outils import Sortie

    monkeypatch.setattr(outils, 'chercher_documents', lambda e: Sortie(ok=False, erreur='recherche_indisponible:Test'))
    e = Etudiant()
    e.dit('انا باك آداب، نجم ندخل طب؟')
    r = e.dit('وقتاش آخر أجل للتوجيه وكيفاش نسجل؟')
    assert not any(b.type == 'programme' for b in r.blocs)
    assert 'orientation.tn' in texte(r) and ('source' in texte(r) or 'مصدر' in texte(r))


def test_une_demande_de_methode_ne_repete_pas_simplement_le_meme_classement():
    e = Etudiant()
    e.dit('ena bac info, n7eb programmation, chnowa tnasa7ni fi Sousse ?')
    r = e.dit('شنوة تنصحني نعمل توة باش نختار؟')
    assert not any(b.type == 'recommandations' for b in r.blocs)
    assert 'البرنامج الرسمي' in texte(r) and r.suggestions


def test_preference_negative_ne_perd_pas_l_interet_aider():
    c=v5.comprendre('نحب نعاون الناس أما ما نحبش الطب، ونحب نقرا في سوسة',avec_llm=False)
    assert c.intention=='recommandations' and 'aider' in c.interets


def test_preference_arabe_n_est_pas_une_comparaison_inventee():
    c=v5.comprendre('لا أريد الترجمة، أفضل الإنجليزية.',avec_llm=False)
    assert c.intention=='recommandations'
    assert ('traduction','negative') in [(p.sujet,p.polarite) for p in c.preferences]


def test_reponse_par_carte_conserve_les_options_pour_une_demande_de_methode():
    from tawjih.chat.service import RepClarif
    e=Etudiant()
    r=e.dit('ena bac info, chnowa tnasa7ni ?')
    q=next(b for b in r.blocs if b.type=='clarif')
    r=tour(RequeteChat(eleve_id=r.eleve_id,conversation_id=r.conversation_id,
                      clarification=RepClarif(bloc_id=q.id,valeur=['tech'])),e.mem)
    r=e.terminer(r)
    assert r.contexte['montrees']==next(b.codes for b in r.blocs if b.type=='recommandations')


def test_profil_clair_recommandation_ne_depend_pas_du_modele(monkeypatch):
    from tawjih import llm
    monkeypatch.setattr(llm,'disponible',lambda:True)
    def interdit(*args,**kwargs):
        raise AssertionError('profil et demande explicites : appel externe inutile')
    monkeypatch.setattr(llm,'structure',interdit)
    c=v5.comprendre("Bac maths avec 16.5, j'aime programmer, quelles options à Tunis ?",avec_llm=True)
    assert c.section=='mathematiques' and c.notes['MG']==16.5 and c.ville=='Tunis'


@pytest.mark.parametrize('correction', ['pardon 155 mouch 140, toujours score T lel 30311',
                                      'pas 140 mais 155, toujours score T pour 30311'])
def test_correction_score_t_ne_reprend_pas_l_ancien_nombre(correction):
    e=Etudiant()
    e.dit('ena bac info, score T 140 lel 30311, najem nod5ol ?')
    r=e.dit(correction)
    assert any(b.type=='seuils' and b.t==155 and b.code=='30311' for b in r.blocs)


def test_demande_d_alternatives_sante_n_est_pas_une_question_sur_les_cartes_precedentes():
    e=Etudiant()
    e.dit('انا باك آداب، نجم ندخل طب؟')
    r=e.dit('شنية بدائل في الصحة مفتوحة للآداب؟')
    assert r.debug.intention=='recommandations'
    assert not any(b.type=='programme' for b in r.blocs)


def test_preference_ne_cree_pas_de_sous_demande_de_comparaison():
    c=v5.comprendre('لا أريد الترجمة، أفضل الإنجليزية.',avec_llm=False)
    assert c.intentions==['recommandations']


def test_reponses_d_interets_et_methode_ne_font_pas_d_appel_distant(monkeypatch):
    from tawjih import llm
    e=Etudiant()
    r=e.dit('ena bac info, score 175 chnowa tnasa7ni ?')
    r=e.dit('FG')
    monkeypatch.setattr(llm,'disponible',lambda:True)
    def interdit(*args,**kwargs):
        raise AssertionError('aucun appel externe nécessaire pour ces réponses explicites')
    monkeypatch.setattr(llm,'structure',interdit)
    r=tour(RequeteChat(message='نحب البرمجة وما نجمش نخرج من سوسة',eleve_id=r.eleve_id,
                      conversation_id=r.conversation_id),e.mem)
    r=e.terminer(r)
    assert any(b.type=='recommandations' for b in r.blocs)
    r=tour(RequeteChat(message='شنوة تنصحني نعمل توة باش نختار؟',eleve_id=r.eleve_id,
                      conversation_id=r.conversation_id),e.mem)
    assert r.suggestions and 'البرنامج الرسمي' in texte(r)


def test_calcul_notes_explicites_est_local_et_valide_avant_enregistrement(monkeypatch):
    from tawjih import llm
    monkeypatch.setattr(llm,'disponible',lambda:True)
    def interdit(*args,**kwargs):
        raise AssertionError('les nombres explicites n’ont pas besoin d’un modèle distant')
    monkeypatch.setattr(llm,'structure',interdit)
    r=tour(RequeteChat(message='أنا باك اقتصاد. احسبلي سكور 30311، المعدل 14 والرياضيات 25 والفيزياء 16.'),MemoireRAM())
    assert r.profil.notes=={'MG':14}
    assert '25' in texte(r) and '0–20' in texte(r)
