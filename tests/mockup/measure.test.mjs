// The numbers a comparison rests on, each checked against a picture whose answer is known. Run: node --test tests/mockup/
import assert from 'node:assert/strict'
import test from 'node:test'
import { against, glitches, gray, motion, share, shrink, still } from '../../bloxed/assets/threejs-mockup/stage/measure.js'

const W = 96, H = 54

function picture(width, height, at) {
  const data = new Uint8ClampedArray(width * height * 4)
  for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) data.set([...at(x, y), 255], (y * width + x) * 4)
  return { data, width, height }
}

// Smooth noise that can be sampled anywhere, so a shift of a fraction of a pixel is a real one.
const hash = (x, y) => { const v = Math.sin(x * 127.1 + y * 311.7) * 43758.5453; return v - Math.floor(v) }
function noise(x, y) {
  const i = Math.floor(x), j = Math.floor(y), a = x - i, b = y - j, u = a * a * (3 - 2 * a), v = b * b * (3 - 2 * b)
  return (hash(i, j) * (1 - u) + hash(i + 1, j) * u) * (1 - v) + (hash(i, j + 1) * (1 - u) + hash(i + 1, j + 1) * u) * v
}
const texture = (x, y) => Math.round(255 * (0.15 + 0.5 * noise(x / 5, y / 5) + 0.2 * noise(x / 2.3 + 9, y / 2.3)))
const sliding = (perFrame, count = 12, light = () => 1) =>
  Array.from({ length: count }, (_, i) => gray(picture(W, H, (x, y) => { const v = texture(x, y + perFrame * i) * light(i); return [v, v, v] })))
const near = (value, wanted, slack, message) => assert.ok(Math.abs(value - wanted) <= slack, `${message ?? 'value'}: ${value} is not within ${slack} of ${wanted}`)

test('a still knows how dark, how bright and how burnt out it is', () => {
  const half = still(picture(100, 50, (x) => (x < 50 ? [0, 0, 0] : [255, 255, 255])))
  near(half.brightness, 50, 0.5)
  near(half.black, 50, 0.5)
  near(half.clipped, 50, 0.5)
})

test('the hottest colour is the colour of the brightest pixels, not the average', () => {
  const ember = still(picture(100, 100, (x, y) => (x < 20 && y < 10 ? [255, 150, 40] : [10, 10, 14])))
  assert.deepEqual(ember.hottest, [255, 150, 40])
  assert.ok(ember.color[0] < 20)
})

test('fine detail falls when a picture is smoothed', () => {
  const sharp = still(picture(120, 80, (x, y) => { const v = 60 + 120 * hash(x, y); return [v, v, v] }))
  const soft = still(picture(120, 80, (x, y) => { const v = 60 + 120 * noise(x / 12, y / 12); return [v, v, v] }))
  assert.ok(sharp.detail > soft.detail * 4, `${sharp.detail} against ${soft.detail}`)
})

test('shrinking averages and keeps the shape', () => {
  const small = shrink(picture(100, 60, (x) => (x % 2 ? [0, 0, 0] : [200, 100, 50])), 50)
  assert.deepEqual([small.width, small.height], [50, 30])
  assert.deepEqual([...small.data.slice(0, 3)], [100, 50, 25])
})

