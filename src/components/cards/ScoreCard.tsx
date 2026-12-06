import {Card} from '@astryxdesign/core/Card';
import {Text} from '@astryxdesign/core/Text';
import {HStack, VStack} from '@astryxdesign/core/Layout';
import {Icon} from '@astryxdesign/core/Icon';
import {Collapsible} from '@astryxdesign/core/Collapsible';
import {MetadataList, MetadataListItem} from '@astryxdesign/core/MetadataList';
import {Table} from '@astryxdesign/core/Table';

import {
  ANNEE_ORIENTATION,
  SECTION_LABEL,
  sourceFiliere,
  sourceSeuils,
  type Section,
} from '../../data/modele';
import {nombreFr} from '../../data/affichage';
import {notesRenseignees, type LigneCalculApi} from '../../services/api';
import {filiereParCode} from '../../state/catalogue';
import {I} from '../../ui/icons';
import {BoutonSource} from '../commun';
import {EmptyState, LoadingState} from '../etats';
import {Intitule, TexteArabe, useScoreFiliere} from '../filiere';
import {useEstMobile} from '../shell';
import {ErreurScore, TableauSeuils} from './HistoricalThresholdCard';

interface LigneTable extends Record<string, unknown> {
  id: string;
  element: string;
  detail: string;
  valeur: string;
}

/** Lignes de calcul renvoyées par l'API, plus une ligne de total (valeur de l'API). */
function lignesTable(prefixe: string, lignes: LigneCalculApi[], total: {label: string; valeur: number}): LigneTable[] {
  return [
    ...lignes.map((l, i) => ({
      id: `${prefixe}-${i}`,
      element: l.libelle,
      detail: l.detail,
      valeur: nombreFr(l.valeur),
    })),
    {id: `${prefixe}-total`, element: total.label, detail: '', valeur: nombreFr(total.valeur)},
  ];
}

function TableCalcul({data}: {data: LigneTable[]}) {
  return (
    <Table<LigneTable>
      data={data}
      idKey="id"
      density="balanced"
      columns={[
        {key: 'element', header: 'Élément'},
        {key: 'detail', header: 'Détail'},
        {key: 'valeur', header: 'Valeur', align: 'end'},
      ]}
    />
  );
}

/**
 * Score T d'une filière, calculé par le moteur de tawjih-api (/api/score) à partir des
 * notes de l'élève et de la formule officielle du guide 2026. La carte ne calcule rien :
 * FG, T, écarts et position viennent de la réponse du serveur.
 */
