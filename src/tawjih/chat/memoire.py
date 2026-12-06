"""Mémoire côté serveur : élèves, conversations, tours, journal de faits. Le profil est une vue dérivée des faits.

Règles (feuille de route, P2) :
- un fait a une valeur, un statut (`confirme` : l'élève l'a dit ou choisi ; `deduit` : Tawjih l'a compris ;
  `a_confirmer` : contredit un fait confirmé et attend l'accord de l'élève), le tour d'origine, et `remplace_par`
  quand un fait plus récent l'a remplacé — rien n'est effacé par une correction, tout reste traçable ;
- aucun état émotionnel n'est stocké : pas de colonne d'humeur, et un tour de détresse ne garde ni son texte ni son
  intention (l'alerte vit le temps de la réponse) ;
- l'effacement d'un élève supprime toutes ses lignes (conversations, tours, faits) ;
- les conversations expirent après TAWJIH_RETENTION_JOURS jours (30 par défaut) ; `purger()` les supprime.

Deux implémentations du même contrat : PostgreSQL (schéma `chat`, TAWJIH_PG_URL ou la base du compose) et mémoire
vive (tests, ou quand la base est absente — l'API le signale dans /api/sante).
"""

from __future__ import annotations

import json
import os
import threading
import uuid
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from typing import Any, Literal, Protocol

Statut = Literal["confirme", "deduit", "a_confirmer"]
TEXTE_NON_CONSERVE = "[message non conservé]"


def retention() -> timedelta:
    return timedelta(days=int(os.environ.get("TAWJIH_RETENTION_JOURS", "30")))


def _maintenant() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class Fait:
    id: int
    eleve_id: str
    cle: str
    valeur: Any
    statut: Statut
    source: str
    tour_id: int | None = None
    cree_le: datetime = field(default_factory=_maintenant)
    remplace_par: int | None = None
    rejete: bool = False

    @property
    def actif(self) -> bool:
        return self.remplace_par is None and not self.rejete and self.statut != "a_confirmer"


@dataclass
class TourStocke:
    id: int
    conversation_id: str
    role: Literal["eleve", "assistant"]
    texte: str
    intention: str | None
    cree_le: datetime = field(default_factory=_maintenant)


@dataclass
class Conversation:
    id: str
    eleve_id: str
    expire_le: datetime
    attente: dict | None = None
    cree_le: datetime = field(default_factory=_maintenant)


class Memoire(Protocol):
    def creer_eleve(self) -> str: ...
    def eleve_existe(self, eleve_id: str) -> bool: ...
    def creer_conversation(self, eleve_id: str) -> Conversation: ...
    def conversation(self, conversation_id: str) -> Conversation | None: ...
    def fixer_attente(self, conversation_id: str, attente: dict | None) -> None: ...
    def ajouter_tour(self, conversation_id: str, role: str, texte: str, intention: str | None) -> int: ...
    def tours(self, conversation_id: str, n: int = 6) -> list[TourStocke]: ...
    def faits(self, eleve_id: str) -> list[Fait]: ...
    def ajouter_fait(self, eleve_id: str, cle: str, valeur: Any, statut: Statut, source: str, tour_id: int | None) -> Fait: ...
    def marquer_remplace(self, ancien_id: int, nouveau_id: int) -> None: ...
    def fixer_statut(self, fait_id: int, statut: Statut) -> None: ...
    def rejeter(self, fait_id: int) -> None: ...
    def effacer_eleve(self, eleve_id: str) -> dict[str, int]: ...
    def purger(self, maintenant: datetime | None = None) -> int: ...


def _protege(texte: str, intention: str | None) -> tuple[str, str | None]:
    """Un tour de l'élève en détresse ne garde ni son texte ni son intention. La réponse de l'assistant (texte de
    soutien, sans rien de l'élève) est gardée telle quelle."""
    if intention == "detresse":
        return TEXTE_NON_CONSERVE, None
    return texte, intention


