"""Réponses déterministes, portées de tawjih/src/services/assistant.ts (P2) : le front ne fait plus qu'afficher.

Entrée : l'intention, les paramètres compris (codes, sujets, nombre) et le profil. Sortie : `Reponse` (étapes,
blocs typés, suggestions, sources). Aucun nombre calculé n'est écrit ici : les blocs score et seuils portent les
entrées, la carte du front appelle le moteur (/api/score, /api/comparer) à l'affichage.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from tawjih.moteur import catalogue, libelles
from tawjih.moteur.donnees import Filiere
from tawjih.moteur.matieres import SECTIONS
from tawjih.nlu import politique, sujets as tous_sujets

from .blocs import Action, Clarif, Comparaison, Programme, RefSource, Reponse, Score, Seuils, Soutien, Texte
from .faits import Profil

ETAPE = {
    "verifier": "Je vérifie le guide officiel 2026…",
    "calculer": "Je calcule ton score avec le moteur…",
    "comparer": "Je compare avec les années précédentes…",
    "chercher": "Je cherche des filières adaptées à ton profil…",
}
SUGGESTIONS_GENERALES = ["Chnowa najm na9ra ?", "Na7seb el score mte3i", "Chnowa el far9 bin pharmacie w dentaire ?"]
DEMANDE_FILIERE = ("calcul_score", "question_admission", "info_filiere", "comparaison")


@dataclass
class SujetVise:
    cle: str
    libelle: str
    codes: list[str]
    hors_guide: bool = False


@dataclass
class Params:
    codes: list[str] = field(default_factory=list)
    sujets: list[SujetVise] | None = None
    score_indique: float | None = None
    nombre: float | None = None


def _id() -> str:
    return uuid.uuid4().hex[:12]


def filieres(codes: list[str]) -> list[Filiere]:
    cat = catalogue().filieres
    return [cat[c] for c in codes if c in cat]


def ordonner(fs: list[Filiere], section: str | None) -> list[Filiere]:
    """Ouvertes à la section d'abord, puis par places offertes, puis par code."""
    def places(f: Filiere) -> int:
        o = f.offres.get(section) if section else None
        return o.capacite if o else 0
    return sorted(fs, key=lambda f: (-(section is not None and section in f.offres), -places(f), f.code))


def intitule(f: Filiere) -> str:
    return libelles.intitule(f.nom)


def presentation(f: Filiere) -> str:
    d = libelles.diplome(f.nom)
    duree = libelles.duree(f.nom)
    dd = " · ".join(x for x in (d, f"{duree} ans" if duree else None) if x)
    return f"{intitule(f)} ({', '.join(x for x in (dd, libelles.propre(f.etablissement)) if x)})"


def source_filiere(f: Filiere) -> RefSource:
    return RefSource(docId="capacite", page=f.page_guide, extrait=f"{f.code} · {intitule(f)} · {libelles.propre(f.etablissement)}")


def source_seuils(f: Filiere) -> RefSource:
    return RefSource(docId="seuils", extrait=f"Scores du dernier orienté pour {f.code}, 2023 à 2025.")


def manquantes_fg(section: str, notes: dict[str, float]) -> list[str]:
    return [m for m in politique.coefficients_fg()[section] if m not in notes]


def notes_renseignees(notes: dict[str, float]) -> dict[str, float]:
    return {m: n for m, n in notes.items() if n is not None}


def hors_guide(s: SujetVise | None) -> Reponse:
    nom = s.libelle if s else "Ce domaine"
    return Reponse(
        etapes=[ETAPE["verifier"]],
        blocs=[
            Texte(texte=f"J’ai vérifié : le guide d’orientation 2026 ne propose aucune filière « {nom} » après le bac. "
                        "Je préfère te le dire plutôt que d’inventer. Tnajem tlawej 3la filières qrab fil explorateur, "
                        "wala 9olli chnowa y3ajbek fih."),
            Action(label="Ouvrir l’explorateur", route="explorer"),
        ],
        suggestions=["Chnowa najm na9ra ?", "Ma na3rach chnowa n7eb"],
    )


