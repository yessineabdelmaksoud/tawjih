/**
 * Tiroirs et fenêtres : sources, détail d'une filière, comparaison, aide,
 * réglages. Montés une seule fois, pilotés par useUi().
 */
import {useState} from 'react';
import {Drawer} from '@astryxdesign/core/Drawer';
import {Dialog, DialogHeader} from '@astryxdesign/core/Dialog';
import {AlertDialog} from '@astryxdesign/core/AlertDialog';
import {Heading, Text} from '@astryxdesign/core/Text';
import {HStack, VStack} from '@astryxdesign/core/Layout';
import {Button} from '@astryxdesign/core/Button';
import {Icon} from '@astryxdesign/core/Icon';
import {Badge} from '@astryxdesign/core/Badge';
import {Card} from '@astryxdesign/core/Card';
import {Token} from '@astryxdesign/core/Token';
import {Switch} from '@astryxdesign/core/Switch';
import {Divider} from '@astryxdesign/core/Divider';
import {Collapsible} from '@astryxdesign/core/Collapsible';
import {Blockquote} from '@astryxdesign/core/Blockquote';
import {MetadataList, MetadataListItem} from '@astryxdesign/core/MetadataList';

import {DOCUMENTS, SECTION_LABEL, type RefSource} from '../data/modele';
import {filiereParCode, manquantesFg, libelleMatiere} from '../state/catalogue';
import {notesRenseignees} from '../services/api';
import {useTawjih} from '../state/store';
import {useUi} from '../state/ui';
import {naviguer} from '../state/router';
import {I} from '../ui/icons';
import {ProgramCard} from './cards/ProgramCard';
import {ScoreCard} from './cards/ScoreCard';
import {ComparisonCard} from './cards/ComparisonCard';
import {SupportCard} from './cards/SupportCard';
import {EmptyState} from './etats';

const MOBILE = {isFullWidthOnMobile: true};

export function SourceDrawer() {
  const {sources, fermer} = useUi();
  const refs: RefSource[] = sources ?? [];
  return (
    <Drawer
      isOpen={sources != null}
      onOpenChange={o => !o && fermer('sources')}
      label="Sources"
      width={440}
      padding={5}
      experimental={MOBILE}>
      <VStack gap={4}>
        <HStack hAlign="between" vAlign="center">
          <Heading level={2}>Sources</Heading>
          <Button
            variant="ghost"
            isIconOnly
            label="Fermer les sources"
            icon={<Icon icon={I.Fermer} />}
            onClick={() => fermer('sources')}
          />
        </HStack>
        <Text color="secondary">
          D’où viennent les informations de cette réponse : les documents officiels publiés
          sur orientation.tn.
        </Text>
        {refs.map((r, i) => {
          const doc = DOCUMENTS[r.docId];
          if (!doc) return null;
          return (
            <Card key={`${r.docId}-${r.page ?? ''}-${i}`} padding={4}>
              <VStack gap={3}>
                <VStack gap={1}>
                  <HStack gap={2} vAlign="center" wrap="wrap">
                    <Icon icon={I.Document} size="sm" color="secondary" />
                    <Text weight="semibold">{doc.titre}</Text>
                    {doc.estFictif ? <Badge variant="warning" label="Fictif" /> : null}
                  </HStack>
                  <Text type="supporting" color="secondary">
                    {doc.annee}
                    {r.page != null ? ` · page ${r.page}` : ''}
                  </Text>
                </VStack>
                {r.extrait ? (
                  <Blockquote>
                    <Text dir="auto">{r.extrait}</Text>
                  </Blockquote>
                ) : null}
                <HStack gap={2} wrap="wrap">
                  {doc.url ? (
                    <Button
                      size="sm"
                      label={r.page != null ? `Ouvrir le PDF à la page ${r.page}` : 'Ouvrir le PDF'}
                      icon={<Icon icon={I.Suivant} size="sm" />}
                      onClick={() =>
                        window.open(
                          r.page != null ? `${doc.url}#page=${r.page}` : doc.url!,
                          '_blank',
                          'noopener,noreferrer',
                        )
                      }
                    />
                  ) : null}
                  <Button
                    size="sm"
                    variant="ghost"
                    label="Toutes les sources"
                    onClick={() => {
                      fermer('sources');
                      naviguer('sources');
                    }}
                  />
                </HStack>
                <Collapsible
                  defaultIsOpen={false}
                  trigger={<Text type="supporting">Détails avancés</Text>}>
                  <MetadataList label={{position: 'start', width: 120}}>
                    <MetadataListItem label="Identifiant">
                      <Text type="code">{doc.id}</Text>
                    </MetadataListItem>
                    <MetadataListItem label="Éditeur">
                      <Text>{doc.editeur}</Text>
                    </MetadataListItem>
                    <MetadataListItem label="Lien officiel">
                      <Text wordBreak="break-all">{doc.url ?? 'Aucun'}</Text>
                    </MetadataListItem>
                  </MetadataList>
                </Collapsible>
              </VStack>
            </Card>
          );
        })}
      </VStack>
    </Drawer>
  );
}

