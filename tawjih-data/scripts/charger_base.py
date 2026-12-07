"""Charge les données officielles nettoyées dans PostgreSQL (schéma : sql/01_schema.sql).

    docker compose up -d
    uv run scripts/charger_base.py            # recharge tout (idempotent : tables vidées puis remplies)

Sources : data/interim/catalogue_2026.csv, data/clean/etablissements_gouvernorats.csv,
data/clean/bonus_geographique.json, data/interim/scores_2023_2025.csv, data/clean/regles_2026.json,
data/raw/orientation.tn/manifeste.json (provenance des PDF). Connexion : TAWJIH_PG_URL ou la base du compose.
"""

from __future__ import annotations

import csv
import json
import os
import re
from datetime import datetime
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

RACINE = Path(__file__).resolve().parents[1]
DATA = RACINE / "data"
URL = os.environ.get(
    "TAWJIH_PG_URL", f"postgresql://tawjih:{os.environ.get('TAWJIH_PG_MDP', 'tawjih-local')}@127.0.0.1:5433/tawjih"
)
COLONNES_FILIERE = ("filiere", "conditions", "etablissement", "tutelle", "note_etablissement", "restriction",
                    "specialites", "domaine")


def vide(x: str) -> str | None:
    return x.strip() or None


def annee_de(nom: str) -> int | None:
    """Année la plus récente citée dans le nom (guide2026.pdf, guideBE26.pdf, sd_…_23_24_25.pdf)."""
    annees = [int(a) for a in re.findall(r"20(2\d)", nom)] or [int(a) for a in re.findall(r"(?<!\d)(2\d)(?!\d)", nom)]
    return 2000 + max(annees) if annees else None


def schema(cur: psycopg.Cursor) -> None:
    cur.execute((RACINE / "sql" / "01_schema.sql").read_text(encoding="utf-8"))


def documents(cur: psycopg.Cursor) -> dict[str, int]:
    manifeste = json.loads((DATA / "raw/orientation.tn/manifeste.json").read_text(encoding="utf-8"))
    ids = {}
    for nom, m in manifeste.items():
        cur.execute(
            """INSERT INTO documents (nom, type, url, sha256, octets, annee, collecte_le)
               VALUES (%s, 'pdf_officiel', %s, %s, %s, %s, %s)
               ON CONFLICT (nom) DO UPDATE SET url = EXCLUDED.url, sha256 = EXCLUDED.sha256,
                 octets = EXCLUDED.octets, annee = EXCLUDED.annee, collecte_le = EXCLUDED.collecte_le
               RETURNING id""",
            (nom, m["url"], m["sha256"], m["octets"], annee_de(nom), datetime.fromisoformat(m["collecte_le"])),
        )
        ids[nom] = cur.fetchone()[0]
    return ids


