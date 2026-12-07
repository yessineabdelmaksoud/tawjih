"""Matières du bac tunisien : codes canoniques, alias trouvés dans les documents officiels, libellés."""

from __future__ import annotations

# Code canonique → libellé affiché.
LIBELLES: dict[str, str] = {
    "MG": "Moyenne générale",
    "A": "Arabe",
    "F": "Français",
    "Ang": "Anglais",
    "PH": "Philosophie",
    "HG": "Histoire-géographie",
    "M": "Mathématiques",
    "SP": "Sciences physiques",
    "SVT": "Sciences de la vie et de la terre",
    "Ec": "Économie",
    "Ge": "Gestion",
    "TE": "Technologie",
    "Algo": "Algorithmique et programmation",
    "STI": "Systèmes et technologies de l'information",
    "Info": "Informatique",
    "SB": "Sciences biologiques",
    "SpSport": "Spécialité sport",
    "EP": "Éducation physique",
    "IT": "Italien",
    "All": "Allemand",
    "Esp": "Espagnol",
}

# Variantes d'écriture rencontrées dans le guide et le catalogue officiels.
ALIAS: dict[str, str] = {
    "AR": "A",
    "FR": "F",
    "ANG": "Ang",
    "Inf": "Info",
    "ECO": "Ec",
    "GEST": "Ge",
    "Spt": "SpSport",
    "Sp-sport": "SpSport",
    "ALL": "All",
    "ESP": "Esp",
}

SECTIONS: dict[str, str] = {
    "lettres": "Lettres",
    "mathematiques": "Mathématiques",
    "sciences_experimentales": "Sciences expérimentales",
    "economie_gestion": "Économie et gestion",
    "sciences_techniques": "Sciences techniques",
    "sciences_informatique": "Sciences de l'informatique",
    "sport": "Sport",
}


def canonique(code: str) -> str:
    """Code canonique d'une matière ; KeyError si elle est inconnue."""
    c = ALIAS.get(code, code)
    if c not in LIBELLES:
        raise KeyError(code)
    return c


# ─── Validation des notes contre la section (une seule règle pour l'API, le chat et les outils) ──────────────


class NotesInvalides(ValueError):
    """Notes refusées : matière inconnue, hors de la section, ou note hors de 0–20. `erreurs` dit lesquelles."""

    def __init__(self, erreurs: list[dict]):
        self.erreurs = erreurs
        super().__init__("; ".join(e["message"] for e in erreurs))


def matieres_de_section(section: str) -> frozenset[str]:
    """Matières qu'un bachelier de cette section peut avoir : celles du FG et celles des formules T officielles de
    sa section (options comprises : langue vivante 3, informatique, spécialité sport)."""
    return _matieres_par_section().get(section, frozenset())


def _matieres_par_section() -> dict[str, frozenset[str]]:
    global _CACHE_SECTIONS
    if _CACHE_SECTIONS is None:
        from tawjih.moteur import catalogue, dossier_donnees, regles

        coefs = regles(dossier_donnees() / "clean/regles_2026.json").coefficients_fg
        par: dict[str, set[str]] = {s: set(c) | {"MG"} for s, c in coefs.items()}
        for f in catalogue().filieres.values():
            for sec, o in f.offres.items():
                if o.formule is not None:
                    par.setdefault(sec, {"MG"}).update(o.formule.matieres)
        _CACHE_SECTIONS = {s: frozenset(m) for s, m in par.items()}
    return _CACHE_SECTIONS


_CACHE_SECTIONS: dict[str, frozenset[str]] | None = None


def valider_notes(notes: dict, section: str | None = None) -> dict[str, float]:
    """Notes aux codes canoniques. Lève NotesInvalides (toutes les erreurs d'un coup) plutôt que d'ignorer une
    matière : une note mal rangée donnerait un score faux sans que personne ne le voie."""
    propres: dict[str, float] = {}
    erreurs: list[dict] = []
    permises = matieres_de_section(section) if section else None
    for code, note in (notes or {}).items():
        try:
            c = canonique(str(code))
        except KeyError:
            erreurs.append({"matiere": code, "motif": "matiere_inconnue", "message": f"matière inconnue : {code}"})
            continue
        if permises is not None and c not in permises:
            erreurs.append({"matiere": c, "motif": "hors_section",
                            "message": f"{LIBELLES[c]} ({c}) n'est pas une matière de la section {SECTIONS.get(section, section)}"})
            continue
        try:
            n = float(note)
        except (TypeError, ValueError):
            erreurs.append({"matiere": c, "motif": "note_invalide", "message": f"note illisible pour {c} : {note}"})
            continue
        if not 0 <= n <= 20:
            erreurs.append({"matiere": c, "motif": "hors_bornes", "message": f"note hors de 0–20 pour {c} : {note}"})
            continue
        propres[c] = n
    if erreurs:
        raise NotesInvalides(erreurs)
    return propres
