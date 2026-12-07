"""Vecteurs du moteur de recommandation (P4), calculés une fois hors ligne :

- une ligne par filière : vecteur dense BGE-M3 de sa fiche (passages `fiche_filiere` de l'index RAG, moyenne normalisée) ;
- une ligne par sujet et par intérêt : BGE-M3 d'une courte description multilingue (fr + ar + en).

  uv run --extra rag python scripts/vecteurs_reco.py   → data/clean/reco_vecteurs.npz

L'API n'a besoin que de numpy à l'exécution : l'alignement est un produit scalaire entre vecteurs déjà calculés.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import psycopg

sys.path.insert(0, str(Path(__file__).parent))
from construire_rag import API, URL, Encodeur  # noqa: E402

SORTIE = Path(__file__).resolve().parents[1] / "data/clean/reco_vecteurs.npz"
INTERETS = {
    "tech": "technologie, informatique, ingénierie / تكنولوجيا وإعلامية / technology and engineering",
    "science": "sciences fondamentales, recherche, laboratoire / علوم / science and research",
    "sante": "santé, médecine, soins / الصحة والطب / health and medicine",
    "business": "business, gestion, économie, commerce / التصرف والاقتصاد / business and management",
    "creativite": "créativité, arts, design / الفنون والتصميم / creativity, arts and design",
    "aider": "aider les autres, social, éducation / مساعدة الآخرين / helping people",
    "langues": "langues, lettres, traduction / اللغات والآداب / languages and literature",
    "sport": "sport, éducation physique / الرياضة / sport and physical education",
}


def main() -> None:
    with psycopg.connect(URL) as c:
        lignes = c.execute("SELECT code, dense::text FROM passages WHERE genre = 'fiche_filiere' AND dense IS NOT NULL "
                           "ORDER BY code, ordre").fetchall()
    par_code: dict[str, list[np.ndarray]] = {}
    for code, v in lignes:
        par_code.setdefault(code.strip(), []).append(np.array(json.loads(v), dtype=np.float32))
    codes = sorted(par_code)
    F = np.stack([np.mean(par_code[k], axis=0) for k in codes])
    F /= np.linalg.norm(F, axis=1, keepdims=True)
    sujets = json.loads((API / "nlu/sujets.json").read_text(encoding="utf-8"))["sujets"]
    enc = Encodeur()
    textes_s = [f"Filière : {s['libelle']}" for s in sujets]
    S = np.array([d for d, _ in enc.encoder(textes_s)], dtype=np.float32)
    I = np.array([d for d, _ in enc.encoder([f"Intérêt : {t}" for t in INTERETS.values()])], dtype=np.float32)
    np.savez_compressed(SORTIE, codes=np.array(codes), filieres=F.astype(np.float16), sujets_cles=np.array(
        [s["cle"] for s in sujets]), sujets=S.astype(np.float16), interets_cles=np.array(list(INTERETS)),
        interets=I.astype(np.float16))
    print(f"{len(codes)} filières, {len(sujets)} sujets, {len(INTERETS)} intérêts → {SORTIE}")


if __name__ == "__main__":
    main()
