"""Accompagner une recherche de voie avant de lancer des outils sur une filière.

Un score annoncé sans cible n'est jamais appliqué à tout le catalogue. Les étapes
sont explicites et gardées dans la conversation, sans inventer de note de profil.
"""

from __future__ import annotations

import re

from tawjih.nlu import Comprehension
from tawjih.nlu.texte import normaliser

from .blocs import Clarif, Debug, Reponse, Texte
from .faits import Profil
from .gabarits import _id, source_filiere
from . import parcours


def langue(message: str) -> str:
    if re.search(r"[\u0621-\u064a]", message):
        return "ar"
    if re.search(r"\b(?:what|which|studying|study|my|want|like|don't|english)\b", message.lower()):
        return "en"
    if re.search(r"[a-z][235679][a-z]|\b(?:tadhmen\w*|nod5\w*|l3am\w*|chn\w*|najem|najjem|n7eb|ena|3andi|na9ra)\b", message.lower()):
        return "tn"
    return "fr"


def _texte(etat: dict, ar: str, fr: str, en: str, tn: str) -> str:
    return {"ar": ar, "fr": fr, "en": en, "tn": tn}[etat.get("langue", "fr")]


def ouvrir(c: Comprehension, message: str, profil: Profil, contexte: dict) -> Reponse | None:
    # Les demandes précises/composées et le filet de soutien restent au graphe.
    if c.alerte_detresse or c.intention not in ("recommandations", "decouverte") or c.codes:
        return None
    if set(c.intentions) - {"recommandations", "decouverte", "question_admission", "explorer"}:
        return None
    etat = dict(contexte.get("orientation") or {})
    etat["langue"] = langue(message)
    parcours.actualiser(etat, c, message)
    if "villes_confirmees" not in etat and etat.get("ville"):
        etat.update(villes=[etat["ville"]], villes_confirmees=True)
    if re.search(r"بدا[يئ]ل في (?:ال)?صحه|dans la sante|healthcare alternatives", normaliser(message)):
        etat["interets_requis"] = ["sante"]
    if c.nombre is not None:
        etat.pop("attend_code", None)
        etat["nombre"] = c.nombre
        # « Mon score / سكور متاعي » ne distingue pas FG et T. Exiger FG ou T explicite.
        t = normaliser(message)
        etat["sens"] = ("fg" if c.sens_nombre == "fg" else "score" if
                        re.search(r"\b(?:score|scor|سكور|السكور)\s*t\b", t) else None)
    etat.pop("decouverte", None)
    if c.intention == "decouverte":
        etat["decouverte"] = True
    contexte["orientation"] = etat
    return guider(profil, etat)


def reponse_choix(profil: Profil, etat: dict, mode: str, valeur) -> Reponse:
    if mode == "type_nombre":
        etat["sens"] = valeur if valeur in ("fg", "score") else "a_verifier"
    if mode == "interets":
        if not valeur:
            etat["decouverte"] = True
        else:
            etat["interets"] = list(valeur)
            etat.pop("parcours_confirmes", None)
            etat.pop("parcours", None)
    if mode in ("parcours", "villes"):
        choix = list(dict.fromkeys(valeur)) if isinstance(valeur, list) else []
        if mode == "parcours":
            etat.update(parcours=choix, parcours_confirmes=True)
        else:
            etat.update(villes=choix, ville=choix[0] if choix else None, villes_confirmees=True)
    return guider(profil, etat)


