/**
 * Client typé de tawjih-api. Les types suivent `tawjih-api/src/tawjih/api/schemas.py`,
 * `api/routes_chat.py`, `chat/service.py` et `chat/blocs.py` : si le contrat change là-bas,
 * il change ici.
 *
 * En dev, Vite relaie /api vers http://localhost:8000 (voir vite.config.ts).
 * En prod, VITE_API_URL peut pointer vers une autre origine.
 */

import type {Bloc, DebugApi, RefSourceApi} from '../data/historique';
import type {StatutFait} from '../data/affichage';

export type SectionApi =
  | 'lettres'
  | 'mathematiques'
  | 'sciences_experimentales'
  | 'economie_gestion'
  | 'sciences_techniques'
  | 'sciences_informatique'
  | 'sport';

export type PositionApi = 'au-dessus' | 'certaines-annees' | 'en-dessous';

/** Clés d'année envoyées en JSON : des chaînes (« 2023 »). */
export type ParAnnee<T> = Record<string, T>;

export interface SourceApi {
  document: string;
  url: string;
  page?: number | null;
}

export interface LigneCalculApi {
  libelle: string;
  detail: string;
  valeur: number;
}

export interface OffreApi {
  type_bac: SectionApi;
  formule: string;
  formule_a_verifier: boolean;
  capacite: number;
  matiere_exigee: boolean;
  seuils: ParAnnee<number | null>;
}

export interface FiliereCatalogueApi {
  code: string;
  nom: string;
  intitule: string;
  diplome: string | null;
  duree: number | null;
  etablissement: string;
  universite: string;
  universite_fr: string | null;
  domaine: string;
  domaine_fr: string | null;
  restriction: string;
  page_guide: number;
  offres: OffreApi[];
}

export interface CatalogueApi {
  annee: number;
  total: number;
  filieres: FiliereCatalogueApi[];
  sources: SourceApi[];
}

export interface ReglesApi {
  annee: number;
  sections: Record<SectionApi, string>;
  matieres: Record<string, string>;
  coefficients_fg: Record<SectionApi, Record<string, number>>;
  sources: SourceApi[];
}

export type Notes = Record<string, number>;

export interface ScoreApi {
  code: string;
  filiere: string;
  etablissement: string;
  section: SectionApi;
  fg: number;
  fg_lignes: LigneCalculApi[];
  formule: string;
  t: number;
  t_lignes: LigneCalculApi[];
  capacite: number;
  seuils: ParAnnee<number | null>;
  position: PositionApi | null;
  ecarts: ParAnnee<number>;
  annees_sans_score: number[];
  avertissement: string;
  sources: SourceApi[];
}

export type ErreurFiliere =
  | 'non_ouverte_a_la_section'
  | 'formule_a_verifier'
  | 'notes_manquantes'
  | 'filiere_inconnue';

export interface ResultatFiliereApi {
  code: string;
  t: number | null;
  position: PositionApi | null;
  ecarts: ParAnnee<number>;
  moyenne_seuils: number | null;
  erreur: ErreurFiliere | null;
  manquantes: string[];
}

export interface ScoresApi {
  section: SectionApi;
  fg: number;
  fg_lignes: LigneCalculApi[];
  resultats: ResultatFiliereApi[];
  avertissement: string;
  sources: SourceApi[];
}

export interface ComparaisonApi {
  code: string;
  section: SectionApi;
  t: number;
  seuils: ParAnnee<number | null>;
  position: PositionApi | null;
  ecarts: ParAnnee<number>;
  annees_sans_score: number[];
  avertissement: string;
  sources: SourceApi[];
}

// ─── Conversation et mémoire (tawjih/api/routes_chat.py, tawjih/chat/service.py) ─
// Toute la logique (compréhension, faits, recommandations) est côté serveur : le front affiche.

/** Réponse de l'élève à une carte de clarification. */
export interface RepClarifApi {
  bloc_id: string;
  valeur: unknown;
  label?: string | null;
}

/** Réponse de l'élève à une demande de confirmation (fait contradictoire). */
export interface RepConfirmationApi {
  fait_id: number;
  accepte: boolean;
}

/** Un tour : un message tapé, OU une réponse de carte, OU une confirmation. */
export interface RequeteChatApi {
  message?: string | null;
  eleve_id?: string | null;
  conversation_id?: string | null;
  clarification?: RepClarifApi | null;
  confirmation?: RepConfirmationApi | null;
}

