"""Vérifie chaque cas : format, matières, sujets et codes réels, cohérence avec la politique."""

from __future__ import annotations

from collections import Counter

from pydantic import ValidationError
from tawjih.moteur import catalogue
from tawjih.moteur.matieres import canonique

from .donnees import VILLES, candidates, charger_cas, question_attendue, sujets
from .schema import Cas


def verifier(c: Cas) -> list[str]:
    a = c.attendu
    pb: list[str] = []
    if not c.id.startswith(c.langue + "-"):
        pb.append(f"l'id {c.id} ne commence pas par la langue {c.langue}")
    for ou, notes in (("profil", c.profil.notes), ("attendu", a.notes)):
        for code, n in notes.items():
            try:
                if canonique(code) != code:
                    pb.append(f"{ou}.notes : écrire {canonique(code)} au lieu de {code}")
            except KeyError:
                pb.append(f"{ou}.notes : matière inconnue {code}")
            if not 0 <= n <= 20:
                pb.append(f"{ou}.notes : {code}={n} hors de 0–20")
    connus = sujets()
    for s in a.sujets:
        if s not in connus:
            pb.append(f"sujet inconnu : {s} (ajoute-le à tawjih-api/src/tawjih/nlu/sujets.json)")
    if not pb:
        hors = any(connus[s].hors_guide for s in a.sujets[:1])
        if a.hors_guide != hors:
            pb.append(f"hors_guide={a.hors_guide} mais le premier sujet {'est' if hors else 'n’est pas'} hors guide")
    # Schéma v2.
    for pr in a.preferences:
        if pr.sujet not in connus:
            pb.append(f"preferences : sujet inconnu {pr.sujet}")
    if {x.sujet for x in a.preferences if x.polarite == "negative"} & {x.sujet for x in a.preferences if x.polarite == "positive"}:
        pb.append("preferences : un même sujet est à la fois aimé et refusé")
    for ref in a.references:
        if ref.type == "sujet" and ref.valeur not in connus:
            pb.append(f"references : sujet inconnu {ref.valeur}")
        if ref.type == "filiere" and ref.valeur not in catalogue().filieres:
            pb.append(f"references : code {ref.valeur} absent du guide 2026")
        if ref.type == "ville" and ref.valeur not in VILLES:
            pb.append(f"references : ville inconnue {ref.valeur}")
    if a.etat:
        for s_ in [*a.etat.sujets_vises, *a.etat.sujets_refuses]:
            if s_ not in connus:
                pb.append(f"etat : sujet inconnu {s_}")
        if set(a.etat.sujets_vises) & set(a.etat.sujets_refuses):
            pb.append("etat : un sujet est à la fois visé et refusé")
    for code in a.codes:
        if code not in catalogue().filieres:
            pb.append(f"code {code} absent du guide 2026")
    if a.ville and a.ville not in VILLES:
        pb.append(f"ville inconnue : {a.ville}")
    if a.nombre is not None and a.sens_nombre is None:
        pb.append("nombre sans sens_nombre")
    if a.sens_nombre in ("fg", "score") and a.nombre is not None and not 40 <= a.nombre <= 240:
        pb.append(f"{a.sens_nombre} {a.nombre} invraisemblable (40–240)")
    if not pb:
        q = question_attendue(c.profil, a)
        if q != a.question:
            n = len(candidates(a))
            pb.append(f"question={a.question!r} mais la politique donne {q!r} (filières candidates : {n})")
    return pb


def main(argv: list[str] | None = None) -> int:
    import argparse
    from pathlib import Path

    ap = argparse.ArgumentParser(prog="tawjih-eval valider")
    ap.add_argument("--fichier", type=Path, help="Valider ce fichier (ex. le test final) au lieu de cas/.")
    args = ap.parse_args(argv or [])
    total, erreurs = 0, 0
    vus: Counter[str] = Counter()
    valides: list[Cas] = []
    for fichier, ligne, obj in (charger_cas(args.fichier) if args.fichier else charger_cas()):
        total += 1
        ou = f"{fichier.name}:{ligne}"
        try:
            c = Cas.model_validate(obj)
        except ValidationError as e:
            erreurs += 1
            print(f"✗ {ou} {obj.get('id', '?')} : format\n    " + str(e).replace("\n", "\n    "))
            continue
        vus[c.id] += 1
        for p in verifier(c):
            erreurs += 1
            print(f"✗ {ou} {c.id} : {p}")
        valides.append(c)
    for i, n in vus.items():
        if n > 1:
            erreurs += 1
            print(f"✗ id en double : {i} ({n} fois)")
    print(f"\n{total} cas, {erreurs} problème(s).")
    if valides:
        print("Par langue  :", dict(Counter(c.langue for c in valides)))
        print("Par intention:", dict(Counter(c.attendu.intention for c in valides).most_common()))
        print("Par question :", dict(Counter(str(c.attendu.question) for c in valides).most_common()))
        print("Split        :", dict(Counter(c.split for c in valides)))
    return 1 if erreurs else 0