def inconnue() -> Reponse:
    return Reponse(
        blocs=[Texte(texte="Ma fhemtekch mli7. Tnajem t3awed b kelmet okhrin ? Mathalan, tnajem tes2elni 3la filière, "
                           "3la score-ek, wala tqaren bin zouz. Tnajem zeda tekteb el code mte3 el filière (5 chiffres).")],
        suggestions=SUGGESTIONS_GENERALES,
    )


def clarif(mode: str, suite: str, p: Params) -> Reponse:
    intro = {
        "type_nombre": "Bech nejjem n3awnek mli7, lazem nefhem el nombre hedha.",
        "section": "Bech na3tik réponse s7i7a, lazem na3ref section-ek.",
        "notes": "Bech na7seb, lazem notes mte3 el bac (moyenne générale w les matières mte3 el FG). Tal9ahom fi relevé de notes.",
        "interets": "Bech nlawej 3la filières elli tnesbek, 9olli chnowa y3ajbek.",
        "filiere": (f"D’accord, {p.score_indique} est ton score pour une filière. Laquelle ?" if p.score_indique is not None
                    else f"Fama {len(p.codes)} filières possibles. Le score T change selon la filière, parce que chacune "
                         "a sa formule. Laquelle ?" if len(p.codes) > 1
                    else "Le score T change selon la filière, parce que chacune a sa formule. Laquelle t’intéresse ?"),
    }[mode]
    return Reponse(blocs=[
        Texte(texte=intro),
        Clarif(id=_id(), mode=mode, suite=suite, codes=p.codes, nombre=p.nombre, scoreIndique=p.score_indique),  # type: ignore[arg-type]
    ])


