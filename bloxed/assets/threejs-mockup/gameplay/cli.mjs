import {readFileSync} from 'node:fs';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {check, plan, simulate} from './replay.mjs';
import {inspect} from './scene.mjs';

const [command, file, ...rest] = process.argv.slice(2);
const read = name => readFileSync(new URL(name, import.meta.url), 'utf8');
const input = () => JSON.parse(readFileSync(file || 0, 'utf8'));
function report(value) {
  console.log(JSON.stringify(value, null, 2));
  if (value.findings?.length) process.exitCode = 1;
}
try {
  switch (command) {
    case 'plan': report(plan()); break;
    case 'sample': report({source: 'simulation', runs: plan().map(simulate)}); break;
    case 'check': {
      const {source, runs} = input();
      if (typeof source !== 'string' || !source.trim()) throw Error('Identify the source of the observations.');
      report({source, findings: check(runs)});
      break;
    }
    case 'scene': report(inspect(input())); break;
    case 'surfaces': {
      const child = spawnSync('python3', ['-B', fileURLToPath(new URL('surfaces.py', import.meta.url)), file, ...rest], {stdio:'inherit'});
      if (child.error) throw child.error;
      process.exitCode = child.status ?? 2;
      break;
    }
    case 'preview': console.log(read('preview.html').replace('/* replay */', () => read('replay.mjs'))); break;
    default: throw Error('Use plan, sample, check [runs.json], scene [pass.json], surfaces model.glb or preview.');
  }
} catch (error) {
  console.error(error.message);
  process.exitCode = 2;
}
