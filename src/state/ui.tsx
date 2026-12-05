/**
 * État de l'interface partagé : quels tiroirs et quelles fenêtres sont
 * ouverts (sources, détail d'une filière, comparaison, aide, réglages).
 */
import {createContext, useContext, useMemo, useState, type ReactNode} from 'react';
import type {RefSource} from '../data/modele';

export interface Ui {
  sources: RefSource[] | null;
  programme: string | null;
  estComparaisonOuverte: boolean;
  estAideOuverte: boolean;
  estReglagesOuverts: boolean;
  ouvrirSources: (refs: RefSource[]) => void;
  ouvrirProgramme: (code: string) => void;
  ouvrirComparaison: () => void;
  ouvrirAide: () => void;
  ouvrirReglages: () => void;
  fermer: (quoi: 'sources' | 'programme' | 'comparaison' | 'aide' | 'reglages') => void;
}

const Ctx = createContext<Ui | null>(null);

export function useUi(): Ui {
  const v = useContext(Ctx);
  if (!v) throw new Error('useUi doit être utilisé dans <UiProvider>');
  return v;
}

export function UiProvider({children}: {children: ReactNode}) {
  const [sources, setSources] = useState<RefSource[] | null>(null);
  const [programme, setProgramme] = useState<string | null>(null);
  const [estComparaisonOuverte, setComparaison] = useState(false);
  const [estAideOuverte, setAide] = useState(false);
  const [estReglagesOuverts, setReglages] = useState(false);

  const value = useMemo<Ui>(
    () => ({
      sources,
      programme,
      estComparaisonOuverte,
      estAideOuverte,
      estReglagesOuverts,
      ouvrirSources: refs => setSources(refs),
      ouvrirProgramme: code => setProgramme(code),
      ouvrirComparaison: () => setComparaison(true),
      ouvrirAide: () => setAide(true),
      ouvrirReglages: () => setReglages(true),
      fermer: quoi => {
        if (quoi === 'sources') setSources(null);
        if (quoi === 'programme') setProgramme(null);
        if (quoi === 'comparaison') setComparaison(false);
        if (quoi === 'aide') setAide(false);
        if (quoi === 'reglages') setReglages(false);
      },
    }),
    [sources, programme, estComparaisonOuverte, estAideOuverte, estReglagesOuverts],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