def catalogue(cur: psycopg.Cursor, doc_guide: int) -> tuple[int, int, int]:
    lignes = list(csv.DictReader((DATA / "interim/catalogue_2026.csv").open(encoding="utf-8")))
    lieux = {(g["etablissement"], g["universite"]): g for g in
             csv.DictReader((DATA / "clean/etablissements_gouvernorats.csv").open(encoding="utf-8"))}
    sans_bonus = set(json.loads((DATA / "clean/bonus_geographique.json").read_text(encoding="utf-8"))
                     ["codes_filiere_exclus"])
    etabs: dict[tuple[str, str], int] = {}
    vus: set[str] = set()
    nb_f = nb_o = 0
    for x in lignes:
        cle = (x["etablissement"].strip(), x["tutelle"].strip())
        if cle not in etabs:
            g = lieux[cle]
            cur.execute(
                """INSERT INTO etablissements (nom_ar, universite_ar, gouvernorat, localisation) VALUES (%s, %s, %s, %s)
                   ON CONFLICT (nom_ar, universite_ar) DO UPDATE SET gouvernorat = EXCLUDED.gouvernorat,
                     localisation = EXCLUDED.localisation RETURNING id""",
                (*cle, g["gouvernorat"] or None, g["methode"]),
            )
            etabs[cle] = cur.fetchone()[0]
        if x["code"] not in vus:  # colonnes de la filière : on garde la première ligne du guide
            vus.add(x["code"])
            cur.execute(
                """INSERT INTO filieres (code, intitule_ar, domaine_ar, etablissement_id, conditions, restriction,
                     specialites, note_etablissement, bonus_geo, document_id, page)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (x["code"], x["filiere"].strip(), vide(x["domaine"]), etabs[cle], vide(x["conditions"]),
                 vide(x["restriction"]), vide(x["specialites"]), vide(x["note_etablissement"]),
                 x["code"] not in sans_bonus, doc_guide,
                 int(x["page"]) if x["page"] else None),
            )
            nb_f += 1
        cur.execute(
            """INSERT INTO offres (code, type_bac, matiere_exigee, formule, formule_a_verifier, capacite,
                 document_id, page) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            (x["code"], x["type_bac"], vide(x["matiere_exigee"]), vide(x["formule"]),
             x["formule_a_verifier"].strip().lower() in ("1", "true", "oui", "vrai"),
             int(float(x["capacite"])) if x["capacite"] else None, doc_guide, int(x["page"]) if x["page"] else None),
        )
        nb_o += 1
    return len(etabs), nb_f, nb_o


def seuils(cur: psycopg.Cursor, doc_scores: int) -> int:
    n = 0
    with cur.copy("COPY seuils (code, type_bac, annee, score, document_id, page) FROM STDIN") as cp:
        for x in csv.DictReader((DATA / "interim/scores_2023_2025.csv").open(encoding="utf-8")):
            cp.write_row((x["code"], x["type_bac"], int(x["annee"]), float(x["score"]), doc_scores,
                          int(x["page"]) if x["page"] else None))
            n += 1
    return n


def regles(cur: psycopg.Cursor, doc_guide: int) -> int:
    r = json.loads((DATA / "clean/regles_2026.json").read_text(encoding="utf-8"))
    cur.execute("INSERT INTO regles (annee, contenu, document_id) VALUES (%s, %s, %s)",
                (r["annee"], Jsonb(r), doc_guide))
    for section, f in r["formules_fg"].items():
        cur.execute(
            """INSERT INTO formules_fg (annee, section, section_ar, texte, coefficients, document_id)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            (r["annee"], section, f.get("ar"), f["texte"], Jsonb(f["coefficients"]), doc_guide),
        )
    return len(r["formules_fg"])


def main() -> None:
    with psycopg.connect(URL) as conn, conn.cursor() as cur:
        schema(cur)
        cur.execute("TRUNCATE seuils, offres, filieres, etablissements, formules_fg, regles RESTART IDENTITY")
        docs = documents(cur)
        n_e, n_f, n_o = catalogue(cur, docs["guide_2026_tp.pdf"])  # guide de capacité, tour principal
        n_s = seuils(cur, docs["sd_par_typbac_23_24_25.pdf"])
        n_r = regles(cur, docs["guide2026.pdf"])
        cur.execute("SELECT count(*) FROM v_offres WHERE dernier_seuil IS NOT NULL")
        avec_seuil = cur.fetchone()[0]
        cur.execute("SELECT count(*) FILTER (WHERE gouvernorat IS NULL), count(*) FROM etablissements")
        sans_gouv, tous = cur.fetchone()
        cur.execute("SELECT count(*) FROM filieres WHERE NOT bonus_geo")
        sans_bonus_n = cur.fetchone()[0]
    print(f"documents {len(docs)} · établissements {n_e} · filières {n_f} · offres {n_o} · seuils {n_s} · "
          f"formules FG {n_r} · offres avec un seuil connu {avec_seuil} · établissements localisés "
          f"{tous - sans_gouv}/{tous} · filières sans bonus géographique {sans_bonus_n}")


if __name__ == "__main__":
    main()
