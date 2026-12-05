import '@astryxdesign/core/reset.css';
import '@astryxdesign/core/astryx.css';

import {StrictMode} from 'react';
import {createRoot} from 'react-dom/client';
import {Theme} from '@astryxdesign/core/theme';
import {InternationalizationProvider} from '@astryxdesign/core/i18n';
import frFR from '@astryxdesign/core/locales/fr-FR.generated.js';

import {themes, defaultThemeSlug} from './astryx-themes';
import App from './App';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <InternationalizationProvider locale="fr-FR" messages={{'fr-FR': frFR}}>
      <Theme theme={themes[defaultThemeSlug]} mode="light">
        <App />
      </Theme>
    </InternationalizationProvider>
  </StrictMode>,
);
