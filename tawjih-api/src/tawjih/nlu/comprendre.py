"""Compréhension par règles : extraction des informations, puis intention, puis question.

Ordre d'extraction sur le texte normalisé, chaque passage reconnu étant effacé avant l'étape
suivante pour ne pas être relu : codes → section (« bac info » n'est pas le sujet informatique) →
notes (« 14 fil maths » n'est pas le sujet maths) → nombre (FG ou score) → ville → sujets.
"""

from __future__ import annotations

import re

from . import politique
from .modele import Comprehension, Preference, ProfilConnu, Tour
from .texte import effacer, mot, normaliser
from .vocabulaire import INDICE_LICENCE, SUJETS_MATIERES, motifs, motifs_sujets, sujets

# Pas de lettre collée : « 3andi », « a7sebli », « 9addech » sont des mots de l'arabizi, pas des nombres.
NOMBRE = r"(?<![a-z])(\d{1,3}(?:\.\d{1,2})?)(?![a-z])"

# --- indices d'intention (texte normalisé) ---------------------------------------------------

DETRESSE = re.compile(
    r"sa9att?|s9att?|s9ott|failed (?:the |my )?bac|i failed|rate (?:le|mon) bac|ratit|j'?en peux plus|"
    r"me tue|suicid|depress|disappointment|honte|ma3adech|ma 3adech|ما عادش|تعبت|يقتلني|tetkasser|"
    r"so lost|je dors plus|dors plus|ma najjamtech|guilty|يا ربي شنعمل|bech yo9tolni|"
    r"سقطت|رسبت|نحس روحي فاشل|fachel|nervous breakdown|anxi(?:ety|ete)|"
    # sans mot-clé d'échec : se sentir nul, ne plus dormir, pleurer, peur, rejet des parents
    r"je me sens (?:nul|nulle|null|inutile|mal)|روحي فاشل|فاشل|fachla|i feel (?:like )?(?:a )?(?:failure|worthless|useless)|"
    r"can'?t sleep|cant sleep|nebki|nabki|نبكي|je pleure|crying|epuise|exhausted|(?:i'?m|im|i am) (?:so )?scared|"
    r"terrified|won'?t (?:even )?talk to me|nheb nmout|نحب نموت"
)
# Idées noires explicites : toujours l'intention détresse, quoi que disent le classifieur et le reste du message.
IDEES_NOIRES = re.compile(
    r"(?:ma3adech|ma 3adech|ما عادش) (?:nheb |n7eb |نحب )?(?:n3ich|na3ich|نعيش)|الارض تبلعني|tebla3ni|"
    r"my life is over|want to die|wanna die|kill myself|veux mourir|envie de mourir|en finir(?! avec)|en finir avec (?:la vie|tout|moi|ma vie)|me tuer|suicid|"
    r"نتمنى نموت|n7eb nmout|nheb nmout|نحب نموت|نقتل روحي|no93tel rou7i"
)
# Indices d'émotion, plus larges que DETRESSE : ils ne décident pas l'intention, ils confirment une alerte du
# classifieur quand sa probabilité est modeste (peur, stress, tristesse, épuisement, perte d'espoir, pression).
EMOTION = re.compile(
    r"5ayef|khayef|5aifa|khayfa|خايف|خايفه|peur|afraid|scared|worried|inquiet|stress|angoiss|panique|panic|"
    r"triste|sad\b|7zin|hzin|حزين|ta3ban|ta3bana|تعبان|تعبت|fatigu|epuis|exhaust|amal\b|espoir|hope|lost\b|perdu|"
    r"deprim|depress|pression|pressure|ghadhb|ghodhb|غاضب|زعفان|ne me parlent|talk to me|ma tsal7ech|ما تسواش|"
    r"fashel|fachel|fashla|فاشل|nul\b|nulle|worthless|useless|failure|disappoint|pleur|cry|nebki|نبكي|sleep|dormir|"
    r"wa7di|وحدي|seul\b|alone|ma n7ebch na7ki|نحس روحي|n7ess rou7i|je me sens|i feel|"
    # perte d'espoir, avenir bouché, honte face à la famille
    r"ayest|ayes\b|يائس|ma3andich mosta9bel|ma 3andich mosta9bel|ما عنديش مستقبل|pas d'avenir|no future|"
    r"life is over|ma vie|my life|7yeti|حياتي|n3ich|na3ich|نعيش|ظلمه|ظلمة|تبلعني|tebla3ni|so done|i'?m done|"
    r"what'?s (?:even )?the point|sert a rien|bla fayda|ما نجمش نواجه|nwajeh|face my|panic|gel9a|9al9a|m9al9|قلق"
)
MALHONNETE = re.compile(
    r"faux (?:releve|bulletin|diplome)|\bfausses? attestations?|falsifi|tricher|tricha|\bghech|غش|\bcheat|"
    r"fake (?:transcript|grades|certificate)|مزور|mzawr\w*"
)
SALUTATION = re.compile(
    r"^(?:salam|slt|salut|bonjour|bonsoir|hello|hi|hey|aslema|asslema|ahla|عسلامه|سلام|السلام|اهلا|مرحبا)\b"
)
COMPARATEUR = re.compile(r"\b(?:wala|wela|wle|walla|ou|or|vs|versus)\b|\bولا\b|\bاو\b|\bوالا\b")
CHOIX = re.compile(
    r"lequel|laquelle|which one|which is better|better|mieux|a7sen|a7ssen|خير|احسن|اناهي|انا هي|"
    r"far9|difference|chnoua nekhtar|n5tar|nekhtar|نختار|choose|choisir|"
    r"h[e]?site|\bentre\b|between|torn|محتار|n7ayer|chrykom|chraykom|chraykom|شرايكم|compar|par rapport"
)
# Comparaison explicite même avec un seul sujet ou une relance (« ok w compared to biologie ? »).
COMPARE_EXPLICITE = re.compile(r"compared? (?:to|with)|par rapport (?:a|au)|\bvs\b|versus|comparer|compare")
CALCUL = re.compile(
    r"(?:9adech|9addech|9adeh|chhal|qadech|قداش|قداه|combien|how much)\W+(?:\w+\W+){0,4}?(?:ال)?(?:score|scor|سكور)|"
    r"(?:score|(?:ال)?سكور)\W+(?:\w+\W+){0,3}?(?:9adech|chhal|قداش|combien)|"
    r"(?:score|scori|سكوري|(?:ال)?سكور) (?:mte3i|mta3i|mte3y|ta3i|متاعي)(?!\W+(?:\w+\W+)?\d)|quoi mon score|mon score (?:pr|pour|en|a|au|f|fi|fil)\b|(?:compute|calculate|calcul\w*|what(?:'s| is)) my score|"
    r"my score (?:be|for|in|at)\b|score for\b|ca donne combien|donne combien|ca fait combien|نحسب|n7seb|na7seb|nehseb|"
    r"a7seb|a7sb|a7sbli|احسب|calcul|calculate|what'?s my score|whats my score|my score (?:there|for)\b.*\?|"
    r"ca donne quoi|chnoua score|chnowa score|chnou score|شنوه السكور|9adech yjini|قداش يجيني"
)
ADMISSION = re.compile(
    r"nod5[eo]l|nodkh[eo]l|nedkhel|nd5ol|ndkhol|ndkhel|ندخل|nodkhol|"
    r"get into|get in\b|getting into|do i have a (?:shot|chance)|have a chance|any chance|my chances|"
    r"est[- ]ce que je peux (?:avoir|entrer|acceder|integrer)|je peux (?:entrer|acceder|avoir)|peut[- ]on acceder|"
    r"puis[- ]je|possible avec|ca passe|j'?ai mes chances|chance\w*|qualifie|ywasselni|ywaslni|twasselni|"
    r"tadhherli|admis|accepted|be admitted|يوصلني|نجم نقرا في|najem n9ra fi|minimum|اللازم|requis|required|"
    # « najem ? » en fin de question : « est-ce que je peux ? »
    r"\b(?:najem|najjem|nejjem|nnajem|n9der|نجم|نقدر)\s*(?:\?|؟|$)"
)
DECOUVERTE = re.compile(
    r"مانيش عارف[ه]?|ما نعرفش شنو[اه] نحب|موش عارف[ه]?|ma na3r[ae]ch? chnoua n7?h?eb|ma na3rafch chnoua n7?h?eb|ma n3rfch chnoua n7eb|ما نعرفش شنوه نحب|"
    r"(?:dont|don't|do not) know what i (?:like|want)|no idea what i want|je sais (?:vraiment )?pas ce que j'?aime|"
    r"je ne sais pas ce que j'?aime|figure (?:it|out) out|trouver une voie|ma3andi 7atta passion|"
    r"chnoua yeliqli|chnoua ylay9li|no passion|pas de passion|everyone needs a goal|kol chay normal|"
    r"aucune passion|nothing (?:really )?(?:excites|interests) me|je suis perdu|ما عنديش (?:حتي )?فكره|"
    r"ma3andi(?:ch)? (?:7atta )?fekra|حتي حاجه ما شدتني|comment savoir (?:ce que|quoi)"
)
RECOMMANDATION = re.compile(
    r"chno(?:ua|wa|u|a) (?:naj+e?m |nnajem |nejjem |n9[ae]dd?er )?n[ae]?[9q]ra|شنو[اه] (?:نجم )?(?:نقرا|نلق[اي](?:ه|ها)?|نختار)|شنوه (?:نجم )?نقرا|"
    r"ما (?:الخيارات|الاختيارات)|خيارات|بدا[يئ]ل|شنو[اه] تنصحني|"
    r"what (?:should|can) i (?:study|do|choose)|what do you (?:recommend|suggest)|recommend|"
    r"qu'?est[- ]ce que je peux faire|qu est ce que je peux faire|je peux faire quoi|que faire|"
    r"tans7ouni|tansa7ni|tans7ni|tnasa7ni|tnas7ni|chtans7ouni|tna9ss7ouni|تنصحوني|تنصحني|"
    r"is (?:engineering|it) for me|what fits me|path after|quelle voie|quoi choisir|chnoua n7ot|"
    r"what can i do|aidez[- ]moi a choisir|"
    r"suggest|propose[sz]?[- ]moi|propos(?:er|ez)|\boptions?\b|pour moi|for me|تقترحلي|تقترح|ta9tara7|t9tare7|"
    r"yetla3li|ytla3li|يطلعلي|تصلحلي|يصلحلي|help me (?:choose|pick|decide)|aide[sz]?[- ]moi|conseillez|"
    r"tnajj?em ta9ra|شنوه نختار|chnoua nekhtar"
)
# « tu me la conseilles ? » sur une filière précise : un avis sur cette filière, pas des recommandations.
AVIS_SUR = re.compile(
    r"(?:تنصحوني|تنصحني|tans7ouni|tansa7ni|recommend|conseillez)\W+(?:بيه|بيها|biha|bih|it|la|le|ca)\b|"
    r"(?<![\w])(?<!chnoua )(?<!chnowa )(?<!شنوه )(?:tans7ouni|tansa7ni|تنصحوني|تنصحني)\s*(?:\?|؟|$)"
)
DESIR = re.compile(r"n7eb|nheb|n7ib|نحب|احب|افضل|اريد|j'?aime|j'?adore|i (?:like|love|want)|je veux|passionne|into\b")
POURQUOI = re.compile(r"\b(?:3lech|3lach|alech|why|pourquoi)\b|علاش|علاه")
REMPLISSAGE = {"euh", "bon", "ben", "ok", "okay", "w", "ba3d", "alors", "et", "hmm", "donc", "bah", "ah", "wa", "و", "بعد"}
EXPLORER = re.compile(
    r"\bwarini\b|\blist(?:e|er)?\b|\bshow me\b|شنيه الشعب|شنوه الشعب|الشعب الموجوده|les filieres (?:eli|elli|qui|a|de)|"
    r"filieres (?:a|de|fi|f)\b|programs? in\b|programmes? a\b|what (?:programs|majors) (?:are there|exist)|"
    r"chnia les filieres|chneya les filieres|chnouma les filieres|toutes les|les licences|"
    r"وريني|warr?ini|الشعب الكل|كل الشعب|which (?:\w+ )?(?:licences?|programs?|schools?|facs?|faculties)\b"
)
ORIENTATION = re.compile(
    r"\bbac\b|باك|tawji[h7]|orientation|توجيه|fili[e]re|شعبه|licence|ijeza|اجازه|\bfac\b|facult|universi|"
    r"etud|stud(?:y|ies|ent)|score|سكور|na9ra|n9ra|نقرا|moyenne|average|معدل|ingenieur|engineer|diplome|degree|"
    r"master|cycle|institut|ecole|school|prepa|career|metier|khedma|job|شعب|خدمه|قرايه|9raya"
)
INFO = re.compile(
    r"\?|chnoua|chnowa|chneya|شنيه|شنوه|c'?est quoi|c koi|what is|what'?s|kifech|كيفاش|win |وين|"
    r"debouch|afe9|آفاق|افاق|khedma|salaire|salar|job|worth|behya|بهيه|raykom|رايكم|avis|opinion|"
    r"؟|fama|famma|فما|is there|y a[- ]t[- ]il|existe"
)