def guider(profil: Profil, etat: dict) -> Reponse:
    etat["section"] = profil.section
    prefixe = ""
    if profil.section == "sciences_informatique":
        prefixe = _texte(etat, "فهمتك، إنت باك إنفورماتيك. ", "D’accord, tu es en bac informatique. ",
                         "Got it, you are in bac informatique. ", "Fhemtek, enti bac info. ")
    n = etat.get("nombre")
    if n is not None and not etat.get("sens"):
        texte = prefixe + _texte(
            etat, f"الـ {n:g} اللي قلت عليه هو FG (الصيغة الإجمالية) وإلا score T متاع شعبة معيّنة؟ السكور T يتبدّل حسب الشعبة، لذلك الرقم وحده ما يكفيش باش نعرف شنوا ينجم يناسبك.",
            f"Les {n:g} que tu annonces, c’est ton FG (formule globale) ou le score T d’une filière précise ? Le score T change selon la filière : ce nombre seul ne suffit pas pour savoir quelles options sont accessibles.",
            f"Is the {n:g} you mentioned your FG (overall formula) or the T score for a specific programme? T changes by programme, so this number alone cannot tell us which options are accessible.",
            f"El {n:g} hedhi FG wala score T mta3 filière mou3ayna ? El T yetbaddel selon el filière, donc el nombre wa7dou ma yekfich.")
        return _question(texte, "type_nombre", nombre=n)
    if not profil.section:
        return _question(_texte(etat, "باش نوجّهك لشعب مفتوحة ليك، شنيا شعبة الباك متاعك؟",
                                "Pour chercher des filières ouvertes à ton bac, quelle est ta section ?",
                                "Which bac section are you in? I’ll use it to check programme eligibility.",
                                "Chnia section el bac mte3ek, bech nchouf les filières elli ma7loulin lik ?"), "section")
    if etat.get("sens") == "score":
        etat["attend_code"] = True
        return Reponse(blocs=[Texte(texte=_texte(
            etat, "باهي، هذا score T. ما نجمش نقارنه بعتبات الشعب الكل خاطر كل شعبة عندها صيغتها. متاع أنهي شعبة وأنهي مؤسسة حسبتو؟ كان عندك كود الشعبة ابعثهولي.",
            "D’accord, c’est un score T. Chaque filière a sa formule : je peux le comparer seulement pour la filière correspondante. Pour quelle formation et quel établissement l’as-tu calculé ? Tu peux envoyer son code.",
            "Thanks, that is a T score. Each programme has its own formula, so I can compare it only for the matching programme. Which programme and institution did you calculate it for? You can send its programme code.",
            "Behi, hedha score T. Kol filière 3andha formule : lezem na3ref l'ena formation w établissement 7sebtou. Ab3ath code el filière ken 3andek."))])
    if n is not None and etat.get("sens") == "a_verifier":
        prefixe += _texte(etat, "ما نحكموش على فرص القبول بالرقم هذا قبل ما نتأكّدوا من معناه. ",
                         "On vérifiera ce nombre avant d’en tirer une conclusion sur l’admission. ",
                         "We’ll verify what this number means before using it to assess admission. ",
                         "Lezem net2akkdou men el nombre 9bal ma na7kiw 3al admission. ")
    if not profil.interets and not profil.sujets_aimes:
        if etat.get("decouverte"):
            return Reponse(blocs=[Texte(texte=prefixe + _texte(
                etat, "عادي كان مازلت موش عارف شنيا تحب. نبدأوا بحاجة بسيطة: تفضّل تعمل برامج وتحلّ مشاكل تقنية، تبدع في التصميم، وإلا تخدم مع الناس وتعاونهم؟ اختار الأقرب ليك، موش لازم تكون متأكد.",
                "C’est normal de ne pas encore savoir. Pour commencer, préfères-tu créer des programmes et résoudre des problèmes techniques, faire du design, ou travailler avec les gens et les aider ? Choisis ce qui t’attire le plus, même sans certitude.",
                "It’s fine to be unsure. Would you rather build software and solve technical problems, create designs, or work with and help people? Pick what sounds most interesting; you do not need to be certain.",
                "Normal ken mazel ma ta3rafch. T7eb aktar programmation w problèmes techniques, design, wala t3awen ennes ? Ikhtar elli qriblek, mouch lezem tkoun met2akked."))],
                suggestions=["نحب البرمجة", "نحب التصميم", "نحب نعاون الناس"] if etat["langue"] == "ar" else
                            ["I like programming", "I like design", "I like helping people"] if etat["langue"] == "en" else
                            ["J’aime la programmation", "J’aime le design", "J’aime aider les gens"])
        texte = prefixe + _texte(
            etat, "باش نعطيك اختيارات تناسبك، شنيا المجالات اللي تحبّها؟ تنجم تختار من البطاقة، وإلا تقلي مازلت موش عارف. شعبة الباك وحدها ما تحدّدش شنيا يلزمك تقرا.",
            "Quels domaines t’intéressent ? Choisis dans la carte, ou dis-moi si tu ne sais pas encore. Ta section du bac ne détermine pas à elle seule ce que tu dois étudier.",
            "Which fields interest you? Choose in the card, or tell me if you are unsure. Your bac section alone does not determine what you should study.",
            "Chnia les domaines elli t7ebhom ? Ikhtar mel carte, wala 9olli ken mazel ma ta3rafch. Section el bac wa7adha ma t7addedch chnowa ta9ra.")
        return _question(texte, "interets")
    if not etat.get("parcours_confirmes"):
        options = parcours.choix_parcours(profil, etat)
        if len(options) == 1:
            etat.update(parcours=[options[0].valeur], parcours_confirmes=True)
        elif options:
            return _question(_texte(etat,
                "باش ما نعطيكش معاهد عشوائية، نضيّقوا الاختيار الأول. هاذم مسارات موجودة في الدليل ومفتوحة لشعبة الباك متاعك حسب ميولاتك. أنهي مسار أو مسارات تشدّك أكثر؟ تنجم تختار أكثر من واحد، وإلا تخلّيهم الكل للمقارنة.",
                "Avant de choisir les établissements, précisons le parcours. Ces intitulés viennent du guide et correspondent à ta section et tes intérêts. Lesquels t’attirent ? Tu peux en choisir plusieurs ou les garder tous pour comparer.",
                "Let’s narrow down the study path before choosing institutions. These are actual catalogue programmes matching your bac section and interests. Which ones interest you? Choose several, or keep all of them for comparison.",
                "9bal ma nekhtarou les instituts, n7adddou el parcours. Hedhom intitulés fil guide, ma7loulin lel bac mte3ek w selon chnowa t7eb. Anhi pistes tchedd-ek ? Tnajem tekhtar akther men wa7da wala tkhalihom el kol."),
                "parcours", etat=etat, options=options)
    if not etat.get("villes_confirmees"):
        return _question(_texte(etat,
            "في أنهي مدينة أو ولايات تحب تقرا؟ اختار أكثر من بلاصة كان تنجم تتنقّل، وإلا اختار «المدن الكل». الأعداد قدّام كل مدينة هي مؤسسات عندها عروض مناسبة، موش ضمان قبول.",
            "Dans quelles villes ou quels gouvernorats peux-tu étudier ? Choisis plusieurs lieux si tu peux déménager, ou garde toutes les villes. Les nombres indiquent les établissements proposant ces parcours, sans garantir l’admission.",
            "Which cities or governorates would you consider? Choose several if you can move, or keep all locations. The counts show institutions offering these paths, rather than guaranteed places.",
            "Fi anhi villes wala wilayat t7eb ta9ra ? Tnajem tekhtar akther men blasa ken tnajem teb3ed, wala les villes el kol. El nombre ywarri les établissements elli 3andhom el parcours, mouch admission garantie."),
            "villes", etat=etat, options=parcours.choix_villes(profil, etat))
    bloc = parcours.shortlist(profil, etat)
    if bloc is None:
        return Reponse(blocs=[Texte(texte=_texte(etat,
            "ما لقيتش عرض يجمع المسار، شعبة الباك والمدن اللي اخترتهم. ما بدّلتش طلبك وحدي. تحب توسّع المدن وإلا تشوف مسارات أخرى؟",
            "Aucune offre ne réunit ta section, les parcours et les villes choisis. Veux-tu élargir les villes ou revoir les parcours ?",
            "No offer matches your bac section, selected paths and locations together. Would you like to broaden the locations or revisit the paths?",
            "Ma l9itch offre tjamma3 section-ek, parcours w villes elli khtarthom. Nwassa3ou les villes wala nchoufou parcours okhrin ?"))],
            suggestions=_suggestions(etat), debug=Debug(intention="recommandations", source="regles"))
    from tawjih.moteur import catalogue

    avertissement = _texte(etat,
        "هاذي قائمة أولية بمؤسسات مختلفة تناسب المسارات والمدن اللي اخترتهم. الترتيب حسب ميولاتك؛ كي تتوفّر النوتات، نعطيوا الأولوية للاختيارات اللي T متاعها فوق عتبات سابقة. شعبة الباك تسمح بالترشّح، أما القبول موش مضمون. اختار مؤسسة باش نشوفوا التفاصيل والسكور متاعها.",
        "Voici une première liste d’établissements différents selon tes parcours et tes villes. Le tri suit tes intérêts ; quand tes notes suffisent, les options dont le T dépasse des seuils passés passent en premier. L’ouverture à ta section permet de candidater, sans garantir l’admission. Quel établissement veux-tu examiner ?",
        "Here is a shortlist of different institutions matching your paths and locations. It follows your interests; when grades are complete, options whose T exceeds past thresholds come first. Bac eligibility allows an application, without guaranteeing admission. Which institution would you like to examine?",
        "Hedhi shortlist mta3 établissements mokhtalfin selon parcours-ek w villes-ek. Nratbou selon chnowa t7eb; ki notes-ek yekfiw, les choix elli T mte3hom fou9 seuils 9dom ijiw loulin. Ouverture lel bac mte3ek mouch admission garantie. Anhi institut nfassrouh ?")
    if n is not None and etat.get("sens") == "fg":
        avertissement = _texte(etat, f"الـ {n:g} اللي عطيتني هو FG، ما قارنتوش مباشرة بالعتبات. ",
            f"Les {n:g} annoncés sont un FG : je ne les compare pas directement aux seuils. ",
            f"Your {n:g} is an FG, so I have not compared it directly with thresholds. ",
            f"El {n:g} FG, ma nqarnouch directement bel seuils. ") + avertissement
    return Reponse(blocs=[Texte(texte=avertissement), bloc],
                   sources=[source_filiere(catalogue().filieres[k]) for k in bloc.codes],
                   suggestions=[f"Compare {bloc.codes[0]} w {bloc.codes[1]}"] + _suggestions(etat)
                   if len(bloc.codes) >= 2 else _suggestions(etat),
                   debug=Debug(intention="recommandations", source="regles", regles=["parcours → villes → établissements distincts"] ))


