/**
 * Scores T du profil pour toutes les filières ouvertes à sa section, calculés en un appel
 * par tawjih-api (/api/scores). Recalculés quand la section ou les notes changent.
 *
 * Aucun score n'est calculé dans le navigateur : sans réponse du serveur, il n'y a pas de score.
 */

import {useEffect, useSyncExternalStore} from 'react';

import {
  api,
  ErreurApi,
  notesRenseignees,
  type LigneCalculApi,
  type ResultatFiliereApi,
} from '../services/api';
import type {Profil, Section} from '../data/modele';
import {manquantesFg} from './catalogue';

export interface EtatScores {
  /** 'incomplet' : section absente ou notes du FG manquantes, rien à calculer. */
  etat: 'incomplet' | 'chargement' | 'pret' | 'erreur';
  cle: string | null;
  section: Section | null;
  fg: number | null;
  fgLignes: LigneCalculApi[];
  manquantesFg: string[];
  parCode: Map<string, ResultatFiliereApi>;
  avertissement: string | null;
  erreur: string | null;
}

const VIDE: EtatScores = {
  etat: 'incomplet',
  cle: null,
  section: null,
  fg: null,
  fgLignes: [],
  manquantesFg: [],
  parCode: new Map(),
  avertissement: null,
  erreur: null,
};

let etat: EtatScores = VIDE;
const abonnes = new Set<() => void>();
let controleur: AbortController | null = null;

function publier(suivant: EtatScores) {
  etat = suivant;
  abonnes.forEach(f => f());
}

function cleDe(p: Pick<Profil, 'section' | 'notes'>): string {
  return JSON.stringify([p.section, notesRenseignees(p.notes)]);
}

export function synchroniserScores(p: Pick<Profil, 'section' | 'notes'>) {
  const cle = cleDe(p);
  if (cle === etat.cle && etat.etat !== 'erreur') return;
  controleur?.abort();
  controleur = null;

  if (p.section == null) {
    publier({...VIDE, cle});
    return;
  }
  const manquantes = manquantesFg(p.section, p.notes);
  if (manquantes.length > 0) {
    publier({...VIDE, cle, section: p.section, manquantesFg: manquantes});
    return;
  }

  const c = new AbortController();
  controleur = c;
  const section = p.section;
  publier({...etat, etat: 'chargement', cle, section, erreur: null});
  api
    .scores(section, notesRenseignees(p.notes), undefined, c.signal)
    .then(r => {
      if (c.signal.aborted) return;
      publier({
        etat: 'pret',
        cle,
        section,
        fg: r.fg,
        fgLignes: r.fg_lignes,
        manquantesFg: [],
        parCode: new Map(r.resultats.map(x => [x.code, x])),
        avertissement: r.avertissement,
        erreur: null,
      });
    })
    .catch((e: unknown) => {
      if (c.signal.aborted) return;
      publier({
        ...VIDE,
        etat: 'erreur',
        cle,
        section,
        manquantesFg: e instanceof ErreurApi ? e.manquantes : [],
        erreur: e instanceof ErreurApi ? e.message : 'Le calcul des scores a échoué.',
      });
    });
}

/** Garde les scores alignés sur le profil (à appeler une fois, dans le fournisseur d'état). */
export function useSynchroScores(p: Pick<Profil, 'section' | 'notes'>) {
  const cle = cleDe(p);
  useEffect(() => {
    const t = window.setTimeout(() => synchroniserScores(p), 250);
    return () => window.clearTimeout(t);
    // La clé résume section + notes renseignées.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cle]);
}

export function useScores(): EtatScores {
  return useSyncExternalStore(
    f => {
      abonnes.add(f);
      return () => abonnes.delete(f);
    },
    () => etat,
  );
}

/** Lecture synchrone, pour le moteur de conversation. */
export const scoresActuels = (): EtatScores => etat;

export const resultatPour = (code: string): ResultatFiliereApi | null => etat.parCode.get(code) ?? null;
