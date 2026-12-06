"""Télécharge les PDF officiels du portail orientation.tn (guides + scores).

- Lit les pages du portail et en extrait les liens PDF.
- Ne garde que les guides et les scores du dernier orienté (liste blanche).
- Exclut les listes nominatives d'élèves (données personnelles).
- Écrit data/raw/orientation.tn/<fichier>.pdf et un manifeste JSON
  (url, taille, sha256, date de collecte) pour pouvoir refaire la collecte chaque année.

Usage : uv run scripts/collecter_orientation.py [--dry-run]
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

RACINE = Path(__file__).resolve().parent.parent
SORTIE = RACINE / "data" / "raw" / "orientation.tn"
MANIFESTE = SORTIE / "manifeste.json"

PAGES = [
    "https://www.orientation.tn/orient/",
    "https://www.orientation.tn/orient/liens/score_dernier_ar.htm",
]
# Liste blanche : guides d'orientation et scores du dernier orienté.
GARDER = re.compile(r"/pdf/(guide|sd_)[^/]*\.pdf$", re.IGNORECASE)
# Jamais : listes nominatives (affectations, listes d'attente, convocations).
EXCLURE = re.compile(r"liste|aff_|attente|convoc|test", re.IGNORECASE)

ENTETES = {"User-Agent": "tawjih-data/0.1 (collecte de documents publics d'orientation)"}
PAUSE_S = 1.5  # politesse envers le serveur public


def lire_robots(client: httpx.Client) -> RobotFileParser:
    """robots.txt d'orientation.tn : la règle vaut pour toute la collecte (README de tawjih-data). Absent ou
    illisible → aucune interdiction déclarée."""
    robots = RobotFileParser()
    try:
        r = client.get("https://www.orientation.tn/robots.txt")
        robots.parse(r.text.splitlines() if r.status_code == 200 else [])
    except httpx.HTTPError:
        robots.parse([])
    return robots


def autorise(robots: RobotFileParser, url: str) -> bool:
    ok = robots.can_fetch(ENTETES["User-Agent"], url)
    if not ok:
        print(f"  ! {url} : interdit par robots.txt, ignoré")
    return ok


def liens_pdf(client: httpx.Client, robots: RobotFileParser) -> list[str]:
    urls: set[str] = set()
    for page in PAGES:
        if not autorise(robots, page):
            continue
        r = client.get(page)
        r.raise_for_status()
        soup = BeautifulSoup(r.content, "html.parser")
        for a in soup.find_all("a", href=True):
            url = urljoin(str(r.url), a["href"]).replace("http://", "https://", 1)
            if GARDER.search(url) and not EXCLURE.search(url):
                urls.add(url)
        time.sleep(PAUSE_S)
    return sorted(urls)


def main() -> None:
    dry = "--dry-run" in sys.argv
    SORTIE.mkdir(parents=True, exist_ok=True)
    manifeste = json.loads(MANIFESTE.read_text()) if MANIFESTE.exists() else {}

    with httpx.Client(headers=ENTETES, timeout=120, follow_redirects=True) as client:
        robots = lire_robots(client)
        urls = [u for u in liens_pdf(client, robots) if autorise(robots, u)]
        print(f"{len(urls)} PDF retenus")
        for url in urls:
            nom = url.rsplit("/", 1)[-1]
            if dry:
                print("  -", nom)
                continue
            r = client.get(url)
            if r.status_code != 200 or not r.content.startswith(b"%PDF"):
                print(f"  ! {nom} : HTTP {r.status_code}, ignoré")
                continue
            (SORTIE / nom).write_bytes(r.content)
            manifeste[nom] = {
                "url": url,
                "octets": len(r.content),
                "sha256": hashlib.sha256(r.content).hexdigest(),
                "collecte_le": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }
            print(f"  ✓ {nom} ({len(r.content) / 1e6:.1f} Mo)")
            time.sleep(PAUSE_S)

    if not dry:
        MANIFESTE.write_text(json.dumps(manifeste, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
