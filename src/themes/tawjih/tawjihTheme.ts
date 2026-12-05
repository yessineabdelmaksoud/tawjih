import {defineTheme} from '@astryxdesign/core/theme';
import {themePalette} from '@astryxdesign/core/palette';
import {neutralTheme} from '@astryxdesign/theme-neutral';

/**
 * Tawjih — système de design.
 *
 * Une identité claire, chaleureuse et « éducation » :
 * - Bleu (#2563EB) = la seule couleur d'interaction (boutons, liens, sélection).
 * - Vert, ambre, rouge = des statuts qui ont un sens (au-dessus des seuils,
 *   certaines années, erreur). Jamais décoratifs, toujours doublés d'un texte
 *   ou d'une icône.
 * - Fond ardoise très clair, surfaces blanches, bordures fines.
 *
 * Contrastes vérifiés (WCAG 2.2 AA) : primaire 5,2:1 sur blanc, texte
 * secondaire 7,6:1, bordure des champs 3,5:1, ambre 5,0:1.
 *
 * Polices : Inter pour le latin et l'arabizi, IBM Plex Sans Arabic pour
 * l'arabe (chargées par tawjih.fonts.css). Échelle : texte 16 px, titres de
 * carte ≈ 20 px, titres de section ≈ 24 px, titre de page ≈ 30 px,
 * métadonnées ≈ 13 px.
 */
const POLICES =
  '"IBM Plex Sans Arabic", system-ui, -apple-system, "Segoe UI", Roboto, sans-serif';

export const tawjihTheme = defineTheme({
  name: 'tawjih',
  extends: neutralTheme,
  palette: themePalette({
    accent: '#2563EB',
    info: '#2563EB',
    success: '#15803D',
    warning: '#B45309',
    danger: '#B91C1C',
    neutral: '#64748B',
    vibrancy: 40,
    recipe: 'astryx-oklch-v2',
  }),
  typography: {
    scale: {base: 16, ratio: 1.24},
    body: {family: 'Inter Variable', fallbacks: POLICES},
    heading: {
      family: 'Inter Variable',
      fallbacks: POLICES,
      weight: 'semibold',
      weights: {1: 'semibold', 2: 'semibold', 3: 'semibold', 4: 'semibold'},
    },
  },
  tokens: {
    // Interaction
    '--color-accent': '#2563EB',
    '--color-accent-muted': '#EFF6FF',
    '--color-text-accent': '#1D4ED8',
    '--color-icon-accent': '#2563EB',
    '--color-on-accent': '#FFFFFF',
    '--color-info': '#2563EB',
    '--color-info-muted': '#EFF6FF',
    '--color-text-info': '#1D4ED8',
    '--color-border-info': '#BFDBFE',
    // Surfaces
    '--color-background-body': '#F8FAFC',
    '--color-background-surface': '#FFFFFF',
    '--color-background-card': '#FFFFFF',
    '--color-background-popover': '#FFFFFF',
    '--color-background-muted': '#F1F5F9',
    '--color-background-blue': '#EFF6FF',
    '--color-background-gray': '#F1F5F9',
    // Texte
    '--color-text-primary': '#0F172A',
    '--color-text-secondary': '#475569',
    '--color-icon-primary': '#0F172A',
    '--color-icon-secondary': '#64748B',
    // Bordures
    '--color-border': '#E2E8F0',
    '--color-border-emphasized': '#CBD5E1',
    '--color-border-control': '#7D8BA1',
    // Statuts
    '--color-success': '#15803D',
    '--color-success-muted': '#F0FDF4',
    '--color-text-success': '#15803D',
    '--color-icon-success': '#15803D',
    '--color-border-success': '#BBF7D0',
    '--color-warning': '#B45309',
    '--color-warning-muted': '#FFFBEB',
    '--color-text-warning': '#B45309',
    '--color-icon-warning': '#B45309',
    '--color-border-warning': '#FDE68A',
    '--color-error': '#B91C1C',
    '--color-error-muted': '#FEF2F2',
    '--color-text-error': '#B91C1C',
    '--color-icon-error': '#B91C1C',
    '--color-border-error': '#FECACA',
    // Rayons : cartes 16 px, boutons et champs 10 px
    '--radius-container': '16px',
    '--radius-element': '10px',
    '--radius-inner': '6px',
    '--radius-chat': '18px',
    '--radius-page': '20px',
    // Densité : contrôles plus hauts, texte plus lisible
    '--size-element-sm': '32px',
    '--size-element-md': '40px',
    '--size-element-lg': '44px',
    '--text-label-size': '0.875rem',
    '--text-supporting-size': '0.875rem',
    '--text-supporting-leading': '1.5',
    '--text-body-leading': '1.6',
    '--text-heading-2-size': '1.5rem',
    '--font-size-xs': '0.75rem',
  },
  adaptations: {
    rules: [
      {
        // Écrans tactiles : cibles de 44 px minimum
        when: {pointer: 'coarse'},
        value: {
          tokens: {
            '--size-element-sm': '40px',
            '--size-element-md': '44px',
            '--size-element-lg': '48px',
          },
        },
      },
    ],
  },
  components: {
    button: {
      'variant:primary': {':hover': {backgroundColor: '#1D4ED8'}},
      'size:md': {paddingInline: 'var(--spacing-4)'},
    },
    // Badges doux : fond pâle + bordure fine, jamais un aplat qui crie.
    badge: {
      base: {height: 'auto', minHeight: 'var(--spacing-6)'},
      'variant:success': {
        backgroundColor: 'var(--color-success-muted)',
        color: 'var(--color-text-success)',
        boxShadow: 'inset 0 0 0 1px var(--color-border-success)',
      },
      'variant:warning': {
        backgroundColor: 'var(--color-warning-muted)',
        color: 'var(--color-text-warning)',
        boxShadow: 'inset 0 0 0 1px var(--color-border-warning)',
      },
      'variant:info': {
        backgroundColor: 'var(--color-info-muted)',
        color: 'var(--color-text-info)',
        boxShadow: 'inset 0 0 0 1px var(--color-border-info)',
      },
    },
    'toggle-button': {
      base: {boxShadow: 'inset 0 0 0 1px var(--color-border-emphasized)'},
      'is-pressed:true': {backgroundColor: 'var(--color-accent-muted)', color: 'var(--color-text-accent)'},
    },
  },
});