// Things that move, each with a rate that is known. `roll` gives other random shapes of the same kind, the way a mockup never has the reference's own.
const clip = (count, draw, width = W, height = H) => Array.from({ length: count }, (_, f) => gray(picture(width, height, (x, y) => { const v = draw(x, y, f / 24); return [v, v * 0.7, v * 0.4] })))
const boiling = (rate, { light = 1, roll = 0 } = {}) => clip(72, (x, y, t) => {
  const at = t * 4 * rate, k = Math.floor(at), a = at - k, u = a * a * (3 - 2 * a), shape = (n) => noise(x / 9 + n * 31 + roll, y / 9 + n * 17)
  return (40 + 160 * (shape(k) * (1 - u) + shape(k + 1) * u)) * light
})
const dots = Array.from({ length: 24 }, (_, i) => [hash(i, 1) * W, hash(i, 2) * H])
const wall = Array.from({ length: W * H }, (_, i) => 14 + 10 * noise((i % W) / 6, Math.floor(i / W) / 6))
const rising = (rate, { count = 48, few = 24, bright = 200, back = wall } = {}) => Array.from({ length: count }, (_, f) => {
  const light = [...back]
  for (const [dx, dy] of dots.slice(0, few)) {
    const oy = (((dy - f * 1.2 * rate) % H) + H) % H
    for (let y = Math.max(0, Math.ceil(oy - 4)); y < Math.min(H, oy + 4); y++) for (let x = Math.max(0, Math.ceil(dx - 4)); x < Math.min(W, dx + 4); x++) {
      light[y * W + x] += bright * Math.exp(-((x - dx) ** 2 + (y - oy) ** 2) / 2)
    }
  }
  return gray(picture(W, H, (x, y) => { const v = light[y * W + x]; return [v, v * 0.7, v * 0.4] }))
})
// A fire as a real clip has it: flames that climb and change as they go, over a stone wall, in light that flickers, from a camera that slowly moves in.
const fire = (rate, { roll = 0, push = 1, beat = 1 } = {}) => clip(72, (x, y, t) => {
  const near = 1 + 0.04 * push * t, u = (x - 32) / near, v = (y - 40) / near, up = (40 - v) / 70
  const glow = 1 + 0.16 * Math.sin(t * beat * 13.1 + roll) + 0.1 * Math.sin(t * beat * 23.7 + roll) + 0.07 * Math.sin(t * beat * 5.3)
  const stone = 26 + 34 * noise(u / 5 + 40, v / 5 + 40)
  const lean = (noise(v / 9 + t * 5 * rate + roll, roll) - 0.5) * 26 * up, edge = noise((u + lean) / 6 + roll, v / 6 + t * 10 * rate) - 0.45
  const flame = Math.max(0, Math.min(1, (13 * (1 - 0.8 * up) - Math.abs(u + lean) + 14 * edge) / 6)) * (up > -0.1 && up < 1 ? 1 : 0)
  return stone * glow + 170 * flame
}, 64, 80)
const moved = (one, two, fps = 24, other = fps) => { const rows = against({ ...LOOK, motion: motion(one, fps, H) }, { ...LOOK, motion: motion(two, other, H) }); return Object.fromEntries(rows.map((row) => [row.what, row])) }
const LOOK = { brightness: 20, black: 40, clipped: 1, color: [60, 40, 30], hottest: [255, 170, 60], detail: 2 }
const ratio = (row) => Number(row.says.match(/ ([\d.]+) times/)?.[1] ?? 1)

test('what travels has a speed, and a mockup that is too fast or too slow says by how much', () => {
  for (const [name, make, times] of [['sliding', (rate) => sliding(rate, 48), 2], ['rising', rising, 2], ['rising slowly', rising, 0.5], ['rising wildly', rising, 9]]) {
    const { speed } = moved(make(1), make(times))
    near(ratio(speed), times, times * 0.06, name)
    assert.ok(speed.off, name)
    assert.equal(moved(make(1), make(1)).speed.off, false, name)
  }
})

test('what stands still behind it does not hold it back', () => {
  const rough = Array.from({ length: W * H }, (_, i) => 20 + 110 * noise((i % W) / 3 + 7, Math.floor(i / W) / 3)), dim = { back: rough, bright: 60, few: 12 }
  assert.match(moved(rising(1, dim), rising(2, dim)).speed.a, /^5[1-5]%\/s up$/)
  near(ratio(moved(rising(1, dim), rising(2, dim)).speed), 2, 0.12)
})

test('speed is a share of the height a second, with the way it goes', () => {
  // 1.2 pixels a frame, 24 frames a second, 54 pixels tall.
  const { speed } = moved(rising(1), rising(1))
  assert.match(speed.a, /^5[2-4]%\/s up$/)
  assert.match(moved(sliding(-1, 48), sliding(-1, 48)).speed.a, /down$/)
})

test('what goes less than a pixel a frame has its speed too', () => {
  // A fifth of a pixel a frame, 24 frames a second, 54 pixels tall.
  const { speed } = moved(sliding(0.2, 72), sliding(0.4, 72))
  near(parseFloat(speed.a), 8.9, 0.5)
  near(ratio(speed), 2, 0.1)
})