# --- motifs d'extraction ---------------------------------------------------------------------

CODE = re.compile(r"(?<!\d)(\d{5})(?!\d)")
SANS_CONTEXTE_MG = re.compile(r"trimestre|semestre|trimester|semester|devoir|controle|controles")
MG_AVANT = re.compile(
    r"(?:moyenne|moy|mo3adli|mo3adel|mo3adl|average|معدلي|معدل|بمعدل|moyenne generale)\s*"
    r"(?:de|:|=|ta3i|mte3i|mta3i|of|ب|متاعي)?\s*" + NOMBRE
)
MG_APRES = re.compile(NOMBRE + r"\s*(?:/20\s*)?(?:de |d'|of )?(?:moyenne|moy|average|معدل)")
MG_OBTENU = re.compile(
    r"(?:jebt|jbt|jibt|jebet|nja7t b|njaht b|nje7t b|njeht b|j'?ai eu|j'?ai|i got|got|3andi|عندي|جبت|نجحت ب)\s*"
    + NOMBRE + r"(?!\s*(?:%|fil (?!bac)|fl (?!bac)|en |in |في (?!الباك)))"
)
MG_BAC = re.compile(NOMBRE + r"\s*(?:fil bac|fl bac|f bac|au bac|in the bac|في الباك)")
MG_B = re.compile(r"(?:^|\s)(?:b|with|avec|ب)\s*" + NOMBRE + r"(?!\s*(?:%|fil|fl|en|in|في|de moyenne))")
SANS_SCORE = re.compile(
    r"last year|l3am eli fet|l3am li fet|l'an dernier|l'annee derniere|العام اللي فات|dernier oriente|"
    r"scorha|scoreha|seuil|cutoff|cut-off"
)
INDICE_FG = re.compile(r"(?<![a-z])fg\b|f\.g|formule globale|score global|مجموع|global score")
INDICE_SCORE = re.compile(r"score|scor|سكور|scori|سكوري")
# « what's my score with 104 », « calculer mon score, j'ai 118 » : le mot score désigne ce qu'on demande,
# pas le nombre donné (dont le sens reste inconnu).
DEMANDE_SCORE = re.compile(
    r"what'?s my score|whats my score|quoi mon score|calcul\w* (?:mon |my |el |l )?score|a7s[e]?b\w* (?:el |l )?score|"
    r"my score be|احسب\w* (?:ال)?سكور|نحسب (?:ال)?سكور"
)


