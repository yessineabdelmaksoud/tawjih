"""Réponses de suivi à partir du catalogue, avant de demander un score inutile.

Ces réponses ne déduisent ni admission, ni programme de cours, ni calendrier :
elles utilisent les conditions et durées publiées, ou expliquent l'information manquante.
"""
from __future__ import annotations

import re

from tawjih.moteur import catalogue, libelles
from tawjih.nlu import Comprehension
from tawjih.nlu.texte import normaliser

from .blocs import Clarif, Debug, Programme, Reponse, Texte
from .conseil import _texte, guider, langue
from .faits import Profil
from .gabarits import source_filiere


def _langue(message, contexte):
    return {"langue": langue(message) if len(message.split()) > 2 else
            (contexte.get("orientation") or {}).get("langue", langue(message))}


def directe(message: str, c: Comprehension, profil: Profil, contexte: dict, attente: dict | None) -> Reponse | None:
    if c.intention == "detresse" or c.alerte_detresse:
        return None
    t, style = normaliser(message), _langue(message, contexte)
    from .parcours import demande_details

    if demande_details(message, attente):
        options = attente.get("options") or []
        intro = _texte(style,
            "ما فماش مسار أحسن للناس الكل؛ نختاروا حسب شنوّة يشدّك. هاذم أمثلة اختصاصات يذكرها الدليل، وتتبدّل حسب المؤسسة. المواد المفصّلة يلزم نثبتوها في البرنامج الرسمي قبل القرار.",
            "Il n’y a pas de meilleur parcours pour tout le monde. Voici les spécialités mentionnées dans le guide pour les pistes proposées ; elles varient selon l’établissement. Il faudra vérifier les modules et conditions de choix du parcours dans le programme officiel.",
            "There is no single best path for everyone. Here are the catalogue specialisations for the suggested paths; they vary by institution. Check the official curriculum and specialisation selection rules before deciding.",
            "Ma famech parcours a7sen lel nes el kol. Hedhom spécialités fil guide selon l’établissement. Les modules w chourout choix du parcours lezem nthabtouhom fil programme officiel.")
        lignes = [o["label"] + " — " + o.get("description", "") for o in options[:3]]
        return Reponse(blocs=[Texte(texte=intro), *[Texte(texte=l) for l in lignes],
            Clarif(**{k:v for k,v in attente.items() if k not in ("message", "historique")})],
            debug=Debug(intention="recommandations", source="regles"))
    if contexte.get("montrees") and re.search(r"شنو.*نعمل.*نختار|comment (?:faire pour )?choisir|how (?:do i |to )?choose", t):
        codes = contexte["montrees"][:2]
        return Reponse(blocs=[Texte(texte=_texte(style,
            "ابدأ بمقارنة زوز اختيارات من اللي شفناهم: شوف البرنامج الرسمي والمواد، مكان القراية، وشروط الترشّح. بعد، كي تكون عندك النوتات المطلوبة، نحسبوا T متاع كل اختيار ونقارنوه بالعتبات السابقة. أنهي زوز تحب نقارنوهم؟",
            "Commence par comparer deux pistes : le programme officiel et les matières, le lieu d’études et les conditions de candidature. Ensuite, avec tes notes, on calculera le T de chacune pour le comparer aux seuils passés. Quelles deux options veux-tu comparer ?",
            "Start by comparing two options: their official curriculum, study location and application conditions. Once you have your grades, we can calculate each T score and compare past thresholds. Which two options would you like to compare?",
            "Ebda b zouz choix: thabbet programme officiel w matieres, blasa w chourout ettarach7. Ba3d b notes-ek na7sbou T mta3 kol wa7da w nqarnou bel seuils. Anhi zouz t7eb nqarnouhom ?"))],
            suggestions=["Compare " + " w ".join(codes)] if len(codes) == 2 else [],
            debug=Debug(intention="recommandations", source="regles"))
    if re.search(r"tadh?men|tdhamen|garanti|guarantee|تضمن|تضمنلي", t):
        return Reponse(blocs=[Texte(texte=_texte(style,
            "ما نجمش نضمنلك القبول. نجم نقارن score T متاع الشعبة بعتبات السنوات اللي فاتت، أما عتبة العام الجاي تتبدّل حسب طاقة الاستيعاب والمترشحين. تحب نراجعوا المقارنة للشعبة اللي اخترتها؟",
            "Je ne peux pas garantir l’admission. On peut comparer ton score T aux seuils passés, mais le prochain seuil dépendra des places et des candidats. Veux-tu revoir la comparaison pour la formation choisie ?",
            "I cannot guarantee admission. We can compare your programme T score with past thresholds, but the next threshold depends on places and applicants. Would you like to review that comparison?",
            "Ma najjemch nadhmen l’admission. Najmou nqarnou T bel seuils elli fetou, ama seuil el 3am ejjey yetbaddel selon places w candidats. T7eb nraj3ou el comparaison ?"))],
            debug=Debug(intention="question_admission", source="regles"))
    if attente and attente.get("mode") == "notes" and re.search(
            r"(?:ما عنديش|ماعنديش|ma ?3andich).{0,50}(?:نوتات|notes)|pas.{0,20}(?:mes |les )?notes|don.t have.{0,20}grades", t):
        etat = contexte.setdefault("orientation", {})
        etat["langue"] = style["langue"]
        if contexte.get("ville"):
            etat["ville"] = contexte["ville"]
        r = guider(profil, etat)
        r.blocs.insert(0, Texte(texte=_texte(style,
            "موش مشكل، نخليو حساب السكور لوقت تكون عندك النوتات المطلوبة. ما نعوّض حتى نوتة ناقصة بالتخمين؛ نجموا توة نكتشفوا اختيارات حسب ميولاتك.",
            "Pas de souci, on reprendra le calcul quand tu auras les notes nécessaires. Je ne remplace aucune note manquante par une estimation ; on peut déjà explorer tes intérêts.",
            "That is fine; we can calculate later when you have the required grades. I will not guess missing grades. We can explore your interests now.",
            "Mouch mochkel, nraj3ou lel calcul ki tjib les notes. Ma nkhammen 7atta note na9sa; najmou taw nchoufou chnowa t7eb.")))
        return r
    # Une question d'ouverture de section se vérifie dans le catalogue, sans FG/T ni relevé de notes.
    if re.search(r"مفتوح[ه]?|ouverte?s? (?:a|pour)|open to|maft?ou?7a", t) and profil.section and c.nombre is None and c.intention not in ("recommandations", "decouverte", "explorer"):
        codes = list(c.codes) or [r.valeur for r in c.references if r.type == "filiere"]
        if not codes:
            codes = list(contexte.get("montrees") or [])
        if not codes:
            codes = list(c.candidates)
        fs = [catalogue().filieres[k] for k in codes if k in catalogue().filieres][:3]
        if fs:
            lignes = []
            for f in fs:
                ouvert = profil.section in f.offres
                statut = _texte(style, "مذكورة لشعبتك", "mentionnée pour ta section", "listed for your bac section", "mawjoud lel section mte3ek") if ouvert else _texte(
                    style, "موش مفتوحة لشعبتك", "fermée à ta section", "closed to your bac section", "mouch ma7loula lel section mte3ek")
                ligne = f"{f.code} — {libelles.intitule(f.nom)} : {statut}."
                if ouvert and f.conditions:
                    ligne += _texte(style, " شرط الدليل: ", " Condition publiée : ", " Published condition: ", " Charth fil guide : ") + f.conditions
                lignes.append(ligne)
            lignes.append(_texte(style, "هذا يثبت شروط الترشّح فقط، موش ضمان قبول بالسكور.",
                "Cela vérifie les conditions de candidature, sans garantir l’admission au score.",
                "This checks application conditions, without guaranteeing admission by score.",
                "Hedha ythabbet chourout ettarach7, mouch admission garantie."))
            return Reponse(blocs=[Texte(texte="\n".join(lignes)), *[Programme(code=f.code) for f in fs]],
                           sources=[source_filiere(f) for f in fs], debug=Debug(intention="info_filiere", source="regles"))
    return None


