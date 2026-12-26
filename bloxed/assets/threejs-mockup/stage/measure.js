// Numbers for comparing two pictures or two clips. Pure functions on pixels: { data, width, height }, data being RGBA bytes.
// They point at what to look at. They never say a look is right.

const LUMA = [0.2126, 0.7152, 0.0722]
const luma = (r, g, b) => (r * LUMA[0] + g * LUMA[1] + b * LUMA[2]) / 255
const round = (value, places = 2) => Number(value.toFixed(places))
const median = (values) => [...values].sort((a, b) => a - b)[values.length >> 1] ?? 0

/** The same picture at a smaller width, each new pixel the average of what it covers. */
export function shrink(image, width) {
  if (width >= image.width) return image
  const scale = image.width / width, height = Math.max(1, Math.round(image.height / scale)), tall = image.height / height
  const data = new Uint8ClampedArray(width * height * 4)
  for (let y = 0; y < height; y++) {
    const y0 = Math.floor(y * tall), y1 = Math.max(y0 + 1, Math.min(image.height, Math.floor((y + 1) * tall)))
    for (let x = 0; x < width; x++) {
      const x0 = Math.floor(x * scale), x1 = Math.max(x0 + 1, Math.min(image.width, Math.floor((x + 1) * scale)))
      const sum = [0, 0, 0, 0]
      for (let v = y0; v < y1; v++) for (let u = x0; u < x1; u++) for (let c = 0; c < 4; c++) sum[c] += image.data[(v * image.width + u) * 4 + c]
      const count = (y1 - y0) * (x1 - x0)
      for (let c = 0; c < 4; c++) data[(y * width + x) * 4 + c] = sum[c] / count
    }
  }
  return { data, width, height }
}

/** Brightness only, 0 to 1. */
export function gray(image) {
  const data = new Float32Array(image.width * image.height)
  for (let i = 0; i < data.length; i++) data[i] = luma(image.data[i * 4], image.data[i * 4 + 1], image.data[i * 4 + 2])
  return { data, width: image.width, height: image.height }
}

/** How much of the picture, in percent, is more than `by` steps of 255 apart in any color. */
export function share(a, b, by) {
  let far = 0
  for (let i = 0; i < a.data.length; i += 4) if (Math.abs(a.data[i] - b.data[i]) > by || Math.abs(a.data[i + 1] - b.data[i + 1]) > by || Math.abs(a.data[i + 2] - b.data[i + 2]) > by) far++
  return (far / (a.data.length / 4)) * 100
}

/** One picture: brightness, black and burnt out shares in percent, average and hottest color, and fine detail. */
export function still(image) {
  const { data, width, height } = image, count = width * height, light = gray(image).data
  const color = [0, 0, 0], hottest = [0, 0, 0]
  let sum = 0, black = 0, clipped = 0
  for (let i = 0; i < count; i++) {
    const r = data[i * 4], g = data[i * 4 + 1], b = data[i * 4 + 2]
    color[0] += r; color[1] += g; color[2] += b
    sum += light[i]
    if (light[i] < 0.04) black++
    if (r > 249 && g > 249 && b > 249) clipped++
  }
  const top = Array.from(light.keys()).sort((a, b) => light[b] - light[a]).slice(0, Math.max(1, Math.round(count / 100)))
  for (const i of top) for (let c = 0; c < 3; c++) hottest[c] += data[i * 4 + c]
  let detail = 0
  for (let y = 1; y < height - 1; y++) for (let x = 1; x < width - 1; x++) {
    const i = y * width + x
    let round3 = 0
    for (let v = -1; v <= 1; v++) for (let u = -1; u <= 1; u++) round3 += light[i + v * width + u]
    detail += Math.abs(light[i] - round3 / 9)
  }
  return {
    brightness: round((sum / count) * 100), black: round((black / count) * 100), clipped: round((clipped / count) * 100),
    color: color.map((v) => Math.round(v / count)), hottest: hottest.map((v) => Math.round(v / top.length)),
    detail: round((detail / Math.max(1, (width - 2) * (height - 2))) * 100, 3),
  }
}

