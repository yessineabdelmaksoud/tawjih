import {useMemo, useState} from 'react';
import {VStack, HStack} from '@astryxdesign/core/Layout';
import {Heading, Text} from '@astryxdesign/core/Text';
import {Banner} from '@astryxdesign/core/Banner';
import {Card} from '@astryxdesign/core/Card';
import {Icon} from '@astryxdesign/core/Icon';
import {Link} from '@astryxdesign/core/Link';
import {List, ListItem} from '@astryxdesign/core/List';
import {Pagination} from '@astryxdesign/core/Pagination';
import {Table, pixel, proportional} from '@astryxdesign/core/Table';

import {ANNEES, DOCUMENTS, type DocumentSource, type Filiere} from '../data/modele';
import {useCatalogue} from '../state/catalogue';
import {I} from '../ui/icons';
import {Intitule, TexteArabe} from '../components/filiere';
import {useEstMobile} from '../components/shell';
import {EnTeteSection, LARGEUR_TEXTE, Page} from './partage';

const PAR_PAGE = 20;

/** Ce que Tawjih tire de chaque document officiel. */
function apports(doc: DocumentSource, filieres: Filiere[]): string[] {
  const offres = filieres.flatMap(f => Object.values(f.offres));
  switch (doc.id) {
    case 'guide2026':
      return [
        'Les formules du FG (formule globale) de chaque section, page 16, avec les coefficients de chaque matière.',
        'Les règles de bonification décrites dans le guide (le bonus géographique n’est pas encore appliqué, voir les limites plus bas).',
      ];
    case 'capacite':
      return [
        `La liste des ${filieres.length} filières : code, intitulé officiel, diplôme, établissement et université.`,
        `La formule du score T de chaque filière pour chaque section qui y a accès (${offres.length} couples filière–section).`,
        'Le nombre de places offertes par section, et les conditions particulières (matière exigée, restrictions).',
        'La page du guide où se trouve chaque filière, citée dans les fiches et dans le tableau ci-dessous.',
      ];
    case 'seuils': {
      const avecSeuil = filieres.filter(f =>
        Object.values(f.offres).some(o => ANNEES.some(a => o.seuils[a] != null)),
      ).length;
      return [
        `Le score du dernier orienté de chaque filière en ${ANNEES.join(', ')}, par type de bac (${avecSeuil} filières ont au moins une année publiée).`,
        'Une année sans score signifie que le document n’en publie pas pour cette section : Tawjih ne la remplace jamais par une estimation.',
        'Ces scores servent à situer ton score T face aux années passées, jamais à prédire une admission.',
      ];
    }
    default:
      return [];
  }
}

interface Ligne extends Record<string, unknown> {
  code: string;
  f: Filiere;
}

/** Pages du guide de capacité citées pour chaque filière, paginées. */
function PagesCitees({filieres}: {filieres: Filiere[]}) {
  const estMobile = useEstMobile();
  const [page, setPage] = useState(1);
  const lignes = useMemo<Ligne[]>(
    () =>
      [...filieres]
        .sort((a, b) => a.pageGuide - b.pageGuide || a.code.localeCompare(b.code))
        .map(f => ({code: f.code, f})),
    [filieres],
  );
  const visibles = lignes.slice((page - 1) * PAR_PAGE, page * PAR_PAGE);
  return (
    <VStack gap={3}>
      {estMobile ? (
        <Card padding={2}>
          <List hasDividers>
            {visibles.map(({code, f}) => (
              <ListItem
                key={code}
                align="first-line"
                label={<Intitule f={f} weight="medium" />}
                description={
                  <VStack gap={0.5}>
                    <TexteArabe color="secondary" size="sm">
                      {f.etablissement}
                    </TexteArabe>
                    <Text type="supporting" color="secondary">
                      {code} · page {f.pageGuide}
                    </Text>
                  </VStack>
                }
              />
            ))}
          </List>
        </Card>
      ) : (
        <Card padding={0}>
          <Table<Ligne>
            data={visibles}
            idKey="code"
            density="balanced"
            verticalAlign="top"
            rowCount={lignes.length}
            rowIndexStart={(page - 1) * PAR_PAGE + 1}
            columns={[
              {key: 'code', header: 'Code', width: pixel(88)},
              {
                key: 'intitule',
                header: 'Intitulé',
                width: proportional(1),
                renderCell: l => <Intitule f={l.f} />,
              },
              {
                key: 'etablissement',
                header: 'Établissement',
                width: proportional(1),
                renderCell: l => <TexteArabe color="secondary">{l.f.etablissement}</TexteArabe>,
              },
              {
                key: 'page',
                header: 'Page',
                width: pixel(72),
                align: 'end',
                renderCell: l => <Text hasTabularNumbers>{l.f.pageGuide}</Text>,
              },
            ]}
          />
        </Card>
      )}
      {lignes.length > PAR_PAGE ? (
        <HStack hAlign="center">
          <Pagination
            label="Pages du tableau des filières"
            page={page}
            onChange={setPage}
            totalItems={lignes.length}
            pageSize={PAR_PAGE}
            variant={estMobile ? 'compact' : 'pages'}
          />
        </HStack>
      ) : null}
    </VStack>
  );
}