def construire(intention: str, p: Params, profil: Profil, recommander=None) -> Reponse:
    sujets_ = p.sujets if p.sujets is not None else ([SujetVise("codes", "", p.codes)] if p.codes else [])
    sujet = sujets_[0] if sujets_ else None
    section = profil.section

    if intention == "detresse":
        return Reponse(
            blocs=[Texte(texte="Merci de me le dire. C’est normal d’être stressé avant les choix d’orientation, beaucoup "
                               "d’élèves le vivent. On peut avancer doucement, une question à la fois."), Soutien()],
            suggestions=["Chnowa najm na9ra ?", "Ma na3rach chnowa n7eb"],
        )
    if intention == "hors_sujet":
        return Reponse(blocs=[Texte(texte="Hedha mouch fi majali. Ana n3awnek ken fil orientation : les filières du guide "
                                          "2026, ton score, les seuils des années précédentes.")],
                       suggestions=SUGGESTIONS_GENERALES)
    if intention == "salutation":
        return Reponse(blocs=[Texte(texte="Aaslema ! Najem n3awnek tfhem les filières, ta7seb score-ek, wala tqaren bin "
                                          "zouz. Chnowa t7eb ta3mel ?")], suggestions=SUGGESTIONS_GENERALES)
    if intention == "explorer" and sujet:  # « les filières d'informatique à Sousse » : la liste de ce sujet
        intention = "info_filiere"
    if intention == "info_filiere":
        liste = ordonner(filieres(sujet.codes), section) if sujet else []
        if not liste:
            return inconnue()
        f = liste[0]
        if len(liste) == 1:
            return Reponse(etapes=[ETAPE["verifier"]],
                           blocs=[Texte(texte=f"Voilà ce que dit le guide 2026 sur {presentation(f)}."), Programme(code=f.code)],
                           suggestions=[f"Na7seb el score mte3i l {f.code}", "Chnowa najm na9ra ?"],
                           sources=[source_filiere(f)])
        ouvertes = sum(section in x.offres for x in liste) if section else None
        montrees = liste[:3]
        villes = {x.gouvernorat for x in liste}
        lieu = f" à {next(iter(villes))}" if len(villes) == 1 and next(iter(villes)) else ""
        texte = (f"Le guide 2026 propose {len(liste)} formations pour « {sujet.libelle} »{lieu}"
                 + (f", dont {ouvertes} ouvertes à la section {SECTIONS[section]}." if ouvertes is not None else ".")
                 + f" En voici {len(montrees)} :")
        return Reponse(
            etapes=[ETAPE["verifier"]],
            blocs=[Texte(texte=texte), *[Programme(code=x.code) for x in montrees],
                   Action(label="Voir toutes les filières", route="explorer")],
            suggestions=[f"Na7seb el score mte3i l {montrees[0].code}",
                         *([f"Compare {montrees[0].code} w {montrees[1].code}"] if len(montrees) >= 2 else [])],
            sources=[source_filiere(x) for x in montrees],
        )
    if intention == "comparaison":
        if len(sujets_) >= 2:
            choix = [o[0] for s in sujets_ if (o := ordonner(filieres(s.codes), section))]
        else:
            choix = ordonner(filieres(sujet.codes if sujet else []), section)
        codes = [f.code for f in choix[:3]]
        if len(codes) < 2:
            if not choix:
                return inconnue()
            f = choix[0]
            voisines = [x for x in sorted(catalogue().filieres.values(), key=lambda x: x.code)
                        if x.code != f.code and x.domaine == f.domaine and (not section or section in x.offres)][:3]
            return Reponse(blocs=[Texte(texte=f"Bech nqaren {f.code}, a3tini filière okhra. Hedhom fil nafs el domaine :")],
                           suggestions=[f"Compare {f.code} w {v.code}" for v in voisines])
        montrees = filieres(codes)
        return Reponse(
            etapes=[ETAPE["verifier"]],
            blocs=[Texte(texte="Voilà les points qui changent d’une filière à l’autre. Je n’affiche que ce qui est dans "
                               "les documents officiels."), Comparaison(codes=codes)],
            suggestions=[*[f"Na7seb el score mte3i l {c}" for c in codes[:2]], "Chnowa najm na9ra ?"],
            sources=[source_filiere(f) for f in montrees],
        )
    if intention in ("calcul_score", "question_admission"):
        return score(intention, sujet, p, profil)
    if intention == "recommandations":
        if section is None:
            return clarif("section", intention, p)
        if not profil.interets and not profil.sujets_aimes:
            return clarif("interets", intention, p)
        if recommander is None:
            from tawjih.reco import recommander as recommander  # noqa: PLC0415
        bloc, etapes, textes, sugg = recommander(profil)
        return Reponse(etapes=etapes, blocs=[*[Texte(texte=t) for t in textes], *([bloc] if bloc else []),
                                             Action(label="Voir toutes mes recommandations", route="recommandations")],
                       suggestions=sugg,
                       sources=[source_filiere(f) for f in filieres(bloc.codes)] if bloc else [])
    if intention == "decouverte":
        return Reponse(blocs=[
            Texte(texte="Normal, barcha talaba ma ya3rfouch mel lowel. Nebdew b chnowa y3ajbek : ikhtar elli yechbhek, "
                        "mouch lazem tkoun 3ala yaqin."),
            Clarif(id=_id(), mode="interets", suite="recommandations"),
        ])
    if intention == "explorer":
        return Reponse(
            blocs=[Texte(texte=f"Fama {len(catalogue().filieres)} filières fil guide 2026. Fil explorateur tnajem tfiltri b "
                               "domaine, université w section, w tsajjel elli y3ajbek."),
                   Action(label="Ouvrir l’explorateur", route="explorer")],
            suggestions=["Chnowa pharmacie ?", "Informatique fi Sousse kifech ?", "Chnowa design ?"],
        )
    return inconnue()


