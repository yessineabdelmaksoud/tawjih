"""Collecte les posts et commentaires Reddit sur l'orientation après le bac en Tunisie.

API officielle de Reddit (PRAW, accès en lecture seule). Les identifiants se mettent
dans .env (voir .env.example) ; le script ne les affiche jamais.

Ce que fait le script :
- cherche chaque mot-clé (français, arabe, darja/arabizi) dans chaque subreddit,
  avec plusieurs tris : Reddit plafonne une recherche à ~250–1000 résultats et ne
  filtre plus par date, donc on multiplie les requêtes et on dédoublonne par id ;
- garde les posts publiés entre DEBUT et aujourd'hui ;
- récupère tout l'arbre de commentaires de chaque post retenu ;
- reprend là où il s'est arrêté (les ids déjà collectés sont sautés).

Vie privée : aucun pseudo n'est stocké. L'auteur est remplacé par une empreinte
salée (pour savoir qui est l'auteur du post dans un fil), et les messages
supprimés sont ignorés.

Sorties : data/raw/reddit/posts.jsonl, data/raw/reddit/commentaires.jsonl
Usage : uv run scripts/collecter_reddit.py [--max-posts N] [--sans-commentaires]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import praw
from dotenv import load_dotenv
from prawcore.exceptions import PrawcoreException

RACINE = Path(__file__).resolve().parent.parent
SORTIE = RACINE / "data/raw/reddit"
POSTS = SORTIE / "posts.jsonl"
COMMENTAIRES = SORTIE / "commentaires.jsonl"

DEBUT = datetime(2020, 1, 1, tzinfo=timezone.utc)

# À compléter : tout subreddit où des bacheliers tunisiens posent des questions.
SUBREDDITS = ["Tunisia"]

MOTS_CLES = [
    # français
    "orientation", "orientation universitaire", "réorientation", "bac", "bachelier",
    "score", "FG", "dernier orienté", "capacité", "fac", "faculté", "licence",
    "prépa", "ISET", "ingénieur", "médecine", "pharmacie", "IHEC", "INSAT", "ENIT",
    "quelle filière", "conseil filière", "guide orientation",
    # arabe
    "توجيه", "التوجيه الجامعي", "باكالوريا", "مجموع النقاط", "آخر موجه", "شعبة", "إجازة",
    # darja / arabizi
    "tawjih", "taw9i3", "chnowa nakra", "chnowa naqra", "nakra", "na9ra", "score mte3i",
    "bac 2025", "bac 2024", "bac 2023",
]
TRIS = ["relevance", "new", "top", "comments"]


def empreinte(auteur: object, sel: str) -> str | None:
    if auteur is None:
        return None
    return hashlib.sha256(f"{sel}:{auteur}".encode()).hexdigest()[:16]


def ids_deja(fichier: Path) -> set[str]:
    if not fichier.exists():
        return set()
    with fichier.open(encoding="utf-8") as f:
        return {json.loads(l)["id"] for l in f if l.strip()}


def client() -> praw.Reddit:
    load_dotenv(RACINE / ".env")
    manquants = [k for k in ("REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET", "REDDIT_USER_AGENT") if not os.getenv(k)]
    if manquants:
        sys.exit(f"Identifiants manquants dans .env : {', '.join(manquants)} (voir .env.example)")
    r = praw.Reddit(
        client_id=os.environ["REDDIT_CLIENT_ID"],
        client_secret=os.environ["REDDIT_CLIENT_SECRET"],
        user_agent=os.environ["REDDIT_USER_AGENT"],
        ratelimit_seconds=300,
    )
    r.read_only = True
    return r


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--max-posts", type=int, default=0, help="arrêter après N nouveaux posts (0 = pas de limite)")
    p.add_argument("--sans-commentaires", action="store_true")
    args = p.parse_args()

    reddit = client()
    sel = os.getenv("TAWJIH_SEL", "change-moi")
    SORTIE.mkdir(parents=True, exist_ok=True)
    vus = ids_deja(POSTS)
    coms_vus = ids_deja(COMMENTAIRES)
    nouveaux = 0
    print(f"{len(vus)} posts déjà collectés")

    with POSTS.open("a", encoding="utf-8") as fp, COMMENTAIRES.open("a", encoding="utf-8") as fc:
        for sub in SUBREDDITS:
            for mot in MOTS_CLES:
                for tri in TRIS:
                    try:
                        resultats = reddit.subreddit(sub).search(mot, sort=tri, time_filter="all", limit=None)
                        trouves = 0
                        for s in resultats:
                            trouves += 1
                            cree = datetime.fromtimestamp(s.created_utc, tz=timezone.utc)
                            if s.id in vus or cree < DEBUT or s.selftext in ("[deleted]", "[removed]"):
                                continue
                            vus.add(s.id)
                            nouveaux += 1
                            fp.write(json.dumps({
                                "id": s.id, "subreddit": sub, "cree_le": cree.isoformat(),
                                "titre": s.title, "texte": s.selftext, "flair": s.link_flair_text,
                                "score": s.score, "nb_commentaires": s.num_comments,
                                "lien": f"https://www.reddit.com{s.permalink}",
                                "auteur": empreinte(s.author, sel),
                                "trouve_par": {"mot": mot, "tri": tri},
                            }, ensure_ascii=False) + "\n")
                            if not args.sans_commentaires and s.num_comments:
                                s.comments.replace_more(limit=None)
                                for c in s.comments.list():
                                    if c.id in coms_vus or c.body in ("[deleted]", "[removed]"):
                                        continue
                                    coms_vus.add(c.id)
                                    fc.write(json.dumps({
                                        "id": c.id, "post_id": s.id, "parent_id": c.parent_id,
                                        "cree_le": datetime.fromtimestamp(c.created_utc, tz=timezone.utc).isoformat(),
                                        "texte": c.body, "score": c.score,
                                        "auteur": empreinte(c.author, sel),
                                        "est_auteur_du_post": c.is_submitter,
                                    }, ensure_ascii=False) + "\n")
                            fp.flush(); fc.flush()
                            if args.max_posts and nouveaux >= args.max_posts:
                                print(f"Arrêt : {nouveaux} nouveaux posts")
                                return
                        print(f"r/{sub} « {mot} » [{tri}] : {trouves} résultats, total {len(vus)} posts")
                    except PrawcoreException as e:
                        print(f"  ! r/{sub} « {mot} » [{tri}] : {type(e).__name__}, on continue")
                        time.sleep(10)
    print(f"Terminé : {nouveaux} nouveaux posts, {len(vus)} au total, {len(coms_vus)} commentaires")


if __name__ == "__main__":
    main()
