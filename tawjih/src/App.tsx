// Tawjih — assistant d'orientation après le bac, en darja.
// Cadre : navigation à gauche (pliable), espace de travail au centre,
// navigation en bas sur mobile. Filières et scores : tawjih-api (guide officiel 2026) ;
// profil et conversations : gardés sur l'appareil.

import {useEffect, type ReactNode} from 'react';

import {AppShell} from '@astryxdesign/core/AppShell';
import {StackItem, VStack} from '@astryxdesign/core/Layout';

import {TawjihProvider} from './state/store';
import {UiProvider} from './state/ui';
import {useRoute} from './state/router';
import {NavigationSidebar} from './components/NavigationSidebar';
import {BottomNav, useEstMobile} from './components/shell';
import {Overlays} from './components/overlays';
import {ErrorBoundary, ErrorState, LoadingState} from './components/etats';
import {chargerCatalogue, useCatalogue} from './state/catalogue';
import {AssistantPage} from './pages/AssistantPage';
import {RecommendationsPage} from './pages/RecommendationsPage';
import {ExplorerPage} from './pages/ExplorerPage';
import {ProfilePage} from './pages/ProfilePage';
import {SourcesPage} from './pages/SourcesPage';

function Cadre() {
  const route = useRoute();
  const estMobile = useEstMobile();
  const page = {
    assistant: <AssistantPage />,
    recommandations: <RecommendationsPage />,
    explorer: <ExplorerPage />,
    profil: <ProfilePage />,
    sources: <SourcesPage />,
  }[route];

  return (
    <AppShell
      contentPadding={0}
      variant="wash"
      sideNav={<NavigationSidebar route={route} />}>
      <VStack height="100%">
        <StackItem size="fill">
          <ErrorBoundary key={route}>{page}</ErrorBoundary>
        </StackItem>
        {estMobile ? <BottomNav route={route} /> : null}
      </VStack>
      <Overlays />
    </AppShell>
  );
}

/** Les pages lisent le catalogue de façon synchrone : on attend qu'il soit chargé. */
function AttenteCatalogue({children}: {children: ReactNode}) {
  const c = useCatalogue();
  useEffect(() => {
    void chargerCatalogue();
  }, []);
  if (c.etat === 'pret') return <>{children}</>;
  return (
    <VStack height="100vh" hAlign="center" vAlign="center" padding={6}>
      {c.etat === 'erreur' ? (
        <ErrorState
          title="Le guide officiel n’a pas pu être chargé"
          description={`${c.erreur ?? ''} Si tu lances Tawjih en local, démarre aussi le serveur tawjih-api (port 8000).`}
          retryLabel="Réessayer"
          onRetry={() => void chargerCatalogue()}
        />
      ) : (
        <LoadingState label="Je charge le guide d’orientation 2026…" />
      )}
    </VStack>
  );
}

export default function App() {
  return (
    <AttenteCatalogue>
      <TawjihProvider>
      <UiProvider>
        <Cadre />
      </UiProvider>
      </TawjihProvider>
    </AttenteCatalogue>
  );
}
