import {useEffect, useState} from 'react';

export type Route = 'assistant' | 'recommandations' | 'explorer' | 'profil' | 'sources';

export const ROUTES: Route[] = ['assistant', 'recommandations', 'explorer', 'profil', 'sources'];

function lire(): Route {
  const h = window.location.hash.replace(/^#\/?/, '').split('/')[0];
  return (ROUTES as string[]).includes(h) ? (h as Route) : 'assistant';
}

/** Routeur minimal par hash : #/assistant, #/explorer… */
export function useRoute(): Route {
  const [route, setRoute] = useState<Route>(lire);
  useEffect(() => {
    const onHash = () => setRoute(lire());
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);
  return route;
}

export function naviguer(route: Route) {
  if (lire() !== route || !window.location.hash) window.location.hash = `/${route}`;
}
