import {useEffect, useRef, useState, type ReactNode} from 'react';
import {HStack, VStack} from '@astryxdesign/core/Layout';
import {Heading, Text} from '@astryxdesign/core/Text';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {Collapsible} from '@astryxdesign/core/Collapsible';
import {Grid, GridSpan} from '@astryxdesign/core/Grid';
import {Icon} from '@astryxdesign/core/Icon';
import {List, ListItem} from '@astryxdesign/core/List';
import {MultiSelector} from '@astryxdesign/core/MultiSelector';
import {Selector} from '@astryxdesign/core/Selector';
import {NumberInput} from '@astryxdesign/core/NumberInput';
import {ToggleButton} from '@astryxdesign/core/ToggleButton';
import {SegmentedControl, SegmentedControlItem} from '@astryxdesign/core/SegmentedControl';
import {ProgressBar} from '@astryxdesign/core/ProgressBar';
import {Divider} from '@astryxdesign/core/Divider';
import {useToast} from '@astryxdesign/core/Toast';

import {
  ANNEE_ORIENTATION,
  INTERETS,
  INTERET_IDS,
  MATIERES_OPTIONNELLES,
  SECTIONS,
  SECTION_LABEL,
  estSection,
  type InteretId,
  type Matiere,
  type Profil,
  type Section,
} from '../data/modele';
import {STATUT_INFO, nombreFr} from '../data/affichage';
import {coefficientsFg, libelleMatiere, matieresFg, universites} from '../state/catalogue';
import {synchroniserScores, useScores} from '../state/scores';
import {completion, useTawjih} from '../state/store';
import {I} from '../ui/icons';
import {MemoryManager} from '../components/MemoryManager';
import {LoadingState} from '../components/etats';
import {useEstMobile} from '../components/shell';
import {LARGEUR_TEXTE, Page} from './partage';

/**
 * Statut, côté serveur, des informations d'un champ (« section », « note: », « interet: ») :
 * confirmées par l'élève ou déduites d'un message.
 */
function StatutChamp({prefixe}: {prefixe: string}) {
  const {profil} = useTawjih();
  const statuts = Object.entries(profil.statuts)
    .filter(([cle]) => cle === prefixe || (prefixe.endsWith(':') && cle.startsWith(prefixe)))
    .map(([, s]) => s);
  if (statuts.length === 0) return null;
  const s = statuts.includes('deduit') ? 'deduit' : 'confirme';
  return (
    <Text type="supporting" color="secondary">
      {`${STATUT_INFO[s].label} · ${STATUT_INFO[s].explication}`}
    </Text>
  );
}

/** Correction envoyée au serveur ; un message court si elle échoue. */
function useCorriger() {
  const {corrigerFait} = useTawjih();
  const toast = useToast();
  return (cle: string, valeur: unknown) =>
    corrigerFait(cle, valeur).catch((e: unknown) =>
      toast({body: e instanceof Error ? e.message : 'La modification n’a pas pu être enregistrée.'}),
    );
}

/**
 * Une section du profil, façon réglages : titre et explication dans une colonne
 * à gauche, les champs à droite. Empilés sur téléphone.
 */
export function ProfileSection({
  id,
  titre,
  description,
  children,
}: {
  id?: string;
  titre: string;
  description: string;
  children: ReactNode;
}) {
  const estMobile = useEstMobile();
  const entete = (
    <VStack gap={1}>
      <Heading level={2} id={id}>
        {titre}
      </Heading>
      <Text type="supporting" color="secondary" textWrap="pretty">
        {description}
      </Text>
    </VStack>
  );
  if (estMobile) {
    return (
      <VStack as="section" gap={5} aria-labelledby={id}>
        {entete}
        {children}
      </VStack>
    );
  }
  return (
    <Grid columns={3} columnGap={10} rowGap={4}>
      {entete}
      <GridSpan columns={2}>
        <VStack gap={6}>{children}</VStack>
      </GridSpan>
    </Grid>
  );
}

