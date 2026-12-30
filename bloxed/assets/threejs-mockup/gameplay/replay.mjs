// Milliseconds on a shared clock. A hitch merges updates without moving input timestamps.
export function clock(fps, hitch) {
  const times = [];
  for (let i = 0; i <= fps * 2; i++) {
    const t = i * 1000 / fps;
    if (!hitch || t <= 400 || t >= 550) times.push(t);
  }
  return times;
}

export const controls = {
  buffer: ['Jump buffer', 'ms', 0, 200, 10, 100],
  grace: ['Ledge grace', 'ms', 0, 200, 10, 100],
  ramp: ['Acceleration time', 'ms', 50, 500, 10, 160],
  damping: ['Camera response', 'per second', 2, 24, 1, 12],
  shake: ['Shake strength', 'px', 0, 12, 1, 4],
  stop: ['Hit stop', 'ms', 0, 150, 10, 60],
  particles: ['Burst size', 'particles', 0, 80, 1, 22],
};
export const defaults = Object.fromEntries(Object.entries(controls).map(([key, row]) => [key, row[5]]));
export const original = {...defaults, buffer:0, grace:0, damping:5, shake:0, stop:0, particles:5};
export const modes = {
  landing: 'Press jump 80 ms before landing.',
  ledge: 'Press jump 80 ms after leaving the ledge.',
  impact: 'Run into the target and follow the impact.',
};

// Integrate the linear ramp exactly, including a frame spanning the end of acceleration.
function distance(t, ramp) {
  return 0.008 * (t < ramp ? t * t / (2 * ramp) : t - ramp / 2);
}

export function replay(settings, mode, fps, hitch, offset = 80) {
  const {buffer, grace, ramp, damping, shake, stop, particles} = settings;
  const press = mode === 'landing' ? 500 - offset : 500 + offset;
  const contact = 750 + ramp / 2; // Six studs at eight studs per second, allowing for acceleration.
  let jump = null, camera = 0, previous = 0, pending = null;
  let pressed = false;
  return clock(fps, hitch).map(t => {
    // Keep the edge until its first eligible instant. Process both events in timestamp
    // order even if a single update covers the press, the landing and the expiry.
    if (!pressed && t >= press && mode !== 'impact') {
      pressed = true;
      pending = press;
    }
    if (pending !== null && t >= 500) {
      if (mode === 'landing' ? pending + buffer >= 500 : pending <= 500 + grace) jump = Math.max(500, pending);
      pending = null;
    }
    const impact = mode === 'impact' ? t - contact : -1;
    const paused = Math.min(stop, Math.max(0, impact));
    const x = distance(Math.min(t - paused, 1450), ramp);
    camera += (x - camera) * (1 - Math.exp(-damping * (t - previous) / 1000));
    previous = t;
    const fall = mode === 'ledge' ? Math.max(0, (jump ?? t) - 500) : 0;
    const age = jump === null ? 0 : t - jump;
    const floor = mode === 'ledge' && (jump === null || x < distance(500, ramp) + 2.5) ? -5 : 0;
    const y = Math.max(floor, (mode === 'landing' && t < 500 ? 3 * (1 - (t / 500) ** 2) : 0)
      - 0.000018 * fall ** 2 + age * (0.014 - 0.000018 * age));
    const shakePx = impact < 0 ? 0 : shake * Math.max(0, 1 - impact / 480) ** 2 * Math.sin(impact / 18);
    const sparks = [];
    if (impact >= 0 && impact < 620) {
      for (let i = 0; i < particles; i++) {
        const angle = i * 2.4, radius = impact * (0.06 + (i % 7) * 0.019);
        sparks.push([Math.cos(angle) * radius, Math.sin(angle) * radius + impact ** 2 * 0.00015]);
      }
    }
    return {t, x, y, camera, shakePx, jump, paused, sparks, impact, edge: distance(500, ramp)};
  });
}