test('a fire over a lit wall reads the same whatever its shapes, and too fast when it is', () => {
  const reference = fire(1)
  for (const roll of [7, 19, 31]) {
    const { speed, flicker, movement } = moved(reference, fire(1, { roll }))
    assert.deepEqual([speed.off, flicker?.off ?? false, movement.off], [false, false, false], `${roll}: ${speed.a} against ${speed.b}, ${flicker?.a} against ${flicker?.b}`)
  }
  for (const [rate, low, high] of [[2, 1.5, 2.3], [0.5, 0.4, 0.65]]) for (const roll of [7, 19]) {
    const { speed } = moved(reference, fire(rate, { roll }))
    assert.ok(speed.off && ratio(speed) >= low && ratio(speed) <= high, `${rate} read as ${speed.says}`)
    near(parseFloat(speed.b) / parseFloat(speed.a), ratio(speed), 0.07 * rate, `the two speeds do not give the times: ${speed.a} against ${speed.b}, ${speed.says}`)
  }
})

test('a floor whose tiles all look alike is followed tile by tile, not from one tile to the next', () => {
  // Tiles 11.4 pixels wide, slipping 8 pixels a second to the left and 4.3 down: 17% of a picture 54 pixels tall.
  const floor = (rate, roll, { size = 11.4, lens = 400 } = {}) => clip(72, (x, y, t) => {
    const u = x + 8 * rate * t, v = (y - 4.3 * rate * t) * (1 + y / lens), side = (n) => { const at = (n / size) - Math.floor(n / size); return Math.min(1, Math.min(at, 1 - at) * 7) }
    const seams = 0.55 + 0.45 * Math.min(side(u), side(v)), glow = 1 + 0.14 * Math.sin(t * 13.1 + roll) + 0.09 * Math.sin(t * 23.7 + 2 * roll)
    return (34 + 16 * noise(u / size + 60, v / size + 60) + 9 * noise(u / 2 + 90, v / 2)) * seams * glow + 26 * noise(x / 8 + roll, y / 8 + t * 9) ** 3
  }, 128, 60)
  const reference = floor(1, 0)
  for (const roll of [1, 2, 3]) {
    const { speed } = moved(reference, floor(1, roll))
    assert.equal(speed.off, false, `${roll}: ${speed.a} against ${speed.b}, ${speed.says}`)
    for (const side of [speed.a, speed.b]) near(parseFloat(side), 16.8, 1.5, `${roll}: ${side}`)
  }
  near(ratio(moved(reference, floor(2, 3)).speed), 2, 0.2)
  const small = moved(floor(1, 0, { size: 5, lens: 120 }), floor(1, 1, { size: 5, lens: 120 })).speed
  near(parseFloat(small.a), 16.8, 1.5, 'smaller tiles from closer by, of which the next one is soon where the last one was')
})

test('what goes the wrong way is said, whatever its speed', () => {
  const { speed } = moved(rising(1), rising(-1))
  assert.match(speed.says, /mockup goes down and the reference goes up/)
  assert.ok(speed.off)
})

test('what changes in place has no speed, and is told by how long its shapes last', () => {
  for (const [rate, slack] of [[2.4, 0.3], [0.6, 0.1]]) {
    const { speed, 'shapes last': last } = moved(boiling(1), boiling(rate, { roll: 400 }))
    assert.equal(speed, undefined)
    assert.match(last.a, /^0\.\d+ s$/)
    near(ratio(last), rate, slack)
    assert.ok(last.off)
  }
  assert.equal(moved(boiling(1), boiling(1, { roll: 400 }))['shapes last'].off, false)
  assert.equal(moved(boiling(1), boiling(1, { light: 0.5, roll: 400 }))['shapes last'].off, false, 'dimmer is not slower')
})

test('what changes in place too slowly to be timed is still told from what does not', () => {
  const quick = boiling(1), slow = boiling(0.15, { roll: 400 })
  const last = moved(quick, slow)['shapes last']
  assert.match(`${last.a} : ${last.b}`, /^0\.1[56] s : over 0\.30 s$/)
  assert.match(last.says, /mockup changes at most 0\.5\d? times as fast/)
  assert.match(moved(slow, quick)['shapes last'].says, /mockup changes at least (1\.9|2) times as fast/)
  assert.equal(moved(slow, boiling(0.15, { roll: 800 }))['shapes last'], undefined)
})

