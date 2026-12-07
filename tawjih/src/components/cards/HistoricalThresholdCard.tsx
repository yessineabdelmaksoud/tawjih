import {Card} from '@astryxdesign/core/Card';
import {Heading, Text} from '@astryxdesign/core/Text';
import {HStack, StackItem, VStack} from '@astryxdesign/core/Layout';
import {Icon} from '@astryxdesign/core/Icon';
import {Button} from '@astryxdesign/core/Button';
import {Table} from '@astryxdesign/core/Table';

import {ANNEES, SECTION_LABEL, sourceSeuils, type Section} from '../../data/modele';
import {POSITION_PHRASE, ecartFr, nombreFr, type Position} from '../../data/affichage';
import type {ErreurApi} from '../../services/api';
import {filiereParCode, libelleMatiere} from '../../state/catalogue';
import {naviguer} from '../../state/router';
import {I} from '../../ui/icons';
import {BadgePosition, BoutonSource} from '../commun';
import {EmptyState, ErrorState, LoadingState} from '../etats';
import {Intitule, useComparaison} from '../filiere';
import {useEstMobile} from '../shell';

const AVERTISSEMENT_DEFAUT =
  'C’est un repère, pas une garantie : les seuils changent chaque année selon le nombre de places et de candidats. Tawjih n’a que les seuils des années listées ici, et ton écart est calculé sans bonus géographique.';

interface Ligne extends Record<string, unknown> {
  annee: string;
  seuil: string;
  ecart: string;
}

/** Années à afficher : 2023–2025, plus toute année renvoyée par l'API, dans l'ordre. */
function anneesDe(seuils: Record<string, number | null>, anneesSansScore: number[]): string[] {
  const toutes = new Set<string>([
    ...ANNEES.map(String),
    ...Object.keys(seuils),
    ...anneesSansScore.map(String),
  ]);
  return [...toutes].sort();
}

/**
 * Tableau « dernier orienté » année par année, avec ton écart (calculé par l'API).
 * Présentation seulement : seuils, écarts et position viennent tels quels de tawjih-api
 * (/api/score ou /api/comparer), avec des clés d'année en chaîne (« 2023 »).
 * Une année sans seuil publié affiche « pas de score publié », jamais 0.
 */
export function TableauSeuils({
  seuils,
  ecarts,
  position,
  t,
  anneesSansScore = [],
  avertissement,
  hasBadge = false,
}: {
  seuils: Record<string, number | null>;
  ecarts: Record<string, number>;
  position: Position | null;
  /** Score T comparé (renvoyé par l'API). */
  t: number;
  anneesSansScore?: number[];
  avertissement?: string | null;
  /** Affiche le badge de position au-dessus du tableau. */
  hasBadge?: boolean;
}) {
  const estMobile = useEstMobile();
  const annees = anneesDe(seuils, anneesSansScore);
  const data: Ligne[] = annees.map(a => {
    const seuil = seuils[a];
    const ecart = ecarts[a];
    const publie = seuil != null && !anneesSansScore.includes(Number(a));
    let texteEcart = '—';
    if (publie && ecart != null) {
      const sens = ecart > 0 ? 'au-dessus' : ecart < 0 ? 'en dessous' : 'à égalité';
      texteEcart = estMobile ? ecartFr(ecart) : `${ecartFr(ecart)} (${sens})`;
    }
    return {
      annee: a,
      seuil: publie ? nombreFr(seuil) : 'pas de score publié',
      ecart: texteEcart,
    };
  });
  const aucunPublie = data.every(l => l.ecart === '—');

  return (
    <VStack gap={3}>
      {hasBadge ? (
        <HStack gap={2} hAlign="between" vAlign="center" wrap="wrap">
          <Text type="label" color="secondary">
            Face aux derniers orientés
          </Text>
          {position ? <BadgePosition position={position} /> : null}
        </HStack>
      ) : null}

      <Table<Ligne>
        data={data}
        idKey="annee"
        density="balanced"
        columns={[
          {key: 'annee', header: 'Année'},
          {key: 'seuil', header: 'Dernier orienté', align: 'end'},
          {key: 'ecart', header: `Ton écart (T = ${nombreFr(t)})`, align: 'end'},
        ]}
      />

      <VStack gap={2}>
        {position ? (
          <Text>
            Ton score est {POSITION_PHRASE[position]}. Le « dernier orienté », c’est le score du
            dernier élève accepté cette année-là.
          </Text>
        ) : aucunPublie ? (
          <Text>
            Aucun score du dernier orienté n’a été publié pour ces années : pas de comparaison
            possible.
          </Text>
        ) : null}
        <HStack gap={2} vAlign="start">
          <Icon icon={I.Attention} size="sm" color="secondary" />
          <Text type="supporting" color="secondary">
            {avertissement || AVERTISSEMENT_DEFAUT}
          </Text>
        </HStack>
      </VStack>
    </VStack>
  );
}

/**
 * Erreur d'un calcul tawjih-api (/api/score, /api/comparer), expliquée à l'élève :
 * notes manquantes, filière fermée à la section, formule illisible, filière inconnue,
 * sinon erreur réseau / serveur avec « Réessayer ».
 */
