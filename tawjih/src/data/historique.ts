/**
 * Historique des conversations : contrat des messages et stockage local de l'affichage.
 *
 * Chaque réponse de l'assistant est une suite de blocs typés, produits par tawjih-api
 * (POST /api/chat, voir `tawjih-api/src/tawjih/chat/blocs.py`). Le front les affiche tels
 * quels. Les blocs qui montrent des nombres (score, seuils) ne portent que les ENTRÉES
 * (section, notes, code filière, score donné par l'élève) : les nombres sont calculés par
 * tawjih-api à l'affichage, jamais écrits par le modèle.
 *
 * Seule la transcription affichée est gardée dans ce navigateur (le serveur n'a pas de route
 * pour relire une conversation) ; la mémoire de l'élève, elle, est sur le serveur.
 */

import type {Matiere, RefSource, Section} from './modele';

export type ClarifMode = 'type_nombre' | 'section' | 'notes' | 'interets' | 'filiere' | 'parcours' | 'villes';

/** Raison d'une recommandation, liée au champ calculé qui la justifie. */
export interface RaisonBloc {
  texte: string;
  champ: string;
}

/** Une filière recommandée dans le chat, avec ses raisons telles que le serveur les donne. */
export interface ItemRecoBloc {
  code: string;
  categorie: string;
  raisons: RaisonBloc[];
  ecarts: string[];
}

export type Bloc =
  | {type: 'texte'; texte: string}
  | {type: 'programme'; code: string}
  | {
      /** Score calculé par /api/score à partir de ces notes (copie au moment de la question). */
      type: 'score';
      code: string;
      section: Section;
      notes: Record<Matiere, number>;
    }
  | {
      /** Score T comparé par /api/comparer : donné par l'élève (pas recalculé) ou calculé par le moteur. */
      type: 'seuils';
      code: string;
      section: Section;
      t: number;
      origine?: 'eleve' | 'calcule';
    }
  | {
      type: 'clarif';
      id: string;
      mode: ClarifMode;
      /** Intention que le serveur reprendra une fois la question réglée. */
      suite: string;
      codes: string[];
      nombre?: number | null;
      options?: {valeur: string; label: string; description: string}[];
      titre?: string | null;
      etape?: string | null;
      resume?: string[];
      validerLabel?: string | null;
      passerLabel?: string | null;
      /** Score T déjà confirmé comme tel par l'élève (à comparer, pas à recalculer). */
      scoreIndique?: number | null;
      /** Réponse de l'élève, ajoutée par le front une fois la carte répondue. */
      reponse?: string | null;
    }
  | {type: 'comparaison'; codes: string[]}
  | {type: 'recommandations'; codes: string[]; items: ItemRecoBloc[]}
  | {type: 'soutien'}
  | {type: 'action'; label: string; route: string}
  | {
      /** Extrait d'un document officiel cité par le serveur. */
      type: 'citation';
      document: string;
      page?: number | null;
      extrait: string;
    }
  | {
      /** Un fait contradictoire attend l'accord de l'élève avant de remplacer l'ancien. */
      type: 'confirmation';
      id: string;
      fait_id: number;
      cle: string;
      ancienne: string;
      nouvelle: string;
      /** Réponse de l'élève, ajoutée par le front une fois la carte répondue. */
      reponse?: string | null;
    };

/** Source telle que le serveur l'envoie (`page` et `extrait` peuvent valoir null). */
export interface RefSourceApi {
  docId: string;
  page?: number | null;
  extrait?: string | null;
}

/** Source du serveur → source affichable (sans les null). */
export function depuisSourceApi(s: RefSourceApi): RefSource {
  return {
    docId: s.docId,
    ...(s.page != null ? {page: s.page} : {}),
    ...(s.extrait != null ? {extrait: s.extrait} : {}),
  };
}

/** Détails techniques d'une réponse (mode développeur). */
export interface DebugApi {
  intention: string;
  /** Étage de la compréhension qui a tranché (règles, classifieur, LLM). */
  source?: string | null;
  regles: string[];
}

export type Debug = DebugApi;

export interface Message {
  id: string;
  role: 'user' | 'assistant';
  at: string;
  texte?: string;
  blocs?: Bloc[];
  suggestions?: string[];
  sources?: RefSource[];
  debug?: Debug;
  estSignale?: boolean;
}

export interface Conversation {
  id: string;
  /** Identifiant de la conversation côté serveur (conversation_id), connu après le premier tour. */
  serveurId?: string;
  titre: string;
  estTitreManuel?: boolean;
  creeLe: string;
  majLe: string;
  messages: Message[];
}

const CLE = 'tawjih.conversations.v4';