test('one that travels and one that stays in place are told apart', () => {
  assert.match(moved(rising(1), boiling(1)).speed.says, /reference moves steadily up and the mockup does not, or is too fast or too slow to follow/)
  assert.equal(moved(sliding(0.12, 48), boiling(1)).speed, undefined, 'a few pixels in a whole clip are not worth a word')
})

test('sparks that come and go where they are, grain and boiling light go nowhere', () => {
  const twinkling = (roll) => clip(72, (x, y, t) => {
    let light = 20
    for (let i = 0; i < 25; i++) {
      const at = (t * 24) / (8 + 10 * hash(i, roll)) + hash(i, roll + 3), k = Math.floor(at), far = (x - hash(i * 7 + k, roll + 11) * W) ** 2 + (y - hash(i * 13 + k, roll + 17) * H) ** 2
      if (far < 30) light += 180 * Math.sin(Math.PI * (at - k)) * Math.exp(-far / 3)
    }
    return light
  })
  const grain = (roll) => clip(48, (x, y, t) => 60 + 60 * hash(x + t * 3144 + roll, y + t * 1368))
  for (const make of [twinkling, grain, (roll) => boiling(1, { roll })]) for (const roll of [1, 2, 3]) assert.equal(motion(make(roll), 24, H).travel, null)
})

test('light that comes and goes is counted', () => {
  const lamp = (beat, deep = 0.1) => clip(72, (x, y, t) => (60 + 60 * noise(x / 7, y / 7)) * (1 + deep * Math.sin(t * beat * 2 * Math.PI)))
  const { flicker } = moved(lamp(2), lamp(4))
  assert.match(flicker.a, /^2(\.[0-2])?\/s by (6\.[5-9]|7(\.[0-3])?)%$/)
  assert.match(flicker.says, /flickers (1\.9|2|2\.1) times as fast/)
  assert.equal(moved(lamp(2), lamp(2)).flicker.off, false)
  assert.match(moved(lamp(2), lamp(2, 0.03)).flicker.says, /light of the mockup changes 0\.3 times as much/)
  assert.match(moved(lamp(2), lamp(2, 0)).movement.says, /reference moves and the mockup does not/)
  assert.equal(moved(rising(1), rising(1)).flicker, undefined, 'sparks are not flicker')
  const pulses = clip(72, (x, y, t) => (60 + 60 * noise(x / 7, y / 7)) * (1 + (t % 1 < 0.5 ? 0.12 * Math.sin(t * 4 * Math.PI) : 0) + 0.012 * (hash(t * 24, 5) - 0.5)))
  assert.match(moved(pulses, lamp(2)).flicker.a, /^1(\.[0-3])?\/s/, 'a small wobble while it rests is not another flicker')
  const dawn = clip(72, (x, y, t) => (40 + 40 * noise(x / 7, y / 7)) * (1 + 0.3 * t))
  assert.equal(moved(dawn, dawn).flicker, undefined, 'light that only grows is not flicker')
})

test('the same clip at another frame rate, or with fewer pictures a second, has the same speed', () => {
  assert.equal(moved(rising(1), rising(0.5, { count: 72 }), 24, 48).speed.off, false)
  near(ratio(moved(rising(1), rising(1), 24, 48).speed), 2, 0.12)
  for (const count of [48, 60, 72]) for (const pictures of [12, 8]) {
    const smooth = rising(1, { count }), held = smooth.map((_, i) => smooth[Math.floor((i * pictures) / 24) * (24 / pictures)]), { speed } = moved(held, smooth)
    assert.equal(speed.off, false, `${pictures} pictures a second over ${count} frames: ${speed.says}`)
  }
})

