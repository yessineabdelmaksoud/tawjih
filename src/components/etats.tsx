/** États communs : chargement, vide, erreur. */
import {Component, useEffect, type ReactNode} from 'react';
import {EmptyState as AstryxEmpty} from '@astryxdesign/core/EmptyState';
import {Button} from '@astryxdesign/core/Button';
import {Icon} from '@astryxdesign/core/Icon';
import {HStack} from '@astryxdesign/core/Layout';
import {Spinner} from '@astryxdesign/core/Spinner';
import {Text} from '@astryxdesign/core/Text';
import {useAnnounce} from '@astryxdesign/core/hooks';

import {I} from '../ui/icons';

/** Étape en cours (« Je calcule ton score… »), annoncée aux lecteurs d'écran. */
export function LoadingState({label}: {label: string}) {
  const annoncer = useAnnounce();
  useEffect(() => {
    annoncer(label, 'polite');
  }, [label, annoncer]);
  return (
    <HStack gap={2} vAlign="center" paddingBlock={2}>
      <Spinner size="sm" aria-label={label} />
      <Text color="secondary">{label}</Text>
    </HStack>
  );
}

export function EmptyState(props: {
  title: string;
  description?: string;
  icon?: Parameters<typeof Icon>[0]['icon'];
  actions?: ReactNode;
  isCompact?: boolean;
}) {
  return (
    <AstryxEmpty
      title={props.title}
      description={props.description}
      icon={props.icon ? <Icon icon={props.icon} size="lg" color="secondary" /> : undefined}
      actions={props.actions}
      isCompact={props.isCompact}
    />
  );
}

export function ErrorState({
  onRetry,
  title = 'Oups, quelque chose s’est mal passé',
  description = 'Tes données sont toujours enregistrées sur cet appareil. Recharge la page pour réessayer.',
  retryLabel = 'Recharger',
}: {
  onRetry?: () => void;
  title?: string;
  description?: string;
  retryLabel?: string;
}) {
  return (
    <AstryxEmpty
      title={title}
      description={description}
      icon={<Icon icon={I.Attention} size="lg" color="secondary" />}
      actions={
        <Button
          variant="primary"
          label={retryLabel}
          onClick={onRetry ?? (() => window.location.reload())}
        />
      }
    />
  );
}

/** Attrape une erreur d'affichage et montre ErrorState au lieu d'une page blanche. */
export class ErrorBoundary extends Component<{children: ReactNode}, {hasError: boolean}> {
  state = {hasError: false};
  static getDerivedStateFromError() {
    return {hasError: true};
  }
  render() {
    return this.state.hasError ? <ErrorState /> : this.props.children;
  }
}
