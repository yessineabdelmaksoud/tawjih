// Fait passer le jeu d'évaluation (../tawjih-eval/cas/*.jsonl) dans le chemin réel du front :
// message → /api/comprendre → réponse construite par services/assistant.ts. La question prédite est
// celle que le front pose vraiment (bloc de clarification), ce qui vérifie qu'il suit la politique
// du serveur.
//
// Usage (depuis tawjih/, avec tawjih-api lancé sur :8000) :
//   node scripts/eval-reference.mjs [--local] [sortie.jsonl]
//     défaut   : compréhension tawjih-api → ../tawjih-eval/resultats/front.jsonl
//     --local  : ancienne compréhension locale du front (référence) → resultats/reference.jsonl
// Écrit une prédiction par cas, au format attendu par `tawjih-eval noter`.

import {readFileSync, readdirSync, writeFileSync, mkdirSync} from 'node:fs';
import {dirname, join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createServer} from 'vite';

const ici = dirname(fileURLToPath(import.meta.url));
const racine = resolve(ici, '..');
const args = process.argv.slice(2);
const local = args.includes('--local');
const dossierCas = resolve(process.env.TAWJIH_EVAL_CAS ?? resolve(racine, '../tawjih-eval/cas'));
const sortie = resolve(
  args.find(a => !a.startsWith('--')) ??
    resolve(racine, `../tawjih-eval/resultats/${local ? 'reference' : 'front'}.jsonl`),
);

process.env.VITE_API_URL ??= 'http://localhost:8000';

const vite = await createServer({
  root: racine,
  logLevel: 'error',
  server: {middlewareMode: true, hmr: false},
  appType: 'custom',
});

try {
  const catalogue = await vite.ssrLoadModule('/src/state/catalogue.ts');
  const logique = await vite.ssrLoadModule('/src/data/logique.ts');
  const assistant = await vite.ssrLoadModule('/src/services/assistant.ts');
  await catalogue.chargerCatalogue();
  if (catalogue.toutesFilieres().length === 0) throw new Error('catalogue vide : tawjih-api tourne-t-il sur :8000 ?');

  const cas = readdirSync(dossierCas)
    .filter(f => f.endsWith('.jsonl'))
    .flatMap(f => readFileSync(join(dossierCas, f), 'utf8').split('\n').filter(l => l.trim()).map(l => JSON.parse(l)));

  let replis = 0;
  const lignes = [];
  for (const c of cas) {
    const profil = {
      prenom: 'Élève',
      section: c.profil?.section ?? null,
      annee: 2026,
      notes: {...(c.profil?.notes ?? {})},
      interets: [...(c.profil?.interets ?? [])],
      universites: [],
      mobilite: 'peut_bouger',
      provenance: {},
    };
    let comp, r;
    if (local) {
      comp = logique.comprendre(c.message);
      r = assistant.repondreDepuis(comp, profil);
    } else {
      ({c: comp, ...r} = await assistant.repondreMessage(c.message, profil, c.historique ?? []));
      if (comp.source === 'local') replis += 1;
    }
    const clarif = (r.contenu.blocs ?? []).find(b => b.type === 'clarif');
    const estCode = s => /^\d{5}$/.test(s.cle);
    lignes.push({
      id: c.id,
      intention: comp.intention,
      section: comp.section,
      notes: comp.notes ?? {},
      sujets: comp.sujets.filter(s => !estCode(s)).map(s => s.cle),
      codes: comp.sujets.filter(estCode).map(s => s.cle),
      ville: comp.ville,
      interets: comp.interets ?? [],
      nombre: comp.nombre,
      sens_nombre: comp.sensNombre ?? (comp.nombre != null ? 'inconnu' : null),
      question: clarif?.mode ?? null,
      hors_guide: comp.horsGuide ?? false,
    });
  }

  mkdirSync(dirname(sortie), {recursive: true});
  writeFileSync(sortie, lignes.map(l => JSON.stringify(l)).join('\n') + '\n');
  console.log(`${lignes.length} prédictions → ${sortie}`);
  if (replis) console.warn(`⚠ ${replis} cas compris en local : tawjih-api n'a pas répondu.`);
} finally {
  await vite.close();
}
