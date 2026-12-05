/** Pièces du cadre : en-tête de page, navigation du bas (mobile). */
import type {ReactNode} from 'react';
import {Button} from '@astryxdesign/core/Button';
import {Icon} from '@astryxdesign/core/Icon';
import {HStack, StackItem, VStack} from '@astryxdesign/core/Layout';
import {Heading, Text} from '@astryxdesign/core/Text';
import {useMediaQuery} from '@astryxdesign/core/hooks';

import {naviguer, type Route} from '../state/router';
import {I} from '../ui/icons';

/** Sous 768 px : pas de barres latérales, navigation en bas. */
export function useEstMobile() {
  return useMediaQuery('(max-width: 767px)');
}

export function PageHeader({
  titre,
  sousTitre,
  actions,
  niveau = 1,
}: {
  titre: string;
  sousTitre?: string;
  actions?: ReactNode;
  niveau?: 1 | 2;
}) {
  return (
    <HStack gap={3} vAlign="start" hAlign="between" wrap="wrap">
      <VStack gap={1}>
        <Heading level={niveau}>{titre}</Heading>
        {sousTitre ? <Text color="secondary">{sousTitre}</Text> : null}
      </VStack>
      {actions ? (
        <HStack gap={2} wrap="wrap">
          {actions}
        </HStack>
      ) : null}
    </HStack>
  );
}

const BAS: Array<{route: Route; label: string; icone: (typeof I)[keyof typeof I]}> = [
  {route: 'assistant', label: 'Assistant', icone: I.Assistant},
  {route: 'recommandations', label: 'Filières', icone: I.Recommandations},
  {route: 'explorer', label: 'Explorer', icone: I.Explorer},
  {route: 'profil', label: 'Profil', icone: I.Profil},
];

export function BottomNav({route}: {route: Route}) {
  return (
    <HStack as="nav" aria-label="Navigation principale" gap={1} padding={1.5} hAlign="between">
      {BAS.map(b => (
        <StackItem key={b.route} size="fill">
          <Button
            width="100%"
            size="lg"
            variant={route === b.route ? 'secondary' : 'ghost'}
            label={b.label}
            aria-current={route === b.route ? 'page' : undefined}
            onClick={() => naviguer(b.route)}>
            <VStack gap={0.5} hAlign="center" vAlign="center">
              <Icon icon={b.icone} size="sm" />
              <Text size="sm" weight="medium">
                {b.label}
              </Text>
            </VStack>
          </Button>
        </StackItem>
      ))}
    </HStack>
  );
}
