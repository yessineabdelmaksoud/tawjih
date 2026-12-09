import {useMemo, useRef, useState} from 'react';
import {Card} from '@astryxdesign/core/Card';
import {Heading, Text} from '@astryxdesign/core/Text';
import {HStack, VStack} from '@astryxdesign/core/Layout';
import {Icon} from '@astryxdesign/core/Icon';
import {Button} from '@astryxdesign/core/Button';
import {ToggleButton} from '@astryxdesign/core/ToggleButton';
import {TextInput} from '@astryxdesign/core/TextInput';
import {NumberInput} from '@astryxdesign/core/NumberInput';
import {Selector} from '@astryxdesign/core/Selector';
import {Typeahead, createStaticSource, type SearchableItem} from '@astryxdesign/core/Typeahead';
import {Collapsible} from '@astryxdesign/core/Collapsible';
import {MetadataList, MetadataListItem} from '@astryxdesign/core/MetadataList';

import {
  INTERETS,
  INTERET_IDS,
  SECTIONS,
  SECTION_LABEL,
  type Filiere,
  type InteretId,
  type Section,
} from '../../data/modele';
import {nombreFr} from '../../data/affichage';
import type {Bloc} from '../../data/historique';
import {filiereParCode, libelleMatiere, matieresFg, toutesFilieres} from '../../state/catalogue';
import {naviguer} from '../../state/router';
import {useTawjih} from '../../state/store';
import {I} from '../../ui/icons';

type Clarif = Extract<Bloc, {type: 'clarif'}>;

/** Au-delà, une liste déroulante devient trop longue : on passe à la recherche (Typeahead). */
const MAX_OPTIONS_SELECTOR = 20;

function Termes() {
  return (
    <Collapsible
      defaultIsOpen={false}
      trigger={<Text weight="medium">C’est quoi la différence ?</Text>}>
      <MetadataList label={{position: 'top'}}>
        <MetadataListItem label="FG (formule globale)">
          <Text>
            Un seul nombre calculé à partir de toutes tes moyennes du bac. Il est écrit sur ton
            relevé de notes.
          </Text>
        </MetadataListItem>
        <MetadataListItem label="Score T (score d’une filière)">
          <Text>
            Ton FG plus les notes des matières importantes pour une filière. Il change d’une
            filière à l’autre.
          </Text>
        </MetadataListItem>
      </MetadataList>
    </Collapsible>
  );
}

const noteValide = (n: number | null | undefined): n is number =>
  typeof n === 'number' && Number.isFinite(n) && n >= 0 && n <= 20;

/** Notes du FG de la section, préremplies depuis le profil, validées entre 0 et 20. */
function FormNotes({
  section,
  notesProfil,
  estOccupe,
  onValider,
}: {
  section: Section;
  notesProfil: Record<string, number | null>;
  estOccupe: boolean;
  onValider: (notes: Record<string, number>, label: string) => void;
}) {
  const matieres = matieresFg(section);
  const [notes, setNotes] = useState<Record<string, number | null>>(() =>
    Object.fromEntries(matieres.map(m => [m, notesProfil[m] ?? null])),
  );
  // onEnter arrive juste après onChange : on lit les dernières valeurs ici.
  const notesRef = useRef(notes);
  const [horsBornes, setHorsBornes] = useState<Record<string, boolean>>({});

  const complet = matieres.length > 0 && matieres.every(m => noteValide(notes[m]) && !horsBornes[m]);

  const valider = () => {
    const courant = notesRef.current;
    if (estOccupe || !matieres.every(m => noteValide(courant[m]))) return;
    const propres = Object.fromEntries(matieres.map(m => [m, courant[m] as number]));
    const label = `Mes notes : ${matieres.map(m => `${m} ${nombreFr(propres[m])}`).join(' · ')}`;
    onValider(propres, label);
  };

  if (matieres.length === 0) {
    return (
      <Text color="secondary">
        Les matières du FG de la section {SECTION_LABEL[section]} ne sont pas disponibles pour
        l’instant.
      </Text>
    );
  }

  return (
    <VStack gap={3}>
      <Text color="secondary">
        Tes moyennes du bac sur 20 ({SECTION_LABEL[section]}). Le serveur calcule ton FG avec les
        coefficients officiels.
      </Text>
      <HStack gap={3} wrap="wrap">
        {matieres.map(m => {
          const v = notes[m];
          const erreur = v != null && !noteValide(v);
          return (
            <NumberInput
              key={m}
              label={libelleMatiere(m)}
              value={v}
              onChange={n => {
                const suivant = {...notesRef.current, [m]: n};
                notesRef.current = suivant;
                setNotes(suivant);
              }}
              onEntryErrorChange={e => setHorsBornes(h => ({...h, [m]: e != null}))}
              min={0}
              max={20}
              step={0.01}
              width={160}
              isDisabled={estOccupe}
              status={erreur ? {type: 'error', message: 'Entre 0 et 20'} : undefined}
              onEnter={valider}
            />
          );
        })}
      </HStack>
      <HStack gap={2}>
        <Button
          variant="primary"
          size="lg"
          label="Valider mes notes"
          isDisabled={!complet || estOccupe}
          onClick={valider}
        />
      </HStack>
    </VStack>
  );
}

