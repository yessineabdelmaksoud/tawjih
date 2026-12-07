import {useEffect, useState} from 'react';
import {HStack, VStack} from '@astryxdesign/core/Layout';
import {Text} from '@astryxdesign/core/Text';
import {Badge} from '@astryxdesign/core/Badge';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {Card} from '@astryxdesign/core/Card';
import {Icon} from '@astryxdesign/core/Icon';
import {Divider} from '@astryxdesign/core/Divider';
import {Collapsible} from '@astryxdesign/core/Collapsible';
import {AlertDialog} from '@astryxdesign/core/AlertDialog';
import {Switch} from '@astryxdesign/core/Switch';
import {Timestamp} from '@astryxdesign/core/Timestamp';
import {useToast} from '@astryxdesign/core/Toast';

import {STATUT_INFO, type StatutFait} from '../data/affichage';
import type {FaitApi} from '../services/api';
import {useTawjih} from '../state/store';
import {I} from '../ui/icons';
import {EmptyState, LoadingState} from './etats';
import {useEstMobile} from './shell';

const STATUTS: StatutFait[] = ['confirme', 'deduit', 'a_confirmer'];

/** D'où vient un fait (champ `source` du serveur), en une phrase. */
const SOURCE_LABEL: Record<string, string> = {
  message: 'Dit dans une conversation',
  deduit_du_message: 'Déduit d’un de tes messages',
  choix: 'Choisi dans une carte de la conversation',
  correction: 'Corrigé dans ton profil',
};

function BadgeStatut({statut}: {statut: StatutFait}) {
  const conf = {
    confirme: {variant: 'success', icone: I.AuDessus},
    deduit: {variant: 'info', icone: I.Info},
    a_confirmer: {variant: 'warning', icone: I.Question},
  } as const;
  const c = conf[statut] ?? conf.deduit;
  return <Badge variant={c.variant} icon={<Icon icon={c.icone} size="sm" />} label={STATUT_INFO[statut]?.label ?? statut} />;
}

const estActif = (f: FaitApi) => f.remplace_par == null && !f.rejete;

