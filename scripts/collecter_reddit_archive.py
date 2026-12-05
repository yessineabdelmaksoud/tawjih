"""Collecte Reddit sans clé d'API, via l'archive publique Arctic Shift.

Arctic Shift (https://arctic-shift.photon-reddit.com) archive les posts et
commentaires publics de Reddit ; c'est l'outil des chercheurs depuis la fin de
Pushshift. Pas de clé, mais un débit limité : on reste à ~1 requête/seconde et on
attend quand le serveur le demande.

Trois phases, chacune reprend là où elle s'est arrêtée :
  posts        tous les posts du subreddit depuis DEBUT, page par page dans l'ordre des dates
  filtre       garde les posts qui parlent d'orientation (mots-clés FR / AR / darja-arabizi)
  commentaires récupère l'arbre de commentaires des seuls posts retenus

Vie privée : aucun pseudo stocké (empreinte salée avec TAWJIH_SEL du .env),
messages supprimés ignorés. Données hors git (voir .gitignore).

Sorties (data/raw/reddit/) :
  <sub>_posts.jsonl, <sub>_orientation.jsonl, <sub>_commentaires.jsonl

Usage :
  uv run scripts/collecter_reddit_archive.py posts --sub Tunisia [--max-pages 5]
  uv run scripts/collecter_reddit_archive.py filtre --sub Tunisia
  uv run scripts/collecter_reddit_archive.py commentaires --sub Tunisia [--max-posts 20]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
from dotenv import load_dotenv

RACINE = Path(__file__).resolve().parent.parent
SORTIE = RACINE / "data/raw/reddit"
API = "https://arctic-shift.photon-reddit.com/api"
AGENT = "tawjih-data/0.1 (recherche non commerciale sur l'orientation universitaire)"
DEBUT = "2020-01-01"
PAUSE_S = 1.0
SUPPRIME = {"[deleted]", "[removed]"}

ORIENTATION = re.compile(
    r"orientation|r[ée]orient|tawji[h7]|taw9i|توجيه|\bbac\b|bacc?alaur|bachelier|باكالوريا|باك\b|"
    r"dernier orient|score\s*(fg|t\b|bac|mte3i|mta3i)|\bFG\b|مجموع|آخر موجه|"
    r"fili[èe]re|شعبة|licence|إجازة|pr[ée]pa\b|cycle pr[ée]paratoire|\bISET\b|\bIHEC\b|\bINSAT\b|"
    r"\bENIT\b|\bENSI\b|sup.?com|\bfac\b|facult[ée]|m[ée]decine|pharmacie|dentaire|param[ée]dical|"
    r"ing[ée]nieur|ingenieur|nakra|na9ra|nqra|n9ra|9raya|kraya|chnowa\s+n?a?[k9q]ra|"
    r"guide d.orientation|capacit[ée] d.accueil",
    re.I,
)


def empreinte(auteur: str | None, sel: str) -> str | None:
    if not auteur or auteur in SUPPRIME:
        return None
    return hashlib.sha256(f"{sel}:{auteur}".encode()).hexdigest()[:16]


class Archive:
    def __init__(self) -> None:
        self.c = httpx.Client(headers={"User-Agent": AGENT}, timeout=90)

    def get(self, chemin: str, **params) -> list:
        for essai in range(6):
            try:
                r = self.c.get(f"{API}/{chemin}", params=params)
            except httpx.HTTPError as e:
                print(f"  ! réseau ({type(e).__name__}), nouvel essai")
                time.sleep(10 * (essai + 1))
                continue
            reste = r.headers.get("x-ratelimit-remaining")
            if r.status_code == 429 or (reste is not None and int(reste) <= 1):
                attente = int(r.headers.get("x-ratelimit-reset", "30")) + 1
                print(f"  … limite de débit, pause {attente} s")
                time.sleep(attente)
                if r.status_code == 429:
                    continue
            try:
                corps = r.json()
            except ValueError:
                corps = {"error": f"HTTP {r.status_code}"}
            if corps.get("error") and "not a valid" in str(corps["error"]):
                raise ValueError(f"paramètre refusé par l'archive : {corps['error']}")
            if corps.get("error"):
                print(f"  ! {corps['error']}, nouvel essai")
                time.sleep(10 * (essai + 1))
                continue
            time.sleep(PAUSE_S)
            return corps.get("data") or []
        raise RuntimeError(f"échec répété sur {chemin} {params}")


def derniere_date(fichier: Path) -> int | None:
    if not fichier.exists() or fichier.stat().st_size == 0:
        return None
    with fichier.open("rb") as f:
        f.seek(max(0, fichier.stat().st_size - 20000))
        lignes = [l for l in f.read().split("\n") if l.strip()]
    return json.loads(lignes[-1])["created_utc"]


def phase_posts(a: Archive, sub: str, sel: str, max_pages: int) -> None:
    fichier = SORTIE / f"{sub}_posts.jsonl"
    apres = derniere_date(fichier) or DEBUT
    champs = "id,created_utc,title,selftext,num_comments,score,link_flair_text,author"
    pages = total = 0
    with fichier.open("a", encoding="utf-8") as f:
        while not max_pages or pages < max_pages:
            lot = a.get("posts/search", subreddit=sub, after=apres, sort="asc", limit=100, fields=champs)
            if not lot:
                break
            for p in lot:
                f.write(json.dumps({
                    "id": p["id"], "created_utc": p["created_utc"],
                    "cree_le": datetime.fromtimestamp(p["created_utc"], tz=timezone.utc).isoformat(),
                    "titre": p.get("title") or "",
                    "texte": "" if p.get("selftext") in SUPPRIME else (p.get("selftext") or ""),
                    "flair": p.get("link_flair_text"), "score": p.get("score"),
                    "nb_commentaires": p.get("num_comments"),
                    "lien": f"https://www.reddit.com/comments/{p['id']}",
                    "auteur": empreinte(p.get("author"), sel),
                }, ensure_ascii=False) + "\n")
            f.flush()
            total += len(lot)
            pages += 1
            # +1 s : la borne « after » est inclusive, on évite de reprendre le dernier post.
            apres = lot[-1]["created_utc"] + 1
            if pages % 20 == 0:
                print(f"  {total} posts… jusqu'au {datetime.fromtimestamp(apres, tz=timezone.utc).date()}")
            if len(lot) < 100:
                break
    print(f"posts : {total} nouveaux → {fichier.relative_to(RACINE)}")


def phase_filtre(sub: str) -> None:
    entree, sortie = SORTIE / f"{sub}_posts.jsonl", SORTIE / f"{sub}_orientation.jsonl"
    vus, gardes = set(), 0
    with entree.open(encoding="utf-8") as fi, sortie.open("w", encoding="utf-8") as fo:
        for l in fi:
            p = json.loads(l)
            if p["id"] in vus:
                continue
            vus.add(p["id"])
            if ORIENTATION.search(p["titre"] + "\n" + p["texte"]):
                fo.write(l)
                gardes += 1
    print(f"filtre : {gardes} posts d'orientation sur {len(vus)} → {sortie.relative_to(RACINE)}")


def aplatir(noeuds: list, post_id: str, sel: str, out: list) -> None:
    for n in noeuds:
        if n.get("kind") != "t1":
            continue
        d = n["data"]
        if d.get("body") not in SUPPRIME:
            out.append({
                "id": d["id"], "post_id": post_id, "parent_id": d.get("parent_id"),
                "cree_le": datetime.fromtimestamp(d["created_utc"], tz=timezone.utc).isoformat(),
                "texte": d.get("body") or "", "score": d.get("score"),
                "auteur": empreinte(d.get("author"), sel),
                "est_auteur_du_post": bool(d.get("is_submitter")),
            })
        rep = d.get("replies")
        if isinstance(rep, dict):
            aplatir(rep.get("data", {}).get("children", []), post_id, sel, out)


def phase_commentaires(a: Archive, sub: str, sel: str, max_posts: int) -> None:
    entree, sortie = SORTIE / f"{sub}_orientation.jsonl", SORTIE / f"{sub}_commentaires.jsonl"
    faits = set()
    if sortie.exists():
        faits = {json.loads(l)["post_id"] for l in sortie.open(encoding="utf-8") if l.strip()}
    posts = [json.loads(l) for l in entree.open(encoding="utf-8")]
    a_faire = [p for p in posts if p["id"] not in faits and (p.get("nb_commentaires") or 0) > 0]
    if max_posts:
        a_faire = a_faire[:max_posts]
    total = 0
    with sortie.open("a", encoding="utf-8") as f:
        for i, p in enumerate(a_faire, 1):
            out: list = []
            aplatir(a.get("comments/tree", link_id=p["id"], limit=9999), p["id"], sel, out)
            for c in out:
                f.write(json.dumps(c, ensure_ascii=False) + "\n")
            f.flush()
            total += len(out)
            if i % 25 == 0:
                print(f"  {i}/{len(a_faire)} posts, {total} commentaires")
    print(f"commentaires : {total} pour {len(a_faire)} posts → {sortie.relative_to(RACINE)}")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("phase", choices=["posts", "filtre", "commentaires"])
    p.add_argument("--sub", default="Tunisia")
    p.add_argument("--max-pages", type=int, default=0)
    p.add_argument("--max-posts", type=int, default=0)
    args = p.parse_args()

    load_dotenv(RACINE / ".env")
    sel = os.getenv("TAWJIH_SEL") or "change-moi"
    SORTIE.mkdir(parents=True, exist_ok=True)
    if args.phase == "posts":
        phase_posts(Archive(), args.sub, sel, args.max_pages)
    elif args.phase == "filtre":
        phase_filtre(args.sub)
    else:
        phase_commentaires(Archive(), args.sub, sel, args.max_posts)


if __name__ == "__main__":
    main()
