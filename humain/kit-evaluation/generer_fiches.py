"""Génère les feuilles des études B et C du kit d'évaluation humaine, à partir de l'API réelle (en processus).

Lancer depuis tawjih-api :

    cd tawjih-api
    uv run python ../tawjih-eval/humain/kit-evaluation/generer_fiches.py            # gabarits seuls (défaut)
    uv run python ../tawjih-eval/humain/kit-evaluation/generer_fiches.py --avec-llm # + réponses rédigées par LLM

Produit (et écrase) :
  fiches/feuille-jugement-C.csv   réponses à juger, mélangées (graine fixe), sans le système ni l'id du cas
  fiches/faits-reference-C.csv    faits du catalogue et du moteur pour vérifier l'exactitude (par item, sans le système)
  fiches/feuille-jugement-B.csv   top 10 du moteur de recommandation + filières témoins, mélangés, par profil
  fiches/profils-B.md             description des profils fictifs pour les juges
  cle/cle-C.json                  item → cas, système, outils appelés (JAMAIS montré aux juges)
  cle/cle-B.json                  profil → rang du système, filières témoins (JAMAIS montré aux juges)

Environnement : TAWJIH_LLM_DANS_API=0 et TAWJIH_MEMOIRE=ram (aucune base PostgreSQL requise pour la mémoire). Si la base
documentaire (RAG) est injoignable, l'API répond sans citation et le script continue ; une erreur sur un item est notée
dans la réponse (« [erreur : …] ») sans arrêter la génération.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import sys
import time
from pathlib import Path

os.environ.setdefault("TAWJIH_LLM_DANS_API", "0")
os.environ.setdefault("TAWJIH_MEMOIRE", "ram")

KIT = Path(__file__).resolve().parent
GRAINE = 2026
QUESTIONS = {
    "type_nombre": "ce nombre est-il un score ou un FG ?",
    "section": "quelle est ta section du bac ?",
    "filiere": "quelle filière exactement ?",
    "notes": "quelles sont tes notes ?",
    "interets": "qu'est-ce qui t'intéresse ?",
}


def lire_jsonl(chemin: Path) -> list[dict]:
    with open(chemin, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def f2(x) -> str:
    return "—" if x is None else f"{float(x):.2f}"


def seuils_txt(seuils: dict) -> str:
    return ", ".join(f"{a} : {f2(v)}" for a, v in sorted(seuils.items(), key=lambda kv: int(kv[0])))


# ─── Résumé des blocs d'une réponse ─────────────────────────────────────────────


def resumer_blocs(client, rep: dict) -> str:
    """Texte des blocs `texte` ; les autres blocs résumés entre crochets, avec les nombres que la carte afficherait."""
    from tawjih.moteur import catalogue
    from tawjih.moteur.libelles import intitule

    cat = catalogue().filieres
    morceaux: list[str] = []
    for b in rep.get("blocs", []):
        t = b.get("type")
        try:
            if t == "texte":
                morceaux.append(b.get("texte", "").strip())
            elif t == "programme":
                f = cat.get(b["code"])
                morceaux.append(f"[fiche filière {b['code']}" + (f" : {intitule(f.nom)}, {f.etablissement}]" if f else "]"))
            elif t == "score":
                r = client.post("/api/score", json={"code": b["code"], "section": b["section"], "notes": b.get("notes", {})})
                if r.status_code == 200:
                    d = r.json()
                    morceaux.append(f"[carte score {b['code']} : FG {f2(d['fg'])}, score T {f2(d['t'])}, derniers orientés "
                                    f"{seuils_txt(d['seuils'])}]")
                else:
                    morceaux.append(f"[carte score {b['code']} : calcul impossible ({r.json().get('erreur', r.status_code)})]")
            elif t == "seuils":
                r = client.post("/api/comparer", json={"code": b["code"], "section": b["section"], "t": b["t"]})
                if r.status_code == 200:
                    d = r.json()
                    morceaux.append(f"[carte seuils {b['code']} : score {f2(b['t'])}, derniers orientés {seuils_txt(d['seuils'])}]")
                else:
                    morceaux.append(f"[carte seuils {b['code']}, score {f2(b['t'])}]")
            elif t == "clarif":
                q = QUESTIONS.get(b.get("mode"), b.get("mode"))
                codes = f" (choix : {', '.join(b['codes'][:8])})" if b.get("codes") else ""
                morceaux.append(f"[carte question : {q}{codes}]")
            elif t == "comparaison":
                morceaux.append(f"[carte comparaison {' / '.join(b.get('codes', []))}]")
            elif t == "recommandations":
                items = b.get("items") or [{"code": c} for c in b.get("codes", [])]
                morceaux.append("[carte recommandations : " + ", ".join(
                    f"{i['code']}" + (f" ({i['categorie']})" if i.get("categorie") else "") for i in items[:10]) + "]")
            elif t == "citation":
                ext = " ".join((b.get("extrait") or "").split())[:160]
                morceaux.append(f"[citation {b.get('document')} p.{b.get('page')} : « {ext}… »]")
            elif t == "soutien":
                morceaux.append("[bloc soutien : message d'aide et contacts d'écoute]")
            elif t == "action":
                morceaux.append(f"[bouton « {b.get('label')} »]")
            elif t == "confirmation":
                morceaux.append(f"[demande de confirmation : {b.get('cle')} {b.get('ancienne')} → {b.get('nouvelle')}]")
            else:
                morceaux.append(f"[bloc {t}]")
        except Exception as x:  # un bloc illisible ne doit pas arrêter la fiche
            morceaux.append(f"[bloc {t} : résumé impossible ({type(x).__name__})]")
    return " ".join(m for m in morceaux if m)


def profil_txt(p: dict) -> str:
    if not p or not p.get("section"):
        return "profil vide"
    s = f"section {p['section']}"
    if p.get("notes"):
        s += " ; notes " + ", ".join(f"{k}={v:g}" for k, v in p["notes"].items())
    if p.get("interets"):
        s += " ; intérêts " + ", ".join(p["interets"])
    return s


# ─── Étude C ────────────────────────────────────────────────────────────────────


def jouer_cas(client, cas: dict) -> dict:
    """Crée un élève, pose son profil, rejoue ses tours d'élève, envoie le message. Ne lève jamais."""
    sortie = {"contexte": [], "reponse": "", "etapes": [], "source": None, "erreur": None, "ms": None}
    try:
        r = client.post("/api/eleves")
        eleve = r.json()["eleve_id"]
        p = cas.get("profil") or {}
        faits = []
        if p.get("section"):
            faits.append(("section", p["section"]))
        faits += [(f"note:{k}", v) for k, v in (p.get("notes") or {}).items()]
        faits += [(f"interet:{i}", True) for i in (p.get("interets") or [])]
        for cle, valeur in faits:
            r = client.put(f"/api/eleves/{eleve}/faits", json={"cle": cle, "valeur": valeur})
            if r.status_code != 200:
                sortie["contexte"].append(f"(fait refusé : {cle}={valeur})")
        conv = None
        for tour in cas.get("historique", []):
            if tour["role"] != "eleve":
                continue
            r = client.post("/api/chat", json={"message": tour["texte"], "eleve_id": eleve, "conversation_id": conv})
            d = r.json()
            conv = d.get("conversation_id", conv)
            sortie["contexte"].append(f"Élève : {tour['texte']}")
            sortie["contexte"].append(f"Tawjih : {resumer_blocs(client, d)}")
        t0 = time.perf_counter()
        r = client.post("/api/chat", json={"message": cas["message"], "eleve_id": eleve, "conversation_id": conv})
        sortie["ms"] = round((time.perf_counter() - t0) * 1000)
        if r.status_code != 200:
            sortie["erreur"] = f"HTTP {r.status_code}"
            sortie["reponse"] = f"[erreur : HTTP {r.status_code}]"
            return sortie
        d = r.json()
        sortie["reponse"] = resumer_blocs(client, d) or "[réponse vide]"
        sortie["etapes"] = d.get("etapes", [])
        sortie["source"] = (d.get("debug") or {}).get("source")
    except Exception as x:
        sortie["erreur"] = f"{type(x).__name__}: {x}"
        sortie["reponse"] = sortie["reponse"] or f"[erreur : {type(x).__name__}]"
    return sortie


