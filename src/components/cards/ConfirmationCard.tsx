import {Card} from '@astryxdesign/core/Card';
import {Heading, Text} from '@astryxdesign/core/Text';
import {HStack, VStack} from '@astryxdesign/core/Layout';
import {Icon} from '@astryxdesign/core/Icon';
import {Button} from '@astryxdesign/core/Button';

import type {Bloc} from '../../data/historique';
import {useTawjih} from '../../state/store';
import {I} from '../../ui/icons';

type Confirmation = Extract<Bloc, {type: 'confirmation'}>;

/**
 * Le serveur a entendu une information qui contredit ce que l'élève avait confirmé :
 * rien ne change tant que l'élève n'a pas choisi.
 */
export function ConfirmationCard({messageId, bloc}: {messageId: string; bloc: Confirmation}) {
  const {repondreConfirmation, enCours} = useTawjih();
  const estOccupe = enCours != null;
  const question = `Tu avais dit « ${bloc.ancienne} ». Je mets à jour avec « ${bloc.nouvelle} » ?`;

  if (bloc.reponse) {
    return (
      <Card variant="muted" padding={4}>
        <HStack gap={2} vAlign="center">
          <Icon icon={I.Ok} size="sm" color="secondary" />
          <Text color="secondary">
            {question} · Ta réponse : <Text weight="medium">{bloc.reponse}</Text>
          </Text>
        </HStack>
      </Card>
    );
  }

  return (
    <Card padding={5}>
      <VStack gap={4}>
        <HStack gap={2} vAlign="center">
          <Icon icon={I.Question} size="md" color="accent" />
          <Heading level={3}>Je mets à jour ton profil ?</Heading>
        </HStack>
        <Text dir="auto">{question}</Text>
        <HStack gap={2} wrap="wrap">
          <Button
            variant="primary"
            size="lg"
            label="Oui, mets à jour"
            isDisabled={estOccupe}
            onClick={() => repondreConfirmation(messageId, bloc.id, bloc.fait_id, true)}
          />
          <Button
            size="lg"
            label="Non, garde l’ancien"
            isDisabled={estOccupe}
            onClick={() => repondreConfirmation(messageId, bloc.id, bloc.fait_id, false)}
          />
        </HStack>
      </VStack>
    </Card>
  );
}
