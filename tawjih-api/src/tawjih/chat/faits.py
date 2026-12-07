"""Journal de faits → profil, et mise à jour du journal à partir d'un tour compris.

Clés : `section`, `note:<code matière>`, `interet:<id>`, `gout:<clé de sujet>` (valeur `positive` | `negative`),
`universite:<nom officiel>`, `gouvernorat`, `mobilite` (`reste` | `peut_bouger`). Rien d'autre : ni nom, ni contact, ni
état émotionnel.
La ville citée dans un message est un filtre de la demande, pas un fait sur l'élève : elle vit dans le contexte de
la conversation (service.py), pas ici.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from tawjih.moteur.matieres import SECTIONS
from tawjih.nlu import Comprehension, ProfilConnu, sujets

from .blocs import Confirmation
from .memoire import Fait, Memoire

INTERETS_LABEL = {
    "tech": "Technologie", "science": "Sciences", "sante": "Santé", "business": "Business", "creativite": "Créativité",
    "aider": "Aider les autres", "langues": "Langues", "sport": "Sport",
}


@dataclass
class Profil:
    section: str | None = None
    notes: dict[str, float] = field(default_factory=dict)
    interets: list[str] = field(default_factory=list)
    sujets_aimes: list[str] = field(default_factory=list)
    sujets_refuses: list[str] = field(default_factory=list)
    universites: list[str] = field(default_factory=list)
    gouvernorat: str | None = None
    mobilite: str = "peut_bouger"
    statuts: dict[str, str] = field(default_factory=dict)

    def connu(self) -> ProfilConnu:
        return ProfilConnu(section=self.section, notes=self.notes, interets=self.interets)  # type: ignore[arg-type]


def actifs(faits: list[Fait]) -> dict[str, Fait]:
    """Le fait actif le plus récent de chaque clé."""
    out: dict[str, Fait] = {}
    for f in faits:
        if f.actif:
            out[f.cle] = f
    return out


def profil(faits: list[Fait]) -> Profil:
    p = Profil()
    for cle, f in actifs(faits).items():
        p.statuts[cle] = f.statut
        if cle == "section":
            p.section = f.valeur
        elif cle.startswith("note:"):
            p.notes[cle[5:]] = float(f.valeur)
        elif cle.startswith("interet:") and f.valeur:
            p.interets.append(cle[8:])
        elif cle.startswith("gout:"):
            (p.sujets_aimes if f.valeur == "positive" else p.sujets_refuses).append(cle[5:])
        elif cle.startswith("universite:") and f.valeur:
            p.universites.append(cle[11:])
        elif cle == "gouvernorat":
            p.gouvernorat = f.valeur
        elif cle == "mobilite":
            p.mobilite = f.valeur
    return p


def libelle(cle: str, valeur: Any) -> str:
    if cle == "section":
        return SECTIONS.get(valeur, str(valeur))
    if cle.startswith("note:"):
        return f"{cle[5:]} = {valeur}"
    if cle.startswith("interet:"):
        return INTERETS_LABEL.get(cle[8:], cle[8:])
    if cle.startswith("universite:"):
        return cle[11:]
    if cle == "mobilite":
        return "peut changer de ville" if valeur == "peut_bouger" else "reste dans sa région"
    if cle.startswith("gout:"):
        s = sujets().get(cle[5:])
        return f"{'aime' if valeur == 'positive' else 'ne veut pas'} {s.libelle if s else cle[5:]}"
    return str(valeur)


def _ecrire(mem: Memoire, eleve: str, cle: str, valeur: Any, statut: str, source: str, tour_id: int | None,
            existants: dict[str, Fait]) -> Confirmation | None:
    """Ajoute un fait. Contredit un fait confirmé → `a_confirmer` et une demande de confirmation.
    Une clé invalide n'est jamais écrite (la NLU ne produit que des listes fermées : c'est un garde-fou)."""
    if not cle_valide(cle, valeur):
        import logging

        logging.getLogger(__name__).warning("fait refusé : clé ou valeur invalide (%s)", cle.split(":")[0])
        return None
    ancien = existants.get(cle)
    if ancien is not None and ancien.valeur == valeur:
        if ancien.statut == "deduit" and statut == "confirme":
            mem.fixer_statut(ancien.id, "confirme")
        return None
    if ancien is not None and ancien.statut == "confirme":
        if statut == "deduit":
            return None  # une déduction ne remet jamais en cause ce que l'élève a confirmé
        nouveau = mem.ajouter_fait(eleve, cle, valeur, "a_confirmer", source, tour_id)
        return Confirmation(id=uuid.uuid4().hex[:12], fait_id=nouveau.id, cle=cle,
                            ancienne=libelle(cle, ancien.valeur), nouvelle=libelle(cle, valeur))
    nouveau = mem.ajouter_fait(eleve, cle, valeur, statut, source, tour_id)  # type: ignore[arg-type]
    if ancien is not None:
        mem.marquer_remplace(ancien.id, nouveau.id)
    existants[cle] = nouveau
    return None


def enregistrer(mem: Memoire, eleve: str, c: Comprehension, tour_id: int | None) -> list[Confirmation]:
    """Ce que le message apprend sur l'élève. Rien pour la détresse ni le hors-sujet, rien pour un nombre sans sens."""
    if c.intention in ("detresse", "hors_sujet"):
        return []
    existants = actifs(mem.faits(eleve))
    demandes: list[Confirmation] = []

    def ecrire(cle, valeur, statut, source="message"):
        d = _ecrire(mem, eleve, cle, valeur, statut, source, tour_id, existants)
        if d:
            demandes.append(d)

    if c.section:
        ecrire("section", c.section, "confirme")
    for m, n in c.notes.items():
        ecrire(f"note:{m}", float(n), "confirme")
    for p in c.preferences:
        ecrire(f"gout:{p.sujet}", p.polarite, "confirme")
    # Intérêts : déduits (d'un goût déclaré ou d'une recherche par domaine), jamais d'une simple question.
    for i in c.interets:
        ecrire(f"interet:{i}", True, "deduit", "deduit_du_message")
    return demandes


