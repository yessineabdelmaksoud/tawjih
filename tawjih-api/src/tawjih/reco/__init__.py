"""Recommandation de filières (P4) : moteur.py ; baseline_front.py garde l'ancienne logique du front pour comparaison."""

from __future__ import annotations

from .moteur import CATEGORIES, POIDS, Item, ProfilReco, evaluer


def depuis_profil(profil) -> ProfilReco:
    return ProfilReco(section=profil.section, notes=dict(profil.notes), interets=list(profil.interets),
                      sujets_aimes=list(profil.sujets_aimes), sujets_refuses=list(profil.sujets_refuses),
                      universites=list(getattr(profil, "universites", [])), gouvernorat=getattr(profil, "gouvernorat", None),
                      mobilite=getattr(profil, "mobilite", "peut_bouger"))


def recommander(profil, ville: str | None = None, interets_requis: list[str] | None = None):
    """(bloc recommandations | None, étapes, textes, suggestions) pour le chat."""
    from tawjih.chat.blocs import ItemReco, Raison, Recommandations
    from tawjih.chat.gabarits import ETAPE, manquantes_fg

    items = evaluer(depuis_profil(profil))
    if ville:
        from tawjih.nlu.vocabulaire import VILLES

        localite = VILLES.get(ville)
        items = [i for i in items if localite and localite in (i.etablissement + " " + i.gouvernorat)]
        if not items:
            return (None, [ETAPE["chercher"]],
                    [f"Je n’ai pas de proposition correspondant à ces critères à {ville}. Veux-tu élargir à une autre ville ?"], [])
    if interets_requis:
        items = [i for i in items if set(interets_requis) & set(i.alignement["interets_correspondants"])]
        if not items:
            return (None, [ETAPE["chercher"]],
                    ["Aucune formation du domaine demandé n’est ouverte à ta section dans ce catalogue avec ces contraintes. Veux-tu élargir le domaine ?"], [])
    correspond = [i for i in items if i.categorie == "correspond"]
    choix = (correspond or [i for i in items if i.categorie in ("ambitieux", "explorer")])[:3]
    if not choix:
        return (None, [ETAPE["chercher"]], ["Ma l9it 7atta filière elli tetnasb m3a les préférences mte3ek. Jarreb "
                                            "tbaddel les universités wala les intérêts."], [])
    notes_ok = not manquantes_fg(profil.section, profil.notes)
    texte = (f"Fama {len(correspond)} filières elli yetnasbou m3a section-ek w les préférences mte3ek. Hedhom "
             f"{len(choix)} bech tebda biha ; pour chacune, je te dis pourquoi." if correspond
             else "Ma fama 7atta filière elli tjema3 kol les préférences mte3ek. Hedhom elli qrab barcha :")
    bloc = Recommandations(codes=[i.code for i in choix], items=[
        ItemReco(code=i.code, categorie=i.categorie, raisons=[Raison(texte=r.texte, champ=r.champ) for r in i.raisons],
                 ecarts=[e.texte for e in i.ecarts]) for i in choix])
    sugg = ([] if notes_ok else ["Na7seb el score mte3i"]) + (
        [f"Compare {choix[0].code} w {choix[1].code}"] if len(choix) >= 2 else [])
    return bloc, [ETAPE["chercher"], *([ETAPE["comparer"]] if notes_ok else [])], [texte], sugg


__all__ = ["CATEGORIES", "POIDS", "Item", "ProfilReco", "depuis_profil", "evaluer", "recommander"]