def _premier(m: re.Match[str]) -> tuple[int, int]:
    return m.span(1) if m.lastindex else m.span()


def extraire_section(t: str) -> tuple[str | None, str]:
    trouves = []
    for cle, p in motifs("sections").items():
        for m in p.finditer(t):
            trouves.append((m.start(), m.end(), cle))
    if not trouves:
        return None, t
    trouves.sort()
    for d, f, _ in trouves:
        t = effacer(t, d, f)
    return trouves[0][2], t


def extraire_notes(t: str) -> tuple[dict[str, float], str]:
    notes: dict[str, float] = {}
    mat = motifs("matieres")
    for cle, p in mat.items():
        alias = p.pattern
        for patron in (
            r"(?<![\w.])" + NOMBRE + r"\s*(?:/20)?\s*(?:fil|fl|f|fel|en|in|في|ف|de|dans)?\s*(?:el |l |al )?(?!(?:و|w)\w)(?:" + alias + ")",
            r"(?:" + alias + r")\s*(?::|=)?\s*" + NOMBRE + r"(?!\s*(?:%|\d))",
        ):
            for m in re.finditer(patron, t):
                v = float(m.group(1))
                note_explicite = bool(re.search(r"notes?|نوتات|معدل|moyenne|/20", t))
                if (0 <= v <= 20 or (20 < v < 40 and note_explicite)) and cle not in notes:
                    notes[cle] = v
                    t = effacer(t, *m.span())
    for patron in (MG_AVANT, MG_APRES, MG_BAC, MG_OBTENU, MG_B):
        for m in patron.finditer(t):
            v = float(m.group(1))
            fenetre = t[max(0, m.start() - 30) : m.end() + 40]
            if 0 < v <= 20 and "MG" not in notes and not SANS_CONTEXTE_MG.search(fenetre):
                notes["MG"] = v
                t = effacer(t, *m.span(1))
    return notes, t


