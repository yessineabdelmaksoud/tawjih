import {useEffect, useMemo, useState} from 'react';
import {HStack, StackItem, VStack} from '@astryxdesign/core/Layout';
import {Text} from '@astryxdesign/core/Text';
import {Badge} from '@astryxdesign/core/Badge';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {IconButton} from '@astryxdesign/core/IconButton';
import {Icon} from '@astryxdesign/core/Icon';
import {Card} from '@astryxdesign/core/Card';
import {Grid} from '@astryxdesign/core/Grid';
import {Token} from '@astryxdesign/core/Token';
import {Selector} from '@astryxdesign/core/Selector';
import {Divider} from '@astryxdesign/core/Divider';
import {Item} from '@astryxdesign/core/Item';
import {Pagination} from '@astryxdesign/core/Pagination';
import {TabList, Tab} from '@astryxdesign/core/TabList';

import {INTERETS, INTERET_IDS, SECTION_LABEL, type Filiere, type InteretId} from '../data/modele';
import {TRI_LABEL, nombreFr, type Tri} from '../data/affichage';
import {ErreurApi, api, type ItemRecoApi, type ReponseRecoApi} from '../services/api';
import {domaines, filiereParCode, libelleMatiere, universites} from '../state/catalogue';
import {useScores} from '../state/scores';
import {useTawjih} from '../state/store';
import {useUi} from '../state/ui';
import {naviguer} from '../state/router';
import {I} from '../ui/icons';
import {RecommendationCard, type RecoVue} from '../components/cards/RecommendationCard';
import {EmptyState, LoadingState} from '../components/etats';
import {Intitule, TexteArabe} from '../components/filiere';
import {useEstMobile} from '../components/shell';
import {
  BarreFiltres,
  EnTeteSection,
  LARGEUR_TEXTE,
  Page,
  TOUS,
  useEstEtroit,
  type ChampFiltre,
} from './partage';

/** Cartes par page dans chaque catégorie. */
const CARTES_PAR_PAGE = 12;
/** Plafond du serveur : toutes les filières recommandées arrivent en un appel. */
const LIMITE = 800;

interface Filtres {
  universite: string;
  domaine: string;
  duree: string;
  interet: string;
}

const FILTRES_VIDES: Filtres = {universite: TOUS, domaine: TOUS, duree: TOUS, interet: TOUS};

function champs(): ChampFiltre[] {
  return [
    {
      cle: 'universite',
      label: 'Université',
      options: universites().map(u => ({value: u.valeur, label: u.label})),
    },
    {
      cle: 'domaine',
      label: 'Domaine',
      options: domaines().map(d => ({value: d.valeur, label: d.label})),
    },
    {
      cle: 'duree',
      label: 'Durée',
      options: [
        {value: 'court', label: '3 ans ou moins'},
        {value: 'long', label: 'Plus de 3 ans'},
      ],
    },
    {
      cle: 'interet',
      label: 'Intérêt',
      options: INTERET_IDS.map(i => ({value: i, label: INTERETS[i].label})),
    },
  ];
}

/** Filtres d'affichage sur la liste renvoyée par le serveur (rien n'est recalculé). */
function appliquer(liste: ItemRecoApi[], f: Filtres) {
  return liste.filter(it => {
    if (f.universite !== TOUS && it.tutelle !== f.universite) return false;
    const x = filiereParCode(it.code);
    if (!x) return f.domaine === TOUS && f.duree === TOUS && f.interet === TOUS;
    if (f.domaine !== TOUS && x.domaine !== f.domaine) return false;
    // Durée non précisée dans le guide : la filière sort dès qu'on filtre sur la durée.
    if (f.duree === 'court' && (x.duree == null || x.duree > 3)) return false;
    if (f.duree === 'long' && (x.duree == null || x.duree <= 3)) return false;
    if (f.interet !== TOUS && !x.interets.includes(f.interet as InteretId)) return false;
    return true;
  });
}

