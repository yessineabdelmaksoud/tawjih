"""Lecture des intitulés officiels (en arabe) pour l'affichage : diplôme, durée, libellés français.

Rien n'est inventé : la durée et le diplôme sont lus dans l'intitulé du guide, les libellés
français des domaines et des universités sont des traductions directes de leurs noms officiels.
"""

from __future__ import annotations

import re

_TATWEEL = "ـ"

DOMAINES_FR = {
    "العلوم الصحيحة والتكنولوجيا": "Sciences exactes et technologie",
    "الآداب واللغات والمراحل التحضيرية الأدبية": "Lettres, langues et prépas littéraires",
    "العلوم الإقتصادية وعلوم التصرف": "Économie et gestion",
    "الثقافة والفنون الجميلة والفنون والحرف": "Culture, beaux-arts et métiers d'art",
    "علوم الصحة والطب وطب الأسنان والصيدلة": "Santé, médecine, dentaire et pharmacie",
    "العلوم الإنسانية والإجتماعية والدينية والتربية": "Sciences humaines, sociales, religieuses et éducation",
    "الهندسة المعمارية والمراحل التحضيرية العلمية": "Architecture et prépas scientifiques",
    "العلوم الفلاحية والبيوتكنولوجيا والبيئة": "Agronomie, biotechnologie et environnement",
    "السياحة والتنشيط والرياضة والتربية البدنية": "Tourisme, animation et sport",
    "العلوم القانونية والعلوم السياسية": "Droit et sciences politiques",
}

UNIVERSITES_FR = {
    "الإدارة العامة للدراسات التكنولوجية": "Réseau des ISET",
    "جامعة صفاقس": "Université de Sfax",
    "جامعة قرطاج": "Université de Carthage",
    "جامعة تونس المنار": "Université de Tunis El Manar",
    "جامعة قابس": "Université de Gabès",
    "جامعة سوسة": "Université de Sousse",
    "جامعة المنستير": "Université de Monastir",
    "جامعة القيروان": "Université de Kairouan",
    "جامعة منوبة": "Université de la Manouba",
    "جامعة قفصة": "Université de Gafsa",
    "جامعة تونس": "Université de Tunis",
    "جامعة جندوبة": "Université de Jendouba",
    "جامعة الزيتونة": "Université Zitouna",
}

_DUREE = re.compile(r"(\d+)\s*سنوات|(سنتان)|(سنة واحدة)")
_FIN = re.compile(r"\s*(\d+\s*سنوات|سنتان|سنة واحدة)\s*(\(أمد\))?\s*$")

# (début de l'intitulé, diplôme en français) — le premier qui correspond gagne.
_DIPLOMES = (
    (re.compile(r"^(ا?ل?[اإ]?جازة|جازة)\s"), "Licence"),
    (re.compile(r"^(ال)?مرحلة تحضيرية|^المرحلة التحضيرية"), "Cycle préparatoire"),
    (re.compile(r"^البكالوريوس"), "Bachelor"),
    (re.compile(r"^الطب"), "Doctorat en médecine"),
    (re.compile(r"^الصيدلة"), "Doctorat en pharmacie"),
    (re.compile(r"^طب الأسنان"), "Doctorat en médecine dentaire"),
    (re.compile(r"^الهندسة المعمارية"), "Diplôme d'architecte"),
)


def propre(texte: str) -> str:
    """Retire le tatweel (lettres étirées « الـطــب ») et les espaces en trop."""
    return " ".join(texte.replace(_TATWEEL, "").split())


def duree(nom: str) -> int | None:
    m = _DUREE.search(propre(nom))
    if not m:
        return None
    return int(m.group(1)) if m.group(1) else 2 if m.group(2) else 1


def intitule(nom: str) -> str:
    """L'intitulé sans la durée finale : « الإجازة في العربية »."""
    return _FIN.sub("", propre(nom)).strip()


def diplome(nom: str) -> str | None:
    n = propre(nom)
    return next((fr for motif, fr in _DIPLOMES if motif.search(n)), None)