function Document({doc, filieres}: {doc: DocumentSource; filieres: Filiere[]}) {
  const id = `doc-${doc.id}`;
  return (
    <VStack as="section" gap={4} aria-labelledby={id}>
      <VStack gap={1}>
        <HStack gap={2} vAlign="center">
          <Icon icon={I.Document} color="secondary" />
          <Heading level={3} accessibilityLevel={2} id={id}>
            {doc.titre}
          </Heading>
        </HStack>
        <Text type="supporting" color="secondary">
          {doc.editeur} · Édition {doc.annee}
          {doc.url ? ' · ' : ''}
          {doc.url ? (
            <Link href={doc.url} isExternalLink type="supporting">
              Ouvrir le document officiel (PDF)
            </Link>
          ) : null}
        </Text>
      </VStack>
      <VStack gap={2} maxWidth={LARGEUR_TEXTE + 120}>
        <Text type="label">Ce que Tawjih en tire</Text>
        <List hasDividers edge="flush">
          {apports(doc, filieres).map(a => (
            <ListItem key={a} label={<Text textWrap="pretty">{a}</Text>} />
          ))}
        </List>
      </VStack>
      {doc.id === 'capacite' && filieres.length ? (
        <VStack gap={2}>
          <Text type="label">Page citée pour chaque filière</Text>
          <PagesCitees filieres={filieres} />
        </VStack>
      ) : null}
    </VStack>
  );
}

/** Limites connues des données, dites telles quelles. */
function Limites({filieres}: {filieres: Filiere[]}) {
  const aVerifier = filieres
    .filter(f => Object.values(f.offres).some(o => o.formuleAVerifier))
    .map(f => f.code);
  const codes = aVerifier.length ? aVerifier : ['10377'];
  const limites = [
    {
      titre: codes.length > 1 ? 'Formules illisibles' : 'Une formule illisible',
      texte: `La formule du score T de ${codes.length > 1 ? 'des filières' : 'la filière'} ${codes.join(', ')} est illisible dans le PDF du guide de capacité. Tawjih ne calcule donc pas ${codes.length > 1 ? 'leur' : 'son'} score T : vérifie-la sur le document officiel.`,
    },
    {
      titre: 'Intitulés en arabe seulement',
      texte: 'Les documents officiels donnent les intitulés des filières et les noms des établissements en arabe. Tawjih les affiche tels quels, sans traduction ; seuls les universités, domaines et diplômes ont un libellé français.',
    },
    {
      titre: 'Centres d’intérêt : un choix de Tawjih',
      texte: 'Le lien entre les centres d’intérêt et les domaines du guide n’existe dans aucun document officiel. C’est un choix éditorial de Tawjih, qui sert seulement à classer les recommandations.',
    },
    {
      titre: 'Bonus géographique pas encore appliqué',
      texte: 'Le bonus géographique décrit dans le guide d’orientation n’est pas encore appliqué par Tawjih. S’il te concerne, ton score réel peut être plus élevé que celui affiché.',
    },
  ];
  return (
    <VStack as="section" gap={4} aria-labelledby="limites">
      <EnTeteSection
        id="limites"
        titre="Limites connues"
        description="Ce que Tawjih ne sait pas encore faire avec ces documents."
      />
      <VStack maxWidth={LARGEUR_TEXTE + 120}>
        <List hasDividers edge="flush">
          {limites.map(l => (
            <ListItem
              key={l.titre}
              align="first-line"
              startContent={<Icon icon={I.Attention} color="secondary" />}
              label={<Text weight="medium">{l.titre}</Text>}
              description={
                <Text type="supporting" color="secondary" textWrap="pretty">
                  {l.texte}
                </Text>
              }
            />
          ))}
        </List>
      </VStack>
    </VStack>
  );
}

/** Bibliothèque des documents officiels d'où viennent les données de Tawjih. */
export function SourcesPage() {
  const estMobile = useEstMobile();
  const {filieres} = useCatalogue();
  return (
    <Page
      titre="Sources"
      sousTitre="Les documents officiels d’où viennent les informations de Tawjih, ce que chacun apporte, et les pages citées pour chaque filière.">
      <Banner
        status="info"
        title="Des documents officiels, publiés sur orientation.tn"
        description="Toutes les filières, formules, places et scores du dernier orienté viennent de ces trois documents du ministère de l’Enseignement supérieur. En cas de doute, c’est le document officiel qui fait foi."
      />
      <VStack gap={estMobile ? 8 : 10}>
        {Object.values(DOCUMENTS).map(doc => (
          <Document key={doc.id} doc={doc} filieres={filieres} />
        ))}
        <Limites filieres={filieres} />
      </VStack>
    </Page>
  );
}
