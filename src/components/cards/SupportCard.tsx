import {Card} from '@astryxdesign/core/Card';
import {Text} from '@astryxdesign/core/Text';
import {HStack, VStack} from '@astryxdesign/core/Layout';
import {Icon} from '@astryxdesign/core/Icon';
import {Badge} from '@astryxdesign/core/Badge';

import {SERVICE_AIDE} from '../../data/modele';
import {I} from '../../ui/icons';

/** Soutien calme et non alarmant. Rien de ce qui est dit ici n'est mémorisé. */
export function SupportCard() {
  return (
    <Card variant="muted" padding={4}>
      <VStack gap={3}>
        <Text>
          Si ça devient trop lourd, en parler à quelqu’un aide : un parent, un professeur, le
          conseiller d’orientation de ton lycée ou un ami.
        </Text>
        <VStack gap={1}>
          <HStack gap={2} vAlign="center" wrap="wrap">
            <Icon icon={I.Aide} size="sm" color="secondary" />
            <Text weight="medium">{SERVICE_AIDE.nom}</Text>
            <Badge variant="warning" label="Exemple fictif" />
          </HStack>
          <Text type="supporting" color="secondary">
            {SERVICE_AIDE.note}
          </Text>
        </VStack>
        <Text type="supporting" color="secondary">
          Ce que tu ressens n’est jamais enregistré dans ton profil ni dans la mémoire.
        </Text>
      </VStack>
    </Card>
  );
}
