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
from .gabarits import Params, _id, construire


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
    if c.ville or contexte.get("ville"):
        etat["ville"] = c.ville or contexte["ville"]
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
    if mode == "interets" and not valeur:
        etat["decouverte"] = True
    return guider(profil, etat)


def guider(profil: Profil, etat: dict) -> Reponse:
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
    # Le moteur existant produit les raisons et les cartes depuis le catalogue.
    from tawjih.reco import recommander

    r = construire("recommandations", Params(), profil,
                   recommander=lambda p: recommander(p, ville=etat.get("ville"), interets_requis=etat.get("interets_requis")))
    avertissement = _texte(
        etat, "هاذم اقتراحات حسب شعبة الباك وميولاتك، موش قبول مضمون. باش نقيّم فرصك يلزم نحسب score T لكل شعبة من نوتاتك ونقارنه بعتبات السنوات اللي فاتت. أنهي اختيار تحب نفصّلوه؟",
        "Voici des pistes selon ta section et tes intérêts, sans garantie d’admission. Pour évaluer tes chances, il faut calculer le score T de chaque filière à partir de tes notes et le comparer aux seuils passés. Quelle option veux-tu approfondir ?",
        "These are options based on your bac section and interests, without an admission guarantee. To assess your chances, we need your grades to calculate each programme’s T score and compare historical thresholds. Which option would you like to explore?",
        "Hedhom pistes selon section-ek w chnowa t7eb, mouch admission garantie. Bech nchoufou les chances, lezem notes-ek w T mta3 kol filière w les seuils elli fetou. Anhi wa7da nfassrouha ?")
    if n is not None and etat.get("sens") == "fg":
        avertissement = _texte(etat, f"سجّلت إنّ الـ {n:g} هو FG، موش score T. ",
                              f"Je retiens que {n:g} est ton FG, pas un score T. ",
                              f"I’m keeping {n:g} as your FG, rather than a programme T score. ",
                              f"El {n:g} FG, el T lezem yet7seb lel filière. ") + avertissement
    # Garder l'explication d'absence de résultats (notamment dans la ville demandée).
    if any(b.type == "recommandations" for b in r.blocs):
        r.blocs = [Texte(texte=avertissement), *[b for b in r.blocs if b.type != "texte"]]
    r.debug = Debug(intention="recommandations", source="regles", regles=["orientation : choix motivés avant admission"])
    return r


def _question(texte: str, mode: str, nombre=None) -> Reponse:
    return Reponse(blocs=[Texte(texte=texte), Clarif(id=_id(), mode=mode, suite="orientation", nombre=nombre)],
                   debug=Debug(intention="recommandations", source="regles", regles=["orientation : une clarification à la fois"]))
