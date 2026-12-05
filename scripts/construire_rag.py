"""Index RAG de Tawjih : passages sourcés + vecteurs BGE-M3 (dense et clairsemés) + plein texte, dans PostgreSQL.

    docker compose up -d && uv run scripts/charger_base.py      # la base et le référentiel d'abord
    uv sync --extra rag
    uv run scripts/construire_rag.py passages     # extrait et découpe → data/interim/rag/passages.jsonl
    uv run scripts/construire_rag.py indexer      # encode (BGE-M3, CPU) et écrit la table passages
    uv run scripts/construire_rag.py chercher "comment calculer le score T ?" [--public bac_tunisien]
    uv run scripts/construire_rag.py evaluer      # rappel@5 sur data/clean/questions_rag.jsonl (20, contrôle de fumée)
    uv run scripts/construire_rag.py evaluer --fichier questions_rag_v2.jsonl --split dev   # 190 questions (P1)

Corpus (aucun chiffre n'en sort vers l'élève : les nombres viennent des tables SQL) :
- guide2026.pdf : procédure, calcul du score, domaines. Texte PyMuPDF ; les 33 pages à police cassée sont
  remplacées par une transcription vision (data/interim/rag/transcriptions/, à relire).
- guideBE26.pdf (bac étranger) : transcription vision.
- guide_bm_tp_2026.pdf (bac français, « mission ») : pages de texte avant les tableaux.
- Fiches filières écrites depuis la base (intitulé, établissement, université, domaine, spécialités, bacs admis).
- Pages des universités (uj.rnu.tn, pilote).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
import unicodedata
from pathlib import Path

import psycopg

RACINE = Path(__file__).resolve().parents[1]
DATA = RACINE / "data"
RAG = DATA / "interim/rag"
PASSAGES = RAG / "passages.jsonl"
URL = os.environ.get(
    "TAWJIH_PG_URL", f"postgresql://tawjih:{os.environ.get('TAWJIH_PG_MDP', 'tawjih-local')}@127.0.0.1:5433/tawjih"
)
MODELE = "BAAI/bge-m3"
RECLASSEUR = "BAAI/bge-reranker-v2-m3"
TAILLE = 900  # caractères visés par passage
BACS = {"lettres": "آداب / lettres", "mathematiques": "رياضيات / mathématiques",
        "sciences_experimentales": "علوم تجريبية / sciences expérimentales",
        "economie_gestion": "اقتصاد وتصرف / économie et gestion", "sciences_techniques": "العلوم التقنية / technique",
        "sciences_informatique": "علوم الإعلامية / sciences de l'informatique", "sport": "رياضة / sport"}


# --- normalisation (la même que le NLU de tawjih-api) ----------------------------------------

def normaliser(t: str) -> str:
    t = unicodedata.normalize("NFKC", t).lower()  # NFKC : formes de présentation arabes → lettres
    t = "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")
    t = unicodedata.normalize("NFC", t).replace("ـ", "")
    t = re.sub("[أإآٱ]", "ا", t).replace("ى", "ي").replace("ة", "ه")
    return re.sub(r"\s+", " ", t).strip()


def langue(t: str) -> str:
    ar = len(re.findall(r"[؀-ۿ]", t))
    lat = len(re.findall(r"[A-Za-z]", t))
    return "ar" if ar > 3 * lat else "fr" if lat > 3 * ar else "mixte"


# --- découpage ---------------------------------------------------------------------------------

TITRE = re.compile(r"^(?:#{1,4} .+|\d+(?:\.\d+)*\s*[\)\-.]\s*\S.{0,70}|[^.:؛،]{3,60})$")


def decouper(texte: str, titre_page: str | None = None) -> list[tuple[str | None, str]]:
    """Paragraphes regroupés jusqu'à ~TAILLE caractères ; chaque passage garde le dernier titre vu."""
    lignes = [l.strip() for l in texte.replace("\r", "").split("\n")]
    blocs, courant = [], []
    for l in lignes:
        if not l:
            if courant:
                blocs.append(" ".join(courant))
                courant = []
            continue
        if l.startswith("#") or l.startswith("|") or l.startswith("- "):
            if courant:
                blocs.append(" ".join(courant))
                courant = []
            blocs.append(l)
        else:
            courant.append(l)
    if courant:
        blocs.append(" ".join(courant))

    passages, titre, tampon = [], titre_page, []
    for b in blocs:
        if b.startswith("#") or (len(b) <= 60 and TITRE.match(b) and not b.startswith("|")):
            if sum(map(len, tampon)) > 250:
                passages.append((titre, "\n".join(tampon)))
                tampon = []
            titre = b.lstrip("# ").strip()
            tampon.append(b)
            continue
        if tampon and sum(map(len, tampon)) + len(b) > TAILLE:
            passages.append((titre, "\n".join(tampon)))
            tampon = []
        tampon.append(b)
    if tampon:
        passages.append((titre, "\n".join(tampon)))
    return [(t, p) for t, p in passages if len(re.sub(r"\W", "", p)) >= 40]