test('a few dim embers in the dark have a speed, and the noise of a compressed clip is not movement', () => {
  const embers = (rate) => rising(rate, { count: 72, few: 3, bright: 50, back: new Array(W * H).fill(0) })
  near(ratio(moved(embers(0.5), embers(1.5)).speed), 3, 0.3)
  let seed = 7
  const noisy = sliding(0, 24).map((frame) => ({ ...frame, data: frame.data.map((v) => { seed = (seed * 16807) % 2147483647; return v + (seed % 3 - 1) / 255 }) }))
  assert.equal(motion(noisy, 24, H).amount, 0)
})

test('a still picture does not move, and a mockup that stands still against a moving reference is said plainly', () => {
  assert.equal(motion(sliding(0, 24), 24, H).amount, 0)
  assert.match(moved(rising(1), sliding(0, 48)).movement.says, /reference moves and the mockup does not/)
  assert.equal(moved(sliding(0, 24), sliding(0, 24)).movement, undefined)
})

test('chance alone can nearly halve how much a clip changes, and that is not worth a look', () => {
  // One scene drawn with five sets of random numbers changed by 1.54% to 2.82% from moment to moment.
  const motion = (amount, seconds) => ({ ...LOOK, motion: { seconds, amount, flicker: { turns: 0, rate: NaN, strong: 1, swing: 1, together: 0 }, lasting: null, travel: null, unsure: false } })
  const movement = (two, seconds = 3) => against(motion(2.82, seconds), motion(two, seconds)).at(-1)
  assert.equal(movement(1.54).off, false)
  assert.match(movement(1.2).says, /changes 0\.43 times as much/)
  assert.equal(movement(1.2, 1).off, false, 'and goes further the shorter the clip')
})

// What a clip cannot answer gets no line, and what chance or a clip's length says is not taken for the scene.

const lit = (roll) => (t) => 1 + 0.16 * Math.sin(t * 13.1 + roll) + 0.1 * Math.sin(t * 23.7 + 2 * roll) + 0.07 * Math.sin(t * 5.3)
const rock = (x, y) => 14 + 10 * noise(x / 6, y / 6)
const spot = (x, y, cx, cy, r) => Math.max(0, Math.min(1, r + 0.5 - Math.hypot(x - cx, y - cy)))
const seam = (n, size) => { const at = n / size - Math.floor(n / size); return Math.min(1, 0.3 + Math.min(at, 1 - at) * size * 0.7) }
/** A disc that turns, with `arms` that all look alike. */
const wheel = (turns, { arms = 5, roll = 0 } = {}) => clip(60, (x, y, t) => {
  const u = x - W / 2, v = y - H / 2, far = Math.hypot(u, v), at = Math.atan2(v, u) - 2 * Math.PI * turns * t + roll
  return far > 25 ? rock(x, y) : far < 4 || far > 22 ? 150 : 30 + 130 * Math.max(0, Math.min(1, 0.5 + far * 0.25 * (Math.cos(at * arms) - 0.7)))
})
const lantern = (rate, roll = 0) => clip(60, (x, y, t) => { const a = 0.6 * Math.sin(t * Math.PI * rate + roll); return rock(x, y) + 200 * spot(x, y, W / 2 + 38 * Math.sin(a), 38 * Math.cos(a), 5) })
const ball = (rate, roll = 0) => clip(60, (x, y, t) => { const a = (t * 1.2 * rate + roll) % 1; return rock(x, y) + 190 * spot(x, y, W / 2, 48 - 150 * a * (1 - a), 5) })
const piston = (rate, roll = 0) => clip(72, (x, y, t) => rock(x, y) + 150 * spot(x, y, W / 2, H / 2 + 14 * Math.sin(2 * Math.PI * rate * t + roll), 8))
const names = (rows) => Object.keys(rows).filter((what) => ['speed', 'shapes last', 'flicker'].includes(what))

test('a wall under a light that flickers goes nowhere, however alike its bricks, planks and tiles are', () => {
  const WALLS = {
    bricks: (x, y) => seam(y, 8) * seam(x + (Math.floor(y / 8) % 2) * 8, 16) * (0.8 + 0.4 * noise(Math.floor((x + (Math.floor(y / 8) % 2) * 8) / 16) * 3.7, Math.floor(y / 8) * 5.3)),
    planks: (x, y) => seam(x, 11) * (0.7 + 0.5 * noise(Math.floor(x / 11) * 3.3, 4) + 0.2 * noise(x / 2, y / 20)),
    tiles: (x, y) => seam(x, 12) * seam(y, 12),
  }
  for (const [name, at] of Object.entries(WALLS)) for (const roll of [0, 1, 2, 3]) {
    const light = lit(roll), found = motion(clip(48, (x, y, t) => 90 * at(x, y) * light(t)), 24, H)
    assert.equal(found.travel, null, `${name} ${roll}`)
  }
})

