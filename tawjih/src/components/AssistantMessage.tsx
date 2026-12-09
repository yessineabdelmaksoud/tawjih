import {Button} from '@astryxdesign/core/Button';
import {Icon} from '@astryxdesign/core/Icon';
import {HStack, VStack} from '@astryxdesign/core/Layout';
import {Text} from '@astryxdesign/core/Text';
import {Collapsible} from '@astryxdesign/core/Collapsible';
import {MetadataList, MetadataListItem} from '@astryxdesign/core/MetadataList';
import {useToast} from '@astryxdesign/core/Toast';
import {useClipboard} from '@astryxdesign/core/hooks';

import {filiereParCode} from '../state/catalogue';
import {libelleIntention} from '../data/affichage';
import type {Bloc, Message} from '../data/historique';
import {useTawjih} from '../state/store';
import {diplomeDuree} from '../data/modele';
import {useUi} from '../state/ui';
import {naviguer, type Route} from '../state/router';
import {useEstMobile} from './shell';
import {I} from '../ui/icons';
import {ProgramCard} from './cards/ProgramCard';
import {ScoreCard} from './cards/ScoreCard';
import {HistoricalThresholdCard} from './cards/HistoricalThresholdCard';
import {ClarificationCard} from './cards/ClarificationCard';
import {ComparisonCard} from './cards/ComparisonCard';
import {RecommendationCard} from './cards/RecommendationCard';
import {SupportCard} from './cards/SupportCard';
import {CitationCard} from './cards/CitationCard';
import {ConfirmationCard} from './cards/ConfirmationCard';

/** Affiche un bloc tel que le serveur l'a produit. */
function BlocVue({bloc, messageId}: {bloc: Bloc; messageId: string}) {
  switch (bloc.type) {
    case 'texte':
      return (
        <Text as="p" display="block" dir="auto">
          {bloc.texte}
        </Text>
      );
    case 'programme':
      return <ProgramCard code={bloc.code} />;
    case 'score':
      return <ScoreCard code={bloc.code} section={bloc.section} notes={bloc.notes} />;
    case 'seuils':
      return (
        <HistoricalThresholdCard code={bloc.code} section={bloc.section} t={bloc.t} origine={bloc.origine} />
      );
    case 'clarif':
      return <ClarificationCard messageId={messageId} bloc={bloc} />;
    case 'comparaison':
      return <ComparisonCard codes={bloc.codes} />;
    case 'recommandations':
      return (
        <VStack gap={4}>
          {(bloc.items.length ? bloc.items : bloc.codes.map(code => ({code, raisons: [], ecarts: []}))).map((it, index) => (
            <RecommendationCard key={it.code} r={it} isCompact rang={index + 1} />
          ))}
        </VStack>
      );
    case 'soutien':
      return <SupportCard />;
    case 'action':
      return (
        <HStack>
          <Button
            variant="secondary"
            label={bloc.label}
            endContent={<Icon icon={I.Suivant} size="sm" />}
            onClick={() => naviguer(bloc.route as Route)}
          />
        </HStack>
      );
    case 'citation':
      return <CitationCard bloc={bloc} />;
    case 'confirmation':
      return <ConfirmationCard messageId={messageId} bloc={bloc} />;
    default:
      // Type de bloc inconnu (serveur plus récent que le front) : on n'affiche rien.
      return null;
  }
}

function texteCopiable(m: Message): string {
  return (m.blocs ?? [])
    .map(b => {
      if (b.type === 'texte') return b.texte;
      if (b.type === 'citation') return `« ${b.extrait} » (${b.document}${b.page != null ? `, p. ${b.page}` : ''})`;
      if (b.type === 'programme') {
        const f = filiereParCode(b.code);
        return f ? `${f.code} · ${f.intitule} (${[diplomeDuree(f), f.etablissement, f.universiteFr].filter(Boolean).join(', ')})` : '';
      }
      if (b.type === 'comparaison' || b.type === 'recommandations')
        return b.codes.map(c => {
          const f = filiereParCode(c);
          return f ? `${f.code} · ${f.intitule}` : '';
        }).filter(Boolean).join(', ');
      return '';
    })
    .filter(Boolean)
    .join('\n\n');
}