// Motion. Nothing can follow a flame or a spark from frame to frame, so this measures what they do together: which way shapes travel and how
// fast, how long they last where nothing goes one way, and how often the light of the whole area comes and goes. A clip has to agree with itself
// before anything is said about it: numbers are found again in each quarter of the clip, and how far those are apart is how far chance goes.

const GAPS = [1, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48]
const NOISE = 4 / 255     // a pixel that changes by less than this may only be how the clip was compressed
const MOVES = 0.00005     // less change than this, noise left out, is a still picture
const LEAST = 0.1         // percent: something that changes by less from moment to moment is too faint to say anything about
const LONGEST = 180       // pixels on the longer side: a larger area is measured smaller, or every frame would take a second
/** A frame this many times further from both its neighbours than usual stands out. */
export const FLASH = 2.5
const sum = (values) => values.reduce((all, v) => all + v, 0)
const average = (values) => sum(values) / Math.max(1, values.length)

/** How different two frames are, and how much of that is more than noise. */
function apart(a, b) {
  let all = 0, real = 0
  for (let i = 0; i < a.data.length; i++) { const by = Math.abs(a.data[i] - b.data[i]); all += by; if (by > NOISE) real += by }
  return [all / a.data.length, real / a.data.length]
}
const difference = (a, b) => apart(a, b)[0]

/** The average of the square around each pixel, the edge pixels repeated beyond the edge. */
function blur(data, w, h, r) {
  const across = new Float32Array(data.length), out = new Float32Array(data.length)
  const pass = (from, to, start, long, step) => {
    const at = (k) => from[start + Math.min(long - 1, Math.max(0, k)) * step]
    let run = 0
    for (let k = -r; k <= r; k++) run += at(k)
    for (let k = 0; k < long; k++) { to[start + k * step] = run / (2 * r + 1); run += at(k + r + 1) - at(k - r) }
  }
  for (let y = 0; y < h; y++) pass(data, across, y * w, w, 1)
  for (let x = 0; x < w; x++) pass(across, out, x, h, w)
  return out
}

/** Each frame as nothing but the shapes that move in it: smooth light goes, because it flickers, and so does whatever is the same for `near` frames before and after. */
function shapes(frames, near) {
  const { width: w, height: h } = frames[0], n = frames.length, size = w * h, r = Math.max(2, Math.round(Math.min(w, h) * 0.12)), held = new Float64Array(size)
  const fine = frames.map(({ data }) => { const smooth = blur(data, w, h, r); return data.map((v, i) => v - smooth[i]) })
  let from = 0, to = -1
  return fine.map((frame, t) => {
    const first = Math.max(0, Math.min(n - 1 - 2 * near, t - near)), last = Math.min(n - 1, first + 2 * near), out = new Float32Array(size)
    while (to < last) { to++; for (let i = 0; i < size; i++) held[i] += fine[to][i] }
    for (; from < first; from++) for (let i = 0; i < size; i++) held[i] -= fine[from][i]
    let power = 1e-9
    for (let i = 0; i < size; i++) { out[i] = frame[i] - held[i] / (to - from + 1); power += out[i] ** 2 }
    const scale = Math.sqrt(size / power) // so that a bright moment counts no more than a dim one
    for (let i = 0; i < size; i++) out[i] *= scale
    return out
  })
}

/** Fourier transforms in place, of `count` rows that start `apart` from each other and are each `n` long, a power of two, in steps of `step`. */
function transform(re, im, n, step, count, apart, back) {
  const cos = new Float64Array(n / 2), sin = new Float64Array(n / 2)
  for (let k = 0; k < n / 2; k++) { cos[k] = Math.cos((2 * Math.PI * k) / n); sin[k] = (back ? 1 : -1) * Math.sin((2 * Math.PI * k) / n) }
  for (let row = 0; row < count; row++) {
    const start = row * apart
    for (let i = 1, j = 0; i < n; i++) {
      let bit = n >> 1
      for (; j & bit; bit >>= 1) j ^= bit
      j ^= bit
      if (i < j) { const a = start + i * step, b = start + j * step, x = re[a], y = im[a]; re[a] = re[b]; im[a] = im[b]; re[b] = x; im[b] = y }
    }
    for (let half = 1, skip = n >> 1; half < n; half <<= 1, skip >>= 1) for (let k = 0; k < half; k++) {
      const c = cos[k * skip], s = sin[k * skip]
      for (let a = start + k * step, end = start + n * step; a < end; a += 2 * half * step) {
        const b = a + half * step, x = re[b] * c - im[b] * s, y = re[b] * s + im[b] * c
        re[b] = re[a] - x; im[b] = im[a] - y; re[a] += x; im[a] += y
      }
    }
  }
}

