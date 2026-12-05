"""Traits du classifieur d'intention qui viennent du code : l'intention trouvée par les règles, en one-hot.

Le classifieur apprend ainsi quand croire les règles (elles sont sûres sur certaines formes, perdues sur d'autres)
au lieu de les ignorer. Fonction de module : le modèle sérialisé (joblib) la retrouve à l'import.
"""

from __future__ import annotations

from typing import get_args

import numpy as np
from scipy.sparse import csr_matrix

from .comprendre import comprendre
from .modele import Intention

INTENTIONS = list(get_args(Intention))


def intention_regles(textes) -> csr_matrix:
    lignes = np.arange(len(textes))
    colonnes = [INTENTIONS.index(comprendre(t).intention) for t in textes]
    return csr_matrix((np.ones(len(textes)), (lignes, colonnes)), shape=(len(textes), len(INTENTIONS)))
