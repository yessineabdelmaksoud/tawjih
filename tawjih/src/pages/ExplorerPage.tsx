import {useMemo, useState} from 'react';
import {HStack, VStack} from '@astryxdesign/core/Layout';
import {Text} from '@astryxdesign/core/Text';
import {Button} from '@astryxdesign/core/Button';
import {Grid} from '@astryxdesign/core/Grid';
import {Pagination} from '@astryxdesign/core/Pagination';
import {TextInput} from '@astryxdesign/core/TextInput';

import {SECTIONS, SECTION_LABEL, type Filiere} from '../data/modele';
import {chargerCatalogue, domaines, universites, useCatalogue} from '../state/catalogue';
import {useTawjih} from '../state/store';
import {I} from '../ui/icons';
import {ProgramCard} from '../components/cards/ProgramCard';
import {EmptyState, ErrorState, LoadingState} from '../components/etats';
import {useEstMobile} from '../components/shell';
import {BarreFiltres, Page, TOUS, type ChampFiltre} from './partage';

const PAR_PAGE = 30;

/**
 * Texte de recherche sans accents ni casse ; en arabe, sans voyelles brèves
 * et avec les formes de l'alif et du ta marbouta ramenées à une seule.
 */
function plier(texte: string): string {
  return texte
    .toLowerCase()
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/[ً-ْٰـ]/g, '')
    .replace(/[أإآ]/g, 'ا')
    .replace(/ة/g, 'ه')
    .replace(/ى/g, 'ي')
    .replace(/[’'`-]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

/** Ce sur quoi porte la recherche : code, intitulé, établissement, université, domaine, diplôme. */
const texteRecherche = (f: Filiere) =>
  plier([f.code, f.intitule, f.nom, f.etablissement, f.universiteFr, f.domaineFr, f.diplome ?? ''].join(' '));

/** Diplômes présents dans le catalogue, du plus fréquent au plus rare. */
function diplomes(filieres: Filiere[]): Array<{value: string; label: string}> {
  const n = new Map<string, number>();
  for (const f of filieres) if (f.diplome) n.set(f.diplome, (n.get(f.diplome) ?? 0) + 1);
  return [...n]
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], 'fr'))
    .map(([d]) => ({value: d, label: d}));
}

type Cle = 'domaine' | 'universite' | 'section' | 'diplome';
const FILTRES_VIDES: Record<Cle, string> = {domaine: TOUS, universite: TOUS, section: TOUS, diplome: TOUS};