/** `alike(gap, from, to)` gives a function of (x, y): how alike a frame and the one `gap` frames later are once it is shifted by that much, over the frames from `from` to `to`. 1 is the same. */
function lineups(frames, w, h) {
  const roomy = (n) => 2 ** Math.ceil(Math.log2(n * 1.3)), W = roomy(w), H = roomy(h), size = W * H
  const both = (re, im, back) => { transform(re, im, W, 1, H, W, back); transform(re, im, H, W, W, 1, back) }
  const waves = frames.map((frame) => {
    const re = new Float32Array(size), im = new Float32Array(size)
    for (let y = 0; y < h; y++) re.set(frame.subarray(y * w, (y + 1) * w), y * W)
    both(re, im)
    return [re, im]
  })
  const wide = Math.min(w >> 1, W - w) - 1, tall = Math.min(h >> 1, H - h) - 1, row = 2 * wide + 3
  const alike = (gap, from = 0, to = frames.length - gap) => {
    const re = new Float32Array(size), im = new Float32Array(size)
    for (let t = from; t < to; t++) {
      const [a, b] = waves[t], [c, d] = waves[t + gap]
      for (let i = 0; i < size; i++) { re[i] += a[i] * c[i] + b[i] * d[i]; im[i] += a[i] * d[i] - b[i] * c[i] }
    }
    both(re, im, true)
    const out = new Float32Array(row * (2 * tall + 3))
    for (let y = -tall - 1, i = 0; y <= tall + 1; y++) for (let x = -wide - 1; x <= wide + 1; x++) out[i++] = re[((y + H) % H) * W + ((x + W) % W)] / size / (to - from) / ((w - Math.abs(x)) * (h - Math.abs(y)))
    return (x, y) => out[(y + tall + 1) * row + x + wide + 1]
  }
  return { alike, wide, tall }
}

/** Quarters of `count` things in a row, [from, to]. */
const quarters = (count) => [0, 1, 2, 3].map((k) => [Math.floor((k * count) / 4), Math.floor(((k + 1) * count) / 4)]).filter(([from, to]) => to > from)
/** The shorter a clip, the further chance goes: every allowance grows by this. */
const calm = (seconds) => Math.sqrt(Math.max(1, 3 / seconds))
/** How far chance moves the average of some numbers, as a share of it. */
const chance = (values) => { const mean = average(values); return values.length < 2 ? 1 : Math.sqrt(sum(values.map((v) => (v - mean) ** 2)) / (values.length - 1) / values.length) / Math.abs(mean || 1) }

/**
 * Which way shapes go, how far they have come after each gap, [seconds, pixels], and how far chance goes in the speed (`loose`) and the way (`swerve`).
 * Null when nothing lines up: what boils or only flickers, or a camera that moves straight in. `unsure` when something does, but as much the other
 * way or not all the time: what turns or swings, or goes one way for a moment.
 */
