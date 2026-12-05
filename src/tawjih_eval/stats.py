"""Statistiques du rapport : intervalles bootstrap, macro-F1, F1 d'ensembles, quantiles de latence."""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence

GRAINE = 2026


def bootstrap(valeurs: Sequence, stat: Callable[[Sequence], float], n: int = 2000, graine: int = GRAINE) -> tuple[float, float]:
    """IC à 95 % par bootstrap percentile (rééchantillonnage des cas)."""
    if not valeurs:
        return (float("nan"), float("nan"))
    r = random.Random(graine)
    k = len(valeurs)
    tirages = sorted(stat([valeurs[r.randrange(k)] for _ in range(k)]) for _ in range(n))
    return tirages[int(0.025 * n)], tirages[int(0.975 * n) - 1]


def moyenne(xs: Sequence[float]) -> float:
    return sum(xs) / len(xs) if xs else float("nan")


def macro_f1(paires: Sequence[tuple[str, str]]) -> float:
    """paires = (attendu, prédit). Moyenne des F1 par classe attendue présente."""
    classes = {a for a, _ in paires}
    f1s = []
    for c in classes:
        vp = sum(1 for a, p in paires if a == c and p == c)
        fp = sum(1 for a, p in paires if a != c and p == c)
        fn = sum(1 for a, p in paires if a == c and p != c)
        f1s.append(2 * vp / (2 * vp + fp + fn) if vp else 0.0)
    return moyenne(f1s)


def f1_ensembles(paires: Sequence[tuple[set, set]]) -> float:
    """F1 micro sur des ensembles d'éléments (slots) : chaque élément attendu/prédit compte une fois."""
    vp = sum(len(a & p) for a, p in paires)
    na = sum(len(a) for a, _ in paires)
    np_ = sum(len(p) for _, p in paires)
    if na + np_ == 0:
        return 1.0
    return 2 * vp / (na + np_)


def quantile(xs: Sequence[float], q: float) -> float:
    if not xs:
        return float("nan")
    s = sorted(xs)
    return s[min(len(s) - 1, int(q * len(s)))]


def kappa(a: Sequence[str], b: Sequence[str]) -> float:
    """κ de Cohen entre deux annotateurs (mêmes items, même ordre)."""
    n = len(a)
    if n == 0:
        return float("nan")
    po = sum(x == y for x, y in zip(a, b)) / n
    cats = set(a) | set(b)
    pe = sum((list(a).count(c) / n) * (list(b).count(c) / n) for c in cats)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)