/** Toutes les filières du guide 2026, mêmes données que l'assistant. */
export function ExplorerPage() {
  const catalogue = useCatalogue();
  const {profil} = useTawjih();
  const estMobile = useEstMobile();
  const [q, setQ] = useState('');
  const [filtres, setFiltres] = useState<Record<Cle, string>>(() => ({
    ...FILTRES_VIDES,
    section: profil.section ?? TOUS,
  }));

  const {filieres} = catalogue;
  const index = useMemo(() => filieres.map(f => ({f, texte: texteRecherche(f)})), [filieres]);
  const champs = useMemo<ChampFiltre[]>(
    () => [
      {
        cle: 'section',
        label: 'Ouverte à la section',
        options: SECTIONS.map(s => ({value: s, label: SECTION_LABEL[s]})),
      },
      {
        cle: 'domaine',
        label: 'Domaine',
        options: domaines().map(d => ({value: d.valeur, label: `${d.label} (${d.total})`})),
      },
      {
        cle: 'universite',
        label: 'Université',
        options: universites().map(u => ({value: u.valeur, label: u.label})),
      },
      {cle: 'diplome', label: 'Diplôme', options: diplomes(filieres)},
    ],
    // Le catalogue est chargé une fois : domaines() et universites() en dépendent.
    [filieres],
  );

  const mots = plier(q).split(' ').filter(Boolean);
  const liste = index
    .filter(({f, texte}) => {
      if (mots.some(m => !texte.includes(m))) return false;
      if (filtres.domaine !== TOUS && f.domaine !== filtres.domaine) return false;
      if (filtres.universite !== TOUS && f.universite !== filtres.universite) return false;
      if (filtres.section !== TOUS && !f.sections.some(s => s === filtres.section)) return false;
      if (filtres.diplome !== TOUS && f.diplome !== filtres.diplome) return false;
      return true;
    })
    .map(x => x.f);

  // La page revient à 1 dès que la recherche ou un filtre change.
  const cle = JSON.stringify([mots, filtres]);
  const [pagination, setPagination] = useState({cle, page: 1});
  const totalPages = Math.max(1, Math.ceil(liste.length / PAR_PAGE));
  const page = pagination.cle === cle ? Math.min(pagination.page, totalPages) : 1;
  const visibles = liste.slice((page - 1) * PAR_PAGE, page * PAR_PAGE);
  const allerA = (p: number) => {
    setPagination({cle, page: p});
    document.getElementById('explorer-resultats')?.scrollIntoView({behavior: 'smooth', block: 'start'});
  };

  const reinitialiser = () => {
    setQ('');
    setFiltres(FILTRES_VIDES);
  };

  if (catalogue.etat === 'chargement') {
    return (
      <Page titre="Explorer les filières">
        <LoadingState label="Chargement des filières du guide…" />
      </Page>
    );
  }
  if (catalogue.etat === 'erreur') {
    return (
      <Page titre="Explorer les filières">
        <ErrorState
          title="Les filières n’ont pas pu être chargées"
          description={catalogue.erreur ?? 'Vérifie ta connexion puis réessaie.'}
          retryLabel="Réessayer"
          onRetry={() => void chargerCatalogue()}
        />
      </Page>
    );
  }

  return (
    <Page
      titre="Explorer les filières"
      avecComparaison
      sousTitre={`Les ${filieres.length} filières du guide d’orientation 2026. Cherche, filtre, et garde celles qui te rendent curieux.`}>
      <VStack gap={estMobile ? 4 : 5}>
        <BarreFiltres
          champs={champs}
          valeurs={filtres}
          onChange={(c, v) => setFiltres({...filtres, [c]: v})}
          onEffacer={() => setFiltres(FILTRES_VIDES)}
          avant={
            <TextInput
              label="Rechercher une filière"
              isLabelHidden
              placeholder="Code, intitulé, établissement, université…"
              startIcon={I.Recherche}
              hasClear
              value={q}
              onChange={setQ}
              type="search"
            />
          }
        />
        <HStack gap={3} hAlign="between" vAlign="center" wrap="wrap" id="explorer-resultats">
          <Text weight="medium" aria-live="polite">
            {liste.length} {liste.length > 1 ? 'filières' : 'filière'}
          </Text>
          {totalPages > 1 ? (
            <Text type="supporting" color="secondary">
              Page {page} sur {totalPages}
            </Text>
          ) : null}
        </HStack>
      </VStack>

      {liste.length === 0 ? (
        <EmptyState
          icon={I.Recherche}
          title="Aucune filière ne correspond"
          description="Essaie un autre mot ou retire un filtre."
          actions={<Button label="Effacer la recherche et les filtres" onClick={reinitialiser} />}
        />
      ) : (
        <VStack gap={estMobile ? 5 : 6}>
          <Grid columns={{minWidth: 340}} gap={estMobile ? 4 : 5}>
            {visibles.map(f => (
              <ProgramCard key={f.code} code={f.code} isCompact />
            ))}
          </Grid>
          {totalPages > 1 ? (
            <HStack hAlign="center">
              <Pagination
                label="Pages de résultats"
                page={page}
                onChange={allerA}
                totalItems={liste.length}
                pageSize={PAR_PAGE}
                variant={estMobile ? 'compact' : 'pages'}
              />
            </HStack>
          ) : null}
        </VStack>
      )}
    </Page>
  );
}