class MemoireRAM:
    def __init__(self) -> None:
        self._verrou = threading.Lock()
        self.eleves: set[str] = set()
        self.convs: dict[str, Conversation] = {}
        self._tours: list[TourStocke] = []
        self._faits: list[Fait] = []
        self._n = 0

    def _id(self) -> int:
        self._n += 1
        return self._n

    def creer_eleve(self) -> str:
        e = str(uuid.uuid4())
        self.eleves.add(e)
        return e

    def eleve_existe(self, eleve_id: str) -> bool:
        return eleve_id in self.eleves

    def creer_conversation(self, eleve_id: str) -> Conversation:
        c = Conversation(str(uuid.uuid4()), eleve_id, _maintenant() + retention())
        self.convs[c.id] = c
        return c

    def conversation(self, conversation_id: str) -> Conversation | None:
        return self.convs.get(conversation_id)

    def fixer_attente(self, conversation_id: str, attente: dict | None) -> None:
        self.convs[conversation_id].attente = attente

    def ajouter_tour(self, conversation_id: str, role: str, texte: str, intention: str | None) -> int:
        texte, intention = _protege(texte, intention)
        with self._verrou:
            t = TourStocke(self._id(), conversation_id, role, texte, intention)  # type: ignore[arg-type]
            self._tours.append(t)
        return t.id

    def tours(self, conversation_id: str, n: int = 6) -> list[TourStocke]:
        return [t for t in self._tours if t.conversation_id == conversation_id][-n:]

    def faits(self, eleve_id: str) -> list[Fait]:
        return [f for f in self._faits if f.eleve_id == eleve_id]

    def ajouter_fait(self, eleve_id, cle, valeur, statut, source, tour_id) -> Fait:
        with self._verrou:
            f = Fait(self._id(), eleve_id, cle, valeur, statut, source, tour_id)
            self._faits.append(f)
        return f

    def _maj(self, fait_id: int, **k) -> None:
        self._faits = [replace(f, **k) if f.id == fait_id else f for f in self._faits]

    def marquer_remplace(self, ancien_id: int, nouveau_id: int) -> None:
        self._maj(ancien_id, remplace_par=nouveau_id)

    def fixer_statut(self, fait_id: int, statut: Statut) -> None:
        self._maj(fait_id, statut=statut)

    def rejeter(self, fait_id: int) -> None:
        self._maj(fait_id, rejete=True)

    def effacer_eleve(self, eleve_id: str) -> dict[str, int]:
        convs = {c for c, v in self.convs.items() if v.eleve_id == eleve_id}
        n = {"conversations": len(convs), "tours": sum(t.conversation_id in convs for t in self._tours),
             "faits": sum(f.eleve_id == eleve_id for f in self._faits), "eleves": int(eleve_id in self.eleves)}
        self._tours = [t for t in self._tours if t.conversation_id not in convs]
        self._faits = [f for f in self._faits if f.eleve_id != eleve_id]
        self.convs = {c: v for c, v in self.convs.items() if c not in convs}
        self.eleves.discard(eleve_id)
        return n

    def compter(self, eleve_id: str) -> int:
        convs = {c for c, v in self.convs.items() if v.eleve_id == eleve_id}
        return (int(eleve_id in self.eleves) + len(convs) + sum(t.conversation_id in convs for t in self._tours)
                + sum(f.eleve_id == eleve_id for f in self._faits))

    def purger(self, maintenant: datetime | None = None) -> int:
        m = maintenant or _maintenant()
        morts = {c for c, v in self.convs.items() if v.expire_le <= m}
        self._tours = [t for t in self._tours if t.conversation_id not in morts]
        self.convs = {c: v for c, v in self.convs.items() if c not in morts}
        return len(morts)


SCHEMA = """
CREATE SCHEMA IF NOT EXISTS chat;
CREATE TABLE IF NOT EXISTS chat.eleves (
    id uuid PRIMARY KEY,
    cree_le timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS chat.conversations (
    id uuid PRIMARY KEY,
    eleve_id uuid NOT NULL REFERENCES chat.eleves(id) ON DELETE CASCADE,
    cree_le timestamptz NOT NULL DEFAULT now(),
    expire_le timestamptz NOT NULL,
    attente jsonb
);
CREATE TABLE IF NOT EXISTS chat.tours (
    id bigserial PRIMARY KEY,
    conversation_id uuid NOT NULL REFERENCES chat.conversations(id) ON DELETE CASCADE,
    role text NOT NULL CHECK (role IN ('eleve', 'assistant')),
    texte text NOT NULL,
    intention text CHECK (intention IS DISTINCT FROM 'detresse'),
    cree_le timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS chat.faits (
    id bigserial PRIMARY KEY,
    eleve_id uuid NOT NULL REFERENCES chat.eleves(id) ON DELETE CASCADE,
    cle text NOT NULL,
    valeur jsonb NOT NULL,
    statut text NOT NULL CHECK (statut IN ('confirme', 'deduit', 'a_confirmer')),
    source text NOT NULL,
    tour_id bigint REFERENCES chat.tours(id) ON DELETE SET NULL,
    cree_le timestamptz NOT NULL DEFAULT now(),
    remplace_par bigint REFERENCES chat.faits(id) ON DELETE SET NULL,
    rejete boolean NOT NULL DEFAULT false
);
CREATE INDEX IF NOT EXISTS faits_eleve ON chat.faits (eleve_id);
CREATE INDEX IF NOT EXISTS tours_conv ON chat.tours (conversation_id);
"""