/** Ce que Tawjih (le serveur) a retenu, séparé du profil, avec statut et contrôle complet. */
export function MemoryManager({onCorriger}: {onCorriger: () => void}) {
  const {memoire, chargerMemoire, corrigerFait, confirmerFait, toutOublier} = useTawjih();
  const toast = useToast();
  const [aOublier, setAOublier] = useState<FaitApi | null>(null);
  const [estToutOublier, setToutOublier] = useState(false);
  const [occupe, setOccupe] = useState(false);
  const estMobile = useEstMobile();

  // La mémoire est relue au serveur à chaque ouverture.
  useEffect(() => {
    void chargerMemoire();
  }, [chargerMemoire]);

  /** Lance une action sur le serveur ; un message court en cas de succès ou d'échec. */
  const agir = async (action: () => Promise<void>, succes: string) => {
    setOccupe(true);
    try {
      await action();
      toast({body: succes});
    } catch (e) {
      toast({body: e instanceof Error ? e.message : 'L’action n’a pas pu être faite.'});
    } finally {
      setOccupe(false);
    }
  };

  const faits = [...memoire.faits].sort(
    (a, b) => Number(estActif(b)) - Number(estActif(a)) || b.cree_le.localeCompare(a.cree_le),
  );
  const actifs = memoire.faits.filter(estActif);
  const retention =
    memoire.retentionJours != null
      ? `Tes conversations sont effacées du serveur ${memoire.retentionJours} jours après leur début. Ce qui est retenu ici reste jusqu’à ce que tu le corriges ou l’effaces.`
      : null;

  return (
    <VStack gap={5}>
      <Collapsible
        defaultIsOpen={false}
        trigger={<Text weight="medium">Comment Tawjih décide quoi retenir</Text>}>
        <VStack gap={3} paddingBlockStart={2}>
          {STATUTS.map(s => (
            <HStack key={s} gap={2} vAlign="center" wrap="wrap">
              <BadgeStatut statut={s} />
              <Text>{STATUT_INFO[s].explication}</Text>
            </HStack>
          ))}
          <Text color="secondary">
            Tawjih ne retient que ta section, tes notes, tes intérêts, tes goûts, tes universités,
            ton gouvernorat et ta mobilité. Ce que tu ressens (stress, peur) et ton prénom ne sont
            jamais envoyés ni retenus.
          </Text>
          {retention ? <Text color="secondary">{retention}</Text> : null}
        </VStack>
      </Collapsible>

      {memoire.etat === 'chargement' ? (
        <LoadingState label="Je relis ce que Tawjih a retenu…" />
      ) : memoire.etat === 'erreur' ? (
        <Banner
          status="error"
          title="La mémoire n’a pas pu être lue"
          description={memoire.erreur ?? 'Le serveur n’a pas répondu.'}
          endContent={<Button label="Réessayer" onClick={() => void chargerMemoire()} />}
        />
      ) : faits.length === 0 ? (
        <EmptyState
          icon={I.Historique}
          title="Tawjih n’a rien retenu pour l’instant"
          description="Au fil des conversations, ce que tu dis de ta section, de tes notes et de tes goûts apparaîtra ici. Tu pourras toujours le corriger ou l’effacer."
          isCompact
        />
      ) : (
        <Card padding={estMobile ? 4 : 5}>
          <VStack as="ul" gap={5} aria-label="Ce que Tawjih a retenu">
            {faits.map((f, i) => {
              const actif = estActif(f);
              return (
                <VStack as="li" key={f.id} gap={3}>
                  {i > 0 ? <Divider /> : null}
                  <VStack gap={1}>
                    <HStack gap={2} vAlign="center" wrap="wrap">
                      <Text weight="semibold" color={actif ? undefined : 'secondary'} dir="auto">
                        {f.libelle}
                      </Text>
                      {actif ? (
                        <BadgeStatut statut={f.statut} />
                      ) : (
                        <Badge variant="neutral" label={f.rejete ? 'Refusé ou effacé' : 'Remplacé'} />
                      )}
                    </HStack>
                    <Text type="supporting" color="secondary">
                      {`${SOURCE_LABEL[f.source] ?? f.source} · `}
                      <Timestamp value={f.cree_le} format="date" />
                    </Text>
                  </VStack>
                  {actif ? (
                    <HStack gap={2} wrap="wrap">
                      {f.statut === 'a_confirmer' ? (
                        <>
                          <Button
                            label="Oui, mets à jour"
                            icon={<Icon icon={I.Ok} />}
                            isDisabled={occupe}
                            onClick={() =>
                              void agir(() => confirmerFait(f.id, true), 'C’est noté, ton profil est à jour.')
                            }
                          />
                          <Button
                            variant="ghost"
                            label="Non, garde l’ancien"
                            isDisabled={occupe}
                            onClick={() =>
                              void agir(() => confirmerFait(f.id, false), 'D’accord, Tawjih garde l’ancienne valeur.')
                            }
                          />
                        </>
                      ) : null}
                      {f.statut === 'deduit' ? (
                        <Button
                          label="Confirmer"
                          icon={<Icon icon={I.Ok} />}
                          isDisabled={occupe}
                          onClick={() =>
                            void agir(() => corrigerFait(f.cle, f.valeur), 'C’est confirmé. Tawjih en tiendra compte.')
                          }
                        />
                      ) : null}
                      {f.statut !== 'a_confirmer' && (f.cle === 'section' || f.cle.startsWith('note:')) ? (
                        <Button
                          variant="ghost"
                          label="Corriger"
                          icon={<Icon icon={I.Renommer} />}
                          onClick={onCorriger}
                        />
                      ) : null}
                      {f.statut !== 'a_confirmer' ? (
                        <Button
                          variant="ghost"
                          label="Effacer"
                          icon={<Icon icon={I.Supprimer} />}
                          isDisabled={occupe}
                          onClick={() => setAOublier(f)}
                        />
                      ) : null}
                    </HStack>
                  ) : null}
                </VStack>
              );
            })}
          </VStack>
        </Card>
      )}

      {memoire.etat === 'pret' ? (
        <Switch
          label="Afficher l’historique"
          description="Montre aussi les informations remplacées ou refusées."
          value={memoire.avecHistorique}
          onChange={v => void chargerMemoire(v)}
        />
      ) : null}

      {memoire.etat === 'pret' ? (
        <HStack>
          <Button
            variant="destructive"
            label="Tout oublier"
            icon={<Icon icon={I.Supprimer} />}
            isDisabled={occupe}
            onClick={() => setToutOublier(true)}
          />
        </HStack>
      ) : null}

      <AlertDialog
        isOpen={aOublier != null}
        onOpenChange={o => !o && setAOublier(null)}
        title="Effacer ce souvenir ?"
        description={`« ${aOublier?.libelle ?? ''} » sera retiré de ce que Tawjih sait de toi et de ton profil.`}
        actionLabel="Effacer"
        cancelLabel="Annuler"
        onAction={() => {
          const f = aOublier;
          setAOublier(null);
          if (f) void agir(() => corrigerFait(f.cle, null), 'C’est effacé.');
        }}
      />
      <AlertDialog
        isOpen={estToutOublier}
        onOpenChange={setToutOublier}
        title="Tout oublier ?"
        description={`Le serveur de Tawjih efface tout ce qu’il sait de toi : ${actifs.length} information${actifs.length > 1 ? 's' : ''} retenue${actifs.length > 1 ? 's' : ''}, tes conversations et ton profil. Cette action est définitive. Les conversations déjà affichées restent visibles dans ce navigateur ; tu peux les supprimer depuis l’historique.`}
        actionLabel="Tout oublier"
        cancelLabel="Annuler"
        onAction={() => {
          setToutOublier(false);
          void agir(toutOublier, 'Tawjih a tout oublié.');
        }}
      />
    </VStack>
  );
}
