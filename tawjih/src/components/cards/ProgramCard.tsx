import {Card} from '@astryxdesign/core/Card';
import {Text} from '@astryxdesign/core/Text';
import {HStack, VStack} from '@astryxdesign/core/Layout';
import {Icon} from '@astryxdesign/core/Icon';
import {Token} from '@astryxdesign/core/Token';
import {Badge} from '@astryxdesign/core/Badge';
import {Divider} from '@astryxdesign/core/Divider';
import {MetadataList, MetadataListItem} from '@astryxdesign/core/MetadataList';

import {
  ANNEES,
  ANNEE_ORIENTATION,
  SECTION_LABEL,
  diplomeDuree,
  sourceFiliere,
  type Filiere,
} from '../../data/modele';
import {nombreFr} from '../../data/affichage';
import {filiereParCode} from '../../state/catalogue';
import {useTawjih} from '../../state/store';
import {I} from '../../ui/icons';
import {ActionsProgramme, BoutonSource, TitreProgramme} from '../commun';
import {Intitule, TexteArabe} from '../filiere';
import {useEstMobile} from '../shell';

/** Dernière année de seuils publiés dans le document officiel. */
const DERNIERE_ANNEE = ANNEES[ANNEES.length - 1];

/**
 * Seulement quand il y a un problème : une filière fermée à la section de
 * l'élève. Sans section connue, on dit à qui elle est ouverte.
 */
export function Eligibilite({f}: {f: Filiere}) {
  const {profil} = useTawjih();
  if (profil.section == null) {
    return (
      <Text type="supporting" color="secondary">
        Ouverte aux sections : {f.sections.map(s => SECTION_LABEL[s]).join(', ')}
      </Text>
    );
  }
  if (f.sections.includes(profil.section)) return null;
  return (
    <HStack>
      <Badge
        variant="neutral"
        icon={<Icon icon={I.EnDessous} size="sm" />}
        label={`Pas ouverte à ta section (${SECTION_LABEL[profil.section]})`}
      />
    </HStack>
  );
}

/**
 * Les faits d'une carte, sans icônes : établissement (arabe, RTL), puis
 * code · université · (diplôme ·) durée. Rien qui ne soit dans le guide.
 */
export function MetaProgramme({f, avecDiplome = false, masquerEtablissement = false}: {f: Filiere; avecDiplome?: boolean; masquerEtablissement?: boolean}) {
  const faits = [
    `Code ${f.code}`,
    f.universiteFr,
    avecDiplome ? diplomeDuree(f) : f.duree != null ? `${f.duree} ${f.duree > 1 ? 'ans' : 'an'}` : null,
  ].filter(Boolean);
  return (
    <VStack gap={0.5}>
      {!masquerEtablissement ? <TexteArabe color="secondary">{f.etablissement}</TexteArabe> : null}
      <Text color="secondary">{faits.join(' · ')}</Text>
    </VStack>
  );
}

/** Restriction du guide (« إناث »…), seulement si elle existe. */
function Restriction({f}: {f: Filiere}) {
  if (!f.restriction.trim()) return null;
  return (
    <HStack gap={2} vAlign="center" wrap="wrap">
      <Icon icon={I.Info} size="sm" color="secondary" />
      <Text type="supporting" color="secondary">
        Condition du guide :
      </Text>
      <TexteArabe size="sm">{f.restriction}</TexteArabe>
    </HStack>
  );
}

/** Pour la section de l'élève, si la filière y est ouverte : places, formule, dernier orienté. */
function OffreSection({f, isCompact}: {f: Filiere; isCompact: boolean}) {
  const {profil} = useTawjih();
  const estMobile = useEstMobile();
  const section = profil.section;
  const offre = section ? f.offres[section] : undefined;
  if (!section || !offre) return null;
  const seuil = offre.seuils[DERNIERE_ANNEE];
  const texteSeuil = seuil != null ? nombreFr(seuil) : 'pas de score publié';

  if (isCompact) {
    return (
      <Text type="supporting" color="secondary">
        {SECTION_LABEL[section]} : {nombreFr(offre.capacite, 0)} places · dernier orienté{' '}
        {DERNIERE_ANNEE} : {texteSeuil}
      </Text>
    );
  }
  return (
    <VStack gap={2}>
      <Text type="label">Pour ta section ({SECTION_LABEL[section]})</Text>
      <MetadataList label={{position: estMobile ? 'top' : 'start', width: 190}}>
        <MetadataListItem label={`Places ${ANNEE_ORIENTATION}`}>
          <Text hasTabularNumbers>{nombreFr(offre.capacite, 0)}</Text>
        </MetadataListItem>
        <MetadataListItem label="Formule du score">
          <Text>
            {offre.formuleAVerifier
              ? 'Illisible dans le guide officiel (à vérifier)'
              : `T = ${offre.formule}`}
          </Text>
        </MetadataListItem>
        <MetadataListItem label={`Dernier orienté ${DERNIERE_ANNEE}`}>
          <Text hasTabularNumbers>{texteSeuil}</Text>
        </MetadataListItem>
      </MetadataList>
    </VStack>
  );
}

/**
 * Une filière du guide 2026 : intitulé officiel, où, quel diplôme, pour qui.
 * Anatomie : titre → faits → sections et offre → une ligne d'actions.
 * `isDetail` : dans le tiroir de détails (titre simple, source).
 */
export function ProgramCard({
  code,
  isCompact = false,
  isDetail = false,
}: {
  code: string;
  isCompact?: boolean;
  isDetail?: boolean;
}) {
  const {profil} = useTawjih();
  const estMobile = useEstMobile();
  const f = filiereParCode(code);
  if (!f) return null;
  return (
    <Card padding={isCompact || estMobile ? 4 : 5}>
      <VStack gap={isCompact ? 4 : 5}>
        <VStack gap={1}>
          <Text type="supporting" color="secondary">
            {f.domaineFr}
          </Text>
          {isDetail ? (
            <Intitule f={f} size="lg" weight="semibold" />
          ) : (
            <TitreProgramme code={f.code} nom={f.intitule} />
          )}
          <MetaProgramme f={f} avecDiplome={!isCompact} />
        </VStack>

        <Restriction f={f} />

        {!isCompact && f.sections.length > 0 ? (
          <VStack gap={2}>
            <Text type="label">Ouverte aux sections</Text>
            <HStack gap={1.5} wrap="wrap">
              {f.sections.map(s => (
                <Token key={s} label={SECTION_LABEL[s]} size="sm" />
              ))}
            </HStack>
          </VStack>
        ) : null}

        <OffreSection f={f} isCompact={isCompact} />

        {/* Sans section, la liste détaillée ci-dessus dit déjà à qui elle est ouverte. */}
        {isCompact || profil.section != null ? <Eligibilite f={f} /> : null}

        {isDetail ? (
          <VStack gap={4}>
            <Divider />
            <HStack gap={2} wrap="wrap" hAlign="between" vAlign="center">
              <ActionsProgramme code={f.code} />
              <BoutonSource refs={[sourceFiliere(f)]} />
            </HStack>
          </VStack>
        ) : (
          <ActionsProgramme code={f.code} />
        )}
      </VStack>
    </Card>
  );
}