def enrichir(message: str, c: Comprehension, r: Reponse, profil: Profil, contexte: dict) -> Reponse:
    if c.intention == "detresse" or c.alerte_detresse:
        return r
    t, style = normaliser(message), _langue(message, contexte)
    codes = list(dict.fromkeys(k for b in r.blocs for k in (
        [b.code] if b.type in ("programme", "score", "seuils") else
        b.codes if b.type in ("recommandations", "comparaison") else [])))
    if codes:
        contexte["montrees"] = codes
    fs = [catalogue().filieres[k] for k in codes if k in catalogue().filieres]
    # Montrer une condition supplémentaire même quand plusieurs établissements sont proposés.
    candidates = [catalogue().filieres[k] for k in c.candidates if k in catalogue().filieres]
    conditionnelles = [f for f in (fs or candidates) if profil.section in f.offres and f.conditions]
    if c.intention in ("question_admission", "calcul_score", "recommandations", "info_filiere") and conditionnelles:
        conditions = list(dict.fromkeys(f.conditions for f in conditionnelles))
        if any("SVT" in (f.offres[profil.section].formule.matieres if f.offres[profil.section].formule else ())
               for f in conditionnelles) and profil.section == "lettres":
            r.blocs.insert(0, Texte(texte=_texte(style,
                "الدليل يذكر دخول آداب بشرط إضافي (+)، موش دخول آلي: ",
                "Le guide mentionne lettres avec une condition supplémentaire (+), et non un accès automatique : ",
                "The guide lists lettres with an additional (+) condition, rather than automatic access: ",
                "Fil guide fama adab (+), ya3ni chareth zeyed, mouch accès automatique : ") + " ; ".join(conditions)))
            r.sources = list({(s.docId, s.page, s.extrait): s for s in [*r.sources, *[source_filiere(f) for f in conditionnelles]]}.values())
    from tawjih.agent.graphe import _besoin_documents

    if _besoin_documents(message) and not any(b.type == "citation" for b in r.blocs) and not r.sources:
        r.blocs = [Texte(texte=_texte(style,
            "ما عنديش مصدر موثّق كافي هنا باش نعطيك مواعيد أو إجراءات دقيقة. تثبّت في البلاغ الرسمي على orientation.tn؛ المواعيد تتبدّل حسب السنة والدورة.",
            "Je n’ai pas ici de source vérifiée suffisante pour donner des dates ou démarches précises. Vérifie le communiqué officiel sur orientation.tn ; le calendrier dépend de l’année et de la session.",
            "I do not have enough verified source material here to give precise dates or procedures. Check the official announcement on orientation.tn for the relevant year and session.",
            "Ma 3andich source mthabbta houni lel dates wala procédures. Thabbet fil communiqué officiel 3la orientation.tn selon el 3am w eddawra.")),
                   *[b for b in r.blocs if b.type != "texte"]]
    if "comptabilite" in profil.sujets_aimes and any(b.type == "recommandations" for b in r.blocs) and any("محاسب" in f.specialites for f in fs):
        r.blocs.append(Texte(texte=_texte(style,
            "المحاسبة مذكورة في الدليل كتخصص داخل إجازات التصرف المقترحة، موش بالضرورة كعنوان إجازة مستقلة. تثبّت في شروط اختيار التخصص والمواد المشتركة مع المؤسسة.",
            "La comptabilité est mentionnée comme spécialité de licences de gestion proposées, pas nécessairement comme intitulé de licence distinct. Vérifie les conditions de choix du parcours et les cours communs auprès de l’établissement.",
            "Accounting is listed as a specialisation within the proposed management degrees, rather than necessarily as a separate degree title. Check specialisation selection rules and shared modules with the institution.",
            "Comptabilité mawjoud ka spécialité fi licences gestion fil guide. Thabbet m3a l’etablissement kifech tekhtar el parcours w chnia les modules communs.")))
    if not _besoin_documents(message) and len(fs) == 1 and any(b.type == "programme" for b in r.blocs) and c.intention == "info_filiere" and not any(b.type == "citation" for b in r.blocs):
        f = fs[0]
        duree, diplome = libelles.duree(f.nom), libelles.diplome(f.nom)
        intro = _texte(style,
            f"{libelles.intitule(f.nom)} في {libelles.propre(f.etablissement)}.",
            f"{libelles.intitule(f.nom)}, à {libelles.propre(f.etablissement)}.",
            f"{libelles.intitule(f.nom)}, at {libelles.propre(f.etablissement)}.",
            f"{libelles.intitule(f.nom)} fi {libelles.propre(f.etablissement)}.")
        if duree:
            intro += _texte(style, f" المدة المذكورة في الدليل: {duree} سنوات.",
                            f" Durée publiée : {duree} ans ({diplome}).",
                            f" Published duration: {duree} years ({diplome}).", f" Duree fil guide : {duree} snin ({diplome}).")
        if f.conditions:
            intro += _texte(style, " شرط الدليل: ", " Condition publiée : ", " Published condition: ", " Charth : ") + f.conditions
        if re.search(r"شنو.*نقرا|chn\w* (?:na9ra|n9ra)|contenu|modules|matieres|study in|curriculum", t):
            intro += _texte(style,
                " أما تفاصيل المواد والمحتوى ما عنديش عليها مصدر موثّق هنا؛ يلزم تتثبت في البرنامج الرسمي متاع المؤسسة.",
                " Je n’ai pas ici de source vérifiée pour le détail des modules ; il faut consulter le programme officiel de cet établissement.",
                " I do not have a verified module list here; check the institution’s official curriculum.",
                " Ama ma 3andich source mthabbta lel modules; lezem tchouf programme officiel mta3 l’etablissement.")
        r.blocs = [Texte(texte=intro), *[b for b in r.blocs if b.type != "texte"]]
    return r