test('what turns, swings or bounces goes no one way, and is told apart by how long its shapes last', () => {
  for (const [name, make] of [['wheel', (rate, roll) => wheel(0.5 * rate, { arms: 1, roll })], ['lantern', lantern], ['ball', ball], ['piston', piston]]) {
    for (const roll of [0, 2.1]) assert.equal(moved(make(1), make(1, roll)).speed, undefined, `${name} from ${roll}`)
    assert.equal(moved(make(1), make(1, 0.7))['shapes last']?.off ?? false, false, name)
  }
  assert.match(moved(lantern(1), lantern(2, 0.7))['shapes last'].says, /mockup changes (1\.[7-9]|2(\.[0-3])?) times as fast/)
})

test('a second of a swing that is cut where it turns is not told off against one that is cut in the middle', () => {
  const second = (roll) => lantern(1, roll).slice(0, 24)
  assert.ok(motion(second(Math.PI / 2), 24, H).travel.far, 'half a swing goes one way')
  assert.deepEqual(Object.values(moved(second(0), second(Math.PI / 2))).filter((row) => row.off), [])
})

test('what is gone within a frame is only said when it is wrong', () => {
  assert.deepEqual(names(moved(ball(1), ball(2, 0.3))), [], 'nobody can tell from this that it is fine')
  const gear = (turns, roll) => wheel(turns, { arms: 8, roll })
  assert.deepEqual(names(moved(gear(0.4, 0), gear(0.4, 1))), [])
  assert.match(moved(gear(0.4, 0), gear(1, 1))['shapes last'].says, /mockup changes (2(\.\d)?) times as fast/)
})

test('lava that churns in part of a picture goes no way that counts in under a second', () => {
  const smooth = (v) => { const k = Math.max(0, Math.min(1, v * 2 - 0.6)); return k * k * (3 - 2 * k) }
  const lava = (roll, count) => clip(count, (x, y, t) => 40 + 170 * smooth(0.5 * noise(x / 15 + 3 * noise(x / 21 + roll, t * 1.5 + roll), y / 15 + 3 * noise(y / 21 + 40 + roll, t * 1.5 + 9 + roll)) + 0.5 * noise(x / 15 + t * 0.7 + roll, y / 15 + 80 + t + roll)))
  for (const count of [12, 24]) {
    const all = [0, 20, 40, 60, 80, 100].map((roll) => ({ ...LOOK, motion: motion(lava(roll, count), 24, 3 * H) }))
    all.forEach((one, i) => all.slice(i + 1).forEach((two, k) => assert.deepEqual(against(one, two).filter((row) => row.off).map((row) => row.says), [], `${i} and ${i + 1 + k} of ${count} frames`)))
  }
})

test('a wheel that turns the other way lasts as long, and nothing is said about which way', () => {
  const rows = moved(wheel(0.5, { arms: 1 }), wheel(-0.5, { arms: 1 }))
  assert.deepEqual(names(rows), ['shapes last'])
  assert.equal(rows['shapes last'].off, false)
})

test('what happens once has no speed and no beat: a door, a slow zoom, a fade', () => {
  const door = (seconds) => clip(72, (x, y, t) => { const open = Math.min(1, Math.max(0, (t - 0.8) / seconds)); return x > 30 && x < 66 && y > 8 ? (x < 66 - 36 * open ? 70 + 60 * noise((x + 36 * open) / 4, y / 4) : 8) : rock(x, y) })
  const zoom = (rate) => clip(72, (x, y, t) => texture(48 + (x - 48) / (1 + 0.1 * rate * t), 27 + (y - 27) / (1 + 0.1 * rate * t)))
  const fade = (seconds) => clip(48, (x, y, t) => (60 + 60 * noise(x / 7, y / 7)) * Math.min(1, 0.1 + t / seconds))
  for (const [name, one, two] of [['door', door(0.8), door(0.4)], ['zoom', zoom(1), zoom(2)], ['fade', fade(1.2), fade(0.6)], ['same fade', fade(1.2), fade(1.2)]]) assert.deepEqual(names(moved(one, two)), [], name)
})

