import type {ReactNode} from 'react';
import {Button} from '@astryxdesign/core/Button';
import {Icon} from '@astryxdesign/core/Icon';
import {HStack, VStack} from '@astryxdesign/core/Layout';
import {Heading, Text} from '@astryxdesign/core/Text';
import {ProgressBar} from '@astryxdesign/core/ProgressBar';
import {Divider} from '@astryxdesign/core/Divider';
import {Link} from '@astryxdesign/core/Link';
import {MetadataList, MetadataListItem} from '@astryxdesign/core/MetadataList';

import {DOCUMENTS, SECTION_LABEL, type RefSource} from '../data/modele';
import {nombreFr} from '../data/affichage';
import {filiereParCode} from '../state/catalogue';
import {useScores} from '../state/scores';
import {Intitule, TexteArabe} from './filiere';
import {completion, programmeCourant, useTawjih} from '../state/store';
import {useUi} from '../state/ui';
import {naviguer} from '../state/router';
import {I} from '../ui/icons';
import {BadgePosition} from './commun';

/** Ce que Tawjih sait en ce moment : profil, filière en discussion, liste, sources. */
export function ContextPanel({onFermer}: {onFermer?: () => void}) {
  const {profil, active, enregistres} = useTawjih();
  const {ouvrirProgramme, ouvrirSources} = useUi();
  const comp = completion(profil);
  const f = programmeCourant(active);
  const scores = useScores();
  const resultat = f && scores.section === profil.section ? scores.parCode.get(f.code) ?? null : null;

  const sources: RefSource[] = [];
  for (const m of active?.messages ?? []) {
    for (const s of m.sources ?? []) {
      if (!sources.some(x => x.docId === s.docId && x.page === s.page && x.extrait === s.extrait)) sources.push(s);
    }
  }

  return (
    <VStack gap={6} padding={5}>
      <HStack hAlign="between" vAlign="center">
        <Heading level={4}>Contexte</Heading>
        {onFermer ? (
          <Button
            variant="ghost"
            size="sm"
            isIconOnly
            label="Masquer le contexte"
            tooltip="Masquer le contexte"
            icon={<Icon icon={I.Fermer} />}
            onClick={onFermer}
          />
        ) : null}
      </HStack>

      <Section titre="Ton profil">
        <MetadataList label={{position: 'start', width: 80}}>
          <MetadataListItem label="Section">
            <Text>{profil.section ? SECTION_LABEL[profil.section] : 'Pas encore indiquée'}</Text>
          </MetadataListItem>
          <MetadataListItem label="FG">
            <Text hasTabularNumbers>
              {scores.etat === 'pret' && scores.fg != null
                ? nombreFr(scores.fg)
                : scores.etat === 'chargement'
                  ? 'Calcul…'
                  : 'Notes à compléter'}
            </Text>
          </MetadataListItem>
        </MetadataList>
        <ProgressBar
          label={`Profil complété : ${comp.faites} sur ${comp.total}`}
          value={comp.faites}
          max={comp.total}
        />
        <Lien label="Modifier mon profil" onClick={() => naviguer('profil')} />
      </Section>

      <Divider />

      <Section titre="Filière en discussion">
        {f ? (
          <>
            <VStack gap={0.5}>
              <Text type="supporting" color="secondary" hasTabularNumbers>
                {f.code} · {f.universiteFr}
              </Text>
              <Intitule f={f} weight="semibold" />
              <TexteArabe color="secondary" size="sm">
                {f.etablissement}
              </TexteArabe>
            </VStack>
            {resultat?.t != null ? (
              <VStack gap={1.5}>
                <Text>
                  Score T : <Text weight="semibold" hasTabularNumbers>{nombreFr(resultat.t)}</Text>
                </Text>
                {resultat.position ? (
                  <HStack>
                    <BadgePosition position={resultat.position} />
                  </HStack>
                ) : null}
              </VStack>
            ) : null}
            <Lien label="Voir les détails" onClick={() => ouvrirProgramme(f.code)} />
          </>
        ) : (
          <Text color="secondary">Aucune pour l’instant. Pose une question sur une filière.</Text>
        )}
      </Section>

      <Divider />

      <Section titre={`Ma liste (${enregistres.length})`}>
        {enregistres.length === 0 ? (
          <Text color="secondary">Enregistre des filières pour les retrouver ici.</Text>
        ) : (
          <>
            <VStack gap={3}>
              {enregistres.slice(0, 4).map(code => {
                const x = filiereParCode(code);
                return x ? (
                  <Entree
                    key={code}
                    titre={x.intitule}
                    detail={`${x.code} · ${x.universiteFr}`}
                    label={`Voir les détails de la filière ${x.code}`}
                    onClick={() => ouvrirProgramme(code)}
                  />
                ) : null;
              })}
            </VStack>
            <Lien label="Voir ma liste" onClick={() => naviguer('recommandations')} />
          </>
        )}
      </Section>

      <Divider />

      <Section titre="Sources de la conversation">
        {sources.length === 0 ? (
          <Text color="secondary">Les documents cités apparaîtront ici.</Text>
        ) : (
          <VStack gap={3}>
            {sources.map(s => {
              const titre = DOCUMENTS[s.docId]?.titre ?? s.docId;
              return (
                <Entree
                  key={`${s.docId}-${s.page ?? ''}-${s.extrait ?? ''}`}
                  titre={titre}
                  detail={s.page != null ? `Page ${s.page}` : (s.extrait ?? '')}
                  label={`Ouvrir la source : ${titre}${s.page != null ? `, page ${s.page}` : ''}`}
                  onClick={() => ouvrirSources([s])}
                />
              );
            })}
          </VStack>
        )}
      </Section>
    </VStack>
  );
}

function Section({titre, children}: {titre: string; children: ReactNode}) {
  return (
    <VStack gap={3}>
      <Text type="label" color="secondary">
        {titre}
      </Text>
      {children}
    </VStack>
  );
}

/** Lien d'action aligné sur le texte (pas de marge de bouton). */
function Lien({label, onClick}: {label: string; onClick: () => void}) {
  return (
    <HStack>
      <Link weight="medium" onClick={onClick}>
        {label}
      </Link>
    </HStack>
  );
}

/** Une ligne de liste alignée à gauche : titre cliquable + détail. */
function Entree({
  titre,
  detail,
  label,
  onClick,
}: {
  titre: string;
  detail: string;
  label: string;
  onClick: () => void;
}) {
  return (
    <VStack gap={0}>
      <HStack>
        <Link color="primary" label={label} onClick={onClick}>
          <Text dir="auto">{titre}</Text>
        </Link>
      </HStack>
      <Text type="supporting" color="secondary">
        {detail}
      </Text>
    </VStack>
  );
}
