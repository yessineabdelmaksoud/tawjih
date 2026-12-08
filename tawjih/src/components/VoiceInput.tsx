import {useEffect, useRef, useState} from 'react';
import {Button} from '@astryxdesign/core/Button';
import {FileInput} from '@astryxdesign/core/FileInput';
import {Icon} from '@astryxdesign/core/Icon';
import {HStack, VStack} from '@astryxdesign/core/Layout';
import {Text} from '@astryxdesign/core/Text';

import {api, ErreurApi} from '../services/api';
import {versWav} from '../services/audio';
import {I} from '../ui/icons';

type Etat = 'repos' | 'permission' | 'enregistrement' | 'transcription';

export function VoiceInput({isDisabled, onTexte, onBusyChange}: {
  isDisabled: boolean;
  onTexte: (texte: string) => void;
  onBusyChange: (occupe: boolean) => void;
}) {
  const [etat, setEtat] = useState<Etat>('repos');
  const [configure, setConfigure] = useState<boolean | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [importer, setImporter] = useState(false);
  const [fichier, setFichier] = useState<File | null>(null);
  const actif = useRef(false);
  const sequence = useRef(0);
  const micro = useRef<MediaStream | null>(null);
  const enregistreur = useRef<MediaRecorder | null>(null);
  const requete = useRef<AbortController | null>(null);
  const minuterie = useRef<number | null>(null);

  function libererMicro() {
    if (minuterie.current != null) window.clearTimeout(minuterie.current);
    minuterie.current = null;
    if (enregistreur.current) {
      enregistreur.current.onstop = null;
      enregistreur.current.ondataavailable = null;
      enregistreur.current.onerror = null;
      if (enregistreur.current.state !== 'inactive') enregistreur.current.stop();
    }
    enregistreur.current = null;
    micro.current?.getTracks().forEach(piste => piste.stop());
    micro.current = null;
  }

  function annulerRequete() {
    requete.current?.abort();
    requete.current = null;
  }

  function arreterTout() {
    sequence.current++;
    annulerRequete();
    libererMicro();
  }

  useEffect(() => {
    actif.current = true;
    const controle = new AbortController();
    api.sante(controle.signal).then(s => setConfigure(s.stt_disponible)).catch(() => {
      if (!controle.signal.aborted) setConfigure(false);
    });
    return () => {
      actif.current = false;
      controle.abort();
      arreterTout();
      onBusyChange(false);
    };
  }, [onBusyChange]);

  function changerEtat(suivant: Etat) {
    setEtat(suivant);
    onBusyChange(suivant !== 'repos');
  }

  function annuler() {
    arreterTout();
    changerEtat('repos');
  }

  async function transcrire(audio: Blob, convertir: boolean, id: number) {
    changerEtat('transcription');
    const controle = new AbortController();
    requete.current = controle;
    try {
      const wav = convertir ? await versWav(audio) : audio;
      if (controle.signal.aborted || !actif.current || id !== sequence.current) return;
      const reponse = await api.transcrire(wav, controle.signal);
      if (actif.current && id === sequence.current) onTexte(reponse.text);
    } catch (e) {
      if (!controle.signal.aborted && actif.current && id === sequence.current) {
        setErreur(e instanceof ErreurApi ? e.message : 'Cet audio n’a pas pu être transcrit. Réessaie avec un fichier WAV.');
      }
    } finally {
      if (actif.current && id === sequence.current) {
        requete.current = null;
        changerEtat('repos');
      }
    }
  }

  async function demarrer() {
    setErreur(null);
    if (!window.isSecureContext) {
      setErreur('Le micro nécessite HTTPS. Ouvre l’adresse HTTPS de Tawjih sur ton téléphone.');
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      setErreur('Ce navigateur ne permet pas l’enregistrement. Tu peux importer un fichier WAV.');
      return;
    }
    const id = ++sequence.current;
    changerEtat('permission');
    try {
      const flux = await navigator.mediaDevices.getUserMedia({audio: true});
      if (!actif.current || id !== sequence.current) {
        flux.getTracks().forEach(piste => piste.stop());
        return;
      }
      micro.current = flux;
      const mimeType = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4']
        .find(type => MediaRecorder.isTypeSupported(type));
      const recorder = new MediaRecorder(flux, mimeType ? {mimeType} : undefined);
      enregistreur.current = recorder;
      const morceaux: Blob[] = [];
      recorder.ondataavailable = e => { if (e.data.size) morceaux.push(e.data); };
      recorder.onerror = () => {
        if (!actif.current || id !== sequence.current) return;
        libererMicro();
        setErreur('L’enregistrement a échoué. Réessaie ou importe un fichier WAV.');
        changerEtat('repos');
      };
      recorder.onstop = () => {
        const audio = new Blob(morceaux, {type: recorder.mimeType});
        libererMicro();
        if (actif.current && id === sequence.current) void transcrire(audio, true, id);
      };
      recorder.start(1000);
      changerEtat('enregistrement');
      minuterie.current = window.setTimeout(() => {
        if (recorder.state === 'recording') recorder.stop();
      }, 60000);
    } catch (e) {
      if (!actif.current || id !== sequence.current) return;
      libererMicro();
      setErreur(e instanceof DOMException && e.name === 'NotAllowedError'
        ? 'Accès au micro refusé. Autorise-le dans ton navigateur ou importe un fichier WAV.'
        : 'Le micro n’est pas disponible. Tu peux importer un fichier WAV.');
      changerEtat('repos');
    }
  }

  const occupe = etat !== 'repos';
  const enregistrement = etat === 'enregistrement';
  return (
    <VStack gap={1}>
      <HStack gap={2} wrap="wrap" vAlign="center">
        <Button
          size="sm"
          variant={enregistrement ? 'destructive' : 'ghost'}
          label={enregistrement ? 'Arrêter et transcrire' : 'Dicter'}
          icon={<Icon icon={enregistrement ? I.Arreter : I.Microphone} size="sm" />}
          isLoading={etat === 'permission' || etat === 'transcription'}
          isDisabled={isDisabled || configure !== true}
          onClick={() => {
            if (enregistrement) {
              if (enregistreur.current?.state === 'recording') enregistreur.current.stop();
            }
            else void demarrer();
          }}
        />
        {occupe ? (
          <Button size="sm" variant="ghost" label="Annuler" onClick={annuler} />
        ) : (
          <Button size="sm" variant="ghost" label="Importer un WAV"
            isDisabled={isDisabled || configure !== true}
            onClick={() => { setImporter(!importer); setErreur(null); }} />
        )}
      </HStack>
      {importer ? (
        <FileInput label="Audio à transcrire" value={fichier} accept="audio/wav,audio/x-wav,.wav"
          maxSize={10 * 1024 * 1024} isDisabled={isDisabled || occupe || configure !== true}
          description="WAV PCM 16 bits, 60 secondes et 10 Mo maximum."
          onChange={selection => {
            const choix = Array.isArray(selection) ? selection[0] ?? null : selection;
            setFichier(choix);
            setErreur(null);
            if (choix) void transcrire(choix, false, ++sequence.current);
          }} />
      ) : null}
      {occupe ? (
        <Text type="supporting" color="secondary" role="status">
          {etat === 'permission' ? 'Autorise le micro pour commencer.' : enregistrement
            ? 'Enregistrement en cours… 60 secondes maximum.' : 'Transcription en cours…'}
        </Text>
      ) : null}
      {erreur ? <Text type="supporting" role="alert">{erreur}</Text> : null}
      <Text type="supporting" color="secondary">
        {configure === true ? 'Audio envoyé au service vocal. Relis la transcription avant de l’envoyer.'
          : configure === false ? 'Saisie vocale en attente de configuration.' : 'Vérification de la saisie vocale…'}
      </Text>
    </VStack>
  );
}