export function ProgramDrawer() {
  const {programme, fermer} = useUi();
  const {profil, envoyer} = useTawjih();
  const f = filiereParCode(programme);
  const eligible = f != null && profil.section != null && f.sections.includes(profil.section);
  const manquantes = profil.section ? manquantesFg(profil.section, profil.notes) : [];
  const calculable = eligible && manquantes.length === 0;
  return (
    <Drawer
      isOpen={f != null}
      onOpenChange={o => !o && fermer('programme')}
      label={f ? `Détails de la filière ${f.code}` : 'Détails'}
      width={520}
      padding={5}
      experimental={MOBILE}>
      {f ? (
        <VStack gap={4}>
          <HStack hAlign="between" vAlign="center">
            <Text type="label" color="secondary">
              Détails de la filière
            </Text>
            <Button
              variant="ghost"
              isIconOnly
              label="Fermer les détails"
              icon={<Icon icon={I.Fermer} />}
              onClick={() => fermer('programme')}
            />
          </HStack>
          <ProgramCard code={f.code} isDetail />
          {calculable ? (
            <ScoreCard code={f.code} section={profil.section!} notes={notesRenseignees(profil.notes)} />
          ) : (
            <Card variant="muted" padding={4}>
              <VStack gap={3}>
                <Text color="secondary">
                  {profil.section == null
                    ? 'Indique ta section et tes notes dans « Mon profil » pour voir ton score et la comparaison avec les années passées.'
                    : !eligible
                      ? `D’après le guide 2026, cette filière n’est pas ouverte à la section ${SECTION_LABEL[profil.section]} : pas de score à calculer.`
                      : `Pour calculer ton score, il manque : ${manquantes.map(libelleMatiere).join(', ')}.`}
                </Text>
                {profil.section == null || eligible ? (
                  <HStack>
                    <Button
                      size="sm"
                      label="Compléter mon profil"
                      onClick={() => {
                        fermer('programme');
                        naviguer('profil');
                      }}
                    />
                  </HStack>
                ) : null}
              </VStack>
            </Card>
          )}
          <Button
            variant="primary"
            label="Demander à Tawjih"
            icon={<Icon icon={I.Assistant} />}
            onClick={() => {
              fermer('programme');
              naviguer('assistant');
              envoyer(`Chnowa ${f.code} ?`, {nouvelle: true});
            }}
          />
        </VStack>
      ) : null}
    </Drawer>
  );
}

export function CompareDrawer() {
  const {estComparaisonOuverte, fermer} = useUi();
  const {comparaison, basculerComparaison, viderComparaison} = useTawjih();
  return (
    <Drawer
      isOpen={estComparaisonOuverte}
      onOpenChange={o => !o && fermer('comparaison')}
      label="Comparaison"
      width={720}
      padding={5}
      experimental={MOBILE}>
      <VStack gap={4}>
        <HStack hAlign="between" vAlign="center">
          <Heading level={2}>Comparaison</Heading>
          <Button
            variant="ghost"
            isIconOnly
            label="Fermer la comparaison"
            icon={<Icon icon={I.Fermer} />}
            onClick={() => fermer('comparaison')}
          />
        </HStack>
        <HStack gap={2} wrap="wrap" vAlign="center">
          {comparaison.map(c => (
            <Token
              key={c}
              label={c}
              onRemove={() => basculerComparaison(c)}
            />
          ))}
          {comparaison.length > 0 ? (
            <Button size="sm" variant="ghost" label="Tout retirer" onClick={viderComparaison} />
          ) : null}
        </HStack>
        {comparaison.length >= 2 ? (
          <ComparisonCard codes={comparaison} hasSource />
        ) : (
          <EmptyState
            icon={I.Comparer}
            title="Ajoute au moins 2 filières"
            description="Utilise le bouton « Comparer » sur une carte de filière, jusqu’à 3 filières."
            isCompact
          />
        )}
      </VStack>
    </Drawer>
  );
}