/** Sous chaque réponse : copier, sources, signaler. Enregistrer et comparer sont sur les cartes. */
export function MessageActions({m}: {m: Message}) {
  const {signaler} = useTawjih();
  const {ouvrirSources} = useUi();
  const {copy, isCopied} = useClipboard();
  const toast = useToast();
  const estMobile = useEstMobile();
  const taille = estMobile ? 'md' : 'sm';
  const texte = texteCopiable(m);

  return (
    <HStack gap={0.5} wrap="wrap" vAlign="center">
      {texte ? (
        <Button
          size={taille}
          variant="ghost"
          isIconOnly
          label={isCopied ? 'Copié' : 'Copier la réponse'}
          tooltip={isCopied ? 'Copié' : 'Copier la réponse'}
          icon={<Icon icon={isCopied ? I.Ok : I.Copier} size="sm" />}
          onClick={() => copy(texte)}
        />
      ) : null}
      {m.sources?.length ? (
        <Button
          size={taille}
          variant="ghost"
          label={`Sources (${m.sources.length})`}
          icon={<Icon icon={I.Document} size="sm" />}
          onClick={() => ouvrirSources(m.sources!)}
        />
      ) : null}
      <Button
        size={taille}
        variant="ghost"
        isIconOnly
        label={m.estSignale ? 'Erreur signalée, merci' : 'Signaler une erreur'}
        tooltip={m.estSignale ? 'Erreur signalée, merci' : 'Signaler une erreur'}
        isDisabled={m.estSignale}
        icon={<Icon icon={m.estSignale ? I.Ok : I.Signaler} size="sm" />}
        onClick={() => {
          signaler(m.id);
          toast({body: 'Merci. La réponse est marquée pour vérification.'});
        }}
      />
    </HStack>
  );
}

export function DebugDetails({m}: {m: Message}) {
  if (!m.debug) return null;
  return (
    <Collapsible
      defaultIsOpen={false}
      trigger={
        <HStack gap={1} vAlign="center">
          <Icon icon={I.Debug} size="sm" color="secondary" />
          <Text type="supporting">Détails techniques</Text>
        </HStack>
      }>
      <MetadataList label={{position: 'start', width: 130}}>
        <MetadataListItem label="Intention">
          <Text type="code">{libelleIntention(m.debug.intention)}</Text>
        </MetadataListItem>
        <MetadataListItem label="Compris par">
          <Text type="code">{m.debug.source ?? 'non précisé'}</Text>
        </MetadataListItem>
        <MetadataListItem label="Règles">
          <Text type="code">{m.debug.regles.join(' · ') || 'aucune'}</Text>
        </MetadataListItem>
      </MetadataList>
    </Collapsible>
  );
}

export function AssistantMessage({m}: {m: Message}) {
  const {reglages} = useTawjih();
  return (
    <VStack gap={4} data-message-id={m.id}>
      {m.blocs?.map((b, i) => <BlocVue key={i} bloc={b} messageId={m.id} />)}
      {m.blocs?.some(b => b.type === 'clarif') ? null : <MessageActions m={m} />}
      {reglages.debug ? <DebugDetails m={m} /> : null}
    </VStack>
  );
}

/** Prochaines questions possibles, propres au contexte de la réponse. */
export function SuggestedActions({
  suggestions,
  onChoisir,
  isDisabled,
}: {
  suggestions: string[];
  onChoisir: (s: string) => void;
  isDisabled?: boolean;
}) {
  if (suggestions.length === 0) return null;
  return (
    <VStack gap={2}>
      <Text type="supporting" color="secondary">
        Tu peux aussi demander
      </Text>
      <HStack gap={2} wrap="wrap">
        {suggestions.map(s => (
          <Button
            key={s}
            size="md"
            label={s}
            isDisabled={isDisabled}
            onClick={() => onChoisir(s)}
          />
        ))}
      </HStack>
    </VStack>
  );
}