function travel(frames, fps) {
  const { width: w, height: h } = frames[0], gaps = GAPS.filter((gap) => frames.length - gap >= 8)
  if (!gaps.length) return null
  const { alike, wide, tall } = lineups(shapes(frames, Math.max(2, Math.round(fps / 4))), w, h), maps = gaps.map((gap) => alike(gap))
  const between = (map, x, y) => {
    const i = Math.floor(x), j = Math.floor(y), a = x - i, b = y - j
    return (map(i, j) * (1 - a) + map(i + 1, j) * a) * (1 - b) + (map(i, j + 1) * (1 - a) + map(i + 1, j + 1) * a) * b
  }
  /** Where frames are most alike within `room` of a shift, to a part of a pixel, and whether that is only the slope of something further off. */
  const summit = (map, [cx, cy], room) => {
    let v = -1, x = 0, y = 0
    for (let j = Math.max(-tall, Math.ceil(cy - room)); j <= Math.min(tall, cy + room); j++) for (let i = Math.max(-wide, Math.ceil(cx - room)); i <= Math.min(wide, cx + room); i++) if (map(i, j) > v) [v, x, y] = [map(i, j), i, j]
    const sides = [map(x - 1, y), map(x + 1, y), map(x, y - 1), map(x, y + 1)], part = (a, b) => (a + b < 2 * v ? Math.max(-0.5, Math.min(0.5, (0.5 * (a - b)) / (a + b - 2 * v))) : 0)
    return { v, to: [x + part(sides[0], sides[1]), y + part(sides[2], sides[3])], slope: Math.max(...sides) > v }
  }
  // How well each steady travel explains the first gaps.
  const all = [], step = 0.5, across = Math.ceil((2 * wide) / step)
  for (let y = -tall; y < tall; y += step) for (let i = 0; i < across; i++) {
    const x = i * step - wide
    let score = 0
    for (let k = 0; k < Math.min(4, gaps.length) && Math.abs(x) * gaps[k] < wide && Math.abs(y) * gaps[k] < tall; k++) score += between(maps[k], x * gaps[k], y * gaps[k])
    all.push(score)
  }
  const usual = median(all), best = all.reduce((most, v) => Math.max(most, v), -1)
  // How far they really came after each gap, looked for around where one such travel has them.
  const follow = ([vx, vy]) => {
    const found = []
    let most = 0
    gaps.forEach((gap, k) => {
      const at = [vx * gap, vy * gap]
      if (Math.abs(at[0]) > wide || Math.abs(at[1]) > tall) return
      const { v, to, slope } = summit(maps[k], at, 2.499 + 0.3 * Math.hypot(...at))
      most = Math.max(most, v)
      if (v < Math.max(0.04, 0.12 * most) || slope) return // nothing lines up any more
      found.push({ gap, to, map: maps[k], alike: v })
      if (Math.hypot(...to) > 2) [vx, vy] = to.map((d) => d / gap)
    })
    // Steady travel covers as much in every frame, and a gap that says otherwise has lined up two different shapes. So every gap votes on every other
    // one's speed, with as much as the frames were alike, and less the further it is off.
    let steady = { votes: 0, path: [] }
    for (const { gap, to } of found) {
      const votes = found.map((one) => 1 - Math.hypot(one.to[0] - (to[0] * one.gap) / gap, one.to[1] - (to[1] * one.gap) / gap) / (0.5 + (0.25 * Math.hypot(...to) * one.gap) / gap))
      const all = sum(found.map(({ alike }, k) => alike * Math.max(0, votes[k])))
      if (all > steady.votes) steady = { votes: all, path: found.filter((_, k) => votes[k] > 0), way: to.map((d) => d / gap) }
    }
    return { found, ...steady }
  }
  // Tiles and bars all look alike, so a wrong start can line up each with the next one along. Every start that is nearly as good is followed,
  // and so is what each gap then says. The right one keeps the frames most alike over the most gaps.
  const starts = all.flatMap((v, i) => {
    const top = v > usual + 0.8 * (best - usual) && [1, across - 1, across, across + 1].every((by) => v >= (all[i - by] ?? -1) && v >= (all[i + by] ?? -1))
    return top ? [[v, (i % across) * step - wide, Math.floor(i / across) * step - tall]] : []
  }).sort((a, b) => b[0] - a[0]).slice(0, 8).map(([, ...from]) => from)
  let right = { votes: 0, path: [] }
  for (let k = 0; k < starts.length && k < 24; k++) {
    const one = follow(starts[k])
    if (one.votes > right.votes) right = one
    for (const { gap, to } of one.found) if (!starts.some(([x, y]) => Math.hypot(x - to[0] / gap, y - to[1] / gap) < 0.4)) starts.push(to.map((d) => d / gap))
  }
  const { found, path, way } = right
  if (path.length < 2) return null
  const { gap: last, to: end } = path.at(-1)
  if (Math.hypot(...end) < 2 || path.length * 2 < found.filter((one) => one.gap <= last).length) return null
  // What turns or swings goes the other way just as much. So frames have to be more alike moved than moved back, in each quarter of the clip, over the
  // gap that tells those apart best.
  const told = (map, to) => { const room = 0.4 * Math.hypot(...to), there = summit(map, to, room); return { ...there, back: Math.max(0, summit(map, to.map((d) => -d), room).v) } }
  const clear = path.filter(({ to }) => Math.hypot(...to) >= 2).map((one) => ({ ...one, ...told(one.map, one.to), from: one.to })).sort((a, b) => b.v - b.back - (a.v - a.back))[0]
  const each = quarters(frames.length - clear.gap).map(([from, to]) => told(alike(clear.gap, from, to), clear.from))
  const [x, y] = way.map((d) => d / Math.hypot(...way)), along = each.map(({ to }) => to[0] * x + to[1] * y), aside = each.map(({ to }) => to[1] * x - to[0] * y)
  if (clear.v < 2 * clear.back || each.some(({ v, back }) => v < 1.4 * back || v < 0.5 * clear.v)) return { unsure: true }
  return { path: [[0, 0], ...path.map((one) => [one.gap / fps, Math.hypot(...one.to)])], way, loose: chance(along), swerve: chance(aside.map((v) => 1 + v / Math.hypot(...clear.from))) }
}