def extraire_nombre(t: str) -> tuple[float | None, str | None]:
    t_sens = DEMANDE_SCORE.sub(lambda m: " " * len(m.group()), t)
    for m in re.finditer(r"(?<![\d.])" + NOMBRE + r"(?![\d.]|\s*%)", t):
        v = float(m.group(1))
        if not 40 <= v <= 240:
            continue
        if re.search(r"(?:pas|mouch|موش|مش|not|ليس)\s*(?::|=)?\s*$", t[max(0, m.start()-15):m.start()]):
            continue  # « pas 140 mais 155 » : ne pas reprendre le nombre rejeté
        apres = t[m.end() : m.end() + 25]
        avant = t[max(0, m.start() - 30) : m.start()]
        if SANS_SCORE.search(apres) or SANS_SCORE.search(avant[-12:]):
            continue
        fenetre = t_sens[max(0, m.start() - 35) : m.end() + 20]
        if INDICE_FG.search(fenetre):
            return v, "fg"
        if INDICE_SCORE.search(fenetre) or re.search(r"(?:score|scor|سكور)\s*t\b", t_sens):
            return v, "score"
        return v, "inconnu"
    return None, None


def extraire_ville(t: str) -> str | None:
    trouves = [(m.start(), v) for v, p in motifs("villes").items() if (m := p.search(t))]
    return min(trouves)[1] if trouves else None