/** Tri d'affichage : « Recommandé » garde l'ordre du serveur. */
function trier(liste: ItemRecoApi[], tri: Tri): ItemRecoApi[] {
  if (tri === 'recommande') return liste;
  const nom = (it: ItemRecoApi) => filiereParCode(it.code)?.intitule ?? it.nom;
  const lieu = (it: ItemRecoApi) => filiereParCode(it.code)?.universiteFr ?? it.tutelle;
  const parNom = (a: ItemRecoApi, b: ItemRecoApi) => nom(a).localeCompare(nom(b), 'ar') || a.code.localeCompare(b.code);
  return [...liste].sort((a, b) => {
    switch (tri) {
      case 'position':
        // Marge calculée par le serveur (score T moins la moyenne des seuils publiés) ; inconnue en dernier.
        return (b.marge ?? -Infinity) - (a.marge ?? -Infinity) || parNom(a, b);
      case 'nom':
        return parNom(a, b);
      default:
        return lieu(a).localeCompare(lieu(b), 'fr') || parNom(a, b);
    }
  });
}

const vue = (it: ItemRecoApi): RecoVue => ({
  code: it.code,
  raisons: it.raisons,
  ecarts: it.ecarts.map(e => e.texte),
  item: it,
});

type EtatRecos =
  | {etat: 'vide' | 'chargement'}
  | {etat: 'erreur'; erreur: string}
  | {etat: 'pret'; reponse: ReponseRecoApi};

/** Recommandations du serveur pour l'élève ; relues quand son profil change. */
function useRecommandations(): {recos: EtatRecos; reessayer: () => void} {
  const {eleveId, profil, chargerMemoire} = useTawjih();
  const [essai, setEssai] = useState(0);
  const [resultat, setResultat] = useState<{cle: string; recos: EtatRecos} | null>(null);
  const cle = JSON.stringify([eleveId, profil, essai]);

  useEffect(() => {
    if (!eleveId) return;
    const c = new AbortController();
    api.recommandations(eleveId, {limite: LIMITE}, c.signal).then(
      reponse => setResultat({cle, recos: {etat: 'pret', reponse}}),
      (e: unknown) => {
        if (c.signal.aborted) return;
        // Élève inconnu du serveur : le magasin repart d'un profil vide.
        if (e instanceof ErreurApi && e.code === 'eleve_inconnu') void chargerMemoire();
        setResultat({
          cle,
          recos: {etat: 'erreur', erreur: e instanceof Error ? e.message : 'Le serveur n’a pas répondu.'},
        });
      },
    );
    return () => c.abort();
  }, [cle, eleveId, chargerMemoire]);

  const recos: EtatRecos = !eleveId
    ? {etat: 'vide'}
    : resultat?.cle === cle
      ? resultat.recos
      : {etat: 'chargement'};
  return {recos, reessayer: () => setEssai(n => n + 1)};
}

/** Page courante d'une liste ; revient à 1 quand `cle` (filtres, tri, profil) change. */
function usePage(cle: string, total: number, parPage: number) {
  const [etat, setEtat] = useState({cle, page: 1});
  const totalPages = Math.max(1, Math.ceil(total / parPage));
  const page = etat.cle === cle ? Math.min(etat.page, totalPages) : 1;
  return {
    page,
    totalPages,
    debut: (page - 1) * parPage,
    fin: page * parPage,
    allerA: (p: number) => setEtat({cle, page: p}),
  };
}

/** Libellés français des universités choisies dans le profil. */
function universitesChoisies(valeurs: string[]): string[] {
  const labels = new Map(universites().map(u => [u.valeur, u.label]));
  return valeurs.map(v => labels.get(v) ?? v);
}

