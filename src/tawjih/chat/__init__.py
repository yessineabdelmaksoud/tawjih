"""Conversation côté serveur (P2) : /api/chat, mémoire de faits, gabarits déterministes."""

from .service import RequeteChat, ReponseChat, repondre, tour

__all__ = ["RequeteChat", "ReponseChat", "repondre", "tour"]
