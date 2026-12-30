import test from 'node:test';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {check, plan, simulate, replay, defaults, draw, metrics} from '../../bloxed/assets/threejs-mockup/gameplay/replay.mjs';
import {coverage, inspect} from '../../bloxed/assets/threejs-mockup/gameplay/scene.mjs';

test('six cadences preserve input timestamps, one held press, the moving contact and release distance', () => {
  const courses = plan();
  assert.equal(courses.length, 6);
  assert.deepEqual(check(courses.map(simulate)), []);
  for (const {fps, hitch, times} of courses) {
    assert.equal(times.includes(500), !hitch);
    for (const mode of ['landing', 'ledge']) {
      const run = replay(defaults, mode, fps, hitch);
      assert.equal(run.at(-1).jump, mode === 'landing' ? 500 : 580);
      assert.equal(replay({...defaults, grace:0, buffer:0}, mode, fps, hitch).at(-1).jump, null);
    }
    const hit = replay(defaults, 'impact', fps, hitch);
    assert.equal(hit.at(-1).paused, 60);
    assert.equal(hit.at(-1).sparks.length, 0);
    assert.ok(hit.some(f => f.sparks.length === 22));
  }
});
test('the checker trips on every independent fault, incomplete evidence and duplicate schedules', () => {
  for (const [field, value] of Object.entries({landing:[0,0],ledge:[2,0],travel:[0.25,3,10.96],driftPx:1,peakPx:0,
      hits:[true,true,false],damage:['held','held','crossing']})) {
    const runs = plan().map(simulate);
    runs[5][field] = value;
    assert.deepEqual(check(runs).map(r => r.field), [field]);
    delete runs[5][field];
    assert.equal(check(runs).length, 1);
  }
  assert.throws(() => check([]));
  assert.throws(() => check(Array(6).fill(simulate(plan()[0]))));
  for (const damage of [['early','crossing','held'],['held'],['late','crossing','held']]) {
    const runs = plan().map(simulate);
    runs[0].damage = damage;
    assert.equal(check(runs).length, 1);
  }
});

const camera = {aspect:1,fov:90,quads:[[0,0,1,2,2]]};
test('camera clips offscreen and behind, scales with distance and adds simultaneous effects', () => {
  const got = quads => coverage({...camera,quads});
  assert.ok(Math.abs(got([[0,0,2,2,2]])-0.25)<1e-8);
  assert.ok(Math.abs(got([[1,0,1,2,2]])-0.5)<1e-8);
  assert.equal(got([[0,0,-1,2,2],[3,0,1,2,2]]),0);
  assert.equal(inspect({budget:1.5,frames:[{...camera,ms:0,quads:[...camera.quads,...camera.quads]}]}).findings[0].issue,'overdraw');
  assert.throws(() => got([[1]]));
  assert.throws(() => inspect({budget:1,frames:[]}));
});
test('pacing at the boundary exposes churn, disappearing landmarks, pops and flicker', () => {
  function findings(change) {
    const frames = [9,11,9,11,9,11].map((distance,i) => ({...camera,ms:i*50,
      landmark:{distance,lod:'near',required:true,loaded:true,visible:true,area:12/distance**2,luma:0.3,...change(i)}}));
    return inspect({budget:1.5,frames}).findings.map(r=>r.issue);
  }
  assert.deepEqual(findings(()=>({})),[]);
  for (const [issue, fields] of Object.entries({'detail churn':{lod:'far'},'streaming churn':{loaded:false},
    'missing landmark':{visible:false},'silhouette pop':{area:0.4},'surface flicker':{luma:0.8}}))
    assert.ok(findings(i => i%2 ? fields : {}).includes(issue),issue);
});
test('standalone preview is self contained and all three modes draw and measure', () => {
  const html = execFileSync(process.execPath,['../../bloxed/assets/threejs-mockup/gameplay/cli.mjs','preview'],
    {cwd:new URL('.',import.meta.url),encoding:'utf8'});
  assert.ok(html.includes('export function replay'));
  assert.ok(!html.includes('/* replay */'));
  for (const mode of ['landing','ledge','impact']) {
    let count=0;
    const context = {setTransform(){},clearRect(){},fillRect(){count++}};
    const frame = replay(defaults,mode,60,false)[54];
    draw({getContext:()=>context,width:720,height:400},frame,mode,{});
    assert.ok(count>20);
    assert.equal(metrics(frame,mode).length,5);
  }
});

test('a counted jump still fails on a low apex, early return or short landing', () => {
  for (const mode of ['landing','ledge']) for (const field of ['peak','airMs','landingX']) {
    const runs = plan().map(simulate);
    runs[0].arcs[mode][field] *= 0.51;
    assert.deepEqual(check(runs).map(r=>r.field), ['arcs.'+mode+'.'+field]);
    delete runs[0].arcs[mode][field];
    assert.equal(check(runs).length, 1);
  }
});