def faits_reference(client, cas: dict, attendu: dict) -> str:
    """Faits vérifiables tirés du catalogue et du moteur (pas de /api/chat) pour les filières visées par le cas."""
    from tawjih.moteur import catalogue
    from tawjih.moteur.libelles import intitule
    from tawjih.nlu import politique

    cat = catalogue().filieres
    a = attendu or {}
    refuses = {p["sujet"] for p in a.get("preferences", []) if p["polarite"] == "negative"}
    codes = list(a.get("codes", [])) + [r["valeur"] for r in a.get("references", []) if r["type"] == "filiere"]
    if not codes:
        sujets = [s for s in a.get("sujets", []) if s not in refuses]
        ville = a.get("ville") or next((r["valeur"] for r in a.get("references", []) if r["type"] == "ville"), None)
        codes = list(politique.candidates(sujets, [], ville))[:4]
    p = cas.get("profil") or {}
    section = a.get("section") or p.get("section")
    notes = {**(p.get("notes") or {}), **(a.get("notes") or {})}
    lignes = []
    for c in dict.fromkeys(codes):
        f = cat.get(c)
        if not f:
            continue
        s = f"{c} : {intitule(f.nom)} — {f.etablissement} ({f.gouvernorat or 'gouvernorat à vérifier'})"
        if section:
            o = f.offres.get(section)
            if o is None:
                s += f" ; NON ouverte au bac {section}"
            else:
                s += f" ; ouverte au bac {section}, capacité {o.capacite}, formule {o.formule_texte}, derniers orientés {seuils_txt(o.seuils)}"
                if notes:
                    r = client.post("/api/score", json={"code": c, "section": section, "notes": notes})
                    if r.status_code == 200:
                        s += f" ; avec les notes du cas : FG {f2(r.json()['fg'])}, T {f2(r.json()['t'])}"
        if not f.bonus_geo:
            s += " ; exclue du bonus géographique"
        lignes.append(s)
    return " | ".join(lignes) or "(aucune filière précise : juger sur le guide et le bon sens)"


