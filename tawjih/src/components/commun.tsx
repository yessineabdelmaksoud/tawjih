/** Petites pièces partagées par les cartes et les pages. */
import {Badge} from '@astryxdesign/core/Badge';
import {Button} from '@astryxdesign/core/Button';
import {Icon} from '@astryxdesign/core/Icon';
import {HStack} from '@astryxdesign/core/Layout';
import {Heading, Text} from '@astryxdesign/core/Text';
import {Link} from '@astryxdesign/core/Link';
import {useToast} from '@astryxdesign/core/Toast';

import type {RefSource} from '../data/modele';
import {filiereParCode} from '../state/catalogue';
import {POSITION_LABEL, type Position} from '../data/affichage';
import {MAX_COMPARAISON, useTawjih} from '../state/store';
import {useUi} from '../state/ui';
import {I} from '../ui/icons';

/** Position face aux seuils : toujours une icône ET un texte, jamais la couleur seule. */
export function BadgePosition({position, label}: {position: Position; label?: string}) {
  const conf = {
    'au-dessus': {variant: 'success', icone: I.AuDessus},
    'certaines-annees': {variant: 'warning', icone: I.Attention},
    'en-dessous': {variant: 'neutral', icone: I.EnDessous},
  } as const;
  const c = conf[position];
  return (
    <Badge
      variant={c.variant}
      icon={<Icon icon={c.icone} size="sm" />}
      label={label ?? POSITION_LABEL[position]}
    />
  );
}

export function BoutonSource({refs, label = 'Voir la source'}: {refs: RefSource[]; label?: string}) {
  const {ouvrirSources} = useUi();
  return (
    <Button
      variant="ghost"
      size="sm"
      label={label}
      icon={<Icon icon={I.Document} size="sm" />}
      onClick={() => ouvrirSources(refs)}
    />
  );
}

/**
 * Enregistrer et comparer : les mêmes actions partout. Les détails s'ouvrent
 * depuis le titre de la carte, la source depuis la vue détail.
 */
export function ActionsProgramme({code}: {code: string}) {
  const {enregistres, comparaison, basculerEnregistre, basculerComparaison} = useTawjih();
  const {ouvrirComparaison} = useUi();
  const toast = useToast();
  const f = filiereParCode(code);
  if (!f) return null;
  const estEnregistre = enregistres.includes(code);
  const estCompare = comparaison.includes(code);
  return (
    <HStack gap={2} wrap="wrap">
      <Button
        variant="secondary"
        label={estEnregistre ? 'Enregistrée' : 'Enregistrer'}
        aria-pressed={estEnregistre}
        icon={<Icon icon={estEnregistre ? I.Enregistre : I.Enregistrer} color={estEnregistre ? 'accent' : undefined} />}
        onClick={() => {
          const ajoute = basculerEnregistre(code);
          toast({
            body: ajoute
              ? `Filière ${f.code} ajoutée à ta liste.`
              : `Filière ${f.code} retirée de ta liste.`,
          });
        }}
      />
      <Button
        variant="ghost"
        label={estCompare ? 'Dans la comparaison' : 'Comparer'}
        aria-pressed={estCompare}
        icon={<Icon icon={estCompare ? I.Ok : I.Comparer} color={estCompare ? 'accent' : undefined} />}
        onClick={() => {
          const r = basculerComparaison(code);
          if (r === 'plein') {
            toast({
              body: `Tu compares déjà ${MAX_COMPARAISON} filières. Retire-en une pour ajouter la filière ${f.code}.`,
              type: 'error',
            });
          } else if (r === 'ajoute') {
            toast({
              body: `Filière ${f.code} ajoutée à la comparaison.`,
              endContent: (
                <Button size="sm" variant="ghost" label="Comparer" onClick={ouvrirComparaison} />
              ),
            });
          }
        }}
      />
    </HStack>
  );
}

/** Titre de carte cliquable : ouvre le tiroir de détails de la filière. */
export function TitreProgramme({code, nom}: {code: string; nom: string}) {
  const {ouvrirProgramme} = useUi();
  return (
    <Heading level={3}>
      <Link
        type="inherit"
        color="inherit"
        tooltip="Voir les détails"
        onClick={() => ouvrirProgramme(code)}>
        <Text type="inherit" dir="auto">
          {nom}
        </Text>
      </Link>
    </Heading>
  );
}

