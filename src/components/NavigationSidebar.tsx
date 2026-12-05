import {useState} from 'react';
import {
  SideNav,
  SideNavHeading,
  SideNavItem,
  SideNavSection,
} from '@astryxdesign/core/SideNav';
import {NavIcon} from '@astryxdesign/core/NavIcon';
import {Icon} from '@astryxdesign/core/Icon';
import {Button} from '@astryxdesign/core/Button';
import {MoreMenu} from '@astryxdesign/core/MoreMenu';
import {Dialog, DialogHeader} from '@astryxdesign/core/Dialog';
import {AlertDialog} from '@astryxdesign/core/AlertDialog';
import {TextInput} from '@astryxdesign/core/TextInput';
import {HStack, VStack} from '@astryxdesign/core/Layout';
import {Text} from '@astryxdesign/core/Text';
import {Stack} from '@astryxdesign/core/Stack';
import {useContainerReveal, useMediaQuery} from '@astryxdesign/core/hooks';

import {grouper, type Conversation} from '../data/historique';
import {useTawjih} from '../state/store';
import {useUi} from '../state/ui';
import type {Route} from '../state/router';
import {I} from '../ui/icons';
import {useEstMobile} from './shell';

const SEUIL_RECHERCHE = 6;

export const NAV: Array<{route: Route; label: string; icone: (typeof I)[keyof typeof I]}> = [
  {route: 'assistant', label: 'Assistant', icone: I.Assistant},
  {route: 'recommandations', label: 'Mes recommandations', icone: I.Recommandations},
  {route: 'explorer', label: 'Explorer les filières', icone: I.Explorer},
  {route: 'profil', label: 'Mon profil', icone: I.Profil},
];

function ConversationItem({
  c,
  isSelected,
  onRenommer,
  onSupprimer,
}: {
  c: Conversation;
  isSelected: boolean;
  onRenommer: () => void;
  onSupprimer: () => void;
}) {
  const {ouvrirConversation} = useTawjih();
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const {getContainerProps, getContentRevealProps} = useContainerReveal();
  return (
    <Stack {...getContainerProps({forceState: isMenuOpen ? 'active' : undefined})}>
      <SideNavItem
        label={c.titre}
        isSelected={isSelected}
        onClick={() => ouvrirConversation(c.id)}
        actions={
          <HStack {...getContentRevealProps()}>
            <MoreMenu
              size="sm"
              label={`Options de « ${c.titre} »`}
              onOpenChange={setIsMenuOpen}
              items={[
                {label: 'Renommer', onClick: onRenommer},
                {label: 'Supprimer', onClick: onSupprimer},
              ]}
            />
          </HStack>
        }
      />
    </Stack>
  );
}

