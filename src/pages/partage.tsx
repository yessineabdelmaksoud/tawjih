import type {ReactNode} from 'react';
import {Layout, LayoutContent, LayoutFooter, HStack, StackItem, VStack} from '@astryxdesign/core/Layout';
import {Badge} from '@astryxdesign/core/Badge';
import {Button} from '@astryxdesign/core/Button';
import {IconButton} from '@astryxdesign/core/IconButton';
import {Collapsible} from '@astryxdesign/core/Collapsible';
import {Grid} from '@astryxdesign/core/Grid';
import {Icon} from '@astryxdesign/core/Icon';
import {Selector} from '@astryxdesign/core/Selector';
import {Heading, Text} from '@astryxdesign/core/Text';

import {filiereParCode} from '../state/catalogue';
import {MAX_COMPARAISON, useTawjih} from '../state/store';
import {useUi} from '../state/ui';
import {I} from '../ui/icons';
import {useEstMobile} from '../components/shell';
import {useMediaQuery} from '@astryxdesign/core/hooks';

/** Tablette et téléphone : sous 1024 px, les rangées se replient. */
export function useEstEtroit() {
  return useMediaQuery('(max-width: 1023px)');
}

/** Largeur de lecture confortable pour les paragraphes (environ 70 caractères). */
export const LARGEUR_TEXTE = 680;

/**
 * Cadre commun des pages : en-tête aéré, contenu centré et défilant.
 * Avec `avecComparaison`, la comparaison en cours reste visible en pied de page
 * pendant qu'on fait défiler les cartes.
 */
export function Page({
  titre,
  sousTitre,
  actions,
  avecComparaison,
  children,
}: {
  titre: string;
  sousTitre?: string;
  actions?: ReactNode;
  avecComparaison?: boolean;
  children: ReactNode;
}) {
  const estMobile = useEstMobile();
  const estEtroit = useEstEtroit();
  const {comparaison} = useTawjih();
  const marge = estMobile ? 4 : estEtroit ? 6 : 10;
  return (
    <Layout
      height="fill"
      contentWidth={1120}
      footer={
        avecComparaison && comparaison.length > 0 ? (
          <LayoutFooter hasDivider padding={0} label="Comparaison en cours">
            <BarreComparaison marge={marge} />
          </LayoutFooter>
        ) : undefined
      }
      content={
        <LayoutContent padding={marge}>
          <VStack gap={estMobile ? 6 : 8} paddingBlockEnd={estMobile ? 6 : 10}>
            <HStack gap={4} vAlign="end" hAlign="between" wrap="wrap">
              <VStack gap={2} maxWidth={LARGEUR_TEXTE}>
                <Heading level={1}>{titre}</Heading>
                {sousTitre ? (
                  <Text color="secondary" textWrap="pretty">
                    {sousTitre}
                  </Text>
                ) : null}
              </VStack>
              {actions ? (
                <HStack gap={2} wrap="wrap">
                  {actions}
                </HStack>
              ) : null}
            </HStack>
            {children}
          </VStack>
        </LayoutContent>
      }
    />
  );
}

/** En-tête d'une section de page : titre, nombre d'éléments, une ligne d'explication. */
export function EnTeteSection({
  titre,
  nombre,
  description,
  id,
}: {
  titre: string;
  nombre?: number;
  description?: string;
  id?: string;
}) {
  return (
    <VStack gap={1} maxWidth={LARGEUR_TEXTE}>
      <Heading level={2} id={id}>
        {titre}
        {nombre != null ? (
          <>
            {' '}
            <Badge label={String(nombre)} />
          </>
        ) : null}
      </Heading>
      {description ? (
        <Text color="secondary" textWrap="pretty">
          {description}
        </Text>
      ) : null}
    </VStack>
  );
}

export const TOUS = 'tous';

export interface ChampFiltre {
  cle: string;
  label: string;
  options: Array<{value: string; label: string}>;
}

/**
 * Un filtre en forme de puce : vide, il affiche le nom du champ (« Ville ») ;
 * choisi, toute la clause (« Ville : Sousse ») avec une croix pour l'effacer.
 */
function PuceFiltre({
  champ,
  valeur,
  onChange,
  estPleineLargeur,
}: {
  champ: ChampFiltre;
  valeur: string;
  onChange: (v: string) => void;
  estPleineLargeur?: boolean;
}) {
  return (
    <Selector
      label={champ.label}
      isLabelHidden
      placeholder={champ.label}
      hasClear
      variant={valeur === TOUS ? 'secondary' : 'input'}
      width={estPleineLargeur ? '100%' : undefined}
      value={valeur === TOUS ? null : valeur}
      onChange={v => onChange(v ?? TOUS)}
      options={champ.options}
      renderValue={o => `${champ.label} : ${o.label ?? o.value}`}
    />
  );
}