test('a few sparks in a second of film are not told off for chance, and twice as fast still is', () => {
  // Seven sparks, each with its own speed: another seven are never as fast to the tenth.
  const few = (rate, roll) => clip(24, (x, y, t) => {
    let light = rock(x, y)
    for (let i = 0; i < 7; i++) {
      const dx = x - hash(i, roll + 5) * W, own = 0.5 + hash(i, roll + 9), dy = y - ((((hash(i, roll + 7) * 60 - 26 * own * rate * t) % 60) + 60) % 60 - 3)
      if (dx * dx + dy * dy < 30) light += 190 * Math.exp(-(dx * dx + dy * dy) / 3)
    }
    return light
  })
  const clips = [0, 20, 40, 60, 80].map((roll) => few(1, roll))
  clips.forEach((one, i) => clips.slice(i + 1).forEach((two, k) => { const { speed } = moved(one, two); assert.equal(speed.off, false, `${i} and ${i + 1 + k}: ${speed.a} against ${speed.b}, ${speed.says}`) }))
  for (const roll of [20, 40, 60]) assert.equal(moved(clips[0], few(2.2, roll)).speed.off, true, `${roll}`)
})

test('two seconds of light without a beat are not told off for how it happened to fall', () => {
  const candle = (roll) => clip(48, (x, y, t) => (60 + 60 * noise(x / 7, y / 7)) * (0.8 + 0.4 * noise(t * 10 + roll * 17, roll + 3)))
  const all = [0, 1, 2, 3, 4, 5, 6, 7].map(candle)
  all.forEach((one, i) => all.slice(i + 1).forEach((two, k) => { const { flicker } = moved(one, two); assert.equal(flicker?.off ?? false, false, `${i} and ${i + 1 + k}: ${flicker?.a} against ${flicker?.b}, ${flicker?.says}`) }))
})

test('a distance too short to read has no say in the speed', () => {
  // One percent of the height a frame against two. What stands still behind them holds the first pixel or two back.
  const going = (path) => ({ ...LOOK, motion: { seconds: 3, amount: 5, flicker: { turns: 0, rate: NaN, strong: 0, swing: 0, together: 0 }, lasting: null, unsure: false,
    travel: { path: path.map(([gap, far]) => [gap / 24, far]), way: [0, -1], loose: 0.05, swerve: 0.05, fine: 3.7, far: true, long: true } } })
  const rows = against(going([[0, 0], [1, 0.2], [2, 0.8], [3, 2], [4, 3.2], [6, 5.9], [8, 8], [12, 12]]), going([[0, 0], [1, 1.7], [2, 4], [3, 6], [4, 8], [6, 12]]))
  assert.match(rows.find((row) => row.what === 'speed').says, /moves 2 times as fast/)
})

test('a glow that breathes slowly is never called stronger for where it was cut', () => {
  const glow = (rate, roll = 0) => clip(48, (x, y, t) => 20 + 150 * Math.exp(-((x - 48) ** 2 + (y - 27) ** 2) / 300) * (1 + 0.4 * Math.sin(2 * Math.PI * rate * t + roll)))
  for (const roll of [1, 2, 3, 4, 5]) assert.equal(Object.values(moved(glow(0.5), glow(0.5, roll))).filter((row) => row.off).length, 0, `from ${roll}`)
  assert.match(moved(glow(2), glow(4, 1)).flicker.says, /flickers (1\.[89]|2(\.[0-2])?) times as fast/)
})

test('smoke in a second of film has no beat', () => {
  const smoke = (roll) => clip(24, (x, y, t) => 40 + 120 * noise(x / 22 + roll, (y + 6 * t) / 22 + roll) * noise(x / 30 + roll + t * 1.4, 7 + roll))
  for (const roll of [20, 40, 60, 80]) assert.equal(moved(smoke(0), smoke(roll)).flicker, undefined, `${roll}`)
})

