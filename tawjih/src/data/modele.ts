/**
 * Modèle du front : sections, matières, filières, profil.
 *
 * Les filières viennent de tawjih-api (guide d'orientation 2026 et scores des derniers orientés
 * 2023–2025, documents officiels publiés sur orientation.tn). Seule la correspondance
 * domaine → centres d'intérêt est un choix éditorial de Tawjih, signalé comme tel.
 */

import type {EtatProfilApi, FaitApi, FiliereCatalogueApi, SectionApi} from '../services/api';
import type {StatutFait} from './affichage';

// ─── Sections (types de bac) ────────────────────────────────────────────────

export type Section = SectionApi;

export const SECTIONS: Section[] = [
  'sciences_experimentales',
  'mathematiques',
  'sciences_informatique',
  'economie_gestion',
  'lettres',
  'sciences_techniques',
  'sport',
];

export const SECTION_LABEL: Record<Section, string> = {
  sciences_experimentales: 'Sciences expérimentales',
  mathematiques: 'Mathématiques',
  sciences_informatique: 'Sciences de l’informatique',
  economie_gestion: 'Économie et gestion',
  lettres: 'Lettres',
  sciences_techniques: 'Sciences techniques',
  sport: 'Sport',
};

export const estSection = (x: unknown): x is Section =>
  typeof x === 'string' && (SECTIONS as string[]).includes(x);

/** Code de matière de l'API (MG, M, SP, SVT, F, Ang, A, PH…). */
export type Matiere = string;

/** Matières que certaines formules T utilisent en plus de celles du FG. */
export const MATIERES_OPTIONNELLES: Matiere[] = ['A', 'PH', 'Info', 'SVT', 'SpSport', 'All', 'IT', 'Esp'];

// ─── Centres d'intérêt ──────────────────────────────────────────────────────

export type InteretId =
  | 'tech'
  | 'science'
  | 'sante'
  | 'business'
  | 'creativite'
  | 'aider'
  | 'langues'
  | 'sport';

export const INTERETS: Record<InteretId, {label: string; darja: string; description: string}> = {
  tech: {
    label: 'Technologie',
    darja: 'Informatique w machines',
    description: 'Coder, construire, comprendre comment marchent les outils.',
  },
  science: {
    label: 'Sciences',
    darja: 'Nefhem kifech tekhdem el 7ajet',
    description: 'Expérimenter, chercher, analyser.',
  },
  sante: {
    label: 'Santé',
    darja: 'Tob w sa7a',
    description: 'Soigner, prévenir, comprendre le corps humain.',
  },
  business: {
    label: 'Business et droit',
    darja: 'Commerce, gestion, 9anoun',
    description: 'Organiser, convaincre, gérer, défendre.',
  },
  creativite: {
    label: 'Créativité',
    darja: 'Design w ibda3',
    description: 'Dessiner, imaginer, créer des objets ou des images.',
  },
  aider: {
    label: 'Aider les autres',
    darja: 'N3awen e-nas',
    description: 'Accompagner, enseigner, prendre soin.',
  },
  langues: {
    label: 'Langues et lettres',
    darja: 'Loughat w adab',
    description: 'Lire, écrire, traduire, comprendre d’autres cultures.',
  },
  sport: {
    label: 'Sport et tourisme',
    darja: 'Riadha w siya7a',
    description: 'Bouger, animer, encadrer, accueillir.',
  },
};

export const INTERET_IDS = Object.keys(INTERETS) as InteretId[];

/**
 * Choix éditorial de Tawjih (pas un document officiel) : quels centres d'intérêt
 * correspondent à chacun des 10 domaines du guide 2026.
 */