def score(intention: str, sujet: SujetVise | None, p: Params, profil: Profil) -> Reponse:
    candidates = ordonner(filieres(sujet.codes if sujet else []), profil.section)
    if p.nombre is not None and p.score_indique is None:
        return clarif("type_nombre", intention, p)
    if profil.section is None:
        return clarif("section", intention, p)
    if candidates and not any(profil.section in f.offres for f in candidates):
        nom = sujet.libelle if sujet and sujet.libelle else intitule(candidates[0])
        return Reponse(blocs=[Texte(texte=f"D’après le guide 2026, aucune des formations « {nom} » demandées n’est ouverte à la section {SECTIONS[profil.section]}. Le score ne change pas cette condition d’accès.")],
                       suggestions=["Chnowa najm na9ra ?"], sources=[source_filiere(f) for f in candidates])
    if len(candidates) != 1:
        return clarif("filiere", intention, Params(codes=[f.code for f in candidates], sujets=p.sujets,
                                                   score_indique=p.score_indique, nombre=p.nombre))
    f, section = candidates[0], profil.section
    if section not in f.offres:
        v = next((x for x in sorted(catalogue().filieres.values(), key=lambda x: x.code)
                  if x.domaine == f.domaine and x.code != f.code and section in x.offres and intitule(x) == intitule(f)), None)
        return Reponse(
            etapes=[ETAPE["verifier"]],
            blocs=[Texte(texte=f"D’après le guide 2026, {f.code} ({intitule(f)}) n’est pas ouverte à la section "
                               f"{SECTIONS[section]}. Donc je ne calcule pas de score pour elle."),
                   *([Programme(code=v.code)] if v else [])],
            suggestions=[*([f"Na7seb el score mte3i l {v.code}"] if v else []), "Chnowa najm na9ra ?"],
            sources=[source_filiere(f)],
        )
    if p.score_indique is not None:
        nom = f.code if sujet and len(sujet.codes) == 1 else (sujet.libelle.lower() if sujet and sujet.libelle else f.code)
        return Reponse(
            etapes=[ETAPE["verifier"], ETAPE["comparer"]],
            blocs=[Texte(texte=f"Je compare le score que tu m’as donné ({p.score_indique}) aux derniers orientés de "
                               f"{f.code}. Je ne l’ai pas recalculé."),
                   Seuils(code=f.code, section=section, t=p.score_indique)],
            suggestions=[f"Chnowa {nom} ?", "Chnowa najm na9ra ?"],
            sources=[source_seuils(f)],
        )
    if manquantes_fg(section, profil.notes):
        return clarif("notes", intention, Params(codes=[f.code], sujets=p.sujets))
    if f.offres[section].formule is None:
        return Reponse(etapes=[ETAPE["verifier"]],
                       blocs=[Texte(texte=f"La formule de {f.code} est illisible dans le document officiel. Je préfère ne "
                                          "pas calculer de score approximatif : vérifie-la dans le guide.")],
                       sources=[source_filiere(f)])
    return Reponse(
        etapes=[ETAPE["verifier"], ETAPE["calculer"], ETAPE["comparer"]],
        blocs=[Texte(texte=f"Voilà ton score T pour {presentation(f)}, calculé à partir de tes notes, puis comparé aux "
                           "trois dernières années."),
               Score(code=f.code, section=section, notes=notes_renseignees(profil.notes))],
        suggestions=["Chnowa najm na9ra ?", "Nektechef les filières"],
        sources=[RefSource(docId="guide2026", page=16), source_filiere(f), source_seuils(f)],
    )


def sujets_vises(cles: list[str], refuses: set[str], ville: str | None) -> list[SujetVise]:
    """Sujets compris, refusés exclus ; le premier filtré par la ville (même résolveur que `candidates`)."""
    tous = tous_sujets()
    vises = [k for k in cles if k not in refuses and k in tous]
    return [SujetVise(k, tous[k].libelle,
                      list(politique.filieres_du_sujet(k, ville) if i == 0 else politique.filieres_par_sujet(k)),
                      tous[k].hors_guide)
            for i, k in enumerate(vises)]