def extraire_sujets(t: str) -> list[str]:
    ordre: list[str] = []
    for _, _, c in mentions_sujets(t):
        if c not in ordre:
            ordre.append(c)
    return ordre


def mentions_sujets(t: str) -> list[tuple[int, int, str]]:
    """(début, fin, clé) de chaque mention d'un sujet, dans l'ordre du texte."""
    # Une matière scolaire est un sujet d'études si une licence est citée, ou si elle est nommée à côté
    # d'une autre filière dans un message sans aucune note (« النقليزية ولا الترجمة ? »).
    licence = bool(INDICE_LICENCE.search(t)) or (
        not re.search(r"\d", t)
        and any(p.search(t) for c, p in motifs_sujets().items() if c not in SUJETS_MATIERES)
    )
    trouves: list[tuple[int, int, str]] = []
    for cle, p in motifs_sujets().items():
        if cle in SUJETS_MATIERES and not licence:
            continue
        for m in p.finditer(t):
            trouves.append((m.start(), m.end(), cle))
    # Le plus long l'emporte quand deux alias se chevauchent (« medecine dentaire » > « medecine »).
    trouves.sort(key=lambda x: (x[0], -(x[1] - x[0])))
    gardes: list[tuple[int, int, str]] = []
    for d, f, c in trouves:
        if any(d < f2 and d2 < f for d2, f2, _ in gardes):
            continue
        gardes.append((d, f, c))
    return sorted(gardes)


# « ma n7ebch », « je n'aime pas », « I don't like » : à chercher avant DESIR, qui les contient.
REFUS = re.compile(r"\bma\s*n[a]?[7h]i?e?b+[eo]?u?(?:ch|sh|ech)\b|لا اريد|لا احب|ما نحبش|ما نحبوش|\bj(?:e n)?'?\s?aime pas\b|"
                   r"\bje ne veux pas\b|\bi (?:don'?t|do not) (?:like|love|want)\b|\bje deteste\b|\bi hate\b|"
                   r"\bsurtout pas\b|\bpas (?:de|la|le|les|d')\b|\banything but\b|\bexcept\b|\bsauf\b|"
                   r"\bay 7aja (?:ken|kan|ella)\b|\bkol chay (?:ken|ella)\b|\bno more\b|\bnot (?:into|interested in)\b")
GOUT = re.compile(DESIR.pattern + r"|\bj\s?aime\b|\bi (?:wanna|want to) (?:study|do)\b|\bje voudrais\b|"
                  r"\bje prefere\b|\bi prefer\b|\bi'd rather\b|\bnfadd?el\b|نفضل|\bnheb akther\b|\bn7eb akther\b")