/** Un champ avec un libellé visible et une aide courte, pour les contrôles qui n'en ont pas. */
function Champ({label, aide, children}: {label: string; aide?: string; children: ReactNode}) {
  return (
    <VStack gap={2}>
      <VStack gap={0.5}>
        <Text type="label">{label}</Text>
        {aide ? (
          <Text type="supporting" color="secondary">
            {aide}
          </Text>
        ) : null}
      </VStack>
      {children}
    </VStack>
  );
}

function Completion() {
  const {profil} = useTawjih();
  const comp = completion(profil);
  const manquent = comp.etapes.filter(e => !e.estFait).map(e => e.label.toLowerCase());
  const estComplet = manquent.length === 0;
  return (
    <VStack gap={2} maxWidth={LARGEUR_TEXTE}>
      <ProgressBar
        label={estComplet ? 'Profil complet' : `Profil complété : ${comp.faites} sur ${comp.total}`}
        variant={estComplet ? 'success' : 'accent'}
        value={comp.faites}
        max={comp.total}
      />
      <HStack gap={1.5} vAlign="center">
        <Icon icon={estComplet ? I.AuDessus : I.EnDessous} size="sm" color="secondary" />
        <Text type="supporting" color="secondary">
          {estComplet
            ? 'Section, notes, intérêts et universités sont renseignés.'
            : `Encore à compléter : ${manquent.join(', ')}.`}
        </Text>
      </HStack>
    </VStack>
  );
}

/** Une note sur 20 ; vide = pas encore renseignée. */
function ChampNote({
  matiere,
  description,
  notes,
  onChange,
}: {
  matiere: Matiere;
  description?: string;
  notes: Profil['notes'];
  onChange: (m: Matiere, v: number | null) => void;
}) {
  return (
    <NumberInput
      label={libelleMatiere(matiere)}
      description={description}
      placeholder="Sur 20"
      value={notes[matiere] ?? null}
      onChange={(v: number | null) => onChange(matiere, v != null && Number.isFinite(v) ? v : null)}
      min={0}
      max={20}
      step={0.01}
      hasClear
    />
  );
}

/** FG calculé par tawjih-api à partir des notes : jamais calculé dans le navigateur. */
function FgCalcule({section}: {section: Section}) {
  const {profil} = useTawjih();
  const scores = useScores();
  const aJour = scores.section === section;

  if (!aJour || scores.etat === 'chargement') return <LoadingState label="Calcul de ton FG…" />;
  if (scores.etat === 'erreur') {
    return (
      <Banner
        status="error"
        title="Ton FG n’a pas pu être calculé"
        description={scores.erreur ?? 'Le serveur n’a pas répondu.'}
        endContent={<Button label="Réessayer" onClick={() => synchroniserScores(profil)} />}
      />
    );
  }
  if (scores.etat === 'incomplet') {
    const manquent = scores.manquantesFg.map(libelleMatiere);
    return (
      <Text type="supporting" color="secondary" textWrap="pretty">
        {manquent.length
          ? `Ton FG sera calculé quand toutes les notes de ta section seront renseignées. Il manque : ${manquent.join(', ')}.`
          : 'Ton FG sera calculé quand toutes les notes de ta section seront renseignées.'}
      </Text>
    );
  }
  return (
    <VStack gap={2}>
      <HStack gap={2} vAlign="center" wrap="wrap">
        <Text type="label">FG calculé</Text>
        <Text size="xl" weight="semibold" hasTabularNumbers>
          {scores.fg != null ? nombreFr(scores.fg) : '—'}
        </Text>
      </HStack>
      <Text type="supporting" color="secondary" textWrap="pretty">
        Calculé par Tawjih avec la formule officielle de ta section (guide d’orientation 2026, page 16).
        Vérifie qu’il correspond à celui de ton relevé de notes.
      </Text>
      {scores.fgLignes.length ? (
        <Collapsible defaultIsOpen={false} trigger={<Text weight="medium">Voir le détail du calcul</Text>}>
          <List hasDividers edge="flush">
            {scores.fgLignes.map((l, i) => (
              <ListItem
                key={`${l.libelle}-${i}`}
                label={l.libelle}
                description={
                  l.detail ? (
                    <Text type="supporting" color="secondary">
                      {l.detail}
                    </Text>
                  ) : undefined
                }
                endContent={<Text hasTabularNumbers>{nombreFr(l.valeur)}</Text>}
              />
            ))}
          </List>
        </Collapsible>
      ) : null}
    </VStack>
  );
}