/** Profil dérivé des faits actifs (vue du serveur). `statuts` : statut par clé de fait. */
export interface EtatProfilApi {
  section: SectionApi | null;
  notes: Notes;
  interets: string[];
  sujets_aimes: string[];
  sujets_refuses: string[];
  statuts: Record<string, StatutFait>;
}

export interface ReponseChatApi {
  etapes: string[];
  blocs: Bloc[];
  suggestions: string[];
  sources: RefSourceApi[];
  debug: DebugApi | null;
  eleve_id: string;
  conversation_id: string;
  profil: EtatProfilApi;
  /** Contexte du dialogue (sujets, codes et ville en cours) : non affiché. */
  contexte: Record<string, unknown>;
}

/** Un fait retenu sur l'élève. Clés : section, note:<matière>, interet:<id>, gout:<sujet>,
 * universite:<nom officiel>, gouvernorat, mobilite. */
export interface FaitApi {
  id: number;
  cle: string;
  valeur: unknown;
  libelle: string;
  statut: StatutFait;
  source: string;
  cree_le: string;
  remplace_par: number | null;
  rejete: boolean;
}

export interface ProfilCompletApi {
  eleve_id: string;
  profil: EtatProfilApi;
  faits: FaitApi[];
  retention_jours: number;
}

export interface EffacementApi {
  efface: boolean;
  lignes: number;
}

// ─── Recommandations (POST /api/recommandations) ────────────────────────────

export interface RaisonRecoApi {
  texte: string;
  /** Champ calculé de l'item qui justifie la raison (chemin pointé). */
  champ: string;
}

export interface ItemRecoApi {
  code: string;
  nom: string;
  etablissement: string;
  tutelle: string;
  gouvernorat: string;
  categorie: string;
  score: number;
  t: number | null;
  position: PositionApi | null;
  marge: number | null;
  faisabilite: {
    proba: number | null;
    annees_connues: number;
    annees_au_dessus: number | null;
    historique_court: boolean;
    moyenne_seuils: number | null;
    sigma: number | null;
  };
  alignement: {
    score: number | null;
    semantique: number | null;
    sujets_correspondants: string[];
    interets_correspondants: string[];
  };
  notes: {
    fit: number | null;
    points_forts: string[];
    matieres_formule: string[];
  };
  contraintes: {
    universite_preferee: boolean | null;
    meme_gouvernorat: boolean | null;
    score: number | null;
  };
  raisons: RaisonRecoApi[];
  ecarts: RaisonRecoApi[];
}

export interface ReponseRecoApi {
  items: ItemRecoApi[];
  total: number;
  par_categorie: Record<string, number>;
  /** Catégories définies par le serveur, dans l'ordre d'affichage. */
  categories: Record<string, {titre: string; description: string}>;
  poids: Record<string, number>;
  /** Ce qui manque au profil : « section », « notes », « preferences ». */
  profil_incomplet: string[];
}

/** Erreur structurée renvoyée par l'API ({erreur, message, details}) ou erreur réseau. */
export class ErreurApi extends Error {
  readonly statut: number;
  readonly code: string;
  readonly details: Record<string, unknown> | null;

  constructor(statut: number, code: string, message: string, details: Record<string, unknown> | null = null) {
    super(message);
    this.name = 'ErreurApi';
    this.statut = statut;
    this.code = code;
    this.details = details;
  }

  /** Codes des matières manquantes, pour une erreur `notes_manquantes`. */
  get manquantes(): string[] {
    const liste = this.details?.manquantes;
    return Array.isArray(liste) ? liste.map(m => String((m as {code: string}).code)) : [];
  }
}

const BASE = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') ?? '';

async function appeler<T>(chemin: string, init?: RequestInit): Promise<T> {
  let r: Response;
  try {
    r = await fetch(`${BASE}${chemin}`, {
      ...init,
      headers: {
        ...(init?.body instanceof FormData ? {} : {'Content-Type': 'application/json'}),
        ...init?.headers,
      },
    });
  } catch {
    throw new ErreurApi(0, 'reseau', 'Le serveur Tawjih ne répond pas. Vérifie ta connexion, puis réessaie.');
  }
  const corps = await r.json().catch(() => null);
  if (!r.ok) {
    if (corps && typeof corps.erreur === 'string') {
      throw new ErreurApi(r.status, corps.erreur, corps.message ?? corps.erreur, corps.details ?? null);
    }
    // Validation FastAPI (422 sans format maison) ou erreur serveur.
    throw new ErreurApi(r.status, r.status === 422 ? 'requete_invalide' : 'serveur', 'La demande n’a pas pu être traitée.');
  }
  return corps as T;
}

