/**
 * État de l'application. Le front n'a AUCUNE logique métier : la conversation, la mémoire de
 * l'élève (les faits) et les recommandations vivent dans tawjih-api.
 *
 * - Chaque message, réponse de carte de clarification ou de confirmation part à POST /api/chat ;
 *   la réponse (blocs, suggestions, sources, profil) est affichée telle quelle.
 * - Le profil et la mémoire sont relus au serveur (/api/eleves/{id}/profil) et corrigés par
 *   PUT /api/eleves/{id}/faits.
 *
 * Gardés dans ce navigateur : les identifiants (eleve_id, et le conversation_id de chaque
 * conversation), la transcription affichée des conversations, la liste enregistrée, les
 * réglages, et le prénom, qui sert seulement à saluer et n'est JAMAIS envoyé au serveur.
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react';

import {PROFIL_INITIAL, profilDepuisApi, type Profil} from '../data/modele';
import {filiereParCode, manquantesFg} from './catalogue';
import {useSynchroScores} from './scores';
import {
  chargerConversations,
  depuisSourceApi,
  maintenant,
  nouvelId,
  sauverConversations,
  titreDepuis,
  type Bloc,
  type Conversation,
  type Message,
} from '../data/historique';
import {
  ErreurApi,
  api,
  type FaitApi,
  type ProfilCompletApi,
  type ReponseChatApi,
  type RequeteChatApi,
} from '../services/api';
import {naviguer} from './router';

const CLES = {
  eleve: 'tawjih.eleve.v1',
  prenom: 'tawjih.prenom.v1',
  enregistres: 'tawjih.enregistres.v3',
  reglages: 'tawjih.reglages.v3',
  conversations: 'tawjih.conversations.v4',
};

/** Anciennes clés (profil et mémoire gardés dans le navigateur) : effacées au démarrage. */
const ANCIENNES_CLES = ['tawjih.profil.v3', 'tawjih.memoire.v3', 'tawjih.conversations.v3'];

export const MAX_COMPARAISON = 3;

export interface Reglages {
  debug: boolean;
}

export interface EnCours {
  conversationId: string;
  etape: string | null;
}

/** Ce que le serveur sait de l'élève (faits et durée de conservation). */
export interface EtatMemoire {
  /** 'vide' : pas encore d'élève côté serveur, rien n'est retenu. */
  etat: 'vide' | 'chargement' | 'pret' | 'erreur';
  faits: FaitApi[];
  retentionJours: number | null;
  /** Les faits remplacés ou rejetés sont inclus. */
  avecHistorique: boolean;
  erreur: string | null;
}

const MEMOIRE_VIDE: EtatMemoire = {
  etat: 'vide',
  faits: [],
  retentionJours: null,
  avecHistorique: false,
  erreur: null,
};

/** Valeur envoyée telle quelle au serveur en réponse à une carte de clarification. */
export type ValeurClarif = string | number | string[] | Record<string, number>;

export interface Tawjih {
  /** Prénom pour saluer : local seulement, jamais envoyé. */
  prenom: string;
  eleveId: string | null;
  profil: Profil;
  memoire: EtatMemoire;
  conversations: Conversation[];
  active: Conversation | null;
  enCours: EnCours | null;
  enregistres: string[];
  comparaison: string[];
  reglages: Reglages;

  envoyer: (texte: string, options?: {nouvelle?: boolean}) => void;
  repondreClarif: (messageId: string, blocId: string, valeur: ValeurClarif, label: string) => void;
  repondreConfirmation: (messageId: string, blocId: string, faitId: number, accepte: boolean) => void;
  nouvelleConversation: () => void;
  ouvrirConversation: (id: string) => void;
  renommerConversation: (id: string, titre: string) => void;
  supprimerConversation: (id: string) => void;
  signaler: (messageId: string) => void;

  setPrenom: (prenom: string) => void;
  /** Relit le profil et les faits au serveur. */
  chargerMemoire: (avecHistorique?: boolean) => Promise<void>;
  /** Correction par l'élève (PUT /faits) ; `valeur: null` oublie le fait. */
  corrigerFait: (cle: string, valeur: unknown) => Promise<void>;
  /** Accepte ou rejette un fait en attente de confirmation. */
  confirmerFait: (faitId: number, accepte: boolean) => Promise<void>;
  /** Efface l'élève sur le serveur (faits, conversations, tours), puis les identifiants locaux. */
  toutOublier: () => Promise<void>;