# --- sources -----------------------------------------------------------------------------------

def pages_pdf(nom: str, public: str, jusqua: int | None = None):
    import pymupdf

    doc = pymupdf.open(DATA / "raw/orientation.tn" / nom)
    transcrites = {p.stem: p for p in (RAG / "transcriptions").glob("*.md")}
    for i, page in enumerate(doc):
        if jusqua and i + 1 > jusqua:
            break
        cle = f"{nom[:-4]}_p{i + 1:03d}"
        if cle in transcrites:
            texte = re.sub(r"<!--.*?-->", "", transcrites[cle].read_text(encoding="utf-8"), flags=re.S)
            extraction = "transcription_vision"
        else:
            texte = unicodedata.normalize("NFKC", page.get_text())
            extraction = "pymupdf"
        if len(texte.strip()) < 80:
            continue
        for titre, p in decouper(texte):
            yield {"document": nom, "page": i + 1, "titre": titre, "texte": p, "genre": "guide",
                   "public": public, "extraction": extraction}


def fin_texte_mission() -> int:
    """Dernière page de texte de guide_bm_tp_2026.pdf : les tableaux de filières commencent ensuite."""
    import pymupdf

    doc = pymupdf.open(DATA / "raw/orientation.tn/guide_bm_tp_2026.pdf")
    for i, page in enumerate(doc):
        t = page.get_text()
        if "Établissement et université" in t and "Code" in t:
            return i
    return len(doc)


# Expansion des fiches : libellés français tirés des sources de tawjih-api (sujets du NLU, domaines, universités)
# et ville de l'établissement, pour qu'une question en français ou en arabizi retrouve une fiche écrite en arabe.
API = Path(os.environ.get("TAWJIH_API", RACINE.parent / "tawjih-api")) / "src/tawjih"
VILLES_AR = {
    "تونس": "Tunis", "صفاقس": "Sfax", "سوسة": "Sousse", "المنستير": "Monastir", "القيروان": "Kairouan", "قابس": "Gabès",
    "قفصة": "Gafsa", "جندوبة": "Jendouba", "بنزرت": "Bizerte", "نابل": "Nabeul", "المهدية": "Mahdia", "مدنين": "Médenine",
    "باجة": "Béja", "الكاف": "Le Kef", "القصرين": "Kasserine", "سيدي بوزيد": "Sidi Bouzid", "توزر": "Tozeur",
    "قبلي": "Kébili", "تطاوين": "Tataouine", "زغوان": "Zaghouan", "سليانة": "Siliana", "منوبة": "Manouba",
    "بن عروس": "Ben Arous", "أريانة": "Ariana", "ماطر": "Mateur", "جربة": "Djerba", "نفطة": "Nefta",
}