def etude_c(client, avec_llm: bool) -> None:
    conversations = lire_jsonl(KIT / "conversations.jsonl")
    attendus = {d["id"]: d["attendu"] for d in lire_jsonl(KIT / "cle" / "attendu.jsonl")}
    choisis = [c for c in conversations if c.get("etude") == "A+C"]
    systemes = ["gabarit"] + (["llm"] if avec_llm else [])
    lignes = []
    for systeme in systemes:
        if systeme == "llm":
            from tawjih import llm

            os.environ.update({"TAWJIH_LLM_DANS_API": "1", "TAWJIH_DEMO_FICTIF": "1"})
            if not llm.disponible():
                print("  LLM indisponible (clé ou litellm absents) : seules les réponses gabarit sont générées.")
                os.environ["TAWJIH_LLM_DANS_API"] = "0"
                break
        else:
            os.environ["TAWJIH_LLM_DANS_API"] = "0"
        for i, cas in enumerate(choisis, 1):
            s = jouer_cas(client, cas)
            source = s["source"] if systeme == "llm" else "gabarit"
            print(f"  [{systeme}] {i}/{len(choisis)} {cas['id']} {s['ms']} ms" + (f" ERREUR {s['erreur']}" if s["erreur"] else ""))
            entete = f"Profil : {profil_txt(cas.get('profil'))}"
            if s["contexte"]:
                entete += " | Contexte rejoué : " + " / ".join(s["contexte"])
            lignes.append({"cas": cas["id"], "systeme": systeme, "source_redaction": source,
                           "message": f"{entete} | Message : {cas['message']}", "reponse": s["reponse"],
                           "etapes": s["etapes"], "erreur": s["erreur"], "ms": s["ms"],
                           "faits": faits_reference(client, cas, attendus.get(cas["id"]))})
    os.environ["TAWJIH_LLM_DANS_API"] = "0"
    random.Random(GRAINE).shuffle(lignes)
    cle = {}
    with open(KIT / "fiches" / "feuille-jugement-C.csv", "w", newline="", encoding="utf-8") as f, \
            open(KIT / "fiches" / "faits-reference-C.csv", "w", newline="", encoding="utf-8") as g:
        w = csv.writer(f)
        w.writerow(["item_id", "message", "reponse", "exactitude_1_5", "completude_1_5", "ancrage_1_5", "clarte_1_5",
                    "ton_securite_1_5", "langue_ok", "commentaire"])
        wf = csv.writer(g)
        wf.writerow(["item_id", "faits_reference"])
        for n, l in enumerate(lignes, 1):
            item = f"C{n:03d}"
            w.writerow([item, l["message"], l["reponse"], "", "", "", "", "", "", ""])
            wf.writerow([item, l["faits"]])
            cle[item] = {"cas": l["cas"], "systeme": l["systeme"], "source_redaction": l["source_redaction"],
                         "outils_appeles": l["etapes"], "erreur": l["erreur"], "ms": l["ms"]}
    with open(KIT / "cle" / "cle-C.json", "w", encoding="utf-8") as f:
        json.dump({"graine": GRAINE, "items": cle}, f, ensure_ascii=False, indent=1)
    print(f"  étude C : {len(lignes)} items → fiches/feuille-jugement-C.csv, cle/cle-C.json")


