"""Logique de recommandation de l'ancien front (data/logique.ts : evaluer + trier « recommandé »), portée telle quelle.

Sert de baseline au moteur de P4 : intérêts du domaine (table écrite à la main), puis marge moyenne au-dessus des
seuils. Aucune contrainte de ville ni similarité sémantique.
"""

from __future__ import annotations

from tawjih.moteur import catalogue

from .scores import fg, resultat

INTERETS_PAR_DOMAINE = {
    "العلوم الصحيحة والتكنولوجيا": ["tech", "science"],
    "الآداب واللغات والمراحل التحضيرية الأدبية": ["langues"],
    "العلوم الإقتصادية وعلوم التصرف": ["business"],
    "الثقافة والفنون الجميلة والفنون والحرف": ["creativite"],
    "علوم الصحة والطب وطب الأسنان والصيدلة": ["sante", "aider"],
    "العلوم الإنسانية والإجتماعية والدينية والتربية": ["aider", "langues"],
    "الهندسة المعمارية والمراحل التحضيرية العلمية": ["science", "tech", "creativite"],
    "العلوم الفلاحية والبيوتكنولوجيا والبيئة": ["science"],
    "السياحة والتنشيط والرياضة والتربية البدنية": ["sport"],
    "العلوم القانونية والعلوم السياسية": ["business"],
}


def classer(section: str, interets: list[str], notes: dict[str, float]) -> list[tuple[str, str, list[str], float]]:
    """(code, catégorie, intérêts communs, marge) pour les filières ouvertes à la section, dans l'ordre du front."""
    fg_ = fg(section, notes)
    out = []
    for f in catalogue().filieres.values():
        if section not in f.offres:
            continue
        communs = [i for i in INTERETS_PAR_DOMAINE.get(f.domaine, []) if i in interets]
        r = resultat(f.code, section, notes, fg_) if fg_ is not None else None
        connus = [s for s in f.offres[section].seuils.values() if s is not None]
        marge = (r.t - sum(connus) / len(connus)) if r and r.t is not None and connus else float("-inf")
        cat = "correspond" if communs else ("repli" if r and r.position == "au-dessus" else "explorer")
        out.append((f.code, cat, communs, marge))
    out.sort(key=lambda x: (-len(x[2]), -x[3], f_nom(x[0]), x[0]))
    return out


def f_nom(code: str) -> str:
    return catalogue().filieres[code].nom