export function nouvelId(): string {
  return Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
}

export function maintenant(): string {
  return new Date().toISOString();
}

export function aDesMessagesEleve(c: Conversation): boolean {
  return c.messages.some(m => m.role === 'user');
}

/** Titre lisible : la question de l'élève, nettoyée et raccourcie. */
export function titreDepuis(texte: string): string {
  const propre = texte.replace(/\s+/g, ' ').trim();
  const court = propre.length > 46 ? `${propre.slice(0, 44).trimEnd()}…` : propre;
  return court.charAt(0).toUpperCase() + court.slice(1);
}

export function chargerConversations(): Conversation[] {
  try {
    const brut = localStorage.getItem(CLE);
    if (brut) return JSON.parse(brut) as Conversation[];
  } catch {
    // stockage indisponible : on repart des exemples
  }
  return CONVERSATIONS_EXEMPLE;
}

export function sauverConversations(conversations: Conversation[]) {
  try {
    localStorage.setItem(CLE, JSON.stringify(conversations));
  } catch {
    // navigation privée : l'historique reste le temps de la session
  }
}

export type GroupeDate = 'Aujourd’hui' | 'Hier' | 'Précédentes';

export function groupeDe(iso: string, now = new Date()): GroupeDate {
  const d = new Date(iso);
  const jour = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const diff = Math.round((jour(now) - jour(d)) / 86_400_000);
  if (diff <= 0) return 'Aujourd’hui';
  if (diff === 1) return 'Hier';
  return 'Précédentes';
}

export function grouper(conversations: Conversation[]) {
  const ordre: GroupeDate[] = ['Aujourd’hui', 'Hier', 'Précédentes'];
  const tries = [...conversations].sort((a, b) => b.majLe.localeCompare(a.majLe));
  return ordre
    .map(groupe => ({
      groupe,
      conversations: tries.filter(c => groupeDe(c.majLe) === groupe),
    }))
    .filter(g => g.conversations.length > 0);
}

export function dateCourte(iso: string): string {
  const g = groupeDe(iso);
  if (g !== 'Précédentes') return g;
  return new Date(iso).toLocaleDateString('fr-FR', {day: 'numeric', month: 'short'});
}

// ─── Conversations d'exemple ────────────────────────────────────────────────

const ilYa = (jours: number, heures = 0) =>
  new Date(Date.now() - jours * 86_400_000 - heures * 3_600_000).toISOString();

const CONVERSATIONS_EXEMPLE: Conversation[] = [
  {
    id: 'exemple-pharmacie',
    titre: 'Différence entre pharmacie et dentaire',
    creeLe: ilYa(1, 2),
    majLe: ilYa(1, 2),
    messages: [
      {
        id: 'ex-p1',
        role: 'user',
        at: ilYa(1, 2),
        texte: 'Chnowa el far9 bin pharmacie w dentaire ?',
      },
      {
        id: 'ex-p2',
        role: 'assistant',
        at: ilYa(1, 2),
        blocs: [
          {
            type: 'texte',
            texte:
              'Les deux sont à Monastir, ouvertes aux mêmes sections, mais ce ne sont pas les mêmes études. Voilà ce que disent les documents officiels :',
          },
          {type: 'comparaison', codes: ['34701', '34702']},
        ],
        suggestions: ['Na7seb el score mte3i l pharmacie', 'Chnowa najm na9ra ?'],
        sources: [
          {docId: 'capacite', page: 118, extrait: '34701 · الصيدلة · كلية الصيدلة بالمنستير'},
          {docId: 'capacite', page: 119, extrait: '34702 · طب الأسنان · كلية طب الأسنان بالمنستير'},
        ],
      },
    ],
  },
  {
    id: 'exemple-info',
    titre: 'Informatique à Sousse',
    creeLe: ilYa(4),
    majLe: ilYa(4),
    messages: [
      {
        id: 'ex-i1',
        role: 'user',
        at: ilYa(4),
        texte: 'Informatique fi Sousse kifech ?',
      },
      {
        id: 'ex-i2',
        role: 'assistant',
        at: ilYa(4),
        blocs: [
          {
            type: 'texte',
            texte: 'À Sousse, le guide 2026 propose plusieurs licences en informatique. En voici deux :',
          },
          {type: 'programme', code: '30523'},
          {type: 'programme', code: '30524'},
        ],
        suggestions: ['Na7seb el score mte3i', 'Nektechef les filières'],
        sources: [
          {docId: 'capacite', page: 82, extrait: '30523 · الإجازة في علوم الإعلامية'},
          {docId: 'capacite', page: 86, extrait: '30524 · الإجازة في هندسة نظم الإعلامية'},
        ],
      },
    ],
  },
];
