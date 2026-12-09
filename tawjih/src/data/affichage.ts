/**
 * Affichage seulement : libellés, formats de nombres et raccourcis de l'écran d'accueil.
 *
 * Aucune logique métier ici : la compréhension des messages, la mémoire et les
 * recommandations vivent dans tawjih-api. Ce module ne fait que nommer et formater
 * ce que le serveur renvoie.
 */

import type {PositionApi} from '../services/api';

// ─── Position face au dernier orienté (jamais une probabilité) ──────────────

export type Position = PositionApi;

export const POSITION_LABEL: Record<Position, string> = {
  'au-dessus': 'Au-dessus des années publiées',
  'certaines-annees': 'Au-dessus certaines années',
  'en-dessous': 'En dessous des années publiées',
};

export const POSITION_PHRASE: Record<Position, string> = {
  'au-dessus': 'au-dessus du score du dernier orienté pour chacune des années publiées',
  'certaines-annees': 'au-dessus du score du dernier orienté certaines années seulement',
  'en-dessous': 'en dessous du score du dernier orienté pour chacune des années publiées',
};

export const estPosition = (x: unknown): x is Position =>
  x === 'au-dessus' || x === 'certaines-annees' || x === 'en-dessous';

// ─── Intentions (mode développeur) ──────────────────────────────────────────

export type Intention =
  | 'salutation'
  | 'calcul_score'
  | 'question_admission'
  | 'info_filiere'
  | 'comparaison'
  | 'recommandations'
  | 'decouverte'
  | 'explorer'
  | 'detresse'
  | 'hors_sujet'
  | 'inconnue';

export const INTENTION_LABEL: Record<Intention, string> = {
  salutation: 'salutation',
  calcul_score: 'calcul du score',
  question_admission: 'question d’admission',
  info_filiere: 'info filière',
  comparaison: 'comparaison',
  recommandations: 'recommandations',
  decouverte: 'découverte des intérêts',
  explorer: 'exploration',
  detresse: 'stress ou inquiétude',
  hors_sujet: 'hors orientation',
  inconnue: 'pas sûr',
};

/** Libellé d'une intention renvoyée par le serveur (la clé brute si elle est nouvelle). */
export const libelleIntention = (i: string): string => INTENTION_LABEL[i as Intention] ?? i;

// ─── Tri d'affichage de la page Recommandations ─────────────────────────────

/** « recommande » garde l'ordre du serveur ; les autres trient la liste reçue, sans la recalculer. */
export type Tri = 'recommande' | 'position' | 'nom' | 'lieu';

export const TRI_LABEL: Record<Tri, string> = {
  recommande: 'Recommandé',
  position: 'Position historique',
  nom: 'Nom',
  lieu: 'Université',
};

// ─── Mémoire : statuts des faits renvoyés par le serveur ────────────────────

export type StatutFait = 'confirme' | 'deduit' | 'a_confirmer';

export const STATUT_INFO: Record<StatutFait, {label: string; explication: string}> = {
  confirme: {
    label: 'Confirmé',
    explication: 'Tu l’as dit clairement, choisi toi-même ou confirmé.',
  },
  deduit: {
    label: 'Déduit',
    explication: 'Tawjih l’a compris d’une de tes phrases. Vérifie que c’est juste.',
  },
  a_confirmer: {
    label: 'À confirmer',
    explication: 'Cela contredit ce que tu avais dit avant : Tawjih attend ton accord avant de remplacer.',
  },
};

// ─── Écran d'accueil du chat ────────────────────────────────────────────────

/** Raccourcis de l'accueil : chacun envoie simplement son message à /api/chat. */
export const ACTIONS_ACCUEIL = [
  {
    titre: 'Chnowa najm na9ra?',
    description: 'Tes intérêts, les parcours et les villes, puis une sélection d’établissements.',
    message: 'Chnowa najm na9ra ?',
    icone: 'reco',
  },
  {
    titre: 'Na7seb el score mte3i',
    description: 'Ton score T pour une filière, calculé pas à pas.',
    message: 'Na7seb el score mte3i',
    icone: 'score',
  },
  {
    titre: 'Nektechef les filières',
    description: 'Parcourir les 723 formations du guide 2026.',
    message: 'Nektechef les filières',
    icone: 'explorer',
  },
  {
    titre: 'Ma na3rach chnowa n7eb',
    description: 'On commence par ce qui te plaît, sans pression.',
    message: 'Ma na3rach chnowa n7eb',
    icone: 'decouverte',
  },
] as const;

// ─── Nombres ────────────────────────────────────────────────────────────────

export function nombreFr(n: number, decimales = 2): string {
  return n.toLocaleString('fr-FR', {maximumFractionDigits: decimales});
}

export function ecartFr(n: number): string {
  const r = Math.round(n * 100) / 100;
  if (r === 0) return '0';
  return `${r > 0 ? '+' : '−'}${nombreFr(Math.abs(r))}`;
}