test('grain over a still picture is not movement', () => {
  let seed = 11
  const grainy = (deep) => clip(36, (x, y) => { seed = (seed * 16807) % 2147483647; return texture(x, y) * 0.6 + deep * (seed / 2147483647 - 0.5) })
  assert.deepEqual(Object.keys(moved(grainy(0), grainy(14))).filter((what) => ['movement', 'speed', 'shapes last', 'flicker'].includes(what)), [])
})

test('what falls aslant is told, unless it is only a little', () => {
  const rain = (lean, roll = 0) => clip(48, (x, y, t) => {
    const a = (lean * Math.PI) / 180, u = x * Math.cos(a) - y * Math.sin(a), v = x * Math.sin(a) + y * Math.cos(a)
    return 20 + 170 * Math.max(0, noise(u / 2.5 + roll, v / 9 - t * 6 + roll) - 0.6) * 2.5
  })
  assert.match(moved(rain(0), rain(60, 50)).speed.says, /mockup goes (down and left|left|down and right|right) and the reference goes down/)
  assert.match(moved(rain(5), rain(-5, 50)).speed.a, /down$/)
  assert.equal(moved(rain(0), rain(20, 50)).speed.off, false)
})

test('a second of a wall in flickering light says nothing of how long its shapes last', () => {
  const lamp = (roll) => { const light = lit(roll); return clip(24, (x, y, t) => 60 * seam(x, 9) * seam(y, 9) * light(t) + 30 * noise(x / 3, y / 3) * light(t)) }
  for (const roll of [1, 2, 3, 4]) assert.equal(moved(lamp(0), lamp(roll))['shapes last'], undefined, `${roll}`)
})

test('one light that flickers beside one that does not is said as that', () => {
  const lamp = (deep) => clip(72, (x, y, t) => (60 + 60 * noise(x / 7, y / 7)) * (1 + deep * Math.sin(t * 4 * Math.PI)))
  const { flicker } = moved(lamp(0.1), clip(72, (x, y, t) => (60 + 60 * noise(x / 7, y / 7)) + (x > 60 && y < 20 ? 40 * noise(x / 3, y / 3 + t * 6) : 0)))
  assert.match(flicker.says, /light of the reference flickers and that of the mockup does not/)
  assert.equal(flicker.b, 'steady')
})

test('one odd frame is a glitch, a cut is not', () => {
  const steady = sliding(1, 24)
  assert.deepEqual(glitches(steady), [])
  const odd = [...steady]
  odd[9] = gray(picture(W, H, (x, y) => { const v = 255 - texture(x, y); return [v, v, v] }))
  assert.deepEqual(glitches(odd), [9])
  const cut = [...steady.slice(0, 12), ...Array.from({ length: 12 }, (_, i) => gray(picture(W, H, (x, y) => { const v = texture(x + 50, y + i); return [v, v, v] })))]
  assert.deepEqual(glitches(cut), [])
})

test('a comparison says what is off in words, and stays quiet about what matches', () => {
  const base = { ...LOOK, motion: motion(rising(1), 24, H) }
  assert.deepEqual(against(base, base).filter((row) => row.off), [])
  const said = against(base, { ...base, brightness: 34, hottest: [225, 190, 150], motion: motion(rising(2.4), 24, H) }, ['reference', 'mockup']).filter((row) => row.off)
  assert.deepEqual(said.map((row) => row.what), ['brightness', 'hottest color', 'speed'])
  assert.match(said[0].says, /mockup is 1\.7 times as bright/)
  assert.match(said[2].says, /mockup moves 2\.[345] times as fast/)
})

test('a comparison of stills leaves motion out instead of guessing', () => {
  assert.ok(against(LOOK, LOOK).every((row) => !/speed|flicker|movement/.test(row.what)))
})

test('the share of a picture that changed counts pixels, however little each one moved past the line', () => {
  const plain = picture(100, 10, () => [100, 100, 100]), part = picture(100, 10, (x) => (x < 12 ? [100, 140, 100] : [102, 100, 100]))
  assert.equal(share(plain, part, 25), 12)
  assert.equal(share(plain, part, 1), 100)
  assert.equal(share(plain, plain, 0), 0)
})
