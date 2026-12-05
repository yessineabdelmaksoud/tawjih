"""Crawler poli des sites universitaires tunisiens (*.rnu.tn) pour les fiches de formation.

- Respecte robots.txt, reste sur le domaine de départ, 1 requête toutes les PAUSE_S.
- Parcours en largeur, profondeur et nombre de pages limités.
- Garde les pages HTML dont le texte parle de formation (licence, master, débouchés,
  plan d'études, الإجازة…), et les PDF dont le lien ou le nom le suggère.
- N'enregistre jamais les listes nominatives (résultats, affectations, admis…).

Sorties : data/raw/universites/<domaine>/pages.jsonl (url, titre, texte) et pdf/<fichier>.pdf

Usage : uv run scripts/crawler_universites.py https://www.uj.rnu.tn [--max-pages 60] [--profondeur 3]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from collections import deque
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

RACINE = Path(__file__).resolve().parent.parent
AGENT = "tawjih-data/0.1 (collecte de fiches de formation publiques)"
PAUSE_S = 1.5

SUJET = re.compile(
    r"licence|master|mast[eè]re|d[ée]bouch|plan d.?[ée]tudes|parcours|formation|cursus|"
    r"programme|admission|orientation|الإجازة|إجازة|ماجستير|مسالك|آفاق|التكوين|التوجيه",
    re.I,
)
NOMINATIF = re.compile(r"r[ée]sultat|liste|admis|affect|attente|convoc|نتائج|قائمة|المقبولين", re.I)


def hote(url: str) -> str:
    return urlparse(url).netloc.lower().removeprefix("www.")


def texte_page(html: bytes) -> tuple[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    for t in soup(["script", "style", "nav", "header", "footer", "form"]):
        t.decompose()
    titre = (soup.title.string or "").strip() if soup.title else ""
    texte = re.sub(r"\s+", " ", soup.get_text(" ")).strip()
    return titre, texte


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("depart")
    p.add_argument("--max-pages", type=int, default=60)
    p.add_argument("--profondeur", type=int, default=3)
    a = p.parse_args()

    domaine = hote(a.depart)
    sortie = RACINE / "data/raw/universites" / domaine
    (sortie / "pdf").mkdir(parents=True, exist_ok=True)

    robots = RobotFileParser()
    with httpx.Client(headers={"User-Agent": AGENT}, timeout=30, follow_redirects=True, verify=False) as c:
        try:
            r = c.get(f"{urlparse(a.depart).scheme}://{domaine}/robots.txt")
            robots.parse(r.text.splitlines() if r.status_code == 200 else [])
        except httpx.HTTPError:
            robots.parse([])

        file, vus = deque([(a.depart, 0)]), {a.depart}
        pages = gardees = pdfs = 0
        with (sortie / "pages.jsonl").open("w", encoding="utf-8") as f:
            while file and pages < a.max_pages:
                url, prof = file.popleft()
                if not robots.can_fetch(AGENT, url):
                    continue
                try:
                    rep = c.get(url)
                except httpx.HTTPError as e:
                    print(f"  ! {url} : {type(e).__name__}")
                    continue
                finally:
                    time.sleep(PAUSE_S)
                pages += 1
                type_ = rep.headers.get("content-type", "")
                if "pdf" in type_ or url.lower().endswith(".pdf"):
                    if rep.content.startswith(b"%PDF") and not NOMINATIF.search(url):
                        nom = Path(urlparse(url).path).name or hashlib.sha1(url.encode()).hexdigest()[:10] + ".pdf"
                        (sortie / "pdf" / nom).write_bytes(rep.content)
                        pdfs += 1
                    continue
                if "html" not in type_:
                    continue
                titre, texte = texte_page(rep.content)
                if SUJET.search(titre + " " + texte[:3000]) and not NOMINATIF.search(titre):
                    f.write(json.dumps({"url": str(rep.url), "titre": titre, "texte": texte}, ensure_ascii=False) + "\n")
                    gardees += 1
                if prof >= a.profondeur:
                    continue
                for lien in BeautifulSoup(rep.content, "html.parser").find_all("a", href=True):
                    cible = urldefrag(urljoin(str(rep.url), lien["href"]))[0]
                    if hote(cible) != domaine or cible in vus or not cible.startswith("http"):
                        continue
                    est_pdf = cible.lower().endswith(".pdf")
                    # Les PDF ne sont suivis que si leur lien parle de formation.
                    if est_pdf and not SUJET.search(lien.get_text(" ") + " " + cible):
                        continue
                    if NOMINATIF.search(cible):
                        continue
                    vus.add(cible)
                    file.append((cible, prof + 1))
    print(f"{domaine} : {pages} pages visitées, {gardees} pages de formation gardées, {pdfs} PDF")


if __name__ == "__main__":
    main()