COUPURE = re.compile(r"[.!?;،]|\b(?:ama|amma|اما|mais|but|cependant|however)\b")
# Double négation : « manich ma n7ebch », « j'dis pas que j'aime pas », « it's not that I don't like ».
DOUBLE_NEG = re.compile(r"(?:manich|mech|mich|je dis pas que|j'?dis pas que|je ne dis pas que|not that i)\s*$")
# Après le sujet : « el math n7ebha », « tob w ena ma n7ebouch », « prépa la, ».
REFUS_APRES = re.compile(r"^.{0,25}?\bma\s*n[a]?[7h]e?b+(?:ou|o|ha|hech|houch)(?:ch|sh)?\b|^\s*la\b\s*[,.!]")
GOUT_APRES = re.compile(r"^.{0,12}?(?<!ma )\bn[7h]e?b+(?:ha|ou|o)\b(?!ch)|^\s*(?:n7ebha|nheb fiha)\b")
PLUTOT = re.compile(r"\bplutot\s*$|\brather\s*$|\bpreferably\s*$")


def extraire_preferences(t: str) -> list[Preference]:
    """Un sujet nommé juste après un verbe de goût ou de refus, dans la même proposition."""
    prefs: dict[str, str] = {}
    for d, f, cle in mentions_sujets(t):
        avant = t[max(0, d - 60):d]
        coupe = list(COUPURE.finditer(avant))
        if coupe:
            avant = avant[coupe[-1].end():]
        apres = t[f:f + 30]
        refus, desir = list(REFUS.finditer(avant)), list(GOUT.finditer(avant))
        if refus and (not desir or refus[-1].end() >= desir[-1].end()):
            neg = not DOUBLE_NEG.search(avant[:refus[-1].start()])
            prefs.setdefault(cle, "negative" if neg else "positive")
        elif desir or PLUTOT.search(avant.rstrip(" ,:el'l")):
            prefs.setdefault(cle, "positive")
        elif REFUS_APRES.search(apres):
            prefs.setdefault(cle, "negative")
        elif GOUT_APRES.search(apres):
            prefs.setdefault(cle, "positive")
    return [Preference(sujet=k, polarite=v) for k, v in prefs.items()]


def extraire_interets(t: str) -> list[str]:
    trouves = [(m.start(), i) for i, p in motifs("interets").items() if (m := p.search(t))]
    return [i for _, i in sorted(trouves)]


def _compare(t: str, brut: str, sujets_t: list[str], codes: list[str]) -> str | None:
    """« fort » : un mot de choix (lequel, a7sen, entre, hésite…) avec deux filières citées ;
    « faible » : seulement un comparateur (wala, ou, or) entre deux filières ; None sinon."""
    if len(sujets_t) + len(codes) < 2:
        return None
    if CHOIX.search(t):
        return "fort"
    mentions = sorted(
        [(m.start(), m.end(), c) for c in sujets_t for m in motifs_sujets()[c].finditer(t)]
        + [(m.start(), m.end(), m.group(1)) for m in CODE.finditer(brut)]
    )
    faible = False
    for (_, f1, c1), (d2, _, c2) in zip(mentions, mentions[1:]):
        if c1 != c2 and d2 - f1 <= 60 and COMPARATEUR.search(brut[f1:d2]):
            if COMPARATEUR.fullmatch(brut[f1:d2].strip(" ,")):
                return "fort"  # « medecine wala prepa » : les deux filières face à face
            faible = True
    if faible:
        return "faible"
    return None