class FaitInvalide(ValueError):
    pass


def hors_section(section: str | None, cle: str, valeur: Any) -> list[dict]:
    """Erreurs si `cle` est une note qui ne va pas avec la section (vide sinon). Une section qui change ne
    supprime pas les anciennes notes : elles restent visibles et corrigeables sur la page profil."""
    if not cle.startswith("note:") or valeur is None:
        return []
    from tawjih.moteur.matieres import NotesInvalides, valider_notes

    try:
        valider_notes({cle.split(":", 1)[1]: valeur}, section)
    except NotesInvalides as x:
        return x.erreurs
    return []


def choisir(mem: Memoire, eleve: str, cle: str, valeur: Any, source: str = "choix") -> None:
    """L'élève choisit ou corrige lui-même (carte de clarification, page profil) : confirmé, remplace l'ancien.
    Une clé ou une valeur invalide (matière inconnue, note hors 0–20…) est refusée : FaitInvalide."""
    if not cle_valide(cle, valeur):
        raise FaitInvalide(f"clé ou valeur invalide : {cle}")
    existants = actifs(mem.faits(eleve))
    ancien = existants.get(cle)
    if ancien is not None and ancien.valeur == valeur:
        if ancien.statut != "confirme":
            mem.fixer_statut(ancien.id, "confirme")
        return
    nouveau = mem.ajouter_fait(eleve, cle, valeur, "confirme", source, None)
    if ancien is not None:
        mem.marquer_remplace(ancien.id, nouveau.id)


def confirmer(mem: Memoire, eleve: str, fait_id: int, accepte: bool) -> Fait | None:
    """Réponse à une demande de confirmation : le nouveau fait remplace l'ancien (gardé, marqué remplacé) ou est rejeté."""
    f = next((x for x in mem.faits(eleve) if x.id == fait_id), None)
    if f is None or f.statut != "a_confirmer":
        return None
    if not accepte:
        mem.rejeter(f.id)
        return f
    ancien = actifs(mem.faits(eleve)).get(f.cle)
    mem.fixer_statut(f.id, "confirme")
    if ancien is not None:
        mem.marquer_remplace(ancien.id, f.id)
    return f


def oublier(mem: Memoire, eleve: str, cle: str) -> bool:
    f = actifs(mem.faits(eleve)).get(cle)
    if f is None:
        return False
    mem.rejeter(f.id)
    return True


def cle_valide(cle: str, valeur: Any) -> bool:
    """Seules ces clés existent : rien sur l'état émotionnel, rien d'identifiant."""
    from tawjih.moteur.matieres import LIBELLES

    from tawjih.moteur import catalogue

    if valeur is None:
        return cle in ("section", "gouvernorat", "mobilite") or cle.split(":", 1)[0] in ("note", "interet", "gout",
                                                                                          "universite")
    if cle == "section":
        return valeur in SECTIONS
    if cle == "mobilite":
        return valeur in ("reste", "peut_bouger")
    if cle == "gouvernorat":
        return valeur in {f.gouvernorat for f in catalogue().filieres.values() if f.gouvernorat}
    genre, _, nom = cle.partition(":")
    if genre == "note":
        return nom in LIBELLES and isinstance(valeur, (int, float)) and 0 <= float(valeur) <= 20
    if genre == "interet":
        return nom in INTERETS_LABEL and valeur is True
    if genre == "gout":
        return nom in sujets() and valeur in ("positive", "negative")
    if genre == "universite":
        return valeur is True and nom in {f.tutelle for f in catalogue().filieres.values()}
    return False