export function ScoreCard({
  code,
  section,
  notes,
  hasSource = false,
}: {
  code: string;
  section: Section | null;
  /** Notes du bac sur 20 par code de matière ; seules les notes renseignées partent au serveur. */
  notes: Record<string, number | null>;
  /** Vue détail seulement : dans le chat, « Sources » est sous la réponse. */
  hasSource?: boolean;
}) {
  const estMobile = useEstMobile();
  const f = filiereParCode(code);
  const {etat, donnees: s, erreur, relancer} = useScoreFiliere(code, section, notesRenseignees(notes));

  const titre = (
    <VStack gap={1}>
      <HStack gap={2} vAlign="center">
        <Icon icon={I.Calcul} size="sm" color="accent" />
        <Text as="h3" type="label" color="secondary">
          Ton score T · filière {code}
        </Text>
      </HStack>
      {f ? <Intitule f={f} color="secondary" /> : s ? <TexteArabe color="secondary">{s.filiere}</TexteArabe> : null}
    </VStack>
  );

  let contenu;
  if (section == null) {
    contenu = (
      <EmptyState
        isCompact
        icon={I.Profil}
        title="Indique d’abord ta section"
        description="La formule du score dépend de ta section du bac."
      />
    );
  } else if (etat === 'chargement') {
    contenu = <LoadingState label="Je calcule ton score…" />;
  } else if (etat === 'erreur' || !s) {
    contenu = <ErreurScore erreur={erreur} section={section} code={code} relancer={relancer} />;
  } else {
    contenu = (
      <VStack gap={5}>
        <VStack gap={1}>
          <Text size="3xl" weight="semibold" hasTabularNumbers>
            {nombreFr(s.t)}
          </Text>
          <Text color="secondary">Formule officielle : T = {s.formule}</Text>
        </VStack>

        <MetadataList label={{position: 'start', width: estMobile ? 130 : 180}}>
          <MetadataListItem label="FG">
            <Text hasTabularNumbers>{nombreFr(s.fg)}</Text>
          </MetadataListItem>
          {/* La ligne FG est déjà affichée juste au-dessus. */}
          {s.t_lignes
            .filter(l => !l.libelle.startsWith('FG'))
            .map((l, i) => (
              <MetadataListItem key={`${l.libelle}-${i}`} label={l.libelle}>
                <Text hasTabularNumbers>
                  {l.libelle.startsWith('Formule')
                    ? `+${nombreFr(l.valeur)} (ce que ${l.detail} ajoute au FG)`
                    : `${l.detail} = ${nombreFr(l.valeur)}`}
                </Text>
              </MetadataListItem>
            ))}
          <MetadataListItem label="Section">
            <Text>{SECTION_LABEL[s.section]}</Text>
          </MetadataListItem>
          {/* Limite des données : le chat ne connaît pas toujours le gouvernorat, et la règle de
              l'établissement le plus proche n'est pas calculée (pas de distances officielles). */}
          <MetadataListItem label="Bonus géographique">
            <Text color="secondary">
              Non inclus. S’il s’applique à toi (filière dans ton gouvernorat d’origine, hors liste du guide p. 68),
              ton score réel est 7 % plus élevé. La règle de l’établissement le plus proche n’est pas encore calculée.
            </Text>
          </MetadataListItem>
          <MetadataListItem label={`Places ${ANNEE_ORIENTATION}`}>
            <Text hasTabularNumbers>{nombreFr(s.capacite, 0)}</Text>
          </MetadataListItem>
          <MetadataListItem label="Année de la formule">
            <Text>{ANNEE_ORIENTATION}</Text>
          </MetadataListItem>
        </MetadataList>

        <Collapsible
          defaultIsOpen={false}
          trigger={<Text weight="medium">Voir le calcul détaillé</Text>}>
          <VStack gap={4} paddingBlockStart={2}>
            <VStack gap={2}>
              <Text type="label">1. Formule globale (FG)</Text>
              <TableCalcul data={lignesTable('fg', s.fg_lignes, {label: 'FG', valeur: s.fg})} />
            </VStack>
            <VStack gap={2}>
              <Text type="label">2. Score T : {s.formule}</Text>
              <TableCalcul data={lignesTable('t', s.t_lignes, {label: 'Score T', valeur: s.t})} />
            </VStack>
          </VStack>
        </Collapsible>

        <TableauSeuils
          seuils={s.seuils}
          ecarts={s.ecarts}
          position={s.position}
          t={s.t}
          anneesSansScore={s.annees_sans_score}
          avertissement={s.avertissement}
          hasBadge
        />
      </VStack>
    );
  }

  return (
    <Card padding={estMobile ? 4 : 5}>
      <VStack gap={5}>
        {titre}
        {contenu}
        <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
          <HStack gap={1.5} vAlign="start">
            <Icon icon={I.Info} size="sm" color="secondary" />
            <Text type="supporting" color="secondary">
              Calculé par le moteur de score de Tawjih à partir du guide officiel {ANNEE_ORIENTATION},
              pas par l’IA.
            </Text>
          </HStack>
          {hasSource && f ? <BoutonSource refs={[sourceFiliere(f), sourceSeuils(f)]} label="Voir les sources" /> : null}
        </HStack>
      </VStack>
    </Card>
  );
}
