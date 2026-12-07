"""Entraîne le classifieur d'intention et calibre les seuils de la cascade NLU.

Données : ../tawjih-data/data/clean/nlu_entrainement.jsonl (messages réécrits de posts 2020–2025 + synthétiques).
Le dev et le test de tawjih-eval ne servent PAS ici : la calibration se fait sur une part de validation (20 %)
de ces messages. Le test reste mesuré une fois, après.

    uv sync --extra cascade
    uv run scripts/entrainer_nlu.py                 # avec l'intention des règles comme trait
    uv run scripts/entrainer_nlu.py --sans-regles   # ablation : TF-IDF seul

Sorties : src/tawjih/nlu/modeles/intention.joblib (TF-IDF + régression logistique),
          src/tawjih/nlu/modeles/cascade.json (seuils, précision des règles par intention, mesures de validation).
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import GridSearchCV, train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import FunctionTransformer

from tawjih.nlu.comprendre import comprendre as regles
from tawjih.nlu.texte import normaliser
from tawjih.nlu.traits import intention_regles

RACINE = Path(__file__).resolve().parents[1]
DONNEES = RACINE.parent / "tawjih-data/data/clean/nlu_entrainement.jsonl"
MODELES = RACINE / "src/tawjih/nlu/modeles"
GRAINE = 2026
CIBLE_PRECISION = 0.90  # exactitude visée sur les messages que la cascade tranche sans LLM
RAPPEL_DETRESSE = 0.95  # part des détresses de validation que le filet doit attraper


def pipeline(C: float = 3.0, regles_en_trait: bool = True) -> Pipeline:
    traits = [("regles", FunctionTransformer(intention_regles))] if regles_en_trait else []
    return Pipeline([
        ("traits", FeatureUnion([*traits,
            ("caracteres", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True)),
            ("mots", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), min_df=2, sublinear_tf=True,
                                     token_pattern=r"(?u)\b\w+\b")),
        ])),
        ("lr", LogisticRegression(C=C, class_weight="balanced", max_iter=3000)),
    ])


def main() -> None:
    avec_regles = "--sans-regles" not in sys.argv
    d = [json.loads(l) for l in DONNEES.read_text(encoding="utf-8").splitlines() if l.strip()]
    X = [normaliser(x["message"]) for x in d]
    y = [x["intention"] for x in d]
    i_tr, i_va = train_test_split(range(len(d)), test_size=0.2, random_state=GRAINE, stratify=y)
    Xtr, ytr = [X[i] for i in i_tr], [y[i] for i in i_tr]
    Xva, yva = [X[i] for i in i_va], [y[i] for i in i_va]
    print(f"{len(d)} messages : {len(Xtr)} entraînement, {len(Xva)} validation")

    g = GridSearchCV(pipeline(regles_en_trait=avec_regles), {"lr__C": [1, 3, 10, 30]}, cv=5, scoring="f1_macro", n_jobs=-1).fit(Xtr, ytr)
    C = g.best_params_["lr__C"]
    clf = g.best_estimator_
    sans = pipeline(C, regles_en_trait=False).fit(Xtr, ytr)
    print(f"ablation, sans l'intention des règles en trait : exactitude {accuracy_score(yva, sans.predict(Xva)):.3f}"
          f" F1 macro {f1_score(yva, sans.predict(Xva), average='macro'):.3f}")
    proba = clf.predict_proba(Xva)
    classes = list(clf.classes_)
    p_max = proba.max(1)
    y_clf = [classes[k] for k in proba.argmax(1)]

    y_reg = [regles(d[i]["message"]).intention for i in i_va]
    # Précision des règles par intention prédite : c'est leur « confiance ».
    par = defaultdict(list)
    for p, v in zip(y_reg, yva):
        par[p].append(p == v)
    precision = {k: round(sum(v) / len(v), 3) for k, v in par.items() if len(v) >= 5}
    conf_r = np.array([precision.get(p, 0.0) for p in y_reg])

    # Filet détresse : le seuil le plus haut qui attrape RAPPEL_DETRESSE des détresses de validation.
    k_det = classes.index("detresse")
    p_det = proba[:, k_det]
    det = np.array([v == "detresse" for v in yva])
    seuil_det = 0.5
    for s in np.arange(0.5, 0.0, -0.01):
        if (p_det[det] >= s).mean() >= RAPPEL_DETRESSE:
            seuil_det = round(float(s), 2)
            break
    alerte = (p_det >= seuil_det) & np.array([r != "detresse" for r in y_reg])

    def cascade(tr: float, tc: float, repli: str = "classifieur"):
        """(intention finale sans LLM, masque « envoyé au LLM »). `repli` : qui tranche un doute sans LLM."""
        fin, llm = [], []
        for j in range(len(yva)):
            if conf_r[j] >= tr and not alerte[j]:
                fin.append(y_reg[j]); llm.append(False)
            elif p_max[j] >= tc and not alerte[j]:
                fin.append(y_clf[j]); llm.append(False)
            else:
                llm.append(True)
                if repli == "regles":
                    fin.append(y_reg[j])
                elif repli == "plus_sur":
                    fin.append(y_reg[j] if conf_r[j] >= p_max[j] else y_clf[j])
                else:
                    fin.append(y_clf[j])
        return np.array(fin), np.array(llm)

    yv = np.array(yva)
    meilleur = None
    for tr in np.arange(0.5, 1.001, 0.05):
        for tc in np.arange(0.3, 0.96, 0.05):
            fin, llm = cascade(tr, tc)
            garde = ~llm
            if garde.sum() == 0:
                continue
            prec_garde = (fin[garde] == yv[garde]).mean()
            if prec_garde >= CIBLE_PRECISION:
                cle = (llm.mean(), -(fin == yv).mean())  # le moins d'appels LLM, puis la meilleure exactitude
                if meilleur is None or cle < meilleur[0]:
                    meilleur = (cle, round(float(tr), 2), round(float(tc), 2))
    if meilleur is None:
        sys.exit("aucun réglage n'atteint la précision visée")
    _, tr, tc = meilleur
    # Sans LLM, qui tranche les doutes ? Celui qui a raison le plus souvent sur la validation.
    replis = {r: float((cascade(tr, tc, r)[0] == yv).mean()) for r in ("classifieur", "regles", "plus_sur")}
    repli = max(replis, key=replis.get)
    print("repli sans LLM, exactitude :", {k: round(v, 3) for k, v in replis.items()}, "→", repli)
    fin, llm = cascade(tr, tc, repli)

    courbe = []
    for tc_ in np.arange(0.3, 0.96, 0.05):
        f, l = cascade(tr, tc_)
        courbe.append({"seuil_classifieur": round(float(tc_), 2), "part_llm": round(float(l.mean()), 3),
                       "exactitude_sans_llm": round(float((f[~l] == yv[~l]).mean()), 3) if (~l).any() else None})

    reel = np.array([d[i]["origine"] == "reddit_reecrit" for i in i_va])
    mesures = {
        "validation_reddit_seulement": {
            "messages": int(reel.sum()),
            "regles": round(float((np.array(y_reg) == yv)[reel].mean()), 3),
            "classifieur": round(float((np.array(y_clf) == yv)[reel].mean()), 3),
            "cascade_sans_llm": round(float((fin == yv)[reel].mean()), 3),
        },
        "regles": {"exactitude": round(accuracy_score(yva, y_reg), 3),
                   "f1_macro": round(f1_score(yva, y_reg, average="macro"), 3)},
        "classifieur": {"exactitude": round(accuracy_score(yva, y_clf), 3),
                        "f1_macro": round(f1_score(yva, y_clf, average="macro"), 3), "C": C},
        "cascade_sans_llm": {"exactitude": round(float((fin == yv).mean()), 3),
                             "f1_macro": round(f1_score(yva, list(fin), average="macro"), 3)},
        "part_envoyee_au_llm": round(float(llm.mean()), 3),
        "exactitude_hors_llm": round(float((fin[~llm] == yv[~llm]).mean()), 3),
        "detresse": {"seuil": seuil_det,
                     "rappel_intention": round(float((fin[det] == "detresse").mean()), 3),
                     "rappel_intention_ou_alerte": round(float(((fin == "detresse") | alerte)[det].mean()), 3),
                     "alertes_hors_detresse": int((alerte & ~det).sum())},
        "courbe": courbe,
    }
    print(json.dumps({k: v for k, v in mesures.items() if k != "courbe"}, ensure_ascii=False, indent=1))

    # Modèle final : réentraîné sur toutes les données, mêmes réglages.
    final = pipeline(C, regles_en_trait=avec_regles).fit(X, y)
    MODELES.mkdir(parents=True, exist_ok=True)
    joblib.dump(final, MODELES / "intention.joblib", compress=3)
    (MODELES / "cascade.json").write_text(json.dumps({
        "date": date.today().isoformat(),
        "donnees": {"messages": len(d), "validation": len(Xva), "intentions": dict(Counter(y))},
        "regles_en_trait": avec_regles,
        "seuils": {"regles": tr, "classifieur": tc, "detresse": seuil_det},
        "repli_sans_llm": repli,
        "precision_regles": precision,
        "validation": mesures,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"→ {MODELES.relative_to(RACINE)}/intention.joblib, cascade.json (seuils règles {tr}, classifieur {tc},"
          f" détresse {seuil_det})")


if __name__ == "__main__":
    main()