const INTERETS_PAR_DOMAINE: Record<string, InteretId[]> = {
  'العلوم الصحيحة والتكنولوجيا': ['tech', 'science'],
  'الآداب واللغات والمراحل التحضيرية الأدبية': ['langues'],
  'العلوم الإقتصادية وعلوم التصرف': ['business'],
  'الثقافة والفنون الجميلة والفنون والحرف': ['creativite'],
  'علوم الصحة والطب وطب الأسنان والصيدلة': ['sante', 'aider'],
  'العلوم الإنسانية والإجتماعية والدينية والتربية': ['aider', 'langues'],
  'الهندسة المعمارية والمراحل التحضيرية العلمية': ['science', 'tech', 'creativite'],
  'العلوم الفلاحية والبيوتكنولوجيا والبيئة': ['science'],
  'السياحة والتنشيط والرياضة والتربية البدنية': ['sport'],
  'العلوم القانونية والعلوم السياسية': ['business'],
};

// ─── Années et documents ────────────────────────────────────────────────────

export const ANNEES = [2023, 2024, 2025] as const;
export type Annee = (typeof ANNEES)[number];
export const ANNEE_ORIENTATION = 2026;

export interface DocumentSource {
  id: string;
  titre: string;
  annee: number;
  editeur: string;
  url: string | null;
  estFictif: boolean;
}

const EDITEUR = 'Ministère de l’Enseignement supérieur · orientation.tn';

export const DOCUMENTS: Record<string, DocumentSource> = {
  guide2026: {
    id: 'guide2026',
    titre: 'Guide d’orientation universitaire 2026',
    annee: 2026,
    editeur: EDITEUR,
    url: 'https://www.orientation.tn/orient/pdf/guide2026.pdf',
    estFictif: false,
  },
  capacite: {
    id: 'capacite',
    titre: 'Guide de capacité, session principale 2026',
    annee: 2026,
    editeur: EDITEUR,
    url: 'https://www.orientation.tn/orient/pdf/guide_2026_tp.pdf',
    estFictif: false,
  },
  seuils: {
    id: 'seuils',
    titre: 'Scores du dernier orienté 2023–2025, par type de bac',
    annee: 2025,
    editeur: EDITEUR,
    url: 'https://www.orientation.tn/orient/pdf/sd_par_typbac_23_24_25.pdf',
    estFictif: false,
  },
};

export interface RefSource {
  docId: string;
  page?: number;
  extrait?: string;
}

// ─── Filières ───────────────────────────────────────────────────────────────

export interface Offre {
  section: Section;
  /** Formule T officielle, telle qu'écrite dans le guide (« FG+AR »). */
  formule: string;
  /** Formule illisible dans le PDF : aucun calcul n'est fait. */
  formuleAVerifier: boolean;
  capacite: number;
  matiereExigee: boolean;
  /** Score du dernier orienté ; null = pas de score publié cette année-là. */
  seuils: Record<Annee, number | null>;
}

export interface Filiere {
  code: string;
  /** Intitulé officiel complet, en arabe. */
  nom: string;
  /** Intitulé sans la durée. */
  intitule: string;
  diplome: string | null;
  duree: number | null;
  etablissement: string;
  universite: string;
  universiteFr: string;
  domaine: string;
  domaineFr: string;
  restriction: string;
  pageGuide: number;
  sections: Section[];
  offres: Partial<Record<Section, Offre>>;
  /** Déduits du domaine (choix éditorial, voir INTERETS_PAR_DOMAINE). */
  interets: InteretId[];
}

export function depuisApi(f: FiliereCatalogueApi): Filiere {
  const offres: Partial<Record<Section, Offre>> = {};
  for (const o of f.offres) {
    offres[o.type_bac] = {
      section: o.type_bac,
      formule: o.formule,
      formuleAVerifier: o.formule_a_verifier,
      capacite: o.capacite,
      matiereExigee: o.matiere_exigee,
      seuils: {
        2023: o.seuils['2023'] ?? null,
        2024: o.seuils['2024'] ?? null,
        2025: o.seuils['2025'] ?? null,
      },
    };
  }
  return {
    code: f.code,
    nom: f.nom,
    intitule: f.intitule,
    diplome: f.diplome,
    duree: f.duree,
    etablissement: f.etablissement,
    universite: f.universite,
    universiteFr: f.universite_fr ?? (f.universite || 'Université non précisée'),
    domaine: f.domaine,
    domaineFr: f.domaine_fr ?? f.domaine,
    restriction: f.restriction,
    pageGuide: f.page_guide,
    sections: SECTIONS.filter(s => offres[s] != null),
    offres,
    interets: INTERETS_PAR_DOMAINE[f.domaine] ?? [],
  };
}

