import {Card} from '@astryxdesign/core/Card';
import {Text} from '@astryxdesign/core/Text';
import {HStack, VStack} from '@astryxdesign/core/Layout';
import {Icon} from '@astryxdesign/core/Icon';
import {Blockquote} from '@astryxdesign/core/Blockquote';

import {DOCUMENTS} from '../../data/modele';
import type {Bloc} from '../../data/historique';
import {I} from '../../ui/icons';

type Citation = Extract<Bloc, {type: 'citation'}>;

/** Extrait d'un document officiel cité par le serveur, affiché tel quel avec sa référence. */
export function CitationCard({bloc}: {bloc: Citation}) {
  // Le serveur peut citer un document connu par son identifiant (« guide2026 ») ou par son titre.
  const titre = DOCUMENTS[bloc.document]?.titre ?? bloc.document;
  return (
    <Card variant="muted" padding={4}>
      <VStack gap={2}>
        <HStack gap={2} vAlign="center" wrap="wrap">
          <Icon icon={I.Document} size="sm" color="secondary" />
          <Text type="supporting" color="secondary">
            {bloc.page != null ? `${titre}, page ${bloc.page}` : titre}
          </Text>
        </HStack>
        <Blockquote>
          <Text dir="auto">{bloc.extrait}</Text>
        </Blockquote>
      </VStack>
    </Card>
  );
}