def _libelles():
    import importlib.util

    spec = importlib.util.spec_from_file_location("libelles", API / "moteur/libelles.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sujets = json.loads((API / "nlu/sujets.json").read_text(encoding="utf-8"))["sujets"]
    return mod, [s for s in sujets if not s.get("hors_guide")]


def expansion(intitule: str, domaine: str | None, etab: str, univ: str, lib, sujets) -> str:
    propre = lib.intitule(intitule)
    noms = [s["libelle"] for s in sujets
            if (s.get("motif") and re.search(s["motif"], propre)) or (s.get("diplome") and lib.diplome(intitule) == s["diplome"])]
    villes = [fr for ar, fr in VILLES_AR.items() if ar in etab]
    morceaux = []
    if noms:
        morceaux.append("Filière : " + ", ".join(dict.fromkeys(noms)))
    if lib.diplome(intitule):
        morceaux.append(f"Diplôme : {lib.diplome(intitule)}")
    if villes:
        morceaux.append("Ville : " + ", ".join(villes))
    if domaine and domaine in lib.DOMAINES_FR:
        morceaux.append(f"Domaine : {lib.DOMAINES_FR[domaine]}")
    if univ in lib.UNIVERSITES_FR:
        morceaux.append(f"Université : {lib.UNIVERSITES_FR[univ]}")
    return "\n".join(morceaux)


def fiches_filieres():
    lib, sujets = _libelles()
    with psycopg.connect(URL) as conn:
        lignes = conn.execute(
            """SELECT f.code, f.intitule_ar, f.domaine_ar, e.nom_ar, e.universite_ar, f.specialites, f.conditions,
                      f.restriction, d.nom, f.page, array_agg(o.type_bac ORDER BY o.type_bac)
               FROM filieres f JOIN etablissements e ON e.id = f.etablissement_id
               JOIN offres o USING (code) LEFT JOIN documents d ON d.id = f.document_id
               GROUP BY f.code, e.nom_ar, e.universite_ar, d.nom ORDER BY f.code"""
        ).fetchall()
    for code, intitule, domaine, etab, univ, spec, cond, restr, doc, page, bacs in lignes:
        morceaux = [f"{intitule} (code {code})", f"المؤسسة / établissement : {etab}", f"الجامعة / université : {univ}"]
        if domaine:
            morceaux.append(f"الميدان / domaine : {domaine}")
        if spec:
            morceaux.append(f"الاختصاصات / spécialités : {spec.strip('- ')}")
        if cond or restr:
            morceaux.append(f"شروط / conditions : {' ; '.join(x for x in (cond, restr) if x)}")
        morceaux.append("الباكالوريا المقبولة / bacs admis : " + ", ".join(BACS.get(b, b) for b in bacs))
        if fr := expansion(intitule, domaine, etab, univ, lib, sujets):
            morceaux.append(fr)
        yield {"document": doc, "page": page, "titre": intitule, "texte": "\n".join(morceaux), "genre": "fiche_filiere",
               "public": "bac_tunisien", "extraction": "sql", "code": code}


def pages_universites():
    for f in sorted((DATA / "raw/universites").glob("*/pages.jsonl")):
        for l in f.read_text(encoding="utf-8").split("\n"):
            if not l.strip():
                continue
            p = json.loads(l)
            for titre, texte in decouper(p["texte"].replace(" | ", "\n"), p.get("titre")):
                yield {"document": p["url"], "page": None, "titre": titre, "texte": texte, "genre": "page_universite",
                       "public": "tous", "extraction": "html"}


def phase_passages() -> None:
    tous = [
        *pages_pdf("guide2026.pdf", "bac_tunisien"),
        *pages_pdf("guideBE26.pdf", "bac_etranger"),
        *pages_pdf("guide_bm_tp_2026.pdf", "bac_mission", jusqua=fin_texte_mission()),
        *fiches_filieres(),
        *pages_universites(),
    ]
    vus, uniques = set(), []
    for p in tous:  # les en-têtes répétés d'une page à l'autre ne comptent qu'une fois
        cle = normaliser(p["texte"])
        if cle not in vus:
            vus.add(cle)
            uniques.append(p)
    RAG.mkdir(parents=True, exist_ok=True)
    with PASSAGES.open("w", encoding="utf-8") as f:
        for p in uniques:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    from collections import Counter
    print(len(uniques), "passages →", PASSAGES)
    print(dict(Counter((p["document"] if p["genre"] == "guide" else p["genre"], p["extraction"]) for p in uniques)))


# --- encodeur BGE-M3 (dense + clairsemé), sans dépendance FlagEmbedding --------------------------

class Encodeur:
    def __init__(self) -> None:
        import torch
        from huggingface_hub import snapshot_download
        from transformers import AutoModel, AutoTokenizer

        dossier = Path(snapshot_download(MODELE, allow_patterns=["*.json", "*.bin", "*.pt", "*.model"],
                                         local_files_only=True))
        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(dossier)
        self.modele = AutoModel.from_pretrained(dossier).eval()
        self.clair = torch.nn.Linear(1024, 1)
        self.clair.load_state_dict(torch.load(dossier / "sparse_linear.pt", map_location="cpu"))
        self.speciaux = set(self.tok.all_special_ids)
        torch.set_num_threads(os.cpu_count() or 4)

    def encoder(self, textes: list[str], max_len: int = 512) -> list[tuple[list[float], dict[int, float]]]:
        torch = self.torch
        with torch.inference_mode():
            x = self.tok(textes, padding=True, truncation=True, max_length=max_len, return_tensors="pt")
            h = self.modele(**x).last_hidden_state
            dense = torch.nn.functional.normalize(h[:, 0], dim=-1)
            poids = torch.relu(self.clair(h)).squeeze(-1)
        sortie = []
        for i in range(len(textes)):
            sparse: dict[int, float] = {}
            for tid, w in zip(x["input_ids"][i].tolist(), poids[i].tolist()):
                if tid in self.speciaux or w <= 0:
                    continue
                if w > sparse.get(tid, 0):
                    sparse[tid] = w
            sortie.append((dense[i].tolist(), sparse))
        return sortie


class Reclasseur:
    """Cross-encodeur BGE-reranker-v2-m3 : lit la question et le passage ensemble, donne un score de pertinence."""

    def __init__(self) -> None:
        import torch
        from huggingface_hub import snapshot_download
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        dossier = snapshot_download(RECLASSEUR, local_files_only=True)
        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(dossier)
        self.modele = AutoModelForSequenceClassification.from_pretrained(dossier).eval()

    def scores(self, question: str, textes: list[str], lot: int = 8) -> list[float]:
        sortie: list[float] = []
        with self.torch.inference_mode():
            for i in range(0, len(textes), lot):
                x = self.tok([[question, t] for t in textes[i : i + lot]], padding=True, truncation=True,
                             max_length=512, return_tensors="pt")
                sortie += self.modele(**x).logits.view(-1).float().tolist()
        return sortie


def vec(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in v) + "]"


def svec(s: dict[int, float]) -> str:
    # pgvector : indices à partir de 1
    return "{" + ",".join(f"{k + 1}:{v:.5f}" for k, v in sorted(s.items())) + "}/250002"


def phase_indexer(lot: int = 16) -> None:
    passages = [json.loads(l) for l in PASSAGES.read_text(encoding="utf-8").split("\n") if l.strip()]
    enc = Encodeur()
    with psycopg.connect(URL) as conn:
        docs = dict(conn.execute("SELECT nom, id FROM documents").fetchall())
        for p in passages:
            if p["document"] not in docs:  # pages web : un document par URL
                docs[p["document"]] = conn.execute(
                    """INSERT INTO documents (nom, type, url) VALUES (%s, 'page_universite', %s)
                       ON CONFLICT (nom) DO UPDATE SET url = EXCLUDED.url RETURNING id""",
                    (p["document"], p["document"]),
                ).fetchone()[0]
        # Vecteurs déjà calculés pour un texte identique : réutilisés (seuls les passages nouveaux ou changés sont encodés).
        deja = {(t or "") + "\x00" + x: (d, s) for t, x, d, s in
                conn.execute("SELECT titre, texte, dense::text, clairseme::text FROM passages").fetchall()}
        conn.execute("TRUNCATE passages RESTART IDENTITY")
        ordre: dict[str, int] = {}
        encodes = 0
        for i in range(0, len(passages), lot):
            groupe = passages[i : i + lot]
            cles = [(p["titre"] or "") + "\x00" + p["texte"] for p in groupe]
            a_faire = [j for j, c in enumerate(cles) if c not in deja]
            nouveaux = enc.encoder([(groupe[j]["titre"] + "\n" if groupe[j]["titre"] else "") + groupe[j]["texte"]
                                    for j in a_faire]) if a_faire else []
            for j, (d, s) in zip(a_faire, nouveaux):
                deja[cles[j]] = (vec(d), svec(s))
            encodes += len(a_faire)
            for p, c in zip(groupe, cles):
                d, s = deja[c]
                ordre[p["document"]] = ordre.get(p["document"], 0) + 1
                conn.execute(
                    """INSERT INTO passages (document_id, page, ordre, titre, langue, genre, public, code, extraction,
                         texte, texte_norm, dense, clairseme)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::vector, %s::sparsevec)""",
                    (docs[p["document"]], p["page"], ordre[p["document"]], p["titre"], langue(p["texte"]), p["genre"],
                     p["public"], p.get("code"), p["extraction"], p["texte"], normaliser(p["texte"]), d, s),
                )
            conn.commit()
            print(f"\r{min(i + lot, len(passages))}/{len(passages)}", end="", flush=True)
    print(f"\nindex écrit ({encodes} passages encodés, {len(passages) - encodes} repris).")


# --- recherche hybride : dense + clairsemé + plein texte, fusion RRF ------------------------------

def chercher(conn: psycopg.Connection, enc: Encodeur, question: str, k: int = 5, public: str | None = None,
             voies: tuple[str, ...] = ("dense", "clairseme", "plein_texte"), profondeur: int = 30,
             reclasseur: Reclasseur | None = None, a_reclasser: int = 20) -> list[dict]:
    """Fusion RRF des voies demandées ; avec un reclasseur, les `a_reclasser` premiers sont relus et réordonnés."""
    d, s = enc.encoder([question], max_len=128)[0]
    filtre = "AND (p.public = %(public)s OR p.public = 'tous')" if public else ""
    mots = [m for m in re.findall(r"\w+", normaliser(question)) if len(m) > 1]
    requetes = {
        "dense": f"SELECT p.id FROM passages p WHERE true {filtre} ORDER BY p.dense <=> %(d)s::vector LIMIT %(n)s",
        "clairseme": f"SELECT p.id FROM passages p WHERE true {filtre} "
                     f"ORDER BY p.clairseme <#> %(s)s::sparsevec LIMIT %(n)s",
        "plein_texte": f"SELECT p.id FROM passages p WHERE p.tsv @@ to_tsquery('simple', %(q)s) {filtre} "
                       f"ORDER BY ts_rank(p.tsv, to_tsquery('simple', %(q)s)) DESC LIMIT %(n)s",
    }
    params = {"d": vec(d), "s": svec(s), "q": " | ".join(mots) or "_", "n": profondeur, "public": public}
    scores: dict[int, float] = {}
    for v in voies:
        for rang, (pid,) in enumerate(conn.execute(requetes[v], params).fetchall()):
            scores[pid] = scores.get(pid, 0) + 1 / (60 + rang + 1)  # Reciprocal Rank Fusion
    meilleurs = sorted(scores, key=scores.get, reverse=True)[: a_reclasser if reclasseur else k]
    if not meilleurs:
        return []
    lignes = conn.execute(
        """SELECT p.id, d.nom, p.page, p.titre, p.genre, p.code, p.extraction, p.texte FROM passages p
           JOIN documents d ON d.id = p.document_id WHERE p.id = ANY(%s)""", (meilleurs,)
    ).fetchall()
    par_id = {l[0]: l for l in lignes}
    if reclasseur:
        textes = [((par_id[i][3] + "\n") if par_id[i][3] else "") + par_id[i][7] for i in meilleurs]
        scores = dict(zip(meilleurs, reclasseur.scores(question, textes)))
        meilleurs = sorted(meilleurs, key=scores.get, reverse=True)[:k]
    return [dict(zip(("id", "document", "page", "titre", "genre", "code", "extraction", "texte"), par_id[i]),
                 score=round(scores[i], 4)) for i in meilleurs]


def phase_chercher(question: str, public: str | None) -> None:
    enc = Encodeur()
    with psycopg.connect(URL) as conn:
        for r in chercher(conn, enc, question, public=public, reclasseur=Reclasseur()):
            print(f"[{r['score']}] {r['document']} p.{r['page']} · {r['genre']} {r['code'] or ''} · {r['extraction']}")
            print("   ", r["texte"][:220].replace("\n", " / "))


def phase_evaluer(fichier: str = "questions_rag.jsonl", split: str | None = None, configs_noms: list[str] | None = None
                  ) -> None:
    """Rappel@5 et MRR : la bonne source (document + page, ou code de filière) est-elle dans les 5 premiers ?

    Avec questions_rag_v2.jsonl : seules les questions `repondable` comptent pour le rappel ; pour les autres on
    relève le meilleur score (le seuil de « preuve suffisante » se règle en P3, sur le dev). `--split test` ne se
    lance qu'aux jalons, comme le test final du NLU.
    """
    import statistics

    questions = [json.loads(l) for l in (DATA / "clean" / fichier).read_text(encoding="utf-8").split("\n") if l.strip()]
    if split:
        questions = [q for q in questions if q.get("split", "dev") == split]
    rep = [q for q in questions if q.get("repondable", True)]
    sans = [q for q in questions if not q.get("repondable", True)]
    enc, rec = Encodeur(), Reclasseur()
    tout = ("dense", "clairseme", "plein_texte")
    configs = {"dense": (("dense",), None, 20), "clairseme": (("clairseme",), None, 20),
               "plein_texte": (("plein_texte",), None, 20), "hybride (RRF)": (tout, None, 20),
               "dense + reclasseur 10": (("dense",), rec, 10), "dense + reclasseur 20": (("dense",), rec, 20),
               "hybride + reclasseur 20": (tout, rec, 20)}
    if configs_noms:
        configs = {k: v for k, v in configs.items() if k in configs_noms}
    print(f"{fichier} · split {split or 'tous'} · {len(rep)} répondables, {len(sans)} sans réponse")

    def bon(q, r):
        return bool((q.get("code") and r["code"] == q["code"])
                    or (r["document"] == q.get("document") and r["page"] in q.get("pages", [])))

    with psycopg.connect(URL) as conn:
        for nom, (voies, r, n) in configs.items():
            ok, rr, ms, hauts_rep, hauts_sans = 0, 0.0, [], [], []
            for q in [*rep, *sans]:
                t0 = time.perf_counter()
                res = chercher(conn, enc, q["question"], k=5, public=q.get("public"), voies=voies, reclasseur=r,
                               a_reclasser=n)
                ms.append(1000 * (time.perf_counter() - t0))
                haut = res[0]["score"] if res else float("-inf")
                if q.get("repondable", True):
                    rang = next((i for i, x in enumerate(res, 1) if bon(q, x)), None)
                    ok += rang is not None
                    rr += 1 / rang if rang else 0
                    hauts_rep.append(haut)
                else:
                    hauts_sans.append(haut)
            ms.sort()
            ligne = (f"{nom:26s} rappel@5 = {ok}/{len(rep)} ({100 * ok / max(len(rep), 1):.0f} %) · MRR {rr / max(len(rep), 1):.2f}"
                     f" · p50 {ms[len(ms) // 2]:.0f} ms · p95 {ms[int(0.95 * len(ms)) - 1]:.0f} ms")
            if r and sans:
                ligne += (f" · score haut médian : répondables {statistics.median(hauts_rep):.2f}, "
                          f"sans réponse {statistics.median(hauts_sans):.2f}")
            print(ligne, flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="phase", required=True)
    sp.add_parser("passages")
    sp.add_parser("indexer")
    c = sp.add_parser("chercher")
    c.add_argument("question")
    c.add_argument("--public")
    e = sp.add_parser("evaluer")
    e.add_argument("--fichier", default="questions_rag.jsonl")
    e.add_argument("--split", choices=["dev", "test"])
    e.add_argument("--config", action="append", help="Ne lancer que cette configuration (répétable).")
    a = ap.parse_args()
    if a.phase == "passages":
        phase_passages()
    elif a.phase == "indexer":
        phase_indexer()
    elif a.phase == "chercher":
        phase_chercher(a.question, a.public)
    else:
        phase_evaluer(a.fichier, a.split, a.config)


if __name__ == "__main__":
    main()
