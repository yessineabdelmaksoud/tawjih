"""Accès au catalogue officiel préparé par tawjih-data.

Deux sources, mêmes données :
- PostgreSQL si TAWJIH_PG_URL est défini (base chargée par tawjih-data/scripts/charger_base.py) ;
- sinon les fichiers de tawjih-data : TAWJIH_DATA, ou ../tawjih-data/data par défaut.
"""

from __future__ import annotations

import csv
import json
import os
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from .formules import Formule, FormuleInvalide, lire

ANNEES_HISTORIQUE = (2023, 2024, 2025)


def dossier_donnees() -> Path:
    if env := os.getenv("TAWJIH_DATA"):
        return Path(env)
    return Path(__file__).resolve().parents[4] / "tawjih-data" / "data"


@dataclass(frozen=True)
class Offre:
    """Une filière ouverte à un type de bac : sa formule, ses places, ses scores passés."""

    type_bac: str
    formule_texte: str
    formule: Formule | None  # None si la formule officielle est illisible (à vérifier)
    capacite: int
    matiere_exigee: bool
    seuils: dict[int, float | None]


@dataclass(frozen=True)
class Filiere:
    code: str
    nom: str
    conditions: str
    etablissement: str
    tutelle: str
    note_etablissement: str
    restriction: str
    specialites: str
    domaine: str
    page_guide: int
    offres: dict[str, Offre]
    gouvernorat: str = ""  # vide : pas encore vérifié (jamais deviné)
    bonus_geo: bool = True  # False : filière de la liste officielle sans bonus géographique

    @property
    def code_national(self) -> str:
        """Les 3 derniers chiffres : la même formation, d'un établissement à l'autre."""
        return self.code[2:]


@dataclass(frozen=True)
class Catalogue:
    filieres: dict[str, Filiere]

    def filiere(self, code: str) -> Filiere:
        return self.filieres[code]

    def bonus(self, code: str, gouvernorat_eleve: str) -> tuple[bool | None, str]:
        """Le bonus de 7 % s'applique-t-il ? (oui / non / inconnu, raison). Guide 2026 p. 16 et p. 68."""
        f = self.filieres[code]
        if not f.bonus_geo:
            return False, "filière de la liste officielle sans bonus géographique (guide p. 68)"
        if not f.gouvernorat:
            return None, "gouvernorat de l'établissement pas encore vérifié"
        if f.gouvernorat == gouvernorat_eleve:
            return True, f"établissement situé dans ton gouvernorat ({f.gouvernorat})"
        locales = [g for g in self.filieres.values()
                   if g.code_national == f.code_national and g.gouvernorat == gouvernorat_eleve]
        if locales:
            return False, f"la même formation existe dans ton gouvernorat (code {locales[0].code})"
        return None, ("formation absente de ton gouvernorat : le bonus va à l'établissement le plus proche"
                      " du chef-lieu, que Tawjih ne calcule pas encore")


def _lieux(d: Path) -> tuple[dict[tuple[str, str], str], set[str]]:
    gouv = {(g["etablissement"], g["universite"]): g["gouvernorat"]
            for g in csv.DictReader((d / "clean/etablissements_gouvernorats.csv").open(encoding="utf-8"))}
    sans_bonus = set(json.loads((d / "clean/bonus_geographique.json").read_text(encoding="utf-8"))
                     ["codes_filiere_exclus"])
    return gouv, sans_bonus


def _formule(texte: str, a_verifier: bool) -> Formule | None:
    try:
        return None if a_verifier else lire(texte)
    except FormuleInvalide:
        return None


@cache
def catalogue(dossier: Path | None = None) -> Catalogue:
    if dossier is None and (url := os.getenv("TAWJIH_PG_URL")):
        return _depuis_postgres(url)
    return _depuis_fichiers(dossier or dossier_donnees())