export function ErreurScore({
  erreur,
  section,
  code,
  relancer,
}: {
  erreur: ErreurApi | null;
  section: Section | null;
  code: string;
  relancer: () => void;
}) {
  const f = filiereParCode(code);
  switch (erreur?.code) {
    case 'notes_manquantes': {
      const manquantes = erreur.manquantes;
      return (
        <EmptyState
          isCompact
          icon={I.Calcul}
          title="Il manque des notes pour calculer ton score"
          description={
            manquantes.length > 0
              ? `À compléter : ${manquantes.map(libelleMatiere).join(', ')}.`
              : erreur.message
          }
          actions={
            <Button variant="primary" label="Compléter mes notes" onClick={() => naviguer('profil')} />
          }
        />
      );
    }
    case 'non_ouverte_a_la_section':
      return (
        <EmptyState
          isCompact
          icon={I.EnDessous}
          title={
            section
              ? `Cette filière n’est pas ouverte à la section ${SECTION_LABEL[section]}`
              : 'Cette filière n’est pas ouverte à ta section'
          }
          description={
            f && f.sections.length > 0
              ? `Dans le guide 2026, elle est ouverte aux sections : ${f.sections
                  .map(s => SECTION_LABEL[s])
                  .join(', ')}. Pas de score à calculer.`
              : 'Pas de score à calculer.'
          }
        />
      );
    case 'formule_a_verifier':
      return (
        <EmptyState
          isCompact
          icon={I.Attention}
          title="Formule officielle illisible"
          description="La formule de score de cette filière est illisible dans le guide officiel. Plutôt que de te donner un score approximatif, on n’en calcule pas."
        />
      );
    case 'filiere_inconnue':
      return (
        <EmptyState
          isCompact
          icon={I.Question}
          title={`La filière ${code} est introuvable`}
          description="Ce code n’existe pas dans le guide d’orientation 2026."
        />
      );
    default:
      return (
        <ErrorState
          title="Le calcul n’a pas abouti"
          description={erreur?.message ?? 'Le serveur Tawjih n’a pas répondu.'}
          retryLabel="Réessayer"
          onRetry={relancer}
        />
      );
  }
}

/**
 * Score T placé face au dernier orienté année par année : donné par l'élève (pas recalculé) ou
 * calculé juste avant par le moteur de score. /api/comparer renvoie seuils, écarts et position.
 * Jamais une probabilité.
 */
export function HistoricalThresholdCard({
  code,
  section,
  t,
  origine = 'eleve',
  hasSource = false,
}: {
  code: string;
  section: Section;
  t: number;
  /** « calcule » : T vient du moteur de score (carte de score juste au-dessus). */
  origine?: 'eleve' | 'calcule';
  /** Vue détail seulement : dans le chat, « Sources » est sous la réponse. */
  hasSource?: boolean;
}) {
  const estMobile = useEstMobile();
  const f = filiereParCode(code);
  const {etat, donnees, erreur, relancer} = useComparaison(code, section, t);

  return (
    <Card padding={estMobile ? 4 : 5}>
      <VStack gap={5}>
        <VStack gap={1}>
          <HStack gap={2} hAlign="between" vAlign="start" wrap="wrap">
            <StackItem size="fill">
              <Heading level={3}>Face aux derniers orientés</Heading>
            </StackItem>
            {donnees?.position ? <BadgePosition position={donnees.position} /> : null}
          </HStack>
          {f ? <Intitule f={f} color="secondary" /> : null}
          <Text color="secondary">
            Filière {code} · {SECTION_LABEL[section]} ·{' '}
            {origine === 'calcule' ? 'ton score T calculé' : 'le score que tu as indiqué'} :{' '}
            <Text weight="semibold" color="primary" hasTabularNumbers>
              {nombreFr(donnees?.t ?? t)}
            </Text>
          </Text>
        </VStack>

        {etat === 'chargement' ? <LoadingState label="Je compare ton score aux années passées…" /> : null}

        {etat === 'erreur' ? (
          <ErreurScore erreur={erreur} section={section} code={code} relancer={relancer} />
        ) : null}

        {etat === 'pret' && donnees ? (
          <VStack gap={3}>
            <TableauSeuils
              seuils={donnees.seuils}
              ecarts={donnees.ecarts}
              position={donnees.position}
              t={donnees.t}
              anneesSansScore={donnees.annees_sans_score}
              avertissement={donnees.avertissement}
            />
            <Text type="supporting" color="secondary">
              {origine === 'calcule'
                ? 'Ce score est celui de la carte de score, calculé par le moteur de Tawjih.'
                : 'Ce score n’a pas été recalculé : c’est celui que tu as donné.'}{' '}
              Les écarts sont calculés par le serveur Tawjih à partir des scores officiels du dernier
              orienté.
            </Text>
          </VStack>
        ) : null}

        {hasSource && f ? (
          <HStack>
            <BoutonSource refs={[sourceSeuils(f)]} />
          </HStack>
        ) : null}
      </VStack>
    </Card>
  );
}