/** Rappel discret du profil utilisé pour classer, avec un raccourci pour le modifier. */
function ResumeProfil() {
  const {profil} = useTawjih();
  const scores = useScores();
  const estEtroit = useEstEtroit();
  const section = profil.section ? SECTION_LABEL[profil.section] : 'Section à indiquer';
  const fg =
    scores.etat === 'pret' && scores.fg != null
      ? `FG ${nombreFr(scores.fg)}`
      : scores.etat === 'chargement'
        ? 'FG en calcul…'
        : scores.etat === 'erreur'
          ? 'FG indisponible'
          : 'Notes à compléter';
  const univs = universitesChoisies(profil.universites);
  const MAX_UNIVS = 2;
  const univLabel = univs.length
    ? univs.slice(0, MAX_UNIVS).join(', ') + (univs.length > MAX_UNIVS ? ` +${univs.length - MAX_UNIVS}` : '')
    : 'Toutes les universités';

  if (estEtroit) {
    const resume = [
      section,
      fg,
      profil.interets.length ? profil.interets.map(i => INTERETS[i].label).join(', ') : 'Intérêts à choisir',
      univLabel,
    ].join(' · ');
    return (
      <HStack gap={2} vAlign="center">
        <StackItem size="fill">
          <Text type="supporting" color="secondary">
            Classé d’après : {resume}
          </Text>
        </StackItem>
        <IconButton
          variant="ghost"
          label="Modifier mon profil"
          tooltip="Modifier mon profil"
          icon={<Icon icon={I.Renommer} />}
          onClick={() => naviguer('profil')}
        />
      </HStack>
    );
  }
  return (
    <HStack gap={3} vAlign="center" hAlign="between" wrap="wrap">
      <HStack gap={2} vAlign="center" wrap="wrap">
        <Text type="supporting" color="secondary">
          Classé d’après
        </Text>
        <Token label={section} size="sm" />
        <Token label={fg} size="sm" />
        {profil.interets.length ? (
          profil.interets.map(i => <Token key={i} label={INTERETS[i].label} size="sm" color="blue" />)
        ) : (
          <Token label="Intérêts à choisir" size="sm" />
        )}
        <Token label={univLabel} size="sm" icon={<Icon icon={I.Lieu} size="sm" />} />
      </HStack>
      <Button
        variant="ghost"
        label="Modifier"
        tooltip="Modifier mon profil"
        icon={<Icon icon={I.Renommer} />}
        onClick={() => naviguer('profil')}
      />
    </HStack>
  );
}

/** Ce qui manque au profil d'après le serveur (`profil_incomplet`), et l'avertissement sur les seuils. */
function BandeauProfil({manque}: {manque: string[]}) {
  const scores = useScores();
  const manquantes = scores.manquantesFg.map(libelleMatiere);
  return (
    <VStack gap={3}>
      {manque.includes('notes') ? (
        <Banner
          status="info"
          title="Ajoute tes notes pour voir ta position face aux seuils"
          description={`${manquantes.length ? `Il manque : ${manquantes.join(', ')}. ` : ''}Sans tes notes, Tawjih ne peut pas calculer tes scores T ni estimer tes chances d’après les seuils passés.`}
          endContent={<Button label="Compléter mes notes" onClick={() => naviguer('profil')} />}
        />
      ) : null}
      {manque.includes('preferences') ? (
        <Banner
          status="info"
          title="Dis à Tawjih ce que tu aimes"
          description="Sans intérêt ni goût indiqué, aucune filière ne peut « correspondre à ce que tu cherches »."
          endContent={<Button label="Choisir" onClick={() => naviguer('profil')} />}
        />
      ) : null}
      {scores.etat === 'pret' && scores.avertissement ? (
        <Text type="supporting" color="secondary" textWrap="pretty">
          {scores.avertissement}
        </Text>
      ) : null}
    </VStack>
  );
}

function SelecteurTri({tri, setTri}: {tri: Tri; setTri: (t: Tri) => void}) {
  const estMobile = useEstMobile();
  return (
    <Selector
      label="Trier par"
      isLabelHidden
      variant="ghost"
      startIcon={I.Tri}
      width={estMobile ? '100%' : undefined}
      value={tri}
      onChange={v => setTri((v as Tri) ?? 'recommande')}
      options={(Object.keys(TRI_LABEL) as Tri[]).map(t => ({value: t, label: TRI_LABEL[t]}))}
      renderValue={o => `Trier : ${o.label ?? o.value}`}
    />
  );
}

function PaginationListe({
  label,
  page,
  total,
  parPage,
  onChange,
}: {
  label: string;
  page: number;
  total: number;
  parPage: number;
  onChange: (p: number) => void;
}) {
  const estMobile = useEstMobile();
  if (total <= parPage) return null;
  return (
    <HStack hAlign="center">
      <Pagination
        label={label}
        page={page}
        onChange={onChange}
        totalItems={total}
        pageSize={parPage}
        variant={estMobile ? 'compact' : 'pages'}
      />
    </HStack>
  );
}