/** How many seconds it takes until a frame is only so much like an earlier one, for three such levels, and how far chance goes. Null when it is too long to tell. */
function lasting(frames, fps) {
  const moving = shapes(frames, frames.length), n = frames.length, size = moving[0].length, gaps = GAPS.filter((gap) => n - gap >= 4)
  const like = gaps.map((gap) => Array.from({ length: n - gap }, (_, t) => { let all = 0; for (let i = 0; i < size; i++) all += moving[t][i] * moving[t + gap][i]; return all / size }))
  const until = (level, part = [0, 1]) => {
    const alike = [[0, 1], ...gaps.map((gap, k) => [gap / fps, average(like[k].slice(...part.map((p) => Math.round(p * (n - gap)))))])], k = alike.findIndex(([, v]) => v < level)
    return k < 0 ? null : alike[k - 1][0] + ((alike[k][0] - alike[k - 1][0]) * (alike[k - 1][1] - level)) / (alike[k - 1][1] - alike[k][1])
  }
  const times = [0.7, 0.5, 0.35].map((level) => until(level))
  // What changes once or slowly is as long as the clip lets it be: about a fifth of it, however fast it went.
  if (times.includes(null) || times[1] > n / fps / 10) return null
  return { times, brief: times[1] * fps < 1, loose: chance(quarters(100).map((part) => until(0.5, part.map((p) => p / 100)) ?? n / fps)) }
}

/**
 * How often the light of the whole area comes and goes, by how much of it in percent, what share of all change that is, and how far chance goes in the
 * two (`loose`, `swell`). `swing` is how far the light is from its average with slow changes left in.
 */
