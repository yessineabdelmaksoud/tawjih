"""Benchmark P1 : intention par encodeur (BGE-M3) pour tawjih-eval, gelé ou affiné. CPU seulement.

Entraînement : data/clean/nlu_entrainement.jsonl, même découpe que tawjih-api/scripts/entrainer_nlu.py (graine 2026,
20 % de validation). Les réglages (C, nombre d'époques) se choisissent sur la validation, JAMAIS sur dev/dev2.
Sortie, lue par `tawjih-eval benchmark executer bge_gele bge_affine` :
  tawjih-eval/resultats/p1/intentions-{bge_gele,bge_affine}.jsonl   {id, intention, confiance, alerte, ms}
  tawjih-eval/resultats/p1/intentions-*.meta.json                   réglages, scores de validation, durée

  uv sync --extra rag && uv run scripts/benchmark_encodeurs.py [--gele | --affine]
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split

RACINE = Path(__file__).resolve().parents[1]
SORTIE = RACINE.parent / "tawjih-eval/resultats/p1"
GRAINE = 2026
COUCHES_AFFINEES = 4
MAX_LEN = 96


def donnees():
    d = [json.loads(l) for l in (RACINE / "data/clean/nlu_entrainement.jsonl").open(encoding="utf-8") if l.strip()]
    y = [x["intention"] for x in d]
    i_tr, i_va = train_test_split(range(len(d)), test_size=0.2, random_state=GRAINE, stratify=y)
    cas = [json.loads(l) for f in sorted((RACINE.parent / "tawjih-eval/cas").glob("*.jsonl"))
           for l in f.open(encoding="utf-8") if l.strip()]
    cas = [c for c in cas if c["split"] in ("dev", "dev2")]
    return ([d[i]["message"] for i in i_tr], [y[i] for i in i_tr],
            [d[i]["message"] for i in i_va], [y[i] for i in i_va], cas)


def charger():
    import torch
    from huggingface_hub import snapshot_download
    from transformers import AutoModel, AutoTokenizer

    dossier = snapshot_download("BAAI/bge-m3", allow_patterns=["*.json", "*.bin", "*.model"], local_files_only=True)
    torch.set_num_threads(os.cpu_count() or 4)
    tok = AutoTokenizer.from_pretrained(dossier)
    modele = AutoModel.from_pretrained(dossier, attn_implementation="eager").eval()
    return torch, tok, modele


def ecrire(nom, cas, classes, proba, ms, meta):
    SORTIE.mkdir(parents=True, exist_ok=True)
    k_det = classes.index("detresse")
    seuil = meta["seuil_alerte_detresse"]
    with (SORTIE / f"intentions-{nom}.jsonl").open("w", encoding="utf-8") as f:
        for c, p, t in zip(cas, proba, ms):
            k = int(p.argmax())
            f.write(json.dumps({"id": c["id"], "intention": classes[k], "confiance": round(float(p[k]), 3),
                                "alerte": bool(p[k_det] >= seuil), "ms": round(t, 1)}) + "\n")
    (SORTIE / f"intentions-{nom}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print(f"→ {SORTIE / f'intentions-{nom}.jsonl'}")


def seuil_detresse(classes, proba_va, yva, rappel=0.95) -> float:
    k = classes.index("detresse")
    det = np.array([v == "detresse" for v in yva])
    for s in np.arange(0.5, 0.0, -0.01):
        if (proba_va[det, k] >= s).mean() >= rappel:
            return round(float(s), 2)
    return 0.05


def latence(fonction, messages, n=60) -> float:
    """ms par message, un message à la fois (comme en service), médiane sur n messages."""
    t = []
    for m in messages[:n]:
        t0 = time.perf_counter()
        fonction([m])
        t.append(1000 * (time.perf_counter() - t0))
    return float(np.median(t))


def gele(torch, tok, modele, Xtr, ytr, Xva, yva, cas):
    def emb(textes, lot=32):
        out = []
        with torch.inference_mode():
            for i in range(0, len(textes), lot):
                x = tok(textes[i:i + lot], padding=True, truncation=True, max_length=MAX_LEN, return_tensors="pt")
                out.append(torch.nn.functional.normalize(modele(**x).last_hidden_state[:, 0], dim=-1).numpy())
        return np.concatenate(out)

    t0 = time.perf_counter()
    Etr, Eva = emb(Xtr), emb(Xva)
    meilleur = None
    for C in (1, 3, 10, 30):
        lr = LogisticRegression(C=C, class_weight="balanced", max_iter=4000).fit(Etr, ytr)
        f1 = f1_score(yva, lr.predict(Eva), average="macro")
        if meilleur is None or f1 > meilleur[0]:
            meilleur = (f1, C, lr)
    f1, C, lr = meilleur
    classes = list(lr.classes_)
    pva = lr.predict_proba(Eva)
    messages = [c["message"] for c in cas]
    proba = lr.predict_proba(emb(messages))
    ms = latence(lambda m: lr.predict_proba(emb(m)), messages)
    meta = {"systeme": "BGE-M3 gelé (CLS) + régression logistique", "C": C, "max_len": MAX_LEN,
            "validation": {"exactitude": round(accuracy_score(yva, lr.predict(Eva)), 3), "f1_macro": round(f1, 3)},
            "seuil_alerte_detresse": seuil_detresse(classes, pva, yva), "ms_par_message_cpu": round(ms, 1),
            "duree_s": round(time.perf_counter() - t0)}
    print(meta)
    ecrire("bge_gele", cas, classes, proba, [ms] * len(cas), meta)


def affine(torch, tok, modele, Xtr, ytr, Xva, yva, cas, epoques=4):
    """Les couches basses (gelées) sont calculées une fois ; on entraîne les COUCHES_AFFINEES dernières + une tête."""
    classes = sorted(set(ytr))
    nb = len(modele.encoder.layer)
    bas = nb - COUCHES_AFFINEES
    haut = modele.encoder.layer[bas:]
    for p in modele.parameters():
        p.requires_grad = False
    for p in haut.parameters():
        p.requires_grad = True
    tete = torch.nn.Linear(modele.config.hidden_size, len(classes))
    torch.manual_seed(GRAINE)

    def bas_de_pile(textes, lot=32):
        """États cachés après la couche `bas` (gelée), et masques."""
        H, M = [], []
        with torch.inference_mode():
            for i in range(0, len(textes), lot):
                x = tok(textes[i:i + lot], padding="max_length", truncation=True, max_length=MAX_LEN, return_tensors="pt")
                o = modele(**x, output_hidden_states=True)
                H.append(o.hidden_states[bas].clone())
                M.append(x["attention_mask"])
        return torch.cat(H), torch.cat(M)

    def haut_de_pile(h, m):
        ext = (1.0 - m[:, None, None, :].to(h.dtype)) * torch.finfo(h.dtype).min
        for couche in haut:
            s = couche(h, attention_mask=ext)
            h = s[0] if isinstance(s, tuple) else s
        return tete(h[:, 0])

    t0 = time.perf_counter()
    Htr, Mtr = bas_de_pile(Xtr)
    Hva, Mva = bas_de_pile(Xva)
    ytr_i = torch.tensor([classes.index(v) for v in ytr])
    compte = np.bincount(ytr_i.numpy(), minlength=len(classes))
    poids = torch.tensor(len(ytr) / (len(classes) * np.maximum(compte, 1)), dtype=torch.float32)
    opt = torch.optim.AdamW([{"params": haut.parameters(), "lr": 3e-5}, {"params": tete.parameters(), "lr": 1e-3}],
                            weight_decay=0.01)
    perte = torch.nn.CrossEntropyLoss(weight=poids)
    meilleur, etat = None, None
    g = torch.Generator().manual_seed(GRAINE)
    for ep in range(1, epoques + 1):
        haut.train()
        ordre = torch.randperm(len(ytr), generator=g)
        for i in range(0, len(ordre), 16):
            b = ordre[i:i + 16]
            opt.zero_grad()
            perte(haut_de_pile(Htr[b], Mtr[b]), ytr_i[b]).backward()
            opt.step()
        haut.eval()
        with torch.inference_mode():
            pva = torch.cat([haut_de_pile(Hva[i:i + 64], Mva[i:i + 64]).softmax(-1) for i in range(0, len(Hva), 64)]).numpy()
        pred = [classes[k] for k in pva.argmax(1)]
        f1 = f1_score(yva, pred, average="macro")
        print(f"époque {ep} : validation exactitude {accuracy_score(yva, pred):.3f} F1 macro {f1:.3f} "
              f"({time.perf_counter() - t0:.0f} s)")
        if meilleur is None or f1 > meilleur[0]:
            meilleur = (f1, ep, accuracy_score(yva, pred), pva)
            etat = ({k: v.clone() for k, v in haut.state_dict().items()}, {k: v.clone() for k, v in tete.state_dict().items()})
    haut.load_state_dict(etat[0])
    tete.load_state_dict(etat[1])
    haut.eval()

    def predire(textes):
        H, M = bas_de_pile(textes)
        with torch.inference_mode():
            return torch.cat([haut_de_pile(H[i:i + 64], M[i:i + 64]).softmax(-1) for i in range(0, len(H), 64)]).numpy()

    messages = [c["message"] for c in cas]
    proba = predire(messages)
    ms = latence(predire, messages)
    meta = {"systeme": f"BGE-M3 affiné ({COUCHES_AFFINEES} dernières couches) + tête linéaire", "max_len": MAX_LEN,
            "epoque_retenue": meilleur[1], "epoques": epoques, "lr": {"couches": 3e-5, "tete": 1e-3},
            "validation": {"exactitude": round(meilleur[2], 3), "f1_macro": round(meilleur[0], 3)},
            "seuil_alerte_detresse": seuil_detresse(classes, meilleur[3], yva), "ms_par_message_cpu": round(ms, 1),
            "duree_s": round(time.perf_counter() - t0)}
    print(meta)
    ecrire("bge_affine", cas, classes, proba, [ms] * len(cas), meta)


def main() -> int:
    Xtr, ytr, Xva, yva, cas = donnees()
    print(f"{len(Xtr)} entraînement, {len(Xva)} validation, {len(cas)} cas dev+dev2 (prédits, jamais réglés)")
    torch, tok, modele = charger()
    if "--affine" not in sys.argv:
        gele(torch, tok, modele, Xtr, ytr, Xva, yva, cas)
    if "--gele" not in sys.argv:
        affine(torch, tok, modele, Xtr, ytr, Xva, yva, cas)
    return 0


if __name__ == "__main__":
    sys.exit(main())