/**
 * Barre de filtres compacte, commune aux recommandations et à l'explorateur.
 * Ordinateur : une rangée de puces, le tri à droite.
 * Téléphone : repliée derrière « Filtres et tri (n) ».
 */
export function BarreFiltres({
  champs,
  valeurs,
  onChange,
  onEffacer,
  fin,
  avant,
}: {
  champs: ChampFiltre[];
  valeurs: Record<string, string>;
  onChange: (cle: string, v: string) => void;
  onEffacer: () => void;
  /** Contrôle placé au bout de la rangée (le tri). */
  fin?: ReactNode;
  /** Contrôle placé avant les puces (la recherche). */
  avant?: ReactNode;
}) {
  const estMobile = useEstMobile();
  const actifs = champs.filter(c => (valeurs[c.cle] ?? TOUS) !== TOUS).length;
  const effacer =
    actifs > 0 ? (
      <Button
        variant="ghost"
        label={`Effacer les filtres (${actifs})`}
        icon={<Icon icon={I.Fermer} />}
        onClick={onEffacer}
      />
    ) : null;

  if (estMobile) {
    return (
      <VStack gap={3}>
        {avant}
        <Collapsible
          defaultIsOpen={false}
          trigger={
            <HStack gap={2} vAlign="center">
              <Icon icon={I.Filtres} />
              <Text weight="medium">
                {fin ? 'Filtres et tri' : 'Filtres'}
                {actifs ? ` (${actifs})` : ''}
              </Text>
            </HStack>
          }>
          <VStack gap={3} paddingBlockStart={2}>
            <Grid columns={{minWidth: 150}} gap={2}>
              {champs.map(c => (
                <PuceFiltre
                  key={c.cle}
                  champ={c}
                  valeur={valeurs[c.cle] ?? TOUS}
                  onChange={v => onChange(c.cle, v)}
                  estPleineLargeur
                />
              ))}
            </Grid>
            {fin}
            {effacer ? <HStack>{effacer}</HStack> : null}
          </VStack>
        </Collapsible>
      </VStack>
    );
  }

  return (
    <HStack gap={3} vAlign="center" hAlign="between" wrap="wrap">
      {avant ? <StackItem size="fill">{avant}</StackItem> : null}
      <HStack gap={2} vAlign="center" wrap="wrap">
        {champs.map(c => (
          <PuceFiltre
            key={c.cle}
            champ={c}
            valeur={valeurs[c.cle] ?? TOUS}
            onChange={v => onChange(c.cle, v)}
          />
        ))}
        {effacer}
      </HStack>
      {fin}
    </HStack>
  );
}

/** Rappel de la comparaison en cours, avec l'action pour l'ouvrir. Une seule ligne, même sur téléphone. */
function BarreComparaison({marge}: {marge: 4 | 6 | 10}) {
  const {comparaison, viderComparaison} = useTawjih();
  const {ouvrirComparaison} = useUi();
  const estMobile = useEstMobile();
  const noms = comparaison.map(c => filiereParCode(c)?.intitule).join(' · ');
  const manqueUne = comparaison.length < 2;
  return (
    <HStack gap={3} vAlign="center" paddingInline={marge} paddingBlock={3}>
      {estMobile ? null : <Icon icon={I.Comparer} color="accent" />}
      <StackItem size="fill" style={{minWidth: 0}}>
        <VStack gap={0.5}>
          <Text weight="semibold">
            Comparaison : {comparaison.length} sur {MAX_COMPARAISON}
          </Text>
          <Text type="supporting" color="secondary" maxLines={1}>
            {manqueUne ? `${noms} · ajoute une autre filière` : noms}
          </Text>
        </VStack>
      </StackItem>
      {/* Les actions gardent leur taille : c'est le texte qui se coupe. */}
      <StackItem style={{flexShrink: 0}}>
        <HStack gap={2} vAlign="center">
          {estMobile ? (
            <IconButton
              variant="ghost"
              label="Vider la comparaison"
              tooltip="Vider"
              icon={<Icon icon={I.Fermer} />}
              onClick={viderComparaison}
            />
          ) : (
            <Button variant="ghost" label="Vider" onClick={viderComparaison} />
          )}
          <Button
            variant="primary"
            label="Comparer"
            isDisabled={manqueUne}
            onClick={ouvrirComparaison}
          />
        </HStack>
      </StackItem>
    </HStack>
  );
}
