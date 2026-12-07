"""Expérience : un encodeur (BGE-M3 gelé + régression logistique) fait-il mieux que TF-IDF pour l'intention ?

Même découpe entraînement / validation que tawjih-api/scripts/entrainer_nlu.py (graine 2026, 20 %), plus le dev
de tawjih-eval comme second jeu (le test n'est pas touché). On compare exactitude, F1 macro et temps par message.

    uv sync --extra rag
    uv run scripts/experience_encodeur.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline

sys.path.insert(0, str(Path(__file__).parent))
from construire_rag import Encodeur, normaliser  # noqa: E402

RACINE = Path(__file__).resolve().parents[1]
GRAINE = 2026


def tfidf(C: float) -> Pipeline:
    return Pipeline([
        ("traits", FeatureUnion([
            ("caracteres", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True)),
            ("mots", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), min_df=2, sublinear_tf=True,
                                     token_pattern=r"(?u)\b\w+\b")),
        ])),
        ("lr", LogisticRegression(C=C, class_weight="balanced", max_iter=3000)),
    ])


def main() -> None:
    d = [json.loads(l) for l in (RACINE / "data/clean/nlu_entrainement.jsonl").open(encoding="utf-8") if l.strip()]
    y = [x["intention"] for x in d]
    i_tr, i_va = train_test_split(range(len(d)), test_size=0.2, random_state=GRAINE, stratify=y)
    dev = [json.loads(l) for f in (RACINE.parent / "tawjih-eval/cas").glob("*.jsonl") for l in f.open(encoding="utf-8")
           if l.strip() and json.loads(l)["split"] == "dev"]
    jeux = {"validation": ([d[i]["message"] for i in i_va], [y[i] for i in i_va]),
            "dev tawjih-eval": ([x["message"] for x in dev], [x["attendu"]["intention"] for x in dev])}
    Xtr, ytr = [d[i]["message"] for i in i_tr], [y[i] for i in i_tr]
    C = json.loads((RACINE.parent / "tawjih-api/src/tawjih/nlu/modeles/cascade.json").read_text())[
        "validation"]["classifieur"]["C"]

    t = tfidf(C).fit([normaliser(m) for m in Xtr], ytr)
    enc = Encodeur()

    def emb(textes: list[str]) -> np.ndarray:
        return np.array([v for i in range(0, len(textes), 32) for v, _ in enc.encoder(textes[i:i + 32], 256)])

    debut = time.perf_counter()
    Etr = emb(Xtr)
    ms_enc = 1000 * (time.perf_counter() - debut) / len(Xtr)
    e = LogisticRegression(C=10, class_weight="balanced", max_iter=3000).fit(Etr, ytr)

    print(f"entraînement {len(Xtr)} messages ; encodeur {ms_enc:.0f} ms/message (CPU, par lots de 32)")
    for nom, (X, yv) in jeux.items():
        debut = time.perf_counter()
        p_t = t.predict([normaliser(m) for m in X])
        ms_t = 1000 * (time.perf_counter() - debut) / len(X)
        E = emb(X)
        p_e = e.predict(E)
        # Mélange : moyenne des probabilités des deux modèles.
        cl = list(t.classes_)
        assert cl == list(e.classes_)
        p_m = np.array(cl)[(t.predict_proba([normaliser(m) for m in X]) + e.predict_proba(E)).argmax(1)]
        print(f"\n{nom} ({len(X)} messages)")
        for n, p in (("TF-IDF", p_t), ("BGE-M3 gelé", p_e), ("moyenne des deux", p_m)):
            print(f"  {n:18s} exactitude {accuracy_score(yv, p):.3f}  F1 macro {f1_score(yv, p, average='macro'):.3f}")
        print(f"  temps TF-IDF {ms_t:.2f} ms/message")


if __name__ == "__main__":
    main()