function SectionCategorie({
  categorie,
  titre,
  description,
  liste,
  poids,
  cle,
}: {
  categorie: string;
  titre: string;
  description: string;
  liste: ItemRecoApi[];
  poids: Record<string, number>;
  cle: string;
}) {
  const estMobile = useEstMobile();
  const id = `cat-${categorie}`;
  const p = usePage(cle, liste.length, CARTES_PAR_PAGE);
  const allerA = (n: number) => {
    p.allerA(n);
    document.getElementById(id)?.scrollIntoView({behavior: 'smooth', block: 'start'});
  };
  return (
    <VStack as="section" gap={5} aria-labelledby={id}>
      <EnTeteSection id={id} titre={titre} nombre={liste.length} description={description} />
      {liste.length === 0 ? (
        <Card variant="muted" padding={4}>
          <Text color="secondary">Aucune filière ici avec tes filtres actuels.</Text>
        </Card>
      ) : (
        <VStack gap={estMobile ? 4 : 5}>
          <Grid columns={{minWidth: 420}} gap={estMobile ? 4 : 5}>
            {liste.slice(p.debut, p.fin).map(it => (
              <RecommendationCard key={it.code} r={vue(it)} poids={poids} />
            ))}
          </Grid>
          <PaginationListe
            label={`Pages : ${titre}`}
            page={p.page}
            total={liste.length}
            parPage={CARTES_PAR_PAGE}
            onChange={allerA}
          />
        </VStack>
      )}
    </VStack>
  );
}

/** Établissement (en arabe) et université (en français) d'une filière, sur deux lignes. */
function LieuFiliere({f, suite}: {f: Filiere; suite?: string}) {
  return (
    <VStack gap={0.5}>
      <TexteArabe color="secondary" size="sm">
        {f.etablissement}
      </TexteArabe>
      <Text type="supporting" color="secondary">
        {f.code} · {f.universiteFr}
        {suite ? ` — ${suite}` : ''}
      </Text>
    </VStack>
  );
}

function ActionsListe({code, nom, i, total}: {code: string; nom: string; i: number; total: number}) {
  const {deplacerEnregistre, basculerEnregistre} = useTawjih();
  const {ouvrirProgramme} = useUi();
  return (
    <HStack gap={1} vAlign="center">
      <IconButton
        variant="ghost"
        label={`Monter ${nom}`}
        tooltip="Monter"
        icon={<Icon icon={I.Haut} />}
        isDisabled={i === 0}
        onClick={() => deplacerEnregistre(code, -1)}
      />
      <IconButton
        variant="ghost"
        label={`Descendre ${nom}`}
        tooltip="Descendre"
        icon={<Icon icon={I.Bas} />}
        isDisabled={i === total - 1}
        onClick={() => deplacerEnregistre(code, 1)}
      />
      <IconButton
        variant="ghost"
        label={`Détails de ${nom}`}
        tooltip="Détails"
        icon={<Icon icon={I.Info} />}
        onClick={() => ouvrirProgramme(code)}
      />
      <IconButton
        variant="ghost"
        label={`Retirer ${nom} de ma liste`}
        tooltip="Retirer de ma liste"
        icon={<Icon icon={I.Supprimer} />}
        onClick={() => basculerEnregistre(code)}
      />
    </HStack>
  );
}

function MaListe() {
  const {enregistres} = useTawjih();
  const estMobile = useEstMobile();
  if (enregistres.length === 0) {
    return (
      <EmptyState
        icon={I.Enregistrer}
        title="Ta liste est vide"
        description="Enregistre les filières qui t’intéressent depuis les recommandations, l’explorateur ou le chat. Tu pourras ensuite les classer dans ton ordre de préférence."
        actions={<Button label="Explorer les filières" onClick={() => naviguer('explorer')} />}
      />
    );
  }
  return (
    <VStack gap={5} maxWidth={LARGEUR_TEXTE + 120}>
      <EnTeteSection
        titre="Mon ordre de préférence"
        description="Ta liste t’appartient : l’ordre que tu choisis ne change pas les recommandations de Tawjih."
      />
      <Card padding={estMobile ? 2 : 3}>
        <VStack as="ol" gap={1} aria-label="Ma liste de filières, dans mon ordre de préférence">
          {enregistres.map((code, i) => {
            const f = filiereParCode(code);
            if (!f) return null;
            const rang = (
              <Text weight="semibold" color="secondary" hasTabularNumbers>
                {i + 1}
              </Text>
            );
            const actions = (
              <ActionsListe code={code} nom={`la filière ${f.code}`} i={i} total={enregistres.length} />
            );
            return estMobile ? (
              <VStack as="li" key={code} gap={2} padding={2}>
                {i > 0 ? <Divider /> : null}
                <HStack gap={3} vAlign="start">
                  {rang}
                  <StackItem size="fill">
                    <VStack gap={0.5}>
                      <Intitule f={f} weight="medium" />
                      <LieuFiliere f={f} />
                    </VStack>
                  </StackItem>
                </HStack>
                <HStack hAlign="end">{actions}</HStack>
              </VStack>
            ) : (
              <Item
                key={code}
                as="li"
                align="first-line"
                startContent={rang}
                label={<Intitule f={f} weight="medium" />}
                description={<LieuFiliere f={f} />}
                endContent={actions}
              />
            );
          })}
        </VStack>
      </Card>
    </VStack>
  );
}