/** Délai avant d'envoyer une note tapée : on n'envoie pas chaque chiffre au serveur. */
const DELAI_NOTE = 700;

function Notes({section}: {section: Section | null}) {
  const {profil} = useTawjih();
  const corriger = useCorriger();
  const estMobile = useEstMobile();
  const colonnes = estMobile ? 2 : 3;
  // Notes en cours de saisie, pas encore enregistrées par le serveur.
  const [brouillon, setBrouillon] = useState<Record<Matiere, number | null>>({});
  const minuteries = useRef<Record<Matiere, number>>({});
  useEffect(() => {
    const m = minuteries.current;
    return () => Object.values(m).forEach(window.clearTimeout);
  }, []);
  const notes: Profil['notes'] = {...profil.notes, ...brouillon};
  const changer = (m: Matiere, v: number | null) => {
    setBrouillon(b => ({...b, [m]: v}));
    window.clearTimeout(minuteries.current[m]);
    if (v != null && (v < 0 || v > 20)) return;
    minuteries.current[m] = window.setTimeout(() => {
      void corriger(`note:${m}`, v).finally(() =>
        setBrouillon(b => {
          const reste = {...b};
          delete reste[m];
          return reste;
        }),
      );
    }, DELAI_NOTE);
  };

  if (section == null) {
    return (
      <Text type="supporting" color="secondary">
        Choisis d’abord ta section : les matières de ton FG en dépendent.
      </Text>
    );
  }
  const fg = matieresFg(section);
  const coefs = coefficientsFg(section);
  const autres = MATIERES_OPTIONNELLES.filter(m => !fg.includes(m));
  return (
    <VStack gap={6}>
      <Champ
        label="Notes du FG"
        aide={`Sur 20, telles qu’écrites sur ton relevé. Ce sont les matières de la formule globale en ${SECTION_LABEL[section]}.`}>
        <Grid columns={colonnes} gap={4}>
          {fg.map(m => (
            <ChampNote
              key={m}
              matiere={m}
              description={coefs[m] != null ? `Coefficient ${nombreFr(coefs[m])}` : undefined}
              notes={notes}
              onChange={changer}
            />
          ))}
        </Grid>
        <StatutChamp prefixe="note:" />
      </Champ>
      <FgCalcule section={section} />
      {autres.length ? (
        <Collapsible
          defaultIsOpen={autres.some(m => notes[m] != null)}
          trigger={<Text weight="medium">Autres matières (certaines filières les utilisent)</Text>}>
          <VStack gap={3} paddingBlockStart={2}>
            <Text type="supporting" color="secondary" textWrap="pretty">
              Elles ne comptent pas dans ton FG, mais la formule du score T de certaines filières les ajoute.
              Laisse vide si tu n’as pas passé l’épreuve.
            </Text>
            <Grid columns={colonnes} gap={4}>
              {autres.map(m => (
                <ChampNote key={m} matiere={m} notes={notes} onChange={changer} />
              ))}
            </Grid>
          </VStack>
        </Collapsible>
      ) : null}
    </VStack>
  );
}