/** Source officielle d'une filière : la page du guide de capacité. */
export const sourceFiliere = (f: Filiere): RefSource => ({
  docId: 'capacite',
  page: f.pageGuide,
  extrait: `${f.code} · ${f.intitule} · ${f.etablissement}`,
});

export const sourceSeuils = (f: Filiere): RefSource => ({
  docId: 'seuils',
  extrait: `Scores du dernier orienté pour ${f.code}, 2023 à 2025.`,
});

/** Libellé court lisible en français : « Licence · 3 ans ». */
export function diplomeDuree(f: Filiere): string {
  const parts = [f.diplome, f.duree != null ? `${f.duree} ans` : null].filter(Boolean);
  return parts.join(' · ');
}

// ─── Profil de l'élève (vue du serveur) ─────────────────────────────────────

/**
 * Profil tel que tawjih-api le dérive des faits retenus (réponse de /api/chat ou de
 * /api/eleves/{id}/profil). Le navigateur ne le garde pas : il le relit au serveur.
 */
export interface Profil {
  section: Section | null;
  /** Notes du bac sur 20, par code de matière de l'API ; le FG est calculé par le serveur. */
  notes: Record<Matiere, number | null>;
  interets: InteretId[];
  /** Sujets aimés et refusés (clés de sujet du serveur). */
  sujetsAimes: string[];
  sujetsRefuses: string[];
  /** Universités préférées (nom officiel en arabe, tel que l'API le renvoie). */
  universites: string[];
  mobilite: 'reste' | 'peut_bouger';
  /** Statut de chaque fait actif, par clé (« section », « note:M »…). */
  statuts: Record<string, StatutFait>;
}

export const PROFIL_INITIAL: Profil = {
  section: null,
  notes: {},
  interets: [],
  sujetsAimes: [],
  sujetsRefuses: [],
  universites: [],
  mobilite: 'peut_bouger',
  statuts: {},
};

const estInteret = (x: string): x is InteretId => x in INTERETS;

/**
 * Vue du serveur → profil affichable. Simple recopie : `universites` et `mobilite` ne sont
 * pas dans le profil renvoyé par le serveur, on les lit dans les faits actifs quand on les a
 * (sinon on garde la dernière valeur connue).
 */
export function profilDepuisApi(p: EtatProfilApi, faits?: FaitApi[], precedent: Profil = PROFIL_INITIAL): Profil {
  const actifs = faits?.filter(f => f.remplace_par == null && !f.rejete && f.statut !== 'a_confirmer');
  const universites = Object.keys(p.statuts)
    .filter(cle => cle.startsWith('universite:'))
    .map(cle => cle.slice('universite:'.length));
  const mobilite = actifs ? actifs.find(f => f.cle === 'mobilite')?.valeur : precedent.mobilite;
  return {
    section: estSection(p.section) ? p.section : null,
    notes: {...p.notes},
    interets: p.interets.filter(estInteret),
    sujetsAimes: [...p.sujets_aimes],
    sujetsRefuses: [...p.sujets_refuses],
    universites,
    mobilite: mobilite === 'reste' ? 'reste' : 'peut_bouger',
    statuts: {...p.statuts},
  };
}

/** Service d'aide d'exemple : à remplacer par un service réel et vérifié. */
export const SERVICE_AIDE = {
  nom: 'Cellule d’écoute (exemple fictif)',
  horaires: 'Horaires à confirmer',
  note: 'Ce service n’existe pas encore. Avant la mise en ligne, le projet doit identifier un service réel, vérifier qu’il est disponible et afficher ses coordonnées ici.',
};