export function RecommendationsPage() {
  const {profil, enregistres, envoyer} = useTawjih();
  const {recos, reessayer} = useRecommandations();
  const estMobile = useEstMobile();
  const [onglet, setOnglet] = useState<'recos' | 'liste'>('recos');
  const [filtres, setFiltres] = useState<Filtres>(FILTRES_VIDES);
  const [tri, setTri] = useState<Tri>('recommande');

  const CHAMPS = useMemo(() => champs(), []);
  const reponse = recos.etat === 'pret' ? recos.reponse : null;
  const toutes = reponse ? trier(appliquer(reponse.items, filtres), tri) : [];
  // Change de filtres, de tri ou de résultats : chaque liste revient à sa première page.
  const cle = JSON.stringify([filtres, tri, reponse?.total, reponse?.items.length]);
  const sansSection =
    recos.etat === 'vide' || (reponse != null && reponse.profil_incomplet.includes('section'));

  return (
    <Page
      titre="Les filières qui te correspondent"
      avecComparaison
      sousTitre="Classées par le serveur de Tawjih d’après ta section, tes notes, ce que tu aimes et tes universités. Rien n’est garanti : les seuils changent chaque année.">
      <TabList value={onglet} onChange={v => setOnglet(v as 'recos' | 'liste')} hasDivider>
        <Tab value="recos" label="Recommandations" />
        <Tab value="liste" label="Ma liste" endContent={<Badge label={String(enregistres.length)} />} />
      </TabList>

      {onglet === 'liste' ? (
        <MaListe />
      ) : sansSection ? (
        <EmptyState
          icon={I.Recommandations}
          title="Indique ta section pour commencer"
          description="Les filières ouvertes dépendent de ta section du bac. Tu peux la donner dans ton profil ou dans la conversation."
          actions={
            <HStack gap={2} wrap="wrap" hAlign="center">
              <Button variant="primary" label="Compléter mon profil" onClick={() => naviguer('profil')} />
              <Button
                label="Demander à Tawjih"
                onClick={() => {
                  naviguer('assistant');
                  envoyer('Chnowa najm na9ra ?', {nouvelle: true});
                }}
              />
            </HStack>
          }
        />
      ) : recos.etat === 'chargement' ? (
        <LoadingState label="Je cherche les filières qui te correspondent…" />
      ) : recos.etat === 'erreur' ? (
        <Banner
          status="error"
          title="Les recommandations n’ont pas pu être chargées"
          description={recos.erreur}
          endContent={<Button label="Réessayer" onClick={reessayer} />}
        />
      ) : reponse ? (
        <VStack gap={estMobile ? 8 : 10}>
          <VStack gap={4}>
            <ResumeProfil />
            <BarreFiltres
              champs={CHAMPS}
              valeurs={filtres as unknown as Record<string, string>}
              onChange={(c, v) => setFiltres({...filtres, [c]: v})}
              onEffacer={() => setFiltres(FILTRES_VIDES)}
              fin={<SelecteurTri tri={tri} setTri={setTri} />}
            />
            <BandeauProfil manque={reponse.profil_incomplet} />
          </VStack>
          {reponse.items.length === 0 ? (
            <EmptyState
              icon={I.Recommandations}
              title="Aucune filière à te proposer pour l’instant"
              description={`Aucune filière ouverte à la section ${profil.section ? SECTION_LABEL[profil.section] : ''} ne passe tes choix (sujets refusés, universités si tu restes dans ta région). Change tes préférences dans ton profil.`}
              actions={<Button label="Modifier mon profil" onClick={() => naviguer('profil')} />}
            />
          ) : (
            Object.entries(reponse.categories).map(([categorie, info]) => (
              <SectionCategorie
                key={categorie}
                categorie={categorie}
                titre={info.titre}
                description={info.description}
                liste={toutes.filter(it => it.categorie === categorie)}
                poids={reponse.poids}
                cle={cle}
              />
            ))
          )}
        </VStack>
      ) : null}
    </Page>
  );
}
