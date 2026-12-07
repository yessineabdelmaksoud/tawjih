import type {ReactNode} from 'react';
import {Card} from '@astryxdesign/core/Card';
import {Heading, Text} from '@astryxdesign/core/Text';
import {HStack, VStack} from '@astryxdesign/core/Layout';
import {Icon} from '@astryxdesign/core/Icon';
import {Table} from '@astryxdesign/core/Table';
import {MetadataList, MetadataListItem} from '@astryxdesign/core/MetadataList';
import {Divider} from '@astryxdesign/core/Divider';
import {useMediaQuery} from '@astryxdesign/core/hooks';

import {
  ANNEES,
  ANNEE_ORIENTATION,
  SECTION_LABEL,
  diplomeDuree,
  sourceFiliere,
  sourceSeuils,
  type Filiere,
} from '../../data/modele';
import {nombreFr, type Position} from '../../data/affichage';
import {filiereParCode} from '../../state/catalogue';
import {useScores} from '../../state/scores';
import {useTawjih} from '../../state/store';
import {I} from '../../ui/icons';
import {BadgePosition, BoutonSource} from '../commun';
import {Intitule, TexteArabe} from '../filiere';
import {AVERTISSEMENT_POSITION, scoreTPour} from './RecommendationCard';

/** Libellés courts pour tenir dans une colonne ; la ligne dit « au-dessus du dernier orienté ». */
const POSITION_COURT: Record<Position, string> = {
  'au-dessus': 'Toutes les années publiées',
  'certaines-annees': 'Certaines années',
  'en-dessous': 'Aucune année publiée',
};

interface Ligne extends Record<string, unknown> {
  critere: string;
  [code: string]: ReactNode;
}

/** Une valeur texte s'enveloppe dans <Text> ; un composant (badge, arabe) passe tel quel. */
const cellule = (v: ReactNode) => (typeof v === 'string' || typeof v === 'number' ? <Text>{v}</Text> : v);

/** 2 ou 3 filières côte à côte. Seulement ce qui est dans les documents officiels. */
export function ComparisonCard({
  codes,
  hasSource = false,
}: {
  codes: string[];
  /** Vue détail seulement : dans le chat, « Sources » est sous la réponse. */
  hasSource?: boolean;
}) {
  const {profil} = useTawjih();
  const scores = useScores();
  const estEtroit = useMediaQuery('(max-width: 640px)');
  const filieres = codes.map(filiereParCode).filter((f): f is Filiere => f != null).slice(0, 3);
  if (filieres.length < 2) return null;
  const section = profil.section;
  const offre = (f: Filiere) => (section ? f.offres[section] : undefined);
  const NON_OUVERTE = 'Pas ouverte à ta section';

  const criteres: Array<{label: string; valeur: (f: Filiere) => ReactNode}> = [
    {label: 'Code', valeur: f => f.code},
    {label: 'Diplôme · durée', valeur: f => diplomeDuree(f) || 'Non précisé'},
    {label: 'Établissement', valeur: f => <TexteArabe>{f.etablissement}</TexteArabe>},
    {label: 'Université', valeur: f => f.universiteFr},
    {label: 'Domaine', valeur: f => f.domaineFr},
    {
      label: 'Sections ouvertes',
      valeur: f => (f.sections.length ? f.sections.map(s => SECTION_LABEL[s]).join(', ') : 'Non précisé'),
    },
  ];

  if (section == null) {
    criteres.push({
      label: 'Places, formule, ton score',
      valeur: () => 'Indique ta section dans ton profil pour les voir',
    });
  } else {
    criteres.push(
      {
        label: `Places ${ANNEE_ORIENTATION} (${SECTION_LABEL[section]})`,
        valeur: f => {
          const o = offre(f);
          return o ? nombreFr(o.capacite, 0) : NON_OUVERTE;
        },
      },
      {
        label: 'Formule du score',
        valeur: f => {
          const o = offre(f);
          if (!o) return NON_OUVERTE;
          return o.formuleAVerifier ? 'Illisible dans le guide (à vérifier)' : `T = ${o.formule}`;
        },
      },
      ...ANNEES.map(a => ({
        label: `Dernier orienté ${a}`,
        valeur: (f: Filiere): ReactNode => {
          const o = offre(f);
          if (!o) return NON_OUVERTE;
          const s = o.seuils[a];
          return s != null ? nombreFr(s) : 'pas de score publié';
        },
      })),
      {
        label: 'Ton score T',
        valeur: f => scoreTPour(f, section, scores).texte,
      },
      {
        label: 'Au-dessus du dernier orienté',
        valeur: f => {
          const pos = scores.parCode.get(f.code)?.position;
          if (!offre(f)) return NON_OUVERTE;
          if (!pos) return scoreTPour(f, section, scores).t == null ? 'Non disponible' : 'Pas de score publié';
          return <BadgePosition position={pos} label={POSITION_COURT[pos]} />;
        },
      },
    );
  }

  const aDesPositions = filieres.some(f => scores.parCode.get(f.code)?.position != null);

  return (
    <Card padding={estEtroit ? 4 : 5}>
      <VStack gap={5}>
        <VStack gap={1}>
          <Text type="label" color="secondary">
            Comparaison
          </Text>
          <Heading level={3}>Filières {filieres.map(f => f.code).join(' · ')}</Heading>
        </VStack>
        {estEtroit ? (
          <VStack gap={5}>
            {filieres.map((f, i) => (
              <VStack key={f.code} gap={3}>
                {i > 0 ? <Divider /> : null}
                <Intitule f={f} size="lg" weight="semibold" />
                <MetadataList label={{position: 'top'}}>
                  {criteres.map(c => (
                    <MetadataListItem key={c.label} label={c.label}>
                      {cellule(c.valeur(f))}
                    </MetadataListItem>
                  ))}
                </MetadataList>
              </VStack>
            ))}
          </VStack>
        ) : (
          <Table<Ligne>
            data={criteres.map(c => ({
              critere: c.label,
              ...Object.fromEntries(filieres.map(f => [f.code, c.valeur(f)])),
            }))}
            idKey="critere"
            density="balanced"
            verticalAlign="top"
            columns={[
              {key: 'critere', header: 'Critère'},
              ...filieres.map(f => ({
                key: f.code,
                header: <Intitule f={f} weight="semibold" maxLines={3} />,
                renderCell: (row: Ligne) => cellule(row[f.code]),
              })),
            ]}
          />
        )}
        {aDesPositions ? (
          <HStack gap={1.5} vAlign="start">
            <Icon icon={I.Attention} size="sm" color="secondary" />
            <Text type="supporting" color="secondary">
              {scores.avertissement || AVERTISSEMENT_POSITION}
            </Text>
          </HStack>
        ) : null}
        <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
          <HStack gap={1.5} vAlign="start">
            <Icon icon={I.Info} size="sm" color="secondary" />
            <Text type="supporting" color="secondary">
              Guide d’orientation {ANNEE_ORIENTATION} et scores du dernier orienté {ANNEES[0]}–{ANNEES[ANNEES.length - 1]}.
              Scores T calculés par le moteur de Tawjih. Une valeur absente reste « non disponible ».
            </Text>
          </HStack>
          {hasSource ? (
            <BoutonSource
              refs={filieres.flatMap(f => [sourceFiliere(f), sourceSeuils(f)])}
              label="Voir les sources"
            />
          ) : null}
        </HStack>
      </VStack>
    </Card>
  );
}
