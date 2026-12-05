/**
 * Briques partagées pour afficher une filière réelle et interroger tawjih-api.
 *
 * - <Intitule> : l'intitulé officiel est en arabe ; on l'affiche en RTL, tel quel.
 * - useScoreFiliere / useComparaison : un appel API avec états chargement / prêt / erreur,
 *   annulé si les entrées changent ou si le composant disparaît.
 */

import {useCallback, useEffect, useState} from 'react';
import {Text} from '@astryxdesign/core/Text';

import {api, ErreurApi, type ComparaisonApi, type Notes, type ScoreApi} from '../services/api';
import type {Filiere, Section} from '../data/modele';

export function Intitule({
  f,
  size,
  weight,
  maxLines,
  color,
}: {
  f: Pick<Filiere, 'intitule'>;
  size?: 'sm' | 'base' | 'lg' | 'xl';
  weight?: 'normal' | 'medium' | 'semibold' | 'bold';
  maxLines?: number;
  color?: 'primary' | 'secondary';
}) {
  return (
    <Text dir="rtl" size={size} weight={weight} maxLines={maxLines} color={color}>
      {f.intitule}
    </Text>
  );
}

/** Texte arabe quelconque (établissement, université en VO). */
export function TexteArabe({children, color, size}: {children: string; color?: 'primary' | 'secondary'; size?: 'sm' | 'base'}) {
  return (
    <Text dir="rtl" color={color} size={size}>
      {children}
    </Text>
  );
}

export interface EtatAppel<T> {
  etat: 'chargement' | 'pret' | 'erreur';
  donnees: T | null;
  erreur: ErreurApi | null;
  relancer: () => void;
}

/** Appel API piloté par une clé : null = rien à appeler. */
export function useAppel<T>(cle: string | null, appel: (signal: AbortSignal) => Promise<T>): EtatAppel<T> {
  const [essai, setEssai] = useState(0);
  const [etat, setEtat] = useState<Omit<EtatAppel<T>, 'relancer'>>({
    etat: 'chargement',
    donnees: null,
    erreur: null,
  });

  useEffect(() => {
    if (cle == null) return;
    const c = new AbortController();
    setEtat({etat: 'chargement', donnees: null, erreur: null});
    appel(c.signal)
      .then(donnees => {
        if (!c.signal.aborted) setEtat({etat: 'pret', donnees, erreur: null});
      })
      .catch((e: unknown) => {
        if (c.signal.aborted) return;
        setEtat({
          etat: 'erreur',
          donnees: null,
          erreur: e instanceof ErreurApi ? e : new ErreurApi(0, 'inconnue', 'Le calcul a échoué.'),
        });
      });
    return () => c.abort();
    // `appel` change à chaque rendu ; la clé résume ses entrées.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cle, essai]);

  const relancer = useCallback(() => setEssai(n => n + 1), []);
  return {...etat, relancer};
}

/** Score T détaillé d'une filière (/api/score) pour ces notes. */
export function useScoreFiliere(code: string, section: Section | null, notes: Notes): EtatAppel<ScoreApi> {
  const cle = section ? JSON.stringify([code, section, notes]) : null;
  return useAppel(cle, signal => api.score(code, section!, notes, signal));
}

/** Score T donné par l'élève, placé face aux seuils (/api/comparer). */
export function useComparaison(code: string, section: Section, t: number): EtatAppel<ComparaisonApi> {
  return useAppel(JSON.stringify([code, section, t]), signal => api.comparer(code, section, t, signal));
}
