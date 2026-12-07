"""Lecture sûre des formules de score T du guide officiel (« FG+(M+SP)/2 », « FG+(2AR+ANG+F)/4 »…).

Pas d'eval : un petit analyseur à descente récursive qui n'accepte que des nombres,
des codes de matière connus, FG, + - * /, des parenthèses et Max/Min.

Grammaire :
  expr    := terme (('+' | '-') terme)*
  terme   := facteur (('*' | '/') facteur)*
  facteur := '-' facteur | NOMBRE [primaire]   (« 2AR » = 2 × AR)
           | primaire
  primaire:= IDENT | FONCTION '(' expr (',' expr)* ')' | '(' expr ')'
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Union

from .matieres import canonique

FONCTIONS = {"Max": max, "Min": min}
_JETON = re.compile(r"\s*(?:(\d+(?:\.\d+)?)|(Sp-sport|[A-Za-z]+)|(.))")


class FormuleInvalide(ValueError):
    pass


@dataclass(frozen=True)
class Nombre:
    valeur: float


@dataclass(frozen=True)
class Variable:
    code: str  # "FG" ou code canonique de matière


@dataclass(frozen=True)
class Operation:
    op: str
    gauche: "Noeud"
    droite: "Noeud"


@dataclass(frozen=True)
class Oppose:
    valeur: "Noeud"


@dataclass(frozen=True)
class Appel:
    fonction: str
    arguments: tuple["Noeud", ...]


Noeud = Union[Nombre, Variable, Operation, Oppose, Appel]


def _jetons(texte: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    pos = 0
    texte = texte.strip()
    while pos < len(texte):
        m = _JETON.match(texte, pos)
        if not m or m.end() == pos:
            break
        nombre, ident, autre = m.groups()
        if nombre:
            out.append(("nombre", nombre))
        elif ident:
            out.append(("ident", ident))
        elif autre.strip():
            if autre not in "+-*/(),":
                raise FormuleInvalide(f"caractère interdit « {autre} » dans « {texte} »")
            out.append(("symbole", autre))
        pos = m.end()
    return out


class _Analyseur:
    def __init__(self, texte: str) -> None:
        self.texte = texte
        self.jetons = _jetons(texte)
        self.i = 0

    def voir(self) -> tuple[str, str] | None:
        return self.jetons[self.i] if self.i < len(self.jetons) else None

    def prendre(self, attendu: str | None = None) -> tuple[str, str]:
        j = self.voir()
        if j is None or (attendu is not None and j[1] != attendu):
            raise FormuleInvalide(f"« {attendu or 'expression'} » attendu dans « {self.texte} »")
        self.i += 1
        return j

    def expr(self) -> Noeud:
        n = self.terme()
        while (j := self.voir()) and j[1] in ("+", "-"):
            self.i += 1
            n = Operation(j[1], n, self.terme())
        return n

    def terme(self) -> Noeud:
        n = self.facteur()
        while (j := self.voir()) and j[1] in ("*", "/"):
            self.i += 1
            n = Operation(j[1], n, self.facteur())
        return n

    def facteur(self) -> Noeud:
        j = self.voir()
        if j is None:
            raise FormuleInvalide(f"formule incomplète : « {self.texte} »")
        if j[1] == "-":
            self.i += 1
            return Oppose(self.facteur())
        if j[0] == "nombre":
            self.i += 1
            n: Noeud = Nombre(float(j[1]))
            suivant = self.voir()
            if suivant and (suivant[0] == "ident" or suivant[1] == "("):
                n = Operation("*", n, self.primaire())  # coefficient implicite
            return n
        return self.primaire()

    def primaire(self) -> Noeud:
        type_, val = self.prendre()
        if type_ == "ident":
            if val in FONCTIONS:
                self.prendre("(")
                args = [self.expr()]
                while (j := self.voir()) and j[1] == ",":
                    self.i += 1
                    args.append(self.expr())
                self.prendre(")")
                return Appel(val, tuple(args))
            if val == "FG":
                return Variable("FG")
            try:
                return Variable(canonique(val))
            except KeyError:
                raise FormuleInvalide(f"matière inconnue « {val} » dans « {self.texte} »") from None
        if val == "(":
            n = self.expr()
            self.prendre(")")
            return n
        raise FormuleInvalide(f"« {val} » inattendu dans « {self.texte} »")


@dataclass(frozen=True)
class Formule:
    texte: str
    arbre: Noeud

    @property
    def matieres(self) -> frozenset[str]:
        """Matières (hors FG) nécessaires au calcul."""
        return frozenset(v for v in _variables(self.arbre) if v != "FG")

    def evaluer(self, valeurs: dict[str, float]) -> float:
        return _evaluer(self.arbre, valeurs)


def lire(texte: str) -> Formule:
    a = _Analyseur(texte)
    arbre = a.expr()
    if a.voir() is not None:
        raise FormuleInvalide(f"texte en trop après « {a.voir()[1]} » dans « {texte} »")
    return Formule(texte, arbre)


def _variables(n: Noeud) -> set[str]:
    if isinstance(n, Variable):
        return {n.code}
    if isinstance(n, Operation):
        return _variables(n.gauche) | _variables(n.droite)
    if isinstance(n, Oppose):
        return _variables(n.valeur)
    if isinstance(n, Appel):
        return set().union(*(_variables(a) for a in n.arguments))
    return set()


def _evaluer(n: Noeud, v: dict[str, float]) -> float:
    if isinstance(n, Nombre):
        return n.valeur
    if isinstance(n, Variable):
        return v[n.code]
    if isinstance(n, Oppose):
        return -_evaluer(n.valeur, v)
    if isinstance(n, Appel):
        return FONCTIONS[n.fonction](*(_evaluer(a, v) for a in n.arguments))
    g, d = _evaluer(n.gauche, v), _evaluer(n.droite, v)
    if n.op == "+":
        return g + d
    if n.op == "-":
        return g - d
    if n.op == "*":
        return g * d
    return g / d