function flicker(frames, fps) {
  const n = frames.length, half = Math.round(fps / 2)
  const steady = (values) => values.map((v, t) => { const r = Math.min(half, t, n - 1 - t); return v - average(values.slice(t - r, t + r + 1)) }) // a slow change is not flicker
  const light = frames.map(({ data }) => average(data)), wave = steady(light), power = sum(wave.map((v) => v * v))
  const turns = []
  let side = 0, all = 1e-12, together = 0
  wave.forEach((v, t) => { // a wave that only touches the middle, or stops there for a frame, has not crossed it
    if (Math.abs(v) < 0.2 * Math.sqrt(power / n)) return
    if (side && Math.sign(v) !== side) turns.push(t)
    side = Math.sign(v)
  })
  for (let i = 0; i < frames[0].data.length; i += 5) {
    const own = steady(frames.map(({ data }) => data[i])), along = sum(own.map((v, t) => v * wave[t]))
    all += sum(own.map((v) => v * v))
    together += (along * along) / (power || 1)
  }
  const waits = turns.slice(1).map((t, k) => t - turns[k]), rate = fps / average(waits) / 2, mean = average(light) || 1
  return {
    rate, turns: turns.length, strong: (Math.sqrt(power / n) / mean) * 100, swing: (Math.sqrt(average(light.map((v) => (v - mean) ** 2))) / mean) * 100, together: together / all,
    loose: chance(waits), swell: chance(waits.map((_, k) => sum(wave.slice(turns[k], turns[k + 1]).map((v) => v * v)) / waits[k])) / 2,
  }
}

/** What one clip says about how it moves. `tall` is the height of the whole picture in the same pixels as the frames. */
export function motion(frames, fps, tall) {
  const { width, height } = frames[0], by = Math.ceil(Math.max(width, height) / LONGEST)
  let amount = 0
  const soft = frames.map((frame) => ({ data: blur(frame.data, width, height, 1) })) // grain is gone in the average of nine pixels, and whatever really moves is not
  for (const gap of GAPS) {
    const pairs = frames.length - gap
    if (pairs < 4) break
    // Pairs from all over the clip and never at a steady step: a clip that shows each picture twice looks still through every second one.
    const some = Math.min(pairs, 40), at = Array.from({ length: some }, (_, k) => (some === pairs ? k : Math.floor(((k * 0.618034) % 1) * pairs)))
    amount = Math.max(amount, average(at.map((i) => apart(soft[i], soft[i + gap])[1])))
  }
  if (amount < MOVES) return { amount: 0 }
  const small = by === 1 ? frames : frames.map(({ data }) => {
    const w = Math.floor(width / by), h = Math.floor(height / by), out = new Float32Array(w * h)
    for (let y = 0; y < h * by; y++) for (let x = 0; x < w * by; x++) out[Math.floor(y / by) * w + Math.floor(x / by)] += data[y * width + x] / by / by
    return { data: out, width: w, height: h }
  })
  const seconds = frames.length / fps, way = travel(small, fps), share = (pixels) => (pixels * by * 100) / tall // of the height, in percent
  return {
    seconds, amount: Math.max(0.01, round(amount * 100)), flicker: flicker(small, fps), lasting: lasting(small, fps), unsure: !!way?.unsure,
    travel: way?.path ? { ...way, path: way.path.map(([t, d]) => [t, share(d)]), fine: share(2), far: share(way.path.at(-1)[1]) > 8 * calm(seconds), long: share(Math.hypot(...way.way) * frames.length) > 12 * calm(seconds) } : null,
  }
}

/** After how long a clip has come so far. */
const when = (path, far) => { const k = path.findIndex(([, d]) => d >= far), [t0, d0] = path[k - 1], [t1, d1] = path[k]; return t0 + ((t1 - t0) * (far - d0)) / (d1 - d0) }
/** The speeds of two clips over the same distance: of all the distances both of them came, the one whose answer is in the middle. */
function speeds(a, b) {
  const far = 0.999 * Math.min(a.path.at(-1)[1], b.path.at(-1)[1]), near = Math.min(far / 3, Math.max(a.fine, b.fine)) // a shift of two pixels is the least that can be read
  const marks = [far, ...[...a.path, ...b.path].map(([, d]) => d).filter((d) => d > near && d < far)]
  const both = marks.map((d) => [d / when(a.path, d), d / when(b.path, d)]).sort(([a, b], [c, d]) => b / a - d / c)
  return both[both.length >> 1]
}
const compass = ([x, y]) => [y < -0.4 * Math.hypot(x, y) ? 'up' : y > 0.4 * Math.hypot(x, y) ? 'down' : '', x < -0.4 * Math.hypot(x, y) ? 'left' : x > 0.4 * Math.hypot(x, y) ? 'right' : ''].filter(Boolean).join(' and ')
const turned = ([a, b], [c, d]) => (Math.atan2(a * d - b * c, a * c + b * d) * 180) / Math.PI

