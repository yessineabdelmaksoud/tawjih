/**
 * Catalogue officiel (filières + règles FG), chargé une fois depuis tawjih-api.
 *
 * Magasin hors React : le moteur de conversation (fonctions synchrones) le lit
 * directement, les composants s'y abonnent avec useCatalogue(). L'application
 * n'affiche ses pages qu'une fois le catalogue prêt (voir App.tsx).
 */

import {useSyncExternalStore} from 'react';

import {api, ErreurApi, type ReglesApi} from '../services/api';
import {depuisApi, type Filiere, type Matiere, type Section} from '../data/modele';

export interface EtatCatalogue {
  etat: 'chargement' | 'pret' | 'erreur';
  filieres: Filiere[];
  parCode: Map<string, Filiere>;
  regles: ReglesApi | null;
  erreur: string | null;
}

let etat: EtatCatalogue = {
  etat: 'chargement',
  filieres: [],
  parCode: new Map(),
  regles: null,
  erreur: null,
};
const abonnes = new Set<() => void>();
let enVol: Promise<void> | null = null;

function publier(suivant: EtatCatalogue) {
  etat = suivant;
  abonnes.forEach(f => f());
}

export function chargerCatalogue(): Promise<void> {
  if (etat.etat === 'pret') return Promise.resolve();
  if (enVol) return enVol;
  publier({...etat, etat: 'chargement', erreur: null});
  enVol = Promise.all([api.catalogue(), api.regles()])
    .then(([c, regles]) => {
      const filieres = c.filieres.map(depuisApi);
      publier({
        etat: 'pret',
        filieres,
        parCode: new Map(filieres.map(f => [f.code, f])),
        regles,
        erreur: null,
      });
    })
    .catch((e: unknown) => {
      publier({
        ...etat,
        etat: 'erreur',
        erreur: e instanceof ErreurApi ? e.message : 'Le catalogue n’a pas pu être chargé.',
      });
    })
    .finally(() => {
      enVol = null;
    });
  return enVol;
}

export function useCatalogue(): EtatCatalogue {
  return useSyncExternalStore(
    f => {
      abonnes.add(f);
      return () => abonnes.delete(f);
    },
    () => etat,
  );
}

// ─── Accès synchrones (catalogue déjà chargé) ───────────────────────────────

export const toutesFilieres = (): Filiere[] => etat.filieres;

export const filiereParCode = (code: string | null | undefined): Filiere | null =>
  (code && etat.parCode.get(code)) || null;

export function libelleMatiere(code: Matiere): string {
  return etat.regles?.matieres[code] ?? code;
}

/** Matières du FG pour une section, dans l'ordre du guide (MG d'abord). */
export function matieresFg(section: Section): Matiere[] {
  return Object.keys(etat.regles?.coefficients_fg[section] ?? {});
}

export function coefficientsFg(section: Section): Record<Matiere, number> {
  return etat.regles?.coefficients_fg[section] ?? {};
}

/** Notes du FG qui manquent encore pour cette section. */
export function manquantesFg(section: Section, notes: Record<Matiere, number | null>): Matiere[] {
  return matieresFg(section).filter(m => notes[m] == null);
}

/** Universités présentes dans le catalogue, avec leur libellé français, triées. */
export function universites(): Array<{valeur: string; label: string}> {
  const vues = new Map<string, string>();
  for (const f of etat.filieres) if (f.universite) vues.set(f.universite, f.universiteFr);
  return [...vues]
    .map(([valeur, label]) => ({valeur, label}))
    .sort((a, b) => a.label.localeCompare(b.label, 'fr'));
}

/** Domaines du guide, avec leur libellé français, dans l'ordre du nombre de filières. */
export function domaines(): Array<{valeur: string; label: string; total: number}> {
  const vus = new Map<string, {label: string; total: number}>();
  for (const f of etat.filieres) {
    const d = vus.get(f.domaine) ?? {label: f.domaineFr, total: 0};
    d.total += 1;
    vus.set(f.domaine, d);
  }
  return [...vus]
    .map(([valeur, d]) => ({valeur, ...d}))
    .sort((a, b) => b.total - a.total);
}