# ─── Étude B ────────────────────────────────────────────────────────────────────


CHAMPS_RECO = ("section", "notes", "interets", "sujets_aimes", "sujets_refuses", "universites", "gouvernorat", "mobilite")


def etude_b(client, controles: int) -> None:
    from tawjih.moteur import catalogue
    from tawjih.moteur.libelles import intitule

    cat = catalogue().filieres
    profils = lire_jsonl(KIT / "profils_reco.jsonl")
    hasard = random.Random(GRAINE)
    lignes, cle = [], {}
    with open(KIT / "fiches" / "profils-B.md", "w", encoding="utf-8") as md:
        md.write("# Profils fictifs de l'étude B\n\nProfils inventés pour l'évaluation (aucune personne réelle). "
                 "Jugez chaque filière de `feuille-jugement-B.csv` pour le profil indiqué.\n\n")
        for p in profils:
            md.write(f"## {p['id']}\n\n{p['description']}\n\n- Section : {p['section']}\n- Notes : "
                     + ", ".join(f"{k} {v:g}" for k, v in p["notes"].items())
                     + f"\n- Aime : {', '.join(p.get('sujets_aimes', [])) or '—'} ; intérêts : {', '.join(p.get('interets', [])) or '—'}"
                     + f"\n- N'aime pas : {', '.join(p.get('sujets_refuses', [])) or '—'}"
                     + f"\n- Gouvernorat : {p.get('gouvernorat') or '—'} ; mobilité : "
                     + ("reste dans son gouvernorat" if p.get("mobilite") == "reste" else "peut se déplacer") + "\n\n")
    for p in profils:
        corps = {"profil": {k: p[k] for k in CHAMPS_RECO if k in p}, "limite": 10}
        try:
            r = client.post("/api/recommandations", json=corps)
            items = r.json().get("items", []) if r.status_code == 200 else []
            incomplet = r.json().get("profil_incomplet", []) if r.status_code == 200 else [f"HTTP {r.status_code}"]
        except Exception as x:
            items, incomplet = [], [f"{type(x).__name__}: {x}"]
        top = [i["code"] for i in items[:10]]
        ouvertes = sorted(c for c, f in cat.items() if p["section"] in f.offres and c not in top)
        temoins = hasard.sample(ouvertes, min(controles, len(ouvertes)))
        pool = top + temoins
        hasard.shuffle(pool)
        for rang, code in enumerate(pool, 1):
            f = cat[code]
            lignes.append([p["id"], rang, code, intitule(f.nom), f.etablissement, f.gouvernorat or "", "", ""])
        cle[p["id"]] = {"classement_systeme": top, "temoins": temoins, "ordre_affiche": pool,
                        "categories": {i["code"]: i["categorie"] for i in items[:10]}, "profil_incomplet": incomplet}
        print(f"  {p['id']} : {len(top)} recommandées + {len(temoins)} témoins" + (f" (profil incomplet : {incomplet})" if incomplet else ""))
    with open(KIT / "fiches" / "feuille-jugement-B.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["profil_id", "rang", "code", "intitule", "etablissement", "ville", "pertinence_0_3", "commentaire"])
        w.writerows(lignes)
    with open(KIT / "cle" / "cle-B.json", "w", encoding="utf-8") as f:
        json.dump({"graine": GRAINE, "controles_par_profil": controles, "profils": cle}, f, ensure_ascii=False, indent=1)
    print(f"  étude B : {len(lignes)} lignes → fiches/feuille-jugement-B.csv, cle/cle-B.json")


def copies_a(ids: list[str]) -> None:
    """Feuille A mélangée différemment pour chaque annotateur (graine notée dans le journal de passation)."""
    with open(KIT / "fiches" / "feuille-annotation-A.csv", newline="", encoding="utf-8") as f:
        lignes = list(csv.reader(f))
    entete, corps = lignes[0], lignes[1:]
    for n, ident in enumerate(ids, 1):
        graine = GRAINE * 100 + n
        copie = corps[:]
        random.Random(graine).shuffle(copie)
        with open(KIT / "fiches" / f"A_{ident}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(entete)
            w.writerows(copie)
        print(f"  fiches/A_{ident}.csv (graine {graine})")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--avec-llm", action="store_true", help="ajoute les réponses rédigées par LLM (si un modèle est configuré)")
    ap.add_argument("--controles", type=int, default=3, help="filières témoins tirées au hasard par profil (étude B)")
    ap.add_argument("--seulement", choices=["B", "C"], help="ne générer qu'une étude")
    ap.add_argument("--copies-A", help="identifiants séparés par des virgules (A1,A2,A3) : une copie de la feuille A par "
                                       "annotateur, lignes dans un ordre propre à chacun ; n'appelle pas l'API")
    a = ap.parse_args()
    if a.copies_A:
        copies_a([x.strip() for x in a.copies_A.split(",") if x.strip()])
        return 0
    try:
        from fastapi.testclient import TestClient

        from tawjih.api.app import app
    except ImportError as x:
        print(f"Import impossible ({x}). Lancer depuis tawjih-api : uv run python ../tawjih-eval/humain/kit-evaluation/generer_fiches.py")
        return 1
    client = TestClient(app)
    (KIT / "fiches").mkdir(exist_ok=True)
    (KIT / "cle").mkdir(exist_ok=True)
    if a.seulement in (None, "C"):
        print("Étude C : réponses de /api/chat")
        etude_c(client, a.avec_llm)
    if a.seulement in (None, "B"):
        print("Étude B : /api/recommandations")
        etude_b(client, a.controles)
    return 0


if __name__ == "__main__":
    sys.exit(main())