def _suggestions(etat: dict) -> list[str]:
    ar = etat.get("langue") == "ar"
    en = etat.get("langue") == "en"
    return (["نبدّل المدن", "نشوف مسارات أخرى"] if ar else
            ["Change cities", "Review study paths"] if en else
            ["Changer les villes", "Revoir les parcours"])


def _question(texte: str, mode: str, nombre=None, etat=None, options=None) -> Reponse:
    etat = etat or {}
    ar, en = etat.get("langue") == "ar", etat.get("langue") == "en"
    titre = ({"parcours": "المسارات اللي تشدّك", "villes": "وين تحب تقرا؟"} if ar else
             {"parcours": "Your study paths", "villes": "Your study locations"} if en else
             {"parcours": "Les parcours qui t’attirent", "villes": "Tes villes d’études"}).get(mode)
    etape = ("الميولات ← المسارات ← المدن ← المؤسسات" if ar else
             "Interests → paths → locations → institutions" if en else
             "Intérêts → parcours → villes → établissements") if options else None
    from tawjih.moteur import catalogue, libelles
    from tawjih.moteur.matieres import SECTIONS

    resume = ["Bac : " + SECTIONS[etat["section"]]] if etat.get("section") else []
    if etat.get("parcours"):
        noms = list(dict.fromkeys(libelles.intitule(f.nom) for f in catalogue().filieres.values()
                    if parcours.identifiant(libelles.intitule(f.nom)) in etat["parcours"]))
        resume.extend(noms[:3])
    if etat.get("villes_confirmees"):
        villes = etat.get("villes") or (["المدن الكل"] if ar else ["All locations"] if en else ["Toutes les villes"])
        resume.append(" · ".join(villes[:3]) + (f" +{len(villes) - 3}" if len(villes) > 3 else ""))
    return Reponse(blocs=[Texte(texte=texte), Clarif(id=_id(), mode=mode, suite="orientation", nombre=nombre,
        options=options or [], titre=titre, etape=etape, resume=resume,
        validerLabel="نكمل باختياراتي" if ar else "Continue with my choices" if en else "Continuer avec mes choix",
        passerLabel=("نقارن المسارات الكل" if mode == "parcours" else "المدن الكل") if ar else
                    ("Compare all paths" if mode == "parcours" else "All locations") if en else
                    ("Comparer toutes ces pistes" if mode == "parcours" else "Toutes les villes"))],
        debug=Debug(intention="recommandations", source="regles", regles=["orientation : une question utile à la fois"]))