def _depuis_postgres(url: str) -> Catalogue:
    import psycopg  # dépendance optionnelle : uv sync --extra postgres

    with psycopg.connect(url) as conn, conn.cursor() as cur:
        cur.execute("SELECT code, type_bac, annee, score FROM seuils")
        historique: dict[tuple[str, str], dict[int, float]] = {}
        for code, bac, annee, score in cur:
            historique.setdefault((code, bac), {})[annee] = float(score)
        cur.execute("""SELECT f.code, f.intitule_ar, coalesce(f.conditions, ''), e.nom_ar, e.universite_ar,
                              coalesce(f.note_etablissement, ''), coalesce(f.restriction, ''),
                              coalesce(f.specialites, ''), coalesce(f.domaine_ar, ''), f.page,
                              coalesce(e.gouvernorat, ''), f.bonus_geo
                       FROM filieres f JOIN etablissements e ON e.id = f.etablissement_id""")
        filieres = {r[0]: r for r in cur.fetchall()}
        cur.execute("""SELECT code, type_bac, coalesce(formule, ''), formule_a_verifier, coalesce(capacite, 0),
                              matiere_exigee IS NOT NULL FROM offres ORDER BY code""")
        offres: dict[str, dict[str, Offre]] = {}
        for code, bac, texte, a_verifier, capa, exigee in cur:
            hist = historique.get((code, bac), {})
            offres.setdefault(code, {})[bac] = Offre(
                type_bac=bac, formule_texte=texte, formule=_formule(texte, a_verifier), capacite=capa,
                matiere_exigee=exigee, seuils={a: hist.get(a) for a in ANNEES_HISTORIQUE},
            )
    return Catalogue({
        code: Filiere(code=code, nom=nom, conditions=cond, etablissement=etab, tutelle=univ,
                      note_etablissement=note, restriction=restr, specialites=spec, domaine=dom,
                      page_guide=page or 0, offres=offres.get(code, {}), gouvernorat=gouv, bonus_geo=bonus)
        for code, nom, cond, etab, univ, note, restr, spec, dom, page, gouv, bonus in filieres.values()
    })


def _depuis_fichiers(d: Path) -> Catalogue:
    lieux, sans_bonus = _lieux(d)
    historique: dict[tuple[str, str], dict[int, float]] = {}
    with (d / "interim/scores_2023_2025.csv").open(encoding="utf-8") as f:
        for h in csv.DictReader(f):
            historique.setdefault((h["code"], h["type_bac"]), {})[int(h["annee"])] = float(h["score"])

    lignes_par_code: dict[str, list[dict]] = {}
    with (d / "interim/catalogue_2026.csv").open(encoding="utf-8") as f:
        for l in csv.DictReader(f):
            lignes_par_code.setdefault(l["code"], []).append(l)

    filieres: dict[str, Filiere] = {}
    for code, lignes in lignes_par_code.items():
        offres: dict[str, Offre] = {}
        for l in lignes:
            formule = _formule(l["formule"], bool(l["formule_a_verifier"]))
            hist = historique.get((code, l["type_bac"]), {})
            seuils: dict[int, float | None] = {a: hist.get(a) for a in ANNEES_HISTORIQUE}
            offres[l["type_bac"]] = Offre(
                type_bac=l["type_bac"],
                formule_texte=l["formule"],
                formule=formule,
                capacite=int(l["capacite"]),
                matiere_exigee=bool(l["matiere_exigee"]),
                seuils=seuils,
            )
        p = lignes[0]
        filieres[code] = Filiere(
            code=code,
            nom=p["filiere"],
            conditions=p["conditions"],
            etablissement=p["etablissement"],
            tutelle=p["tutelle"],
            note_etablissement=p["note_etablissement"],
            restriction=p["restriction"],
            specialites=p["specialites"],
            domaine=p["domaine"],
            page_guide=int(p["page"]),
            offres=offres,
            gouvernorat=lieux.get((p["etablissement"].strip(), p["tutelle"].strip()), ""),
            bonus_geo=code not in sans_bonus,
        )
    return Catalogue(filieres)