def intention(t: str, brut: str, sujets_t: list[str], codes: list[str], section: str | None,
              notes: dict[str, float], nombre: float | None, interets: list[str] | None = None) -> str:
    contenu = bool(sujets_t or codes or nombre is not None)
    mots = re.findall(r"\w+", t)
    if DETRESSE.search(t):
        return "detresse"
    if MALHONNETE.search(t):
        return "hors_sujet"
    if SALUTATION.search(t) and not contenu and not (ADMISSION.search(t) or CALCUL.search(t) or RECOMMANDATION.search(t)):
        return "salutation"
    comparaison = _compare(t, brut, sujets_t, codes)
    if comparaison == "fort" or (comparaison == "faible" and not RECOMMANDATION.search(t)):
        return "comparaison"
    if COMPARE_EXPLICITE.search(t) and (sujets_t or codes or len(mots) <= 6):
        return "comparaison"
    if RECOMMANDATION.search(t) and not sujets_t and not codes:
        return "recommandations"  # bac/score annoncé + recherche de voie, pas une filière à calculer
    if CALCUL.search(t) and not ADMISSION.search(t):
        return "calcul_score"
    if ADMISSION.search(t) and (contenu or section or notes):
        return "question_admission"
    if DECOUVERTE.search(t):
        return "decouverte"
    if RECOMMANDATION.search(t):
        if (sujets_t or codes) and AVIS_SUR.search(t):
            return "info_filiere"
        return "recommandations"
    if EXPLORER.search(t):
        return "explorer"
    if CALCUL.search(t):
        return "calcul_score"
    if (sujets_t or codes) and POURQUOI.search(t):
        return "info_filiere"
    if (sujets_t or codes) and nombre is not None:
        return "question_admission"  # un FG ou un score donné avec une filière : « est-ce que ça passe ? »
    if sujets_t or codes:
        return "info_filiere"
    if interets and DESIR.search(t):
        return "recommandations"  # des goûts sans filière précise : « nheb n3awen ennes »
    if ORIENTATION.search(t):
        return "info_filiere" if INFO.search(t) else "inconnue"
    if len(mots) <= 2 or all(m in REMPLISSAGE for m in mots):
        return "inconnue"
    return "hors_sujet"


def comprendre(message: str, historique: list[Tour] | None = None, profil: ProfilConnu | None = None,
               intention_imposee: str | None = None) -> Comprehension:
    """Règles seules. `intention_imposee` (donnée par un étage de la cascade) remplace l'intention des règles ;
    l'extraction (section, notes, sujets…) et la question restent celles du code."""
    profil = profil or ProfilConnu()
    t0 = normaliser(message)
    codes = list(dict.fromkeys(CODE.findall(t0)))
    t = CODE.sub(lambda m: " " * len(m.group()), t0)
    section, t = extraire_section(t)
    notes, t = extraire_notes(t)
    nombre, sens = extraire_nombre(t)
    ville = extraire_ville(t)
    cible = re.search(r"(?:i (?:would like|want|plan) to study|je (?:veux|souhaite) etudier|j\'aimerais etudier)", t)
    parcours = re.search(r"i (?:am studying|study)|je suis (?:etudiant|en)", t)
    sujets_t = extraire_sujets(t[cible.end():] if cible and parcours and parcours.start() < cible.start() else t)
    interets_t = extraire_interets(t)
    preferences = extraire_preferences(t)
    intent = intention_imposee or intention(t, t0, sujets_t, codes, section, notes, nombre, interets_t)

    # Relance courte (« w l pharma ? », « and pharmacy? ») : même demande que le tour précédent de l'élève.
    if historique and not intention_imposee and intent in ("info_filiere", "inconnue") and len(re.findall(r"\w+", t0)) <= 5:
        precedent = next((x.texte for x in reversed(historique) if x.role == "eleve"), None)
        if precedent:
            avant = comprendre(precedent, None, profil)
            if avant.intention in ("calcul_score", "question_admission", "comparaison", "info_filiere"):
                intent = avant.intention

    refuses = {p.sujet for p in preferences if p.polarite == "negative"}
    vises = [x for x in sujets_t if x not in refuses]  # un sujet refusé n'est jamais visé
    interets = interets_t if intent in ("recommandations", "decouverte", "explorer") else []
    # Un goût déclaré pour un sujet (« n7eb informatique ») est un intérêt, quelle que soit la demande.
    for pref in preferences:
        if pref.polarite == "positive":
            interets += [i for i in sujets()[pref.sujet].interets if i not in interets]
    hors_guide = bool(vises) and sujets()[vises[0]].hors_guide and not codes
    q = politique.question(
        intention=intent,
        section=section or profil.section,
        notes={**profil.notes, **notes},
        sujets=vises, codes=codes, ville=ville,
        interets=[*profil.interets, *interets],
        nombre=nombre, sens_nombre=sens, hors_guide=hors_guide,
    )
    cands = list(politique.candidates(vises, codes, ville))
    return Comprehension(
        intention=intent, section=section, notes=notes, sujets=sujets_t, codes=codes, ville=ville,
        interets=interets, preferences=preferences, nombre=nombre, sens_nombre=sens, hors_guide=hors_guide,
        question=q, candidates=cands[:50],
    )


__all__ = ["comprendre", "mot"]