def url_pg() -> str:
    return os.environ.get("TAWJIH_PG_URL") or (
        f"postgresql://tawjih:{os.environ.get('TAWJIH_PG_MDP', 'tawjih-local')}@127.0.0.1:5433/tawjih")


class MemoirePG:
    def __init__(self, url: str | None = None) -> None:
        import psycopg

        self._psycopg = psycopg
        self.url = url or url_pg()
        with self._c() as c:
            c.execute(SCHEMA)

    def _c(self):
        return self._psycopg.connect(self.url, autocommit=True, connect_timeout=3)

    def creer_eleve(self) -> str:
        e = str(uuid.uuid4())
        with self._c() as c:
            c.execute("INSERT INTO chat.eleves (id) VALUES (%s)", (e,))
        return e

    def eleve_existe(self, eleve_id: str) -> bool:
        try:
            uuid.UUID(eleve_id)
        except ValueError:
            return False
        with self._c() as c:
            return c.execute("SELECT 1 FROM chat.eleves WHERE id = %s", (eleve_id,)).fetchone() is not None

    def creer_conversation(self, eleve_id: str) -> Conversation:
        conv = Conversation(str(uuid.uuid4()), eleve_id, _maintenant() + retention())
        with self._c() as c:
            c.execute("INSERT INTO chat.conversations (id, eleve_id, expire_le) VALUES (%s, %s, %s)",
                      (conv.id, eleve_id, conv.expire_le))
        return conv

    def conversation(self, conversation_id: str) -> Conversation | None:
        try:
            uuid.UUID(conversation_id)
        except ValueError:
            return None
        with self._c() as c:
            r = c.execute("SELECT id, eleve_id, expire_le, attente, cree_le FROM chat.conversations WHERE id = %s",
                          (conversation_id,)).fetchone()
        return None if r is None else Conversation(str(r[0]), str(r[1]), r[2], r[3], r[4])

    def fixer_attente(self, conversation_id: str, attente: dict | None) -> None:
        with self._c() as c:
            c.execute("UPDATE chat.conversations SET attente = %s WHERE id = %s",
                      (None if attente is None else json.dumps(attente), conversation_id))

    def ajouter_tour(self, conversation_id: str, role: str, texte: str, intention: str | None) -> int:
        texte, intention = _protege(texte, intention)
        with self._c() as c:
            return c.execute("INSERT INTO chat.tours (conversation_id, role, texte, intention) VALUES (%s,%s,%s,%s) "
                             "RETURNING id", (conversation_id, role, texte, intention)).fetchone()[0]

    def tours(self, conversation_id: str, n: int = 6) -> list[TourStocke]:
        with self._c() as c:
            rs = c.execute("SELECT id, conversation_id, role, texte, intention, cree_le FROM chat.tours "
                           "WHERE conversation_id = %s ORDER BY id DESC LIMIT %s", (conversation_id, n)).fetchall()
        return [TourStocke(r[0], str(r[1]), r[2], r[3], r[4], r[5]) for r in reversed(rs)]

    def faits(self, eleve_id: str) -> list[Fait]:
        with self._c() as c:
            rs = c.execute("SELECT id, eleve_id, cle, valeur, statut, source, tour_id, cree_le, remplace_par, rejete "
                           "FROM chat.faits WHERE eleve_id = %s ORDER BY id", (eleve_id,)).fetchall()
        return [Fait(r[0], str(r[1]), r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9]) for r in rs]

    def ajouter_fait(self, eleve_id, cle, valeur, statut, source, tour_id) -> Fait:
        with self._c() as c:
            r = c.execute("INSERT INTO chat.faits (eleve_id, cle, valeur, statut, source, tour_id) "
                          "VALUES (%s,%s,%s,%s,%s,%s) RETURNING id, cree_le",
                          (eleve_id, cle, json.dumps(valeur), statut, source, tour_id)).fetchone()
        return Fait(r[0], eleve_id, cle, valeur, statut, source, tour_id, r[1])

    def marquer_remplace(self, ancien_id: int, nouveau_id: int) -> None:
        with self._c() as c:
            c.execute("UPDATE chat.faits SET remplace_par = %s WHERE id = %s", (nouveau_id, ancien_id))

    def fixer_statut(self, fait_id: int, statut: Statut) -> None:
        with self._c() as c:
            c.execute("UPDATE chat.faits SET statut = %s WHERE id = %s", (statut, fait_id))

    def rejeter(self, fait_id: int) -> None:
        with self._c() as c:
            c.execute("UPDATE chat.faits SET rejete = true WHERE id = %s", (fait_id,))

    def effacer_eleve(self, eleve_id: str) -> dict[str, int]:
        if not self.eleve_existe(eleve_id):  # un identifiant non UUID ferait échouer la requête (erreur 500)
            return {"conversations": 0, "tours": 0, "faits": 0, "eleves": 0}
        with self._c() as c:
            n = {
                "conversations": c.execute("SELECT count(*) FROM chat.conversations WHERE eleve_id = %s", (eleve_id,)).fetchone()[0],
                "tours": c.execute("SELECT count(*) FROM chat.tours t JOIN chat.conversations v ON v.id = t.conversation_id "
                                   "WHERE v.eleve_id = %s", (eleve_id,)).fetchone()[0],
                "faits": c.execute("SELECT count(*) FROM chat.faits WHERE eleve_id = %s", (eleve_id,)).fetchone()[0],
            }
            n["eleves"] = c.execute("DELETE FROM chat.eleves WHERE id = %s", (eleve_id,)).rowcount  # cascade
        return n

    def compter(self, eleve_id: str) -> int:
        with self._c() as c:
            return sum(c.execute(q, (eleve_id,)).fetchone()[0] for q in (
                "SELECT count(*) FROM chat.eleves WHERE id = %s",
                "SELECT count(*) FROM chat.conversations WHERE eleve_id = %s",
                "SELECT count(*) FROM chat.tours t JOIN chat.conversations v ON v.id = t.conversation_id WHERE v.eleve_id = %s",
                "SELECT count(*) FROM chat.faits WHERE eleve_id = %s"))

    def purger(self, maintenant: datetime | None = None) -> int:
        with self._c() as c:
            return c.execute("DELETE FROM chat.conversations WHERE expire_le <= %s", (maintenant or _maintenant(),)).rowcount