// A fixed course which an independent driver can replay. Return observations only, never expected values.
export function plan() {
  return [30, 60, 120].flatMap(fps => [false, true].map(hitch => ({
    fps, hitch, times: clock(fps, hitch), ramp: 160, speed: 8, release: 1450, shakeAt: 830, shakePx: 4, hitStop: 60, settleBy: 2000, travelAt: [100, 400, 2000],
    groundChange: 500, window: 100, offsets: [99, 101], holdUntil: 2000,
    shots: [24, 120, 480].map(speed => ({speed, wall: 9.17, thickness: 0.04})),
    swing: {start: 450, end: 550, reach: 1, targets: [
      {id: 'early', x: 0, velocity: 4}, {id: 'held', x: 0, velocity: 0},
      {id: 'crossing', x: -15, velocity: 30}, {id: 'late', x: -4, velocity: 4},
    ]},
  })));
}

function intersects(x, velocity, from, to, low, high) {
  const a = x + velocity * from / 1000, b = x + velocity * to / 1000;
  return Math.min(a, b) <= high && Math.max(a, b) >= low;
}

// Sample from takeoff, excluding the approach fall. The ledge jump starts below the platform.
export function trajectory(frames) {
  const start = frames.findIndex(f => f.jump !== null);
  if (start < 0) return null;
  let peak = -Infinity;
  for (const f of frames.slice(start)) {
    peak = Math.max(peak, f.y);
    if (peak > 0 && f.y <= 0) return {peak, airMs: f.t - f.jump, landingX: f.x};
  }
  return null;
}

export function simulate(course) {
  const {fps, hitch, offsets, times, shots, swing} = course;
  const tuning = {...defaults, buffer: course.window, grace: course.window, ramp: course.ramp, shake: course.shakePx, stop: course.hitStop};
  const steps = times.slice(1).map((to, i) => [times[i], to]);
  const jumps = mode => offsets.map(offset => {
    const frames = replay(tuning, mode, fps, hitch, offset);
    return frames.filter((f, i) => f.jump !== null && frames[i - 1]?.jump === null).length;
  });
  const arcs = Object.fromEntries(['landing', 'ledge'].map(mode =>
    [mode, trajectory(replay(tuning, mode, fps, hitch, offsets[0]))]));
  const frames = replay(tuning, 'impact', fps, hitch);
  const damage = new Set();
  for (const [from, to] of steps) {
    const a = Math.max(from, swing.start), b = Math.min(to, swing.end);
    if (a >= b) continue;
    for (const target of swing.targets) {
      if (intersects(target.x, target.velocity, a, b, -swing.reach, swing.reach)) damage.add(target.id);
    }
  }
  return {fps, hitch, arcs, landing: jumps('landing'), ledge: jumps('ledge'),
    travel: course.travelAt.map(t => frames.find(f => f.t === t).x),
    driftPx: frames.at(-1).shakePx, peakPx: Math.max(...frames.map(f => Math.abs(f.shakePx))),
    hits: shots.map(({speed, wall, thickness}) => steps.some(([a, b]) => intersects(0, speed, a, b, wall, wall + thickness))),
    damage: [...damage].sort()};
}

export function check(runs) {
  if (!Array.isArray(runs) || runs.length !== 6) throw Error('Supply all six replay runs.');
  const findings = [];
  for (const {fps, hitch} of plan()) {
    const run = runs.find(r => r.fps === fps && r.hitch === hitch);
    if (!run) throw Error('Missing run for ' + fps + ' fps with hitch ' + hitch);
    const require = (valid, field, expected) => {
      if (!valid) findings.push({fps, hitch, field, expected, observed: run[field] ?? null});
    };
    for (const [field, expected] of Object.entries({landing: [1, 0], ledge: [1, 0], hits: [true, true, true], damage: ['crossing', 'held']})) {
      const got = field === 'damage' && Array.isArray(run.damage) ? [...run.damage].sort() : run[field];
      require(JSON.stringify(got) === JSON.stringify(expected), field, expected);
    }
    // Reference roots of the ballistic curve in ms. Ground contact is sampled on the next update.
    for (const [mode, peak, air, launch] of [['landing', 2.7222, 777.778, 500], ['ledge', 2.5458, 764.965, 599]]) {
      const flight = run.arcs?.[mode];
      const ground = Math.ceil((launch + air) * fps / 1000) * 1000 / fps;
      for (const [key, expected, tolerance] of [['peak', peak, 0.02], ['airMs', ground - launch, 1], ['landingX', (ground - 80) * 0.008, 0.02]]) {
        const observed = flight?.[key];
        if (!Number.isFinite(observed) || Math.abs(observed - expected) > tolerance)
          findings.push({fps, hitch, field: 'arcs.' + mode + '.' + key, expected, tolerance, observed: observed ?? null});
      }
    }
    const travel = [0.25, 2.56, 10.96];
    require(Array.isArray(run.travel) && run.travel.length === 3 && travel.every((x, i) =>
      Number.isFinite(run.travel[i]) && Math.abs(run.travel[i] - x) <= 0.02), 'travel', travel);
    require(Number.isFinite(run.driftPx) && Math.abs(run.driftPx) <= 0.1, 'driftPx', 'within 0.1 px of base');
    require(Number.isFinite(run.peakPx) && run.peakPx > 0 && run.peakPx <= 4, 'peakPx', 'above zero through 4 px');
  }
  return findings;
}

