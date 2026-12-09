import {Card} from '@astryxdesign/core/Card';
import {Text} from '@astryxdesign/core/Text';
import {HStack, StackItem, VStack} from '@astryxdesign/core/Layout';
import {Icon} from '@astryxdesign/core/Icon';
import {Collapsible} from '@astryxdesign/core/Collapsible';
import {MetadataList, MetadataListItem} from '@astryxdesign/core/MetadataList';

import {
  ANNEES,
  ANNEE_ORIENTATION,
  sourceFiliere,
  sourceSeuils,
  type Filiere,
  type Section,
} from '../../data/modele';
import {ecartFr, nombreFr} from '../../data/affichage';
import type {RaisonBloc} from '../../data/historique';
import type {ItemRecoApi, ResultatFiliereApi} from '../../services/api';
import {filiereParCode, libelleMatiere} from '../../state/catalogue';
import {useScores, type EtatScores} from '../../state/scores';
import {useTawjih} from '../../state/store';
import {I} from '../../ui/icons';
import {ActionsProgramme, BadgePosition, BoutonSource, TitreProgramme} from '../commun';
import {useEstMobile} from '../shell';
import {MetaProgramme} from './ProgramCard';

/** Libellés des critères pondérés par le serveur (clés de `poids`). */
const CRITERE_LABEL: Record<string, string> = {
  alignement: 'ce que tu aimes',
  faisabilite: 'tes chances d’après les seuils passés',
  notes: 'tes points forts',
  contraintes: 'tes universités et ton gouvernorat',
};

/**
 * Ce qu'une carte affiche : la filière, et les raisons telles que le serveur les a écrites
 * (bloc `recommandations` du chat ou item de /api/recommandations). Rien n'est recalculé ici.
 */
export interface RecoVue {
  code: string;
  raisons: RaisonBloc[];
  ecarts: string[];
  /** Item complet de /api/recommandations (page Recommandations) : T, position, critères. */
  item?: ItemRecoApi;
}

export const AVERTISSEMENT_POSITION =
  'Repère tiré des années passées, pas une garantie : les seuils changent chaque année.';

/**
 * Score T de l'élève pour une filière, tel que tawjih-api l'a renvoyé (/api/scores),
 * ou la raison pour laquelle il n'y en a pas. Aucun calcul ici.
 */
export function scoreTPour(
  f: Filiere,
  section: Section | null,
  scores: EtatScores,
  resultat: ResultatFiliereApi | null = scores.parCode.get(f.code) ?? null,
): {t: number | null; texte: string} {
  const sans = (texte: string) => ({t: null, texte});
  if (section == null) return sans('Indique ta section pour le calculer');
  if (!f.sections.includes(section)) return sans('Pas ouverte à ta section');
  if (resultat?.t != null) return {t: resultat.t, texte: nombreFr(resultat.t)};
  const notesACompleter = (codes: string[]) =>
    sans(codes.length > 0 ? `Notes à compléter : ${codes.map(libelleMatiere).join(', ')}` : 'Notes à compléter');
  switch (resultat?.erreur) {
    case 'notes_manquantes':
      return notesACompleter(resultat.manquantes);
    case 'formule_a_verifier':
      return sans('Formule officielle illisible : pas de score approximatif');
    case 'non_ouverte_a_la_section':
      return sans('Pas ouverte à ta section');
    case 'filiere_inconnue':
      return sans('Filière absente du guide');
  }
  switch (scores.etat) {
    case 'chargement':
      return sans('Calcul en cours…');
    case 'incomplet':
      return notesACompleter(scores.manquantesFg);
    case 'erreur':
      return sans('Calcul indisponible pour le moment');
    default:
      return sans('Non disponible');
  }
}

function Liste({
  titre,
  lignes,
  icone,
  estDiscret = false,
}: {
  titre: string;
  lignes: string[];
  icone: (typeof I)[keyof typeof I];
  estDiscret?: boolean;
}) {
  return (
    <VStack gap={1.5}>
      <Text type="label" color="secondary">
        {titre}
      </Text>
      <VStack gap={1}>
        {lignes.map(l => (
          <HStack key={l} gap={2} vAlign="center">
            <Icon icon={icone} size="sm" color={estDiscret ? 'secondary' : 'accent'} />
            <Text color={estDiscret ? 'secondary' : undefined}>{l}</Text>
          </HStack>
        ))}
      </VStack>
    </VStack>
  );
}

/**
 * Une recommandation explique toujours pourquoi elle est là. Pas de
 * pourcentage de « compatibilité » : seulement les raisons écrites par le serveur,
 * chacune liée à un champ calculé. Anatomie : titre + position → une ligne de
 * faits → raisons → actions. T, position et écarts viennent de tawjih-api ;
 * seuils, formule et places de l'offre officielle pour la section de l'élève.
 */