  basculerEnregistre: (code: string) => boolean;
  deplacerEnregistre: (code: string, delta: number) => void;
  basculerComparaison: (code: string) => 'ajoute' | 'retire' | 'plein';
  viderComparaison: () => void;

  setReglages: (r: Reglages) => void;
  reinitialiser: () => void;
}

const Ctx = createContext<Tawjih | null>(null);

export function useTawjih(): Tawjih {
  const v = useContext(Ctx);
  if (!v) throw new Error('useTawjih doit être utilisé dans <TawjihProvider>');
  return v;
}

function lire<T>(cle: string, defaut: T): T {
  try {
    const brut = localStorage.getItem(cle);
    if (brut) return JSON.parse(brut) as T;
  } catch {
    // stockage indisponible
  }
  return defaut;
}

function sauver(cle: string, valeur: unknown) {
  try {
    if (valeur == null) localStorage.removeItem(cle);
    else localStorage.setItem(cle, JSON.stringify(valeur));
  } catch {
    // navigation privée : on garde en mémoire vive
  }
}

function effacerAnciennesCles() {
  try {
    ANCIENNES_CLES.forEach(k => localStorage.removeItem(k));
  } catch {
    // rien à effacer
  }
}

const estEleveInconnu = (e: unknown) => e instanceof ErreurApi && e.code === 'eleve_inconnu';
const messageErreur = (e: unknown) =>
  e instanceof ErreurApi ? e.message : 'Le serveur Tawjih n’a pas pu répondre. Réessaie dans un instant.';

const DELAI_ETAPE = 650;