/** How much each frame differs from the one before it. */
export const changes = (frames) => frames.slice(1).map((frame, i) => difference(frames[i], frame))

/** Frames that jump away from their neighbours and back. A cut jumps once and is left alone. */
export function glitches(frames) {
  const steps = changes(frames), usual = Math.max(median(steps), 0.002), found = []
  for (let i = 1; i < frames.length - 1; i++) {
    if (steps[i - 1] > usual * FLASH && steps[i] > usual * FLASH && difference(frames[i - 1], frames[i + 1]) < Math.min(steps[i - 1], steps[i]) * 0.7) found.push(i)
  }
  return found
}

// Side by side.

const hex = (color) => '#' + color.map((v) => v.toString(16).padStart(2, '0')).join('')
const colors = (a, b) => Math.hypot(...a.map((v, i) => v - b[i])) / Math.sqrt(3)
const times = (value) => (value >= 10 ? Math.round(value) : round(value, value < 1 ? 2 : 1))

/** The rows about how two clips move. What one of them cannot answer gets no row: nothing is said rather than something that may be chance. */
function moves(a, b, { add, scaled, first, second }) {
  const real = (side) => side.travel || side.amount >= LEAST
  if (!real(a) && !real(b)) return
  if (!a.amount || !b.amount) return add('movement', a.amount ? 'moves' : 'still', b.amount ? 'moves' : 'still', true, `the ${a.amount ? first : second} moves and the ${a.amount ? second : first} does not`)
  const wider = calm(Math.min(a.seconds, b.seconds)), off = (by, slack, ...loose) => Math.abs(Math.log(by)) > Math.max(wider * Math.log(slack), 2.5 * Math.hypot(...loose))
  if (!real(a) || !real(b)) return scaled('movement', a.amount, b.amount, 2, LEAST, ['', 'changes # times as much from moment to moment'], '%')
  // Light is a matter of its own where it makes up most of the change. It has a beat once it has come and gone a few times, at least once a second.
  const beats = ({ flicker: { turns, rate } }) => turns >= 5 && rate >= 1, lit = ({ flicker: { together, strong } }) => together > 0.4 && strong > 0.4
  const both = (lit(a) || lit(b)) && beats(a) && beats(b), only = (one, other) => lit(one) && beats(one) && other.flicker.swing < one.flicker.strong / 2
  const hasty = (side) => lit(side) && !beats(side) && !(side.flicker.rate < 1.5) // flickers, in a clip too short to count how often
  if (a.travel && b.travel) {
    const [v, w] = speeds(a.travel, b.travel), [one, two] = [a, b].map((side) => compass(side.travel.way)), row = ['speed', `${times(v)}%/s ${one}`, `${times(w)}%/s ${two}`]
    const by = turned(a.travel.way, b.travel.way), aside = Math.max(45, (2.5 * Math.hypot(a.travel.swerve, b.travel.swerve) * 180) / Math.PI)
    if (Math.abs(by) <= aside) add(...row, off(w / v, 1.3, a.travel.loose, b.travel.loose), `the ${second} moves ${times(w / v)} times as fast`)
    else if (a.travel.long && b.travel.long) add(...row, true, one !== two ? `the ${second} goes ${two} and the ${first} goes ${one}` : `the ${second} goes ${Math.round(Math.abs(by))} degrees ${by > 0 ? 'clockwise' : 'counterclockwise'} from the way the ${first} goes`)
  } else if ((a.travel?.far && !b.unsure) || (b.travel?.far && !a.unsure)) {
    const [goes, name, other] = a.travel ? [a, first, second] : [b, second, first]
    add('speed', a.travel ? 'travels' : 'in place', b.travel ? 'travels' : 'in place', true, `the ${name} moves steadily ${compass(goes.travel.way)} and the ${other} does not, or is too fast or too slow to follow`)
  } else if (!both && !only(a, b) && !only(b, a) && !hasty(a) && !hasty(b)) {
    if (a.lasting && b.lasting) {
      const by = median(a.lasting.times.map((t, i) => t / b.lasting.times[i])), wrong = off(by, 1.5, a.lasting.loose, b.lasting.loose), [x, y] = [a, b].map((side) => `${side.lasting.times[1].toFixed(2)} s`)
      if (wrong || !a.lasting.brief || !b.lasting.brief) add('shapes last', x, y, wrong, `the ${second} changes ${times(by)} times as fast`) // two that are gone within a frame may still not be the same
    } else if (a.lasting || b.lasting) { // the other changes once, or so slowly that a tenth of its clip is not enough
      const [x, y] = [a, b].map((side) => side.lasting?.times[1] ?? side.seconds / 10), by = x / y, told = ({ lasting }, time) => `${lasting ? '' : 'over '}${time.toFixed(2)} s`
      if (off(by, 1.5, (a.lasting ?? b.lasting).loose)) add('shapes last', told(a, x), told(b, y), true, `the ${second} changes at ${a.lasting ? 'most' : 'least'} ${times(by)} times as fast`)
    }
  }
  const beat = ({ flicker: { rate, strong } }) => `${times(rate)}/s by ${times(strong)}%`
  if (both) {
    const [one, two] = [a.flicker, b.flicker], fast = two.rate / one.rate, much = two.strong / one.strong
    if (off(much, 1.75, one.swell, two.swell)) add('flicker', beat(a), beat(b), true, `the light of the ${second} changes ${times(much)} times as much`)
    else add('flicker', beat(a), beat(b), off(fast, 1.4, one.loose, two.loose), `the light of the ${second} flickers ${times(fast)} times as fast`)
  } else if (only(a, b)) add('flicker', beat(a), 'steady', true, `the light of the ${first} flickers and that of the ${second} does not`)
  else if (only(b, a)) add('flicker', 'steady', beat(b), true, `the light of the ${second} flickers and that of the ${first} does not`)
  scaled('movement', a.amount, b.amount, 2 ** wider, LEAST, ['', 'changes # times as much from moment to moment'], '%')
}

