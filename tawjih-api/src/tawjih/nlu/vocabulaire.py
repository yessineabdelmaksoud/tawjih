"""Vocabulaire du NLU : sujets (reliés au catalogue), sections, matières, villes, intérêts.

Les alias sont écrits sous forme normalisée (voir texte.normaliser) : latin sans accents ni
majuscules, arabe avec ا/ه/ي unifiés. Un alias est un fragment de regex.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from tawjih.moteur import catalogue
from tawjih.moteur.libelles import diplome, intitule

from .texte import mot

FICHIER_SUJETS = Path(__file__).with_name("sujets.json")


@dataclass(frozen=True)
class Sujet:
    cle: str
    libelle: str
    motif: str | None
    diplome: str | None
    hors_guide: bool
    interets: tuple[str, ...] = ()
    chercher_specialites: bool = False


@cache
def sujets() -> dict[str, Sujet]:
    brut = json.loads(FICHIER_SUJETS.read_text(encoding="utf-8"))["sujets"]
    return {
        s["cle"]: Sujet(s["cle"], s["libelle"], s.get("motif"), s.get("diplome"), s.get("hors_guide", False),
                        tuple(s.get("interets", ())), s.get("chercher_specialites", False))
        for s in brut
    }


@cache
def filieres_par_sujet(cle: str) -> tuple[str, ...]:
    """Codes du guide 2026 qui correspondent à un sujet (motif sur l'intitulé arabe ou diplôme)."""
    s = sujets()[cle]
    if s.hors_guide:
        return ()
    codes = []
    for f in catalogue().filieres.values():
        if s.diplome and diplome(f.nom) == s.diplome:
            codes.append(f.code)
        elif s.motif and re.search(s.motif, intitule(f.nom) + (" " + f.specialites if s.chercher_specialites else "")):
            codes.append(f.code)
    return tuple(sorted(codes))


# Ville citée → nom arabe cherché dans l'établissement ou l'université.
VILLES = {
    "Tunis": "تونس", "Sfax": "صفاقس", "Sousse": "سوسة", "Monastir": "المنستير",
    "Kairouan": "القيروان", "Gabès": "قابس", "Gafsa": "قفصة", "Jendouba": "جندوبة",
    "Bizerte": "بنزرت", "Nabeul": "نابل", "Mahdia": "المهدية", "Médenine": "مدنين",
    "Béja": "باجة", "Le Kef": "الكاف", "Kasserine": "القصرين", "Sidi Bouzid": "سيدي بوزيد",
    "Tozeur": "توزر", "Kébili": "قبلي", "Tataouine": "تطاوين", "Zaghouan": "زغوان",
    "Siliana": "سليانة", "Manouba": "منوبة", "Ben Arous": "بن عروس", "Ariana": "أريانة",
}

# « تونس », « tounes » désignent le plus souvent le pays : seul « tunis » compte pour la ville.
ALIAS_VILLES: dict[str, tuple[str, ...]] = {
    "Tunis": ("tunis", "تونس العاصمه"),
    "Sfax": ("sfax", "sfa9s", "صفاقس"),
    "Sousse": ("sousse", "soussa", "sousa", "سوسه"),
    "Monastir": ("monastir", "mestir", "منستير"),
    "Kairouan": ("kairouan", "kairaouan", "9ayrouan", "9irwan", "قيروان"),
    "Gabès": ("gabes", "9abes", "قابس"),
    "Gafsa": ("gafsa", "9afsa", "قفصه"),
    "Jendouba": ("jendouba", "جندوبه"),
    "Bizerte": ("bizerte", "bnzart", "بنزرت"),
    "Nabeul": ("nabeul", "nabel", "نابل"),
    "Mahdia": ("mahdia", "مهديه"),
    "Médenine": ("medenine", "mednine", "مدنين"),
    "Béja": ("beja", "باجه"),
    "Le Kef": ("le kef", "kef", "كاف"),
    "Kasserine": ("kasserine", "gasrine", "قصرين"),
    "Sidi Bouzid": ("sidi bouzid", "سيدي بوزيد"),
    "Tozeur": ("tozeur", "توزر"),
    "Kébili": ("kebili", "قبلي"),
    "Tataouine": ("tataouine", "تطاوين"),
    "Zaghouan": ("zaghouan", "زغوان"),
    "Siliana": ("siliana", "سليانه"),
    "Manouba": ("manouba", "منوبه"),
    "Ben Arous": ("ben arous", "بن عروس"),
    "Ariana": ("ariana", "اريانه"),
}

_SC = r"sc(?:iences?|ience)?\.?"
ALIAS_SECTIONS: dict[str, tuple[str, ...]] = {
    # L'ordre compte : « bac sc info » avant « bac sc ».
    "sciences_informatique": (
        rf"bac {_SC} ?info(?:rmatique)?", r"bac info(?:rmatique)?", r"section info(?:rmatique)?",
        r"sciences de l'informatique", r"computer science section", "باك اعلاميه", "باك علوم الاعلاميه", r"باك (?:انفورماتيك|انفرماتيك|انفو)",
    ),
    "economie_gestion": (
        r"(?:bac )?eco(?:nomie)?(?: et | |-)?gestion", r"bac eco(?:nomie|nomics)?",
        r"economics (?:and management )?section", "باك اقتصاد", "اقتصاد و ?تصرف",
    ),
    "sciences_techniques": (
        r"bac tech(?:nique|niques)?", r"sciences? techniques?", r"technical section", r"section technique",
        "باك تقني", "علوم تقنيه",
    ),
    "mathematiques": (
        r"bac maths?", r"bac mathematiques", r"maths? section", r"section maths?", r"(?:je suis|suis|ena|im|i'm) en maths?", "باك رياضيات", "شعبه رياضيات",
    ),
    "sciences_experimentales": (
        rf"{_SC} ?exp(?:e|erimentales?)?", r"sciences? ex", r"experimental sciences?(?: section)?",
        r"bac sc(?:iences?|ience)?(?! ?(?:info|tech|eco))", r"science section", r"(?:en|ena|im|i'm) sciences?(?! ?(?:techn|info|eco))",
        "باك علوم", "علوم تجريبيه",
    ),
    "lettres": (r"bac lettres?", r"lettres", r"adab", "باك اداب", "اداب"),
    "sport": (r"bac sports?", r"section sports?", r"sports? section", "باك رياضه"),
}

# Matière (code canonique) → mots qui la désignent, pour lire « 14 fil maths », « physique 16 ».
ALIAS_MATIERES: dict[str, tuple[str, ...]] = {
    "M": (r"math(?:s|ematiques?)?", r"mat", "ماط", "رياضيات"),
    "SP": (r"physique", r"physi", r"phy", r"physics", r"sp", "فيزياء", "فيزيا", "فيزيك"),
    "SVT": (r"svt", r"sciences naturelles", r"biology", "علوم طبيعيه", "علوم"),
    "F": (r"francais", r"french", r"fr", "فرنسيه", "فرنساوي", "فرنسي"),
    "Ang": (r"anglais", r"english", r"eng", r"ang", "انقليزيه", "انجليزيه", "نقليزيه", "نجليزيه"),
    "A": (r"arabe", r"arabic", "عربيه"),
    "PH": (r"philo(?:sophie)?", r"philosophy", "فلسفه"),
    "HG": (r"histoire(?:[- ]et[- ]| |-)?geo(?:graphie)?", r"hg", "التاريخ و ?الجغرافيا", "تاريخ و ?جغرافيا"),
    "Ec": (r"eco(?:nomie)?", "اقتصاد"),
    "Ge": (r"gestion", "تصرف"),
    "TE": (r"techno(?:logie)?", r"technologie", r"technology"),
    "Algo": (r"algo(?:rithmique)?",),
    "STI": (r"sti",),
    "Info": (r"info(?:rmatique)?", "اعلاميه"),
    "SpSport": (r"sport",),
}

# Matières scolaires : sujet seulement avec une licence citée (sinon ce sont des notes ou des goûts).
SUJETS_MATIERES = {
    "maths", "physique", "chimie", "biologie", "anglais", "francais", "arabe", "allemand", "italien",
    "espagnol", "histoire", "geographie", "philosophie",
}
INDICE_LICENCE = re.compile(r"licen[cs]e|ijeza|ijaza|اجازه|degree|bachelor|major in|fac de")

ALIAS_SUJETS: dict[str, tuple[str, ...]] = {
    "comptabilite": (r"comptabilite", r"compta", r"accounting", "محاسبه"),
    "medecine": (r"medecine", r"medcine", r"medicine", r"medical school", r"med school", r"fac de med", r"med",
                 r"tob", r"tib", "طب", "كليه الطب"),
    "dentaire": (r"(?:medecine )?dentaire", r"dentist(?:e|ry)?", r"dental", "طب الاسنان"),
    "prothese_dentaire": (r"protheses? dentaires?", r"dental prosthe\w*", "بدائل الاسنان"),
    "pharmacie": (r"pharmacie", r"pharma", r"pharmacy", r"pharmacist", r"saydala", "صيدله"),
    "kine": (r"kine(?:sitherapie)?", r"physiotherapy", r"physio", "العلاج الطبيعي", "كيني", "كينيه"),
    "infirmier": (r"infirmi(?:er|ere|ers|eres)", r"sciences infirmieres", r"nursing", r"nurse", "تمريض"),
    "imagerie": (r"imagerie(?: medicale)?", r"radiologie", r"radiology", r"radio", "تصوير طبي", "التصوير الطبي"),
    "biotech": (r"biotech(?:nologie|nology)?", "بيوتكنولوجيا"),
    "nutrition": (r"nutrition", r"dietetique", r"nutritionist", "تغذيه"),
    "orthophonie": (r"orthophonie", r"speech therapy", "تقويم النطق"),
    "anesthesie": (r"anesthesie(?:[- ]reanimation)?", r"anesthesia", "تبنيج", "انعاش"),
    "sage_femme": (r"sages?[- ]femmes?", r"midwife(?:ry)?", "قابله", "توليد"),
    "informatique": (r"informatique(?: de gestion)?", r"info(?:rmatique)? de gestion", r"info", r"computer science", r"cs", r"software(?: engineering)?",
                     r"genie logiciel", r"web dev(?:elopment)?", r"developpement", r"development",
                     "اعلاميه", "تكنولوجيا المعلومات", "تكنولوجيات الاعلاميه"),
    "telecom": (r"telecom(?:munications?)?s?", r"reseaux", r"networks?", r"fibre optique", "اتصالات"),
    "electrique": (r"electrique", r"electricite", r"electrical(?: engineering)?", r"elec", r"electronique",
                   r"electronics", "الكتريك", "كهرباء", "الكترونيك"),
    "mecanique": (r"mecanique", r"mechanical(?: engineering)?", r"meca", "ميكانيك"),
    "genie_civil": (r"genie civil", r"civil engineering", "هندسه (?:ال)?مدنيه"),
    "genie_industriel": (r"genie industriel", r"industrial engineering", "هندسه (?:ال)?صناعيه"),
    "energie": (r"energie", r"energy", "طاقه"),
    "environnement": (r"environnement", r"environment(?:al)?", "بيئه"),
    "logistique": (r"logistique", r"logistics", "لوجستيك"),
    "textile": (r"textile", r"fashion", "نسيج"),
    "agronomie": (r"agronomie", r"agro", r"agriculture", "فلاحه"),
    "prepa": (r"prepa(?: integree)?s?", r"classes? preparatoires?", r"cycle preparatoire", r"preparatory",
              r"mar7ala ta7dhireya", "بريبا", "مرحله تحضيريه", "مرحله ?تحضيريه"),
    "architecture": (r"architecture", r"archi", r"architect", "معماريه", "هندسه (?:ال)?معماريه"),
    "gestion": (r"gestion", r"management", r"commerce", r"ihec", r"isg", "تصرف", "تجاره", "اداره الاعمال"),
    "economie": (r"economie", r"economics", r"eco", "اقتصاد"),
    "finance": (r"finance", r"banque", r"banking", "فينانس", "ماليه", "بنوك"),
    "droit": (r"droit", r"law", "حقوق", "قانون"),
    "journalisme": (r"journalisme", r"journalism", "صحافه"),
    "design": (r"design", r"graphic design", "تصميم", "ديزاين"),
    "arts_plastiques": (r"arts? plastiques?", r"fine arts?", "فنون تشكيليه"),
    "musique": (r"musique", r"music", "موسيقي", "موسيقى"),
    "cinema": (r"cinema", r"audiovisuel", "سينما"),
    "patrimoine": (r"patrimoine", r"archeologie", r"heritage", "تراث", "اثار"),
    "traduction": (r"traduction", r"translation", "ترجمه"),
    "psychologie": (r"psycho(?:logie|logy)?", "علم النفس"),
    "sociologie": (r"sociologie", r"sociology", r"socio", "علم الاجتماع"),
    "education": (r"sciences de l'education", r"education", r"enseignement", "علوم التربيه"),
    "sport": (r"institut (?:superieur )?(?:du |de )?sport", r"staps", r"education physique", r"sport", "رياضه"),
    "tourisme": (r"tourisme", r"tourism", "سياحه"),
    "pilote": (r"pilote(?: de ligne)?", r"pilot", r"aviation", r"armee de l'air", r"air force", "طيار", "بيلوت"),
    "veterinaire": (r"veterinaire", r"vet(?:erinary)?", r"veto", "بيطري"),
    "marketing": (r"marketing(?: digital)?", "ماركتينغ"),
    "aeronautique": (r"aeronautique", r"aerospatial", r"aerospace", r"aeronautics"),
    # Matières : seulement avec INDICE_LICENCE.
    "maths": (r"maths?", r"mathematiques", r"mathematics", "رياضيات"),
    "physique": (r"physique", r"physics", "فيزياء"),
    "chimie": (r"chimie", r"chemistry", "كيمياء"),
    "biologie": (r"biologie", r"biology", r"bio", "بيولوجيا"),
    "anglais": (r"anglais", r"english", "انقليزيه", "انجليزيه", "نقليزيه", "نجليزيه"),
    "francais": (r"francais", r"french", "فرنسيه"),
    "arabe": (r"arabe", r"arabic", "عربيه"),
    "allemand": (r"allemand", r"german", "الماني", "المانيه"),
    "italien": (r"italien", r"italian", "ايطاليه"),
    "espagnol": (r"espagnol", r"spanish", "اسبانيه"),
    "histoire": (r"histoire", r"history", "تاريخ"),
    "geographie": (r"geographie", r"geography", "جغرافيا"),
    "philosophie": (r"philo(?:sophie)?", r"philosophy", "فلسفه"),
}

ALIAS_INTERETS: dict[str, tuple[str, ...]] = {
    "tech": (r"coding", r"code", r"programm\w*", r"robots?", r"robotique", r"(?:fil|fl|f|in|el|the) ai", r"a\.i\.?", r"machine learning",
             r"intelligence artificielle",
             r"tech", r"technolog\w*", r"computers?", r"data", r"ordinateurs?",
             "برمجه", "حواسيب", "ذكاء اصطناعي", "روبوتات"),
    "science": (r"physics", r"science", r"space", r"espace", r"recherche", r"research", r"astronom\w*"),
    "sante": (r"sante", r"health", r"healthcare", r"medical", r"soigner", "صحه"),
    "business": (r"business", r"comptabilite", r"compta", r"accounting", "محاسبه", r"numbers", r"chiffres", r"entrepreneur\w*", r"finance", r"argent", r"بزنس", "فينانس"),
    "creativite": (r"creati\w*", r"design", r"art", r"arts", r"dessin", r"drawing", r"innovation", r"building stuff",
                   r"ecriture", r"writing", "كتابه", "رسم", "تصميم", "ديزاين"),
    "aider": (r"aider (?:les gens|les autres)", r"help(?:ing)? (?:people|others)", r"social", r"n3awen\w*", r"m3a (?:e)?nn?es", "نعاون"),
    "langues": (r"langues", r"languages", r"loughat", r"lougha", "لغات"),
    "sport": (r"sports?",),
}


@cache
def motifs_sujets() -> dict[str, re.Pattern[str]]:
    connus = set(sujets())
    manquants = set(ALIAS_SUJETS) - connus
    if manquants:
        raise ValueError(f"sujets sans entrée dans sujets.json : {manquants}")
    return {cle: mot(*alias) for cle, alias in ALIAS_SUJETS.items()}


@cache
def motifs(table: str) -> dict[str, re.Pattern[str]]:
    source = {"sections": ALIAS_SECTIONS, "matieres": ALIAS_MATIERES, "villes": ALIAS_VILLES,
              "interets": ALIAS_INTERETS}[table]
    return {cle: mot(*alias) for cle, alias in source.items()}