export function TawjihProvider({children}: {children: ReactNode}) {
  const [eleveId, setEleveId] = useState<string | null>(() => {
    effacerAnciennesCles();
    return lire<string | null>(CLES.eleve, null);
  });
  const [prenom, setPrenom] = useState<string>(() => lire(CLES.prenom, ''));
  const [profil, setProfil] = useState<Profil>(PROFIL_INITIAL);
  const [memoire, setMemoire] = useState<EtatMemoire>(MEMOIRE_VIDE);
  const [conversations, setConversations] = useState<Conversation[]>(chargerConversations);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [enCours, setEnCours] = useState<EnCours | null>(null);
  const [enregistres, setEnregistres] = useState<string[]>(() => lire<string[]>(CLES.enregistres, []));
  const [comparaison, setComparaison] = useState<string[]>([]);
  const [reglages, setReglages] = useState<Reglages>(() => ({debug: false, ...lire(CLES.reglages, {})}));

  useEffect(() => sauver(CLES.eleve, eleveId), [eleveId]);
  useEffect(() => sauver(CLES.prenom, prenom || null), [prenom]);
  useEffect(() => sauverConversations(conversations), [conversations]);
  useEffect(() => sauver(CLES.enregistres, enregistres), [enregistres]);
  useEffect(() => sauver(CLES.reglages, reglages), [reglages]);
  useSynchroScores(profil);

  // Références lues dans les minuteries et les promesses (toujours la dernière valeur).
  const eleveRef = useRef(eleveId);
  const convsRef = useRef(conversations);
  const enCoursRef = useRef(enCours);
  const memoireRef = useRef(memoire);
  useEffect(() => {
    eleveRef.current = eleveId;
    convsRef.current = conversations;
    enCoursRef.current = enCours;
    memoireRef.current = memoire;
  });
  const minuteries = useRef<number[]>([]);
  useEffect(() => () => minuteries.current.forEach(window.clearTimeout), []);

  const active = conversations.find(c => c.id === activeId) ?? null;

  const fixerEleve = useCallback((id: string | null) => {
    eleveRef.current = id;
    setEleveId(id);
  }, []);

  /** L'élève n'existe plus côté serveur (effacé, ou mémoire du serveur vidée) : on repart de zéro. */
  const oublierIdsLocaux = useCallback(() => {
    fixerEleve(null);
    setProfil(PROFIL_INITIAL);
    setMemoire(MEMOIRE_VIDE);
    setConversations(cs => cs.map(c => (c.serveurId ? {...c, serveurId: undefined} : c)));
  }, [fixerEleve]);

  const appliquerProfilComplet = useCallback(
    (r: ProfilCompletApi, avecHistorique: boolean) => {
      fixerEleve(r.eleve_id);
      setProfil(p => profilDepuisApi(r.profil, r.faits, p));
      setMemoire({
        etat: 'pret',
        faits: r.faits,
        retentionJours: r.retention_jours,
        avecHistorique,
        erreur: null,
      });
    },
    [fixerEleve],
  );

  const chargerMemoire = useCallback(
    async (avecHistorique = memoireRef.current.avecHistorique) => {
      const id = eleveRef.current;
      if (!id) {
        setMemoire({...MEMOIRE_VIDE, avecHistorique});
        return;
      }
      setMemoire(m => ({...m, etat: m.etat === 'pret' ? 'pret' : 'chargement', avecHistorique, erreur: null}));
      try {
        appliquerProfilComplet(await api.profilEleve(id, avecHistorique), avecHistorique);
      } catch (e) {
        if (estEleveInconnu(e)) oublierIdsLocaux();
        else setMemoire(m => ({...m, etat: 'erreur', erreur: messageErreur(e)}));
      }
    },
    [appliquerProfilComplet, oublierIdsLocaux],
  );

  // Au démarrage : le profil vient du serveur, pas du navigateur.
  useEffect(() => {
    void chargerMemoire(false);
  }, [chargerMemoire]);

  /**
   * Identifiant de l'élève côté serveur. Le serveur n'a pas de route pour créer un élève :
   * il en crée un au premier tour de /api/chat. Pour corriger le profil avant toute
   * conversation, on envoie donc un tour vide (sans message), qui ne fait que créer l'élève.
   */
  const assurerEleve = useCallback(async (): Promise<string> => {
    if (eleveRef.current) return eleveRef.current;
    const r = await api.chat({});
    fixerEleve(r.eleve_id);
    return r.eleve_id;
  }, [fixerEleve]);

  /** Appel REST sur l'élève ; s'il est inconnu du serveur, on en recrée un et on réessaie une fois. */
  const surEleve = useCallback(
    async <T,>(appel: (id: string) => Promise<T>): Promise<T> => {
      try {
        return await appel(await assurerEleve());
      } catch (e) {
        if (!estEleveInconnu(e)) throw e;
        oublierIdsLocaux();
        return appel(await assurerEleve());
      }
    },
    [assurerEleve, oublierIdsLocaux],
  );

  const corrigerFait = useCallback(
    async (cle: string, valeur: unknown) => {
      const r = await surEleve(id => api.corrigerFait(id, cle, valeur));
      appliquerProfilComplet(r, memoireRef.current.avecHistorique);
    },
    [surEleve, appliquerProfilComplet],
  );

  const confirmerFait = useCallback(
    async (faitId: number, accepte: boolean) => {
      const id = eleveRef.current;
      if (!id) return;
      try {
        appliquerProfilComplet(await api.confirmerFait(id, faitId, accepte), memoireRef.current.avecHistorique);
      } catch (e) {
        if (estEleveInconnu(e)) oublierIdsLocaux();
        throw e;
      }
    },
    [appliquerProfilComplet, oublierIdsLocaux],
  );

  const toutOublier = useCallback(async () => {
    const id = eleveRef.current;
    if (id) await api.effacerEleve(id);
    oublierIdsLocaux();
  }, [oublierIdsLocaux]);

  const ajouterMessages = useCallback(
    (convId: string, messages: Message[], patch?: (c: Conversation) => Conversation) => {
      setConversations(cs =>
        cs.map(c => {
          if (c.id !== convId) return c;
          const maj = {...c, messages: [...c.messages, ...messages], majLe: maintenant()};
          return patch ? patch(maj) : maj;
        }),
      );
    },
    [],
  );

  /** Affiche les étapes renvoyées par le serveur une à une, puis la réponse. */
  const derouler = useCallback(
    (convId: string, r: ReponseChatApi) => {
      const etapes = r.etapes;
      setEnCours({conversationId: convId, etape: etapes[0] ?? null});
      etapes.forEach((e, i) => {
        if (i === 0) return;
        minuteries.current.push(
          window.setTimeout(() => setEnCours({conversationId: convId, etape: e}), i * DELAI_ETAPE),
        );
      });
      minuteries.current.push(
        window.setTimeout(
          () => {
            const message: Message = {
              id: nouvelId(),
              role: 'assistant',
              at: maintenant(),
              blocs: r.blocs,
              suggestions: r.suggestions,
              sources: r.sources.map(depuisSourceApi),
              debug: r.debug ?? undefined,
            };
            ajouterMessages(convId, [message]);
            enCoursRef.current = null;
            setEnCours(null);
          },
          Math.max(1, etapes.length) * DELAI_ETAPE,
        ),
      );
    },
    [ajouterMessages],
  );

  /** Un tour côté serveur. `reessai` : message proposé en suggestion si le serveur ne répond pas. */
  const tour = useCallback(
    (convId: string, requete: Omit<RequeteChatApi, 'eleve_id' | 'conversation_id'>, reessai?: string) => {
      // Pendant que tawjih-api répond : « en cours », sans étape, et pas de second envoi.
      const attente: EnCours = {conversationId: convId, etape: null};
      enCoursRef.current = attente;
      setEnCours(attente);
      const conv = convsRef.current.find(c => c.id === convId);
      api
        .chat({...requete, eleve_id: eleveRef.current, conversation_id: conv?.serveurId ?? null})
        .then(r => {
          fixerEleve(r.eleve_id);
          setProfil(p => profilDepuisApi(r.profil, undefined, p));
          setConversations(cs => cs.map(c => (c.id === convId ? {...c, serveurId: r.conversation_id} : c)));
          // Ce tour a pu changer les faits : la mémoire affichée sera relue.
          if (memoireRef.current.etat === 'pret') void chargerMemoire();
          derouler(convId, r);
        })
        .catch((e: unknown) => {
          const message: Message = {
            id: nouvelId(),
            role: 'assistant',
            at: maintenant(),
            blocs: [{type: 'texte', texte: messageErreur(e)}],
            suggestions: reessai ? [reessai] : [],
          };
          ajouterMessages(convId, [message]);
          enCoursRef.current = null;
          setEnCours(null);
        });
    },
    [ajouterMessages, chargerMemoire, derouler, fixerEleve],
  );

  const envoyer = useCallback(
    (texte: string, options?: {nouvelle?: boolean}) => {
      const propre = texte.trim();
      if (!propre || enCoursRef.current) return;
      const existante = options?.nouvelle ? null : (convsRef.current.find(c => c.id === activeId) ?? null);
      const conv: Conversation = existante ?? {
        id: nouvelId(),
        titre: titreDepuis(propre),
        creeLe: maintenant(),
        majLe: maintenant(),
        messages: [],
      };
      if (!existante) {
        convsRef.current = [conv, ...convsRef.current];
        setConversations(cs => [conv, ...cs]);
        setActiveId(conv.id);
      }
      ajouterMessages(conv.id, [{id: nouvelId(), role: 'user', at: maintenant(), texte: propre}]);
      tour(conv.id, {message: propre}, propre);
    },
    [activeId, ajouterMessages, tour],
  );

  /** Marque une carte comme répondue et affiche la réponse de l'élève comme son message. */
  const repondreCarte = useCallback(
    (convId: string, messageId: string, blocId: string, label: string) => {
      const echo: Message = {id: nouvelId(), role: 'user', at: maintenant(), texte: label};
      ajouterMessages(convId, [echo], c => ({
        ...c,
        messages: c.messages.map(m =>
          m.id !== messageId
            ? m
            : {
                ...m,
                blocs: m.blocs?.map(b =>
                  (b.type === 'clarif' || b.type === 'confirmation') && b.id === blocId ? {...b, reponse: label} : b,
                ),
              },
        ),
      }));
    },
    [ajouterMessages],
  );

  const trouverCarte = useCallback((messageId: string, blocId: string) => {
    const conv = convsRef.current.find(c => c.messages.some(m => m.id === messageId));
    const bloc = conv?.messages
      .find(m => m.id === messageId)
      ?.blocs?.find(
        (b): b is Extract<Bloc, {type: 'clarif' | 'confirmation'}> =>
          (b.type === 'clarif' || b.type === 'confirmation') && b.id === blocId,
      );
    return conv && bloc && !bloc.reponse ? {conv, bloc} : null;
  }, []);

  const repondreClarif = useCallback(
    (messageId: string, blocId: string, valeur: ValeurClarif, label: string) => {
      if (enCoursRef.current) return;
      const carte = trouverCarte(messageId, blocId);
      if (!carte) return;
      repondreCarte(carte.conv.id, messageId, blocId, label);
      tour(carte.conv.id, {clarification: {bloc_id: blocId, valeur, label}});
    },
    [trouverCarte, repondreCarte, tour],
  );

  const repondreConfirmation = useCallback(
    (messageId: string, blocId: string, faitId: number, accepte: boolean) => {
      if (enCoursRef.current) return;
      const carte = trouverCarte(messageId, blocId);
      if (!carte) return;
      repondreCarte(carte.conv.id, messageId, blocId, accepte ? 'Oui, mets à jour' : 'Non, garde l’ancien');
      tour(carte.conv.id, {confirmation: {fait_id: faitId, accepte}});
    },
    [trouverCarte, repondreCarte, tour],
  );

  const value = useMemo<Tawjih>(
    () => ({
      prenom,
      eleveId,
      profil,
      memoire,
      conversations,
      active,
      enCours,
      enregistres,
      comparaison,
      reglages,
      envoyer,
      repondreClarif,
      repondreConfirmation,
      nouvelleConversation: () => {
        setActiveId(null);
        naviguer('assistant');
      },
      ouvrirConversation: id => {
        setActiveId(id);
        naviguer('assistant');
      },
      renommerConversation: (id, titre) =>
        setConversations(cs =>
          cs.map(c => (c.id === id ? {...c, titre: titre.trim() || c.titre, estTitreManuel: true} : c)),
        ),
      supprimerConversation: id => {
        setConversations(cs => cs.filter(c => c.id !== id));
        if (activeId === id) setActiveId(null);
      },
      signaler: messageId =>
        setConversations(cs =>
          cs.map(c =>
            c.messages.some(m => m.id === messageId)
              ? {...c, messages: c.messages.map(m => (m.id === messageId ? {...m, estSignale: true} : m))}
              : c,
          ),
        ),
      setPrenom: p => setPrenom(p.trim()),
      chargerMemoire,
      corrigerFait,
      confirmerFait,
      toutOublier,
      basculerEnregistre: code => {
        const present = enregistres.includes(code);
        setEnregistres(l => (present ? l.filter(c => c !== code) : [...l, code]));
        return !present;
      },
      deplacerEnregistre: (code, delta) =>
        setEnregistres(l => {
          const i = l.indexOf(code);
          const j = i + delta;
          if (i < 0 || j < 0 || j >= l.length) return l;
          const copie = [...l];
          [copie[i], copie[j]] = [copie[j], copie[i]];
          return copie;
        }),
      basculerComparaison: code => {
        if (comparaison.includes(code)) {
          setComparaison(l => l.filter(c => c !== code));
          return 'retire';
        }
        if (comparaison.length >= MAX_COMPARAISON) return 'plein';
        setComparaison(l => [...l, code]);
        return 'ajoute';
      },
      viderComparaison: () => setComparaison([]),
      setReglages,
      reinitialiser: () => {
        minuteries.current.forEach(window.clearTimeout);
        // Le serveur oublie aussi l'élève (faits, conversations, tours).
        const id = eleveRef.current;
        if (id) void api.effacerEleve(id).catch(() => undefined);
        [...Object.values(CLES), ...ANCIENNES_CLES].forEach(k => {
          try {
            localStorage.removeItem(k);
          } catch {
            // rien à effacer
          }
        });
        fixerEleve(null);
        setPrenom('');
        setProfil(PROFIL_INITIAL);
        setMemoire(MEMOIRE_VIDE);
        setConversations([]);
        setActiveId(null);
        enCoursRef.current = null;
        setEnCours(null);
        setEnregistres([]);
        setComparaison([]);
        setReglages({debug: false});
        naviguer('assistant');
      },
    }),
    [
      prenom,
      eleveId,
      profil,
      memoire,
      conversations,
      active,
      enCours,
      enregistres,
      comparaison,
      reglages,
      activeId,
      envoyer,
      repondreClarif,
      repondreConfirmation,
      chargerMemoire,
      corrigerFait,
      confirmerFait,
      toutOublier,
      fixerEleve,
    ],
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

/** Programme dont on parle en ce moment dans la conversation (dernier cité). */
export function programmeCourant(c: Conversation | null) {
  if (!c) return null;
  for (let i = c.messages.length - 1; i >= 0; i--) {
    const blocs = c.messages[i].blocs ?? [];
    for (let j = blocs.length - 1; j >= 0; j--) {
      const b = blocs[j];
      if (b.type === 'programme' || b.type === 'score' || b.type === 'seuils') return filiereParCode(b.code);
      if (b.type === 'comparaison') return filiereParCode(b.codes[0]);
    }
  }
  return null;
}

/** Profil complété : 4 étapes simples, aucune obligatoire (simple décompte pour l'affichage). */
export function completion(p: Profil) {
  const etapes = [
    {label: 'Section', estFait: p.section != null},
    {label: 'Notes', estFait: p.section != null && manquantesFg(p.section, p.notes).length === 0},
    {label: 'Intérêts', estFait: p.interets.length > 0 || p.sujetsAimes.length > 0},
    {label: 'Universités', estFait: p.universites.length > 0},
  ];
  return {etapes, faites: etapes.filter(e => e.estFait).length, total: etapes.length};
}