// A side view in studs. Ink is supplied by the host so the same recording follows its theme.
export function draw(canvas, f, mode, ink) {
  const c = canvas.getContext('2d');
  if (!c) return;
  c.setTransform(canvas.width / 360, 0, 0, canvas.height / 200, 0, 0);
  const box = (x, y, w, h, color, opacity = 1) => {
    c.fillStyle = color;
    c.globalAlpha = opacity;
    c.fillRect(x, y, w, h);
  };
  c.clearRect(0, 0, 360, 200);
  const base = 154, origin = 124 - f.camera * 23 + f.shakePx;
  const player = origin + f.x * 23, foot = base - f.y * 23;
  for (let i = -10; i < 24; i++) {
    const x = origin + 23 * i;
    box(x, 0, 1, 200, ink.text, 0.06);
    box(x, 183, 1, i % 4 === 0 ? 9 : 4, ink.text, 0.45);
  }
  function platform(left, right) {
    box(left, base, right - left, 20, ink.text, 0.10);
    box(left, base, right - left, 2, ink.text, 0.65);
  }
  if (mode === 'ledge') {
    platform(-300, origin + f.edge * 23);
    platform(origin + (f.edge + 2.5) * 23, 660);
  } else platform(-300, 660);
  if (mode === 'impact') {
    const target = origin + 6 * 23, age = Math.max(0, f.impact - f.paused);
    box(target + age * 0.26 + 10, base - 40, 8, 40, ink.text, 0.7);
    box(target + age * 0.26 + 5, base - 32, 18, 10, ink.text);
    for (const [x, y] of f.sparks) box(target + 12 + x, base - 26 + y, 4, 4, ink.actor, 1 - f.impact / 620);
  }
  // A block rig with alternating foot plants. The center marks the camera's resting screen position.
  if (foot < 210) {
    const stride = f.y === 0 && f.t - f.paused < 1450 ? Math.sin(f.x * 3) * 5 : 0;
    box(player - 8 - stride, foot - 13, 7, 13, ink.actor);
    box(player + 1 + stride, foot - 13, 7, 13, ink.actor);
    box(player - 10, foot - 32, 20, 18, ink.actor);
    box(player - 7, foot - 47, 14, 14, ink.actor);
    box(player + 2, foot - 43, 3, 4, ink.back);
    box(player - 4, foot - 29, 7, 14, ink.back, 0.42);
  }
  box(124, 8, 1, 9, ink.text, 0.6);
  c.globalAlpha = 1;
}

export function metrics(f, mode) {
  const event = mode === 'impact' ? Math.round(f.paused) + ' ms paused' :
    f.jump !== null ? 'Jumped' : f.t >= 580 ? 'Missed jump' : 'Approaching';
  return [event, f.x.toFixed(2) + ' studs', Math.abs(f.x - f.camera).toFixed(2) + ' camera lag in studs',
    Math.abs(f.shakePx).toFixed(1) + ' px shake', f.sparks.length + ' particles'];
}
