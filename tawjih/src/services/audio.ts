/** WAV PCM 16 bits mono : le service OmniASR reçoit le même format que test.wav. */
export function encoderWav(canaux: Float32Array[], frequence: number): ArrayBuffer {
  const taille = canaux[0]?.length ?? 0;
  const tampon = new ArrayBuffer(44 + taille * 2);
  const vue = new DataView(tampon);
  const texte = (position: number, valeur: string) => {
    for (let i = 0; i < valeur.length; i++) vue.setUint8(position + i, valeur.charCodeAt(i));
  };
  texte(0, 'RIFF');
  vue.setUint32(4, 36 + taille * 2, true);
  texte(8, 'WAVE');
  texte(12, 'fmt ');
  vue.setUint32(16, 16, true);
  vue.setUint16(20, 1, true);
  vue.setUint16(22, 1, true);
  vue.setUint32(24, frequence, true);
  vue.setUint32(28, frequence * 2, true);
  vue.setUint16(32, 2, true);
  vue.setUint16(34, 16, true);
  texte(36, 'data');
  vue.setUint32(40, taille * 2, true);
  for (let i = 0; i < taille; i++) {
    const moyenne = canaux.reduce((somme, canal) => somme + canal[i], 0) / canaux.length;
    const echantillon = Math.max(-1, Math.min(1, moyenne));
    vue.setInt16(44 + i * 2, Math.round(echantillon * (echantillon < 0 ? 32768 : 32767)), true);
  }
  return tampon;
}

export async function versWav(enregistrement: Blob): Promise<Blob> {
  const contexte = new AudioContext({sampleRate: 16000});
  try {
    const audio = await contexte.decodeAudioData(await enregistrement.arrayBuffer());
    const canaux = Array.from({length: audio.numberOfChannels}, (_, i) => audio.getChannelData(i));
    return new Blob([encoderWav(canaux, audio.sampleRate)], {type: 'audio/wav'});
  } finally {
    await contexte.close();
  }
}