export function RecommendationCard({
  r,
  poids,
  isCompact = false,
  rang,
}: {
  r: RecoVue;
  /** Poids des critères du classement, tels que le serveur les renvoie. */
  poids?: Record<string, number>;
  isCompact?: boolean;
  rang?: number;
}) {
  const {profil} = useTawjih();
  const scores = useScores();
  const estMobile = useEstMobile();
  const f = filiereParCode(r.code);
  if (!f) return null;
  const offre = profil.section ? f.offres[profil.section] : undefined;
  const resultat = scores.section === profil.section ? (scores.parCode.get(f.code) ?? null) : null;
  const position = r.item ? r.item.position : (resultat?.position ?? null);
  const score =
    r.item?.t != null ? {t: r.item.t, texte: nombreFr(r.item.t)} : scoreTPour(f, profil.section, scores, resultat);
  const ecartsApi = resultat?.ecarts ?? {};
  const criteres = poids
    ? Object.entries(poids)
        .sort((a, b) => b[1] - a[1])
        .map(([k, v]) => `${CRITERE_LABEL[k] ?? k} (${nombreFr(v * 100, 0)} %)`)
    : [];

  return (
    <Card padding={isCompact || estMobile ? 4 : 5}>
      <VStack gap={isCompact ? 4 : 5}>
        <VStack gap={1}>
          {rang ? <Text type="supporting" color="secondary">Établissement {rang}</Text> : null}
          <HStack gap={2} hAlign="between" vAlign="start" wrap="wrap">
            <StackItem size="fill">
              <TitreProgramme code={f.code} nom={isCompact ? f.etablissement : f.intitule} />
            </StackItem>
            {position ? <BadgePosition position={position} /> : null}
          </HStack>
          {isCompact ? <Text dir="rtl" weight="medium">{f.intitule}</Text> : null}
          <MetaProgramme f={f} masquerEtablissement={isCompact} />
          {isCompact && !position ? <Text type="supporting" color="secondary">
            {profil.section == null ? 'Section du bac à préciser' : !f.sections.includes(profil.section)
              ? 'Non ouverte à ta section actuelle'
              : `${f.restriction.trim() ? 'Conditions de candidature à vérifier' : 'Ouverte à ta section'} · Admission à évaluer avec tes notes`}
          </Text> : null}
          {position ? (
            <HStack gap={1.5} vAlign="start">
              <Icon icon={I.Attention} size="sm" color="secondary" />
              <Text type="supporting" color="secondary">
                {scores.avertissement || AVERTISSEMENT_POSITION}
              </Text>
            </HStack>
          ) : null}
        </VStack>

        {r.raisons.length > 0 || r.ecarts.length > 0 ? (
          <VStack gap={4}>
            {r.raisons.length > 0 ? (
              <Liste titre="Pourquoi elle est là" lignes={r.raisons.map(x => x.texte)} icone={I.Ok} />
            ) : null}
            {r.ecarts.length > 0 ? (
              <Liste titre="À savoir" lignes={r.ecarts} icone={I.Info} estDiscret />
            ) : null}
          </VStack>
        ) : null}

        {!isCompact ? (
          <Collapsible
            defaultIsOpen={false}
            trigger={<Text weight="medium">Détails du classement</Text>}>
            <VStack gap={3} paddingBlockStart={2}>
              <MetadataList label={{position: estMobile ? 'top' : 'start', width: 170}}>
                {offre ? (
                  <>
                    <MetadataListItem label="Formule">
                      <Text>
                        {offre.formuleAVerifier
                          ? 'Illisible dans le guide officiel (à vérifier)'
                          : `T = ${offre.formule}`}
                      </Text>
                    </MetadataListItem>
                    <MetadataListItem label={`Places ${ANNEE_ORIENTATION}`}>
                      <Text hasTabularNumbers>{nombreFr(offre.capacite, 0)}</Text>
                    </MetadataListItem>
                    {ANNEES.map(a => {
                      const seuil = offre.seuils[a];
                      const ecart = ecartsApi[String(a)];
                      return (
                        <MetadataListItem key={a} label={`Dernier orienté ${a}`}>
                          <Text hasTabularNumbers>
                            {seuil == null
                              ? 'pas de score publié'
                              : ecart != null
                                ? `${nombreFr(seuil)} (ton écart : ${ecartFr(ecart)})`
                                : nombreFr(seuil)}
                          </Text>
                        </MetadataListItem>
                      );
                    })}
                  </>
                ) : null}
                <MetadataListItem label="Ton score T">
                  <Text hasTabularNumbers={score.t != null}>{score.texte}</Text>
                </MetadataListItem>
                <MetadataListItem label="Critères de tri">
                  <Text>
                    {criteres.length
                      ? `Classement fait par le serveur de Tawjih, d’après ${criteres.join(', ')}.`
                      : 'Classement fait par le serveur de Tawjih, d’après ce que tu aimes, tes chances face aux seuils passés, tes points forts et tes universités.'}
                  </Text>
                </MetadataListItem>
              </MetadataList>
              <Text type="supporting" color="secondary">
                Score et écarts calculés par le moteur de Tawjih à partir du guide officiel, pas
                par l’IA.
              </Text>
              <HStack>
                <BoutonSource refs={[sourceFiliere(f), sourceSeuils(f)]} label="Voir les sources" />
              </HStack>
            </VStack>
          </Collapsible>
        ) : null}

        <ActionsProgramme code={f.code} />
      </VStack>
    </Card>
  );
}