/** One row per number: { what, a, b, off, says }. `off` marks what is worth a look. */
export function against(a, b, [first, second] = ['reference', 'mockup']) {
  const rows = [], add = (what, one, two, off, says) => rows.push({ what, a: one, b: two, off, says: off ? says : 'close' })
  const ratio = (one, two) => (one > 0 ? two / one : two > 0 ? Infinity : 1)
  const scaled = (what, one, two, slack, least, verb, unit = '') => {
    const by = ratio(one, two)
    add(what, one + unit, two + unit, (by > slack || by < 1 / slack) && Math.abs(two - one) > least,
      by === Infinity ? `the ${second} ${verb[0]} and the ${first} does not` : `the ${second} ${verb[1].replace('#', times(by))}`)
  }
  const points = (what, one, two, least, noun) => add(what, one + '%', two + '%', Math.abs(two - one) > least, `the ${second} has ${two > one ? 'more' : 'less'} ${noun}: ${two}% against ${one}%`)
  scaled('brightness', a.brightness, b.brightness, 1.2, 1.5, ['has light', 'is # times as bright'], '%')
  points('black', a.black, b.black, 8, 'pure black')
  points('burnt out', a.clipped, b.clipped, 1.5, 'burnt out white')
  add('average color', hex(a.color), hex(b.color), colors(a.color, b.color) > 16, `the ${second} averages ${hex(b.color)} against ${hex(a.color)}`)
  add('hottest color', hex(a.hottest), hex(b.hottest), colors(a.hottest, b.hottest) > 28, `the brightest part of the ${second} is ${hex(b.hottest)} against ${hex(a.hottest)}`)
  scaled('fine detail', a.detail, b.detail, 1.5, 0.15, ['has fine detail', 'has # times the fine detail'])
  if (a.motion && b.motion) moves(a.motion, b.motion, { add, scaled, first, second })
  return rows
}
