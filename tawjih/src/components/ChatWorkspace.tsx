import {useEffect, useState} from 'react';
import {
  ChatComposer,
  ChatComposerInput,
  ChatLayout,
  ChatMessage,
  ChatMessageBubble,
  ChatMessageList,
  ChatMessageMetadata,
  ChatSystemMessage,
} from '@astryxdesign/core/Chat';
import {ClickableCard} from '@astryxdesign/core/ClickableCard';
import {Grid} from '@astryxdesign/core/Grid';
import {Icon} from '@astryxdesign/core/Icon';
import {Link} from '@astryxdesign/core/Link';
import {HStack, VStack} from '@astryxdesign/core/Layout';
import {Heading, Text} from '@astryxdesign/core/Text';
import {Timestamp} from '@astryxdesign/core/Timestamp';

import {dateCourte} from '../data/historique';
import {ACTIONS_ACCUEIL} from '../data/affichage';
import {completion, useTawjih} from '../state/store';
import {naviguer} from '../state/router';
import {I} from '../ui/icons';
import {AssistantMessage, SuggestedActions} from './AssistantMessage';
import {LoadingState} from './etats';
import {useEstMobile} from './shell';
import {api} from '../services/api';
import {VoiceInput} from './VoiceInput';

// Astryx empile la zone de texte et le bouton d'envoi. On les met sur une
// seule ligne, texte centré verticalement à côté du bouton.
const COMPOSER_CSS = `
.astryx-chat-composer > div:has(> div > .astryx-chat-composer-input) {
  flex-direction: row;
  align-items: center;
  column-gap: var(--spacing-2);
  padding-block: var(--spacing-2);
}
.astryx-chat-composer > div > div:has(> .astryx-chat-composer-input) {
  flex: 1;
  min-width: 0;
}
.astryx-chat-composer > div:has(> div > .astryx-chat-composer-input) > div:last-child {
  margin: 0;
  padding: 0;
}
`;

const ICONES = {
  reco: I.Recommandations,
  score: I.Calcul,
  explorer: I.Explorer,
  decouverte: I.Idee,
} as const;

function Accueil({onChoisir}: {onChoisir: (message: string) => void}) {
  // Le prénom reste dans ce navigateur : il sert seulement à saluer.
  const {profil, prenom} = useTawjih();
  const comp = completion(profil);
  const estMobile = useEstMobile();
  return (
    <VStack
      gap={estMobile ? 6 : 8}
      paddingBlockStart={estMobile ? 4 : 10}
      paddingBlockEnd={6}
      paddingInline={estMobile ? 0 : 2}>
      <VStack gap={2}>
        <Heading level={1}>
          Aaslema{prenom ? ` ${prenom}` : ''}! 👋 Nlawjou 3la el orientation elli tnesbek.
        </Heading>
        <Text size={estMobile ? 'base' : 'lg'} color="secondary">
          On part de ta section et de ce que tu aimes, on précise les parcours et les villes,
          puis on compare les établissements et tes scores. Réponds en darja, français ou arabe,
          à l’écrit ou au micro.
        </Text>
      </VStack>
      <Grid columns={{minWidth: 260}} gap={estMobile ? 2 : 3}>
        {ACTIONS_ACCUEIL.map(a => (
          <ClickableCard key={a.titre} label={a.titre} padding={4} onClick={() => onChoisir(a.message)}>
            {estMobile ? (
              <HStack gap={3} vAlign="start">
                <Icon icon={ICONES[a.icone]} size="md" color="accent" />
                <VStack gap={0.5}>
                  <Text weight="semibold">{a.titre}</Text>
                  <Text type="supporting" color="secondary">
                    {a.description}
                  </Text>
                </VStack>
              </HStack>
            ) : (
              <VStack gap={2}>
                <Icon icon={ICONES[a.icone]} size="md" color="accent" />
                <Text weight="semibold" size="lg">
                  {a.titre}
                </Text>
                <Text color="secondary">{a.description}</Text>
              </VStack>
            )}
          </ClickableCard>
        ))}
      </Grid>
      {comp.faites < comp.total ? (
        <HStack gap={2} vAlign="start">
          <Icon icon={I.Info} size="sm" color="secondary" />
          <Text color="secondary">
            Pas besoin de formulaire : je te demande ce qu’il faut au fil de la discussion. Tu
            peux aussi{' '}
            <Link onClick={() => naviguer('profil')}>compléter ton profil</Link> (
            {comp.faites} sur {comp.total}).
          </Text>
        </HStack>
      ) : null}
    </VStack>
  );
}