export function ProfilePage() {
  const {profil} = useTawjih();
  const corriger = useCorriger();
  const estMobile = useEstMobile();
  const allerAuxInfos = () =>
    document.getElementById('infos-scolaires')?.scrollIntoView({behavior: 'smooth', block: 'start'});
  const optionsUniversites = universites().map(u => ({value: u.valeur, label: u.label}));
  const basculerInteret = (id: InteretId, on: boolean) => corriger(`interet:${id}`, on ? true : null);
  /** Une préférence d'université = un fait « universite:<nom officiel> » ; null l'oublie. */
  const changerUniversites = async (choisies: string[]) => {
    for (const u of choisies.filter(x => !profil.universites.includes(x))) await corriger(`universite:${u}`, true);
    for (const u of profil.universites.filter(x => !choisies.includes(x))) await corriger(`universite:${u}`, null);
  };

  return (
    <Page
      titre="Mon profil"
      sousTitre="Tawjih utilise ces informations pour calculer tes scores et te proposer des filières. Elles sont gardées par le serveur de Tawjih ; tout est modifiable, et rien n’est obligatoire.">
      <Completion />

      <VStack gap={estMobile ? 8 : 10} paddingBlockStart={estMobile ? 2 : 4}>
        <ProfileSection
          id="infos-scolaires"
          titre="Informations scolaires"
          description={`Bac ${ANNEE_ORIENTATION}. Ta section décide des filières ouvertes ; tes notes servent au calcul de ton FG et de tes scores T, faits par le serveur de Tawjih avec les formules officielles.`}>
          <VStack gap={1} maxWidth={estMobile ? undefined : 420}>
            <Selector
              label="Section"
              placeholder="Choisis ta section"
              value={profil.section ?? undefined}
              onChange={v => void corriger('section', estSection(v) ? v : null)}
              options={SECTIONS.map(s => ({value: s, label: SECTION_LABEL[s]}))}
            />
            <StatutChamp prefixe="section" />
          </VStack>
          <Notes section={profil.section} />
        </ProfileSection>

        <Divider />

        <ProfileSection
          titre="Centres d’intérêt"
          description="Ce qui te plaît. Tawjih s’en sert pour expliquer pourquoi une filière te correspond, jamais pour t’en interdire une.">
          <VStack gap={2}>
            <HStack gap={2} wrap="wrap" role="group" aria-label="Centres d’intérêt">
              {INTERET_IDS.map(id => (
                <ToggleButton
                  key={id}
                  size="lg"
                  label={INTERETS[id].label}
                  tooltip={`${INTERETS[id].description} (${INTERETS[id].darja})`}
                  isPressed={profil.interets.includes(id)}
                  onPressedChange={on => void basculerInteret(id, on)}>
                  {INTERETS[id].label}
                </ToggleButton>
              ))}
            </HStack>
            <StatutChamp prefixe="interet:" />
          </VStack>
        </ProfileSection>

        <Divider />

        <ProfileSection
          titre="Préférences"
          description="Les universités où tu aimerais étudier. Toutes les filières du guide sont publiques.">
          <VStack maxWidth={estMobile ? undefined : 420}>
            <MultiSelector
              label="Universités"
              description="Aucune université choisie = toutes les universités."
              placeholder="Toutes les universités"
              options={optionsUniversites}
              value={profil.universites}
              onChange={v => void changerUniversites(v)}
              triggerDisplay="badges"
              maxBadges={3}
              hasSearch
              searchPlaceholder="Chercher une université"
              emptySearchText="Aucune université ne correspond"
              hasClear
              width="100%"
            />
          </VStack>
          <Champ label="Mobilité" aide="Accepterais-tu d’étudier hors des universités choisies ?">
            <VStack maxWidth={estMobile ? undefined : 420}>
              <SegmentedControl
                label="Mobilité"
                layout="fill"
                value={profil.mobilite}
                onChange={v => void corriger('mobilite', v as Profil['mobilite'])}>
                <SegmentedControlItem value="reste" label="Je reste" />
                <SegmentedControlItem value="peut_bouger" label="Je peux bouger" />
              </SegmentedControl>
            </VStack>
          </Champ>
        </ProfileSection>

        <Divider />

        <ProfileSection
          titre="Ce que Tawjih a retenu"
          description="Gardé par le serveur de Tawjih, pas dans ce navigateur. Chaque élément indique d’où il vient et s’il est confirmé, déduit ou à confirmer ; tu peux le confirmer, le corriger ou l’effacer.">
          <MemoryManager onCorriger={allerAuxInfos} />
        </ProfileSection>
      </VStack>
    </Page>
  );
}