const post = <T>(chemin: string, corps: unknown, signal?: AbortSignal) =>
  appeler<T>(chemin, {method: 'POST', body: JSON.stringify(corps), signal});

/** Seules les notes renseignées partent au serveur. */
export function notesRenseignees(notes: Record<string, number | null | undefined>): Notes {
  return Object.fromEntries(
    Object.entries(notes).filter((e): e is [string, number] => typeof e[1] === 'number'),
  );
}

export const api = {
  catalogue: () => appeler<CatalogueApi>('/api/catalogue'),
  regles: () => appeler<ReglesApi>('/api/regles'),
  /** État du service : mémoire utilisée et traitement par LLM externe (TAWJIH_LLM_DANS_API). */
  sante: (signal?: AbortSignal) => appeler<{
    statut: string; memoire: string; llm_dans_api: boolean; llm_disponible: boolean; stt_disponible: boolean;
  }>('/api/sante', {signal}),
  transcrire: async (audio: Blob, signal?: AbortSignal) => {
    signal?.throwIfAborted();
    let contenu: ArrayBuffer;
    try {
      // Détacher l’envoi du fichier disque choisi dans le navigateur : certains
      // navigateurs intégrés échouent à transmettre un File directement.
      contenu = await audio.arrayBuffer();
    } catch {
      throw new ErreurApi(0, 'audio_illisible', 'Le fichier WAV n’a pas pu être lu. Sélectionne-le à nouveau.');
    }
    signal?.throwIfAborted();
    const corps = new FormData();
    corps.append('file', new Blob([contenu], {type: 'audio/wav'}), 'enregistrement.wav');
    return appeler<{text: string}>('/api/transcriptions', {method: 'POST', body: corps, signal});
  },
  score: (code: string, section: SectionApi, notes: Notes, signal?: AbortSignal) =>
    post<ScoreApi>('/api/score', {code, section, notes}, signal),
  scores: (section: SectionApi, notes: Notes, codes?: string[], signal?: AbortSignal) =>
    post<ScoresApi>('/api/scores', {section, notes, ...(codes ? {codes} : {})}, signal),
  comparer: (code: string, section: SectionApi, t: number, signal?: AbortSignal) =>
    post<ComparaisonApi>('/api/comparer', {code, section, t}, signal),

  // Conversation : un tour par appel. Le prénom de l'élève n'est jamais envoyé.
  chat: (requete: RequeteChatApi, signal?: AbortSignal) => post<ReponseChatApi>('/api/chat', requete, signal),

  // Mémoire de l'élève, gardée par le serveur.
  profilEleve: (eleveId: string, historique = false, signal?: AbortSignal) =>
    appeler<ProfilCompletApi>(
      `/api/eleves/${encodeURIComponent(eleveId)}/profil${historique ? '?historique=true' : ''}`,
      {signal},
    ),
  /** Correction par l'élève ; `valeur: null` oublie le fait. */
  corrigerFait: (eleveId: string, cle: string, valeur: unknown) =>
    appeler<ProfilCompletApi>(`/api/eleves/${encodeURIComponent(eleveId)}/faits`, {
      method: 'PUT',
      body: JSON.stringify({cle, valeur}),
    }),
  confirmerFait: (eleveId: string, faitId: number, accepte: boolean) =>
    appeler<ProfilCompletApi>(
      `/api/eleves/${encodeURIComponent(eleveId)}/faits/${faitId}/confirmation?accepte=${accepte}`,
      {method: 'POST'},
    ),
  effacerEleve: (eleveId: string) =>
    appeler<EffacementApi>(`/api/eleves/${encodeURIComponent(eleveId)}`, {method: 'DELETE'}),

  recommandations: (eleveId: string, options: {categorie?: string; limite?: number} = {}, signal?: AbortSignal) =>
    post<ReponseRecoApi>(
      '/api/recommandations',
      {eleve_id: eleveId, limite: options.limite ?? 50, ...(options.categorie ? {categorie: options.categorie} : {})},
      signal,
    ),
};