/** Dit toujours si les messages partent vers un LLM externe (démo) ou non (réponses déterministes). */
function ModeLlm() {
  const [llm, setLlm] = useState<boolean | null>(null);
  useEffect(() => {
    api.sante().then(s => setLlm(s.llm_dans_api && s.llm_disponible)).catch(() => setLlm(null));
  }, []);
  if (llm == null) return null;
  return (
    <Text type="supporting" color="secondary">
      {llm
        ? 'LLM externe activé (démonstration, profils fictifs) : les nombres de l’élève ne lui sont jamais envoyés.'
        : 'Réponses déterministes ; le modèle de langage externe est inactif.'}
    </Text>
  );
}

export function ChatWorkspace() {
  const {active, enCours, envoyer} = useTawjih();
  const [brouillon, setBrouillon] = useState('');
  const [audioOccupe, setAudioOccupe] = useState(false);
  const messages = active?.messages ?? [];
  const estOccupe = enCours != null;
  const enCoursIci = enCours != null && active != null && enCours.conversationId === active.id;
  const dernier = messages[messages.length - 1];

  // Défilement : vers le bas pendant l'attente ; au début de la réponse
  // quand elle est plus haute que l'écran, pour la lire depuis le haut.
  const nb = messages.length;
  const dernierId = dernier?.id;
  const dernierRole = dernier?.role;
  useEffect(() => {
    const zone = document.querySelector<HTMLElement>('.astryx-chat-layout');
    if (!zone) return;
    // Écran d'accueil : on le lit depuis le haut (ChatLayout colle en bas).
    if (nb === 0 && !enCoursIci) {
      const id = window.requestAnimationFrame(() => zone.scrollTo({top: 0}));
      return () => window.cancelAnimationFrame(id);
    }
    const behavior: ScrollBehavior = window.matchMedia('(prefers-reduced-motion: reduce)').matches
      ? 'auto'
      : 'smooth';
    const id = window.requestAnimationFrame(() => {
      const bas = zone.scrollHeight;
      const el =
        dernierRole === 'assistant' && !enCoursIci
          ? zone.querySelector<HTMLElement>(`[data-message-id="${dernierId}"]`)
          : null;
      if (el && el.offsetHeight > zone.clientHeight * 0.6) {
        const top = el.getBoundingClientRect().top - zone.getBoundingClientRect().top + zone.scrollTop;
        zone.scrollTo({top: top - 24, behavior});
      } else {
        zone.scrollTo({top: bas, behavior});
      }
    });
    return () => window.cancelAnimationFrame(id);
  }, [nb, dernierId, dernierRole, enCoursIci]);

  const envoyerTexte = (texte: string) => {
    if (estOccupe || audioOccupe || !texte.trim()) return;
    envoyer(texte, {nouvelle: active == null});
    setBrouillon('');
  };

  return (
    <>
      <style>{COMPOSER_CSS}</style>
      <ChatLayout
        density="spacious"
        style={{flex: 1, minHeight: 0}}
        composer={
          <VStack gap={1} style={{backgroundColor: 'var(--color-background-body)'}}>
            <ChatComposer
              value={brouillon}
              onChange={setBrouillon}
              onSubmit={envoyerTexte}
              isDisabled={estOccupe || audioOccupe}
              placeholder="Ekteb sou2alek…"
              input={<ChatComposerInput maxRows={6} />}
            />
            <VoiceInput isDisabled={estOccupe} onBusyChange={setAudioOccupe}
              onTexte={texte => setBrouillon(ancien => [ancien.trimEnd(), texte].filter(Boolean).join(' '))} />
            <ModeLlm />
          </VStack>
        }>
        {messages.length === 0 && !enCoursIci ? (
          <Accueil onChoisir={envoyerTexte} />
        ) : (
          <ChatMessageList isStreaming={enCoursIci}>
            {messages[0] ? (
              <ChatSystemMessage variant="divider">{dateCourte(messages[0].at)}</ChatSystemMessage>
            ) : null}
            {messages.map(m =>
              m.role === 'user' ? (
                <ChatMessage key={m.id} sender="user">
                  <ChatMessageBubble
                    metadata={
                      <ChatMessageMetadata timestamp={<Timestamp value={m.at} format="time" />} />
                    }>
                    <Text dir="auto">{m.texte}</Text>
                  </ChatMessageBubble>
                </ChatMessage>
              ) : (
                // Pas d'avatar : les réponses, les suggestions et le séparateur
                // de date partagent le même bord gauche.
                <ChatMessage key={m.id} sender="assistant">
                  <AssistantMessage m={m} />
                </ChatMessage>
              ),
            )}
            {enCoursIci ? (
              <ChatMessage sender="assistant">
                <LoadingState label={enCours.etape ?? 'Je réfléchis…'} />
              </ChatMessage>
            ) : dernier?.role === 'assistant' && dernier.suggestions?.length ? (
              <ChatMessage sender="assistant">
                <SuggestedActions
                  suggestions={dernier.suggestions}
                  onChoisir={envoyerTexte}
                  isDisabled={estOccupe}
                />
              </ChatMessage>
            ) : null}
          </ChatMessageList>
        )}
      </ChatLayout>
    </>
  );
}