type ItemFiliere = SearchableItem;

const libelleFiliere = (f: Filiere) => `${f.code} · ${f.intitule} · ${f.etablissement}`;

/** Choix d'une filière : liste courte → Selector, catalogue entier (~700) → recherche. */
function ChoixFiliere({
  filieres,
  estOccupe,
  onValider,
}: {
  filieres: Filiere[];
  estOccupe: boolean;
  onValider: (f: Filiere) => void;
}) {
  const [code, setCode] = useState<string | null>(null);
  const [item, setItem] = useState<ItemFiliere | null>(null);
  const estCourte = filieres.length <= MAX_OPTIONS_SELECTOR;

  const source = useMemo(
    () =>
      createStaticSource<ItemFiliere>(
        filieres.map(f => ({id: f.code, label: libelleFiliere(f)})),
        {
          keywords: it => {
            const f = filiereParCode(it.id);
            return f ? [f.code, f.universiteFr, f.domaineFr, f.diplome ?? ''] : [];
          },
        },
      ),
    [filieres],
  );

  const choisi = estCourte ? code : (item?.id ?? null);

  if (filieres.length === 0) {
    return <Text color="secondary">Aucune filière ne correspond à ta section dans le guide.</Text>;
  }

  return (
    <VStack gap={3}>
      {estCourte ? (
        <Selector
          label="Filière"
          placeholder="Choisis une filière"
          hasSearch
          searchPlaceholder="Rechercher…"
          emptySearchText="Aucune filière trouvée"
          value={code ?? undefined}
          onChange={v => setCode(v)}
          options={filieres.map(f => ({value: f.code, label: libelleFiliere(f)}))}
          isDisabled={estOccupe}
          width="100%"
        />
      ) : (
        <Typeahead<ItemFiliere>
          label="Filière"
          description={`${filieres.length} filières : tape un code, un mot de l’intitulé, un établissement ou une université.`}
          placeholder="Rechercher une filière…"
          searchSource={source}
          value={item}
          onChange={setItem}
          hasEntriesOnFocus
          maxMenuItems={20}
          emptySearchText="Aucune filière trouvée"
          isDisabled={estOccupe}
          width="100%"
        />
      )}
      <HStack>
        <Button
          variant="primary"
          size="lg"
          label="Valider"
          isDisabled={choisi == null || estOccupe}
          onClick={() => {
            const f = filiereParCode(choisi);
            if (f) onValider(f);
          }}
        />
      </HStack>
    </VStack>
  );
}

