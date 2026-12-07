import {useState} from 'react';
import {Layout, LayoutContent, LayoutHeader, LayoutPanel, HStack, StackItem, VStack} from '@astryxdesign/core/Layout';
import {Button} from '@astryxdesign/core/Button';
import {Icon} from '@astryxdesign/core/Icon';
import {Text} from '@astryxdesign/core/Text';
import {Drawer} from '@astryxdesign/core/Drawer';
import {BottomSheet} from '@astryxdesign/core/BottomSheet';
import {useMediaQuery} from '@astryxdesign/core/hooks';

import {useTawjih} from '../state/store';
import {I} from '../ui/icons';
import {ChatWorkspace} from '../components/ChatWorkspace';
import {ContextPanel} from '../components/ContextPanel';
import {useEstMobile} from '../components/shell';

export function AssistantPage() {
  const {active, nouvelleConversation} = useTawjih();
  const estLarge = useMediaQuery('(min-width: 1200px)');
  const estMobile = useEstMobile();
  // null = automatique : masqué sur l'écran d'accueil, visible dès qu'une
  // conversation est ouverte. Un clic de l'élève fixe le choix.
  const [panneau, setPanneau] = useState<boolean | null>(null);
  const estPanneauVisible = panneau ?? active != null;
  const [estSuperpose, setSuperpose] = useState(false);
  const estInline = estLarge && estPanneauVisible;

  return (
    <>
      <Layout
        height="fill"
        header={
          <LayoutHeader hasDivider padding={3}>
            <HStack gap={3} vAlign="center" hAlign="between">
              <StackItem size="fill">
                <Text as="h1" weight="semibold" size="lg" maxLines={1}>
                  {active?.titre ?? 'Nouvelle conversation'}
                </Text>
              </StackItem>
              <HStack gap={1} vAlign="center">
                {/* Ailleurs, « Nouvelle conversation » est déjà dans la navigation. */}
                {active && estMobile ? (
                  <Button
                    variant="ghost"
                    isIconOnly
                    tooltip="Nouvelle conversation"
                    label="Nouvelle conversation"
                    icon={<Icon icon={I.Nouveau} />}
                    onClick={nouvelleConversation}
                  />
                ) : null}
                {!estInline ? (
                  <Button
                    variant="ghost"
                    isIconOnly={estMobile}
                    tooltip={estMobile ? 'Afficher le contexte' : undefined}
                    label={estMobile ? 'Afficher le contexte' : 'Contexte'}
                    icon={<Icon icon={I.Panneau} />}
                    onClick={() => (estLarge ? setPanneau(true) : setSuperpose(true))}
                  />
                ) : null}
              </HStack>
            </HStack>
          </LayoutHeader>
        }
        end={
          estInline ? (
            <LayoutPanel width={340} hasDivider label="Contexte" padding={0}>
              <ContextPanel onFermer={() => setPanneau(false)} />
            </LayoutPanel>
          ) : undefined
        }
        content={
          <LayoutContent padding={0} isScrollable={false}>
            <VStack height="100%">
              <ChatWorkspace />
            </VStack>
          </LayoutContent>
        }
      />
      {estMobile ? (
        <BottomSheet
          isOpen={estSuperpose}
          onOpenChange={setSuperpose}
          label="Contexte"
          height="tall">
          <ContextPanel />
        </BottomSheet>
      ) : (
        <Drawer
          isOpen={estSuperpose && !estLarge}
          onOpenChange={setSuperpose}
          label="Contexte"
          width={360}
          padding={0}>
          <ContextPanel onFermer={() => setSuperpose(false)} />
        </Drawer>
      )}
    </>
  );
}