export function HelpDialog() {
  const {estAideOuverte, fermer} = useUi();
  return (
    <Dialog isOpen={estAideOuverte} onOpenChange={o => !o && fermer('aide')} width={520}>
      <DialogHeader title="Besoin d’aide ?" onOpenChange={() => fermer('aide')} />
      <VStack gap={4} padding={5}>
        <Text>
          Choisir une orientation, ça peut être stressant, et c’est normal. Prends ton temps :
          tu peux poser tes questions une par une, revenir plus tard, et changer d’avis.
        </Text>
        <SupportCard />
        <Divider />
        <VStack gap={2}>
          <Text weight="semibold">Comment utiliser Tawjih</Text>
          <Text>Écris comme tu parles : darja, français ou arabe.</Text>
          <Text>Si un nombre n’est pas clair, Tawjih te demandera ce qu’il veut dire.</Text>
          <Text>Les scores viennent d’un calcul, pas d’une estimation de l’IA.</Text>
        </VStack>
      </VStack>
    </Dialog>
  );
}

export function SettingsDialog() {
  const {estReglagesOuverts, fermer} = useUi();
  const {reglages, setReglages, reinitialiser} = useTawjih();
  const [estConfirmation, setConfirmation] = useState(false);
  return (
    <>
      <Dialog
        isOpen={estReglagesOuverts}
        onOpenChange={o => !o && fermer('reglages')}
        width={520}>
        <DialogHeader title="Réglages" onOpenChange={() => fermer('reglages')} />
        <VStack gap={5} padding={5}>
          <VStack gap={2}>
            <HStack gap={2} vAlign="center">
              <Icon icon={I.Stockage} color="secondary" />
              <Text weight="semibold">Où sont tes données</Text>
            </HStack>
            <Text>
              Ton profil et ce que Tawjih a retenu de tes conversations sont gardés par le
              serveur de Tawjih, sous un identifiant aléatoire ; tu peux tout voir, corriger ou
              effacer dans « Mon profil ». Ce navigateur garde seulement cet identifiant,
              l’affichage de tes conversations, ta liste et tes réglages. Ton prénom n’est
              jamais envoyé.
            </Text>
          </VStack>
          <Switch
            label="Mode développeur"
            description="Affiche sous chaque réponse ce que le serveur a compris (intention, étage de compréhension, règles). Désactivé par défaut."
            value={reglages.debug}
            onChange={v => setReglages({...reglages, debug: v})}
          />
          <Divider />
          <VStack gap={2}>
            <Text weight="semibold">Effacer mes données</Text>
            <Text color="secondary">
              Efface ton profil et la mémoire sur le serveur de Tawjih, puis l’historique, la liste et les réglages de cet appareil.
            </Text>
            <HStack>
              <Button
                variant="destructive"
                label="Tout effacer"
                icon={<Icon icon={I.Supprimer} />}
                onClick={() => setConfirmation(true)}
              />
            </HStack>
          </VStack>
        </VStack>
      </Dialog>
      <AlertDialog
        isOpen={estConfirmation}
        onOpenChange={setConfirmation}
        title="Tout effacer ?"
        description="Ton profil et la mémoire seront effacés du serveur de Tawjih ; tes conversations, ta liste et tes réglages seront supprimés de cet appareil. Cette action est définitive."
        actionLabel="Tout effacer"
        cancelLabel="Annuler"
        onAction={() => {
          reinitialiser();
          setConfirmation(false);
          fermer('reglages');
        }}
      />
    </>
  );
}

export function Overlays() {
  return (
    <>
      <SourceDrawer />
      <ProgramDrawer />
      <CompareDrawer />
      <HelpDialog />
      <SettingsDialog />
    </>
  );
}