_memoire: Memoire | None = None
_derniere_purge: datetime | None = None


def purger_si_du(mem: "Memoire", maintenant: datetime | None = None) -> int:
    """Rétention appliquée sans tâche planifiée : au plus une purge par heure, déclenchée par le trafic (P7)."""
    global _derniere_purge
    m = maintenant or _maintenant()
    if _derniere_purge is not None and m - _derniere_purge < timedelta(hours=1):
        return 0
    _derniere_purge = m
    try:
        return mem.purger(m)
    except Exception:  # noqa: BLE001 — une purge ratée ne casse pas un tour de conversation ; réessayée plus tard
        _derniere_purge = None
        return 0


def memoire() -> Memoire:
    """PostgreSQL si joignable (TAWJIH_MEMOIRE=pg par défaut), sinon mémoire vive. TAWJIH_MEMOIRE=ram force la RAM."""
    global _memoire
    if _memoire is None:
        if os.environ.get("TAWJIH_MEMOIRE", "pg") == "ram":
            _memoire = MemoireRAM()
        else:
            try:
                _memoire = MemoirePG()
            except Exception:  # base absente : on le dit dans /api/sante, on ne plante pas
                _memoire = MemoireRAM()
    return _memoire


def fixer_memoire(m: Memoire | None) -> None:
    global _memoire
    _memoire = m