export function NavigationSidebar({route}: {route: Route}) {
  const {conversations, active, nouvelleConversation, renommerConversation, supprimerConversation} =
    useTawjih();
  const {ouvrirAide, ouvrirReglages} = useUi();
  const [recherche, setRecherche] = useState('');
  const [aRenommer, setARenommer] = useState<Conversation | null>(null);
  const [titre, setTitre] = useState('');
  const [aSupprimer, setASupprimer] = useState<Conversation | null>(null);

  const filtrees = recherche.trim()
    ? conversations.filter(c => c.titre.toLowerCase().includes(recherche.trim().toLowerCase()))
    : conversations;
  const groupes = grouper(filtrees);
  const estMobile = useEstMobile();
  // Tablette (768 à 1023 px) : la navigation se replie en icônes pour laisser
  // la place au contenu. L'élève peut toujours la déplier.
  const estEtroit = useMediaQuery('(max-width: 1023px)');
  const [estReplie, setReplie] = useState(estEtroit);
  const [etroitPrecedent, setEtroitPrecedent] = useState(estEtroit);
  if (etroitPrecedent !== estEtroit) {
    setEtroitPrecedent(estEtroit);
    setReplie(estEtroit);
  }

  return (
    <>
      <SideNav
        collapsible={{isCollapsed: estReplie && !estMobile, onCollapsedChange: setReplie}}
        resizable={{defaultWidth: 256, minWidth: 240, maxWidth: 320, autoSaveId: 'tawjih-nav'}}
        header={
          <SideNavHeading
            heading="Tawjih"
            subheading={estMobile ? undefined : 'Orientation après le bac'}
            headingHref="#/assistant"
            icon={<NavIcon icon={<Icon icon={I.Diplome} size="sm" />} />}
          />
        }
        topContent={
          <Button
            variant="primary"
            width="100%"
            isIconOnly={estReplie && !estMobile}
            tooltip={estReplie && !estMobile ? 'Nouvelle conversation' : undefined}
            label="Nouvelle conversation"
            icon={<Icon icon={I.Nouveau} />}
            onClick={nouvelleConversation}
          />
        }
        footer={
          <SideNavSection title="Compte" isHeaderHidden>
            <SideNavItem label="Besoin d’aide ?" icon={I.Aide} onClick={ouvrirAide} />
            <SideNavItem label="Réglages" icon={I.Reglages} onClick={ouvrirReglages} />
          </SideNavSection>
        }>
        <SideNavSection title="Navigation" isHeaderHidden>
          {NAV.map(n => (
            <SideNavItem
              key={n.route}
              label={n.label}
              icon={n.icone}
              href={`#/${n.route}`}
              isSelected={route === n.route}
            />
          ))}
          <SideNavItem
            label="Sources"
            icon={I.Sources}
            href="#/sources"
            isSelected={route === 'sources'}
          />
        </SideNavSection>

        {conversations.length > SEUIL_RECHERCHE ? (
          <SideNavSection title="Rechercher dans l’historique" isHeaderHidden>
            <TextInput
              label="Rechercher une conversation"
              isLabelHidden
              placeholder="Rechercher…"
              size="sm"
              startIcon={I.Recherche}
              hasClear
              value={recherche}
              onChange={setRecherche}
            />
          </SideNavSection>
        ) : null}
        {groupes.length === 0 ? (
          <SideNavSection title="Historique">
            <Text type="supporting" color="secondary">
              {conversations.length === 0
                ? 'Tes conversations apparaîtront ici.'
                : 'Aucune conversation ne correspond.'}
            </Text>
          </SideNavSection>
        ) : (
          groupes.map(g => (
            <SideNavSection key={g.groupe} title={g.groupe}>
              {g.conversations.map(c => (
                <ConversationItem
                  key={c.id}
                  c={c}
                  isSelected={route === 'assistant' && active?.id === c.id}
                  onRenommer={() => {
                    setTitre(c.titre);
                    setARenommer(c);
                  }}
                  onSupprimer={() => setASupprimer(c)}
                />
              ))}
            </SideNavSection>
          ))
        )}
      </SideNav>

      <Dialog isOpen={aRenommer != null} onOpenChange={o => !o && setARenommer(null)} purpose="form">
        <DialogHeader title="Renommer la conversation" onOpenChange={() => setARenommer(null)} />
        <VStack gap={4} padding={5}>
          <TextInput
            label="Nouveau titre"
            value={titre}
            onChange={setTitre}
            hasAutoFocus
            onEnter={() => {
              if (aRenommer && titre.trim()) {
                renommerConversation(aRenommer.id, titre);
                setARenommer(null);
              }
            }}
          />
          <HStack gap={2} hAlign="end">
            <Button label="Annuler" variant="ghost" onClick={() => setARenommer(null)} />
            <Button
              label="Enregistrer"
              variant="primary"
              isDisabled={!titre.trim()}
              onClick={() => {
                if (aRenommer) renommerConversation(aRenommer.id, titre);
                setARenommer(null);
              }}
            />
          </HStack>
        </VStack>
      </Dialog>

      <AlertDialog
        isOpen={aSupprimer != null}
        onOpenChange={o => !o && setASupprimer(null)}
        title="Supprimer cette conversation ?"
        description={`« ${aSupprimer?.titre ?? ''} » sera supprimée de cet appareil. Ce que Tawjih a retenu reste dans « Mon profil », où tu peux aussi l’effacer.`}
        actionLabel="Supprimer"
        cancelLabel="Annuler"
        onAction={() => {
          if (aSupprimer) supprimerConversation(aSupprimer.id);
          setASupprimer(null);
        }}
      />
    </>
  );
}