/** Une seule question à la fois, pour lever une ambiguïté avant de calculer. */
export function ClarificationCard({messageId, bloc}: {messageId: string; bloc: Clarif}) {
  const {repondreClarif, enCours, profil} = useTawjih();
  const [interets, setInterets] = useState<InteretId[]>([]);
  const [choix, setChoix] = useState<string[]>([]);
  const [recherche, setRecherche] = useState('');
  const [tout, setTout] = useState(false);
  const ar = /[\u0621-\u064a]/.test(bloc.titre ?? '');
  const en = bloc.validerLabel?.startsWith('Continue with') ?? false;
  const filtre = (s: string) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
    .replace(/[أإآ]/g, 'ا').replace(/ة/g, 'ه');
  const options = (bloc.options ?? []).filter(o => filtre(o.label + ' ' + o.valeur).includes(filtre(recherche)));
  const visibles = recherche || tout || bloc.mode !== 'villes' ? options : options.slice(0, 8);
  const estOccupe = enCours != null;
  const repondre = (v: string | number | string[] | Record<string, number>, label: string) =>
    repondreClarif(messageId, bloc.id, v, label);

  const question: Record<Clarif['mode'], string> = {
    type_nombre: `El ${bloc.nombre != null ? nombreFr(bloc.nombre) : ''} hedha chnowa ?`,
    section: 'Chnowa section-ek fil bac ?',
    notes: '9addech jebt fi kol matière ?',
    interets: 'Chnowa y3ajbek akther ?',
    filiere: 'Ama filière ?',
    parcours: bloc.titre ?? 'Les parcours qui t’attirent',
    villes: bloc.titre ?? 'Tes villes d’études',
  };

  const filieresProposees = useMemo(() => {
    if (bloc.mode !== 'filiere') return [];
    const codes = bloc.codes ?? [];
    if (codes.length > 0) return codes.map(filiereParCode).filter((f): f is Filiere => f != null);
    const s = profil.section;
    return toutesFilieres().filter(f => s == null || f.sections.includes(s));
  }, [bloc.mode, bloc.codes, profil.section]);

  if (bloc.reponse) {
    return (
      <Card variant="muted" padding={4}>
        <HStack gap={2} vAlign="center">
          <Icon icon={I.Ok} size="sm" color="secondary" />
          <Text color="secondary">
            {question[bloc.mode]} · Ta réponse : <Text weight="medium">{bloc.reponse}</Text>
          </Text>
        </HStack>
      </Card>
    );
  }

  return (
    <Card padding={5}>
      <VStack gap={4}>
        {bloc.etape ? <Text type="supporting" color="secondary" dir="auto">{bloc.etape}</Text> : null}
        {bloc.resume?.length ? <Text type="supporting" dir="auto">{bloc.resume.join(' · ')}</Text> : null}
        <HStack gap={2} vAlign="center">
          <Icon icon={I.Question} size="md" color="accent" />
          <Heading level={3}>{question[bloc.mode]}</Heading>
        </HStack>

        {bloc.mode === 'parcours' || bloc.mode === 'villes' ? (
          <VStack gap={3}>
            {bloc.mode === 'villes' ? <TextInput type="search" hasClear
              label={ar ? 'لوّج على مدينة' : en ? 'Find a city' : 'Chercher une ville'}
              value={recherche} onChange={setRecherche} isDisabled={estOccupe} /> : null}
            <Text type="supporting" color="secondary" dir="auto">
              {ar ? 'اختار أكثر من واحد كان تحب، وتنجم تكتب إجابتك زادة.'
                : en ? 'Choose one or several. You can also type your answer.'
                : 'Choisis une ou plusieurs options. Tu peux aussi répondre dans le chat.'}
            </Text>
            <VStack gap={2}>
              {visibles.map(o => <VStack key={o.valeur} gap={0.5}>
                <HStack>
                  <ToggleButton label={o.label} size="lg" isPressed={choix.includes(o.valeur)}
                    isDisabled={estOccupe} onPressedChange={on => setChoix(l => on
                      ? [...l, o.valeur] : l.filter(x => x !== o.valeur))}>
                    <Text dir="auto">{o.label}</Text>
                  </ToggleButton>
                </HStack>
                <Text type="supporting" color="secondary" dir="auto">{o.description}</Text>
              </VStack>)}
              {visibles.length === 0 ? <Text role="status" color="secondary">
                {ar ? 'ما لقيتش مدينة بالاسم هذا.' : en ? 'No matching city.' : 'Aucune ville trouvée.'}
              </Text> : null}
            </VStack>
            {options.length > visibles.length ? <HStack><Button variant="ghost"
              label={ar ? 'المدن الكل' : en ? 'Show all cities' : 'Afficher toutes les villes'}
              onClick={() => setTout(true)} /></HStack> : null}
            {choix.length ? <Text type="supporting" role="status" dir="auto">
              {(bloc.options ?? []).filter(o => choix.includes(o.valeur)).map(o => o.label).join(' · ')}
            </Text> : null}
            <HStack gap={2} wrap="wrap">
              <Button variant="primary" size="lg" label={bloc.validerLabel ?? 'Continuer'}
                isDisabled={estOccupe || choix.length === 0}
                onClick={() => repondre(choix, (bloc.options ?? []).filter(o => choix.includes(o.valeur))
                  .map(o => o.label).join(' · '))} />
              <Button variant="ghost" size="lg" label={bloc.passerLabel ?? 'Garder toutes les options'}
                isDisabled={estOccupe} onClick={() => repondre([], bloc.passerLabel ?? 'Toutes les options')} />
            </HStack>
          </VStack>
        ) : null}

        {bloc.mode === 'type_nombre' ? (
          <>
            <VStack gap={2}>
              <Button
                size="lg"
                width="100%"
                label="C’est mon FG"
                isDisabled={estOccupe}
                onClick={() => repondre('fg', 'C’est mon FG')}
              />
              <Button
                size="lg"
                width="100%"
                label="Score spécifique à une filière"
                isDisabled={estOccupe}
                onClick={() => repondre('score', 'Score spécifique à une filière')}
              />
              <Button
                size="lg"
                width="100%"
                variant="ghost"
                label="Je ne sais pas"
                isDisabled={estOccupe}
                onClick={() => repondre('inconnu', 'Je ne sais pas')}
              />
            </VStack>
            <Termes />
          </>
        ) : null}

        {bloc.mode === 'section' ? (
          <HStack gap={2} wrap="wrap">
            {SECTIONS.map(s => (
              <Button
                key={s}
                size="lg"
                label={SECTION_LABEL[s]}
                isDisabled={estOccupe}
                onClick={() => repondre(s, SECTION_LABEL[s])}
              />
            ))}
          </HStack>
        ) : null}

        {bloc.mode === 'notes' ? (
          profil.section == null ? (
            <VStack gap={3}>
              <Text color="secondary">
                Avant tes notes, j’ai besoin de ta section du bac : les matières et les
                coefficients du FG en dépendent.
              </Text>
              <HStack>
                <Button
                  variant="primary"
                  size="lg"
                  label="Indiquer ma section"
                  onClick={() => naviguer('profil')}
                />
              </HStack>
            </VStack>
          ) : (
            <FormNotes
              key={profil.section}
              section={profil.section}
              notesProfil={profil.notes}
              estOccupe={estOccupe}
              onValider={(n, label) => repondre(n, label)}
            />
          )
        ) : null}

        {bloc.mode === 'interets' ? (
          <VStack gap={3}>
            <Text color="secondary">Choisis autant que tu veux. Tu pourras changer plus tard.</Text>
            <HStack gap={2} wrap="wrap">
              {INTERET_IDS.map(id => (
                <ToggleButton
                  key={id}
                  size="lg"
                  label={INTERETS[id].label}
                  tooltip={INTERETS[id].description}
                  isPressed={interets.includes(id)}
                  isDisabled={estOccupe}
                  onPressedChange={on =>
                    setInterets(l => (on ? [...l, id] : l.filter(x => x !== id)))
                  }>
                  {INTERETS[id].label}
                </ToggleButton>
              ))}
            </HStack>
            <HStack gap={2} wrap="wrap">
              <Button
                variant="primary"
                size="lg"
                label="Valider mes choix"
                isDisabled={interets.length === 0 || estOccupe}
                onClick={() =>
                  repondre(interets, interets.map(i => INTERETS[i].label).join(', '))
                }
              />
              <Button
                variant="ghost"
                size="lg"
                label="Je ne sais pas encore"
                isDisabled={estOccupe}
                onClick={() => repondre([], 'Je ne sais pas encore')}
              />
            </HStack>
          </VStack>
        ) : null}

        {bloc.mode === 'filiere' ? (
          <ChoixFiliere
            filieres={filieresProposees}
            estOccupe={estOccupe}
            onValider={f => repondre(f.code, `${f.code} · ${f.intitule}`)}
          />
        ) : null}
      </VStack>
    </Card>
  );
}
